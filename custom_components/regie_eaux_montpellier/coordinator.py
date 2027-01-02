"""Poll once a day and retain historical readings across restarts."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later, async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import InvalidAuth, MFARequired, MontpellierClient, PortalError, PortalSession, TemporaryError
from .const import (
    CONF_CONTRACT, CONF_COST_ENABLED, CONF_REAUTH_DEFERRED_UNTIL, CONF_TARIFFS,
    DOMAIN, NAME, REAUTH_IGNORED,
)
from .contract import ContractSummary
from .history import PARIS, Reading, decode_history, encode_history, hourly_totals, merge_readings
from .http import PortalTransport
from .intervals import suspected_duplicate
from .periods import Periods, periods
from .session import SessionCache
from .statistics import WaterCostStatistics, WaterStatistics
from .tariffs import decode_tariffs, estimate_costs

_LOGGER = logging.getLogger(__name__)
MIN_REFRESH_INTERVAL = 60
DAILY_REFRESH_TIME = time(5, 15)


class WaterCoordinator(DataUpdateCoordinator[tuple[Reading, ...]]):
    """Fetch, persist and publish a contract's meter history."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, transport: PortalTransport,
        cache: SessionCache, session: PortalSession,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=NAME,
            config_entry=entry,
        )
        contract_key = entry.unique_id
        assert contract_key is not None
        self.contract_key = contract_key
        self._contract = entry.data[CONF_CONTRACT]
        self._session_cache = cache
        self._client = MontpellierClient(
            transport, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD], session
        )
        self.summary = ContractSummary(self, self._client, self._contract)
        self._store: Store[dict] = Store(
            hass, 1, f"{DOMAIN}.{contract_key}", private=True, atomic_writes=True
        )
        self._statistics = WaterStatistics(hass, contract_key)
        self._cost_statistics = WaterCostStatistics(hass, contract_key)
        self._readings: tuple[Reading, ...] = ()
        self._period_cache: tuple[date, Periods] | None = None
        self.last_sync: datetime | None = None
        self._failures = 0
        self._next_attempt = 0.0
        self._needs_publish = True
        self._cancel_daily_refresh: Callable[[], None] | None = None
        self._cancel_retry: Callable[[], None] | None = None
        self._cancel_reauth_reminder: Callable[[], None] | None = None
        self.auth_pending = False

    @property
    def portal_connected(self) -> bool:
        return self.last_update_success and not self.auth_pending

    @property
    def reauth_pending(self) -> bool:
        return self.auth_pending or isinstance(self.last_exception, ConfigEntryAuthFailed)

    @callback
    def async_schedule_reauth_reminder(self) -> None:
        """Restore a deferred repair without logging in or sending an email."""
        until = self.config_entry.options.get(CONF_REAUTH_DEFERRED_UNTIL)
        if not self.auth_pending or until == REAUTH_IGNORED or until is None:
            return
        now = dt_util.utcnow()
        if until <= now.timestamp():
            self.config_entry.async_start_reauth(self.hass)
            return
        self._cancel_reauth_reminder = async_track_point_in_utc_time(
            self.hass, self._async_reauth_reminder, dt_util.utc_from_timestamp(until)
        )

    async def _async_reauth_reminder(self, _now: datetime) -> None:
        self._cancel_reauth_reminder = None
        if not self.hass.is_stopping and self.auth_pending:
            self.config_entry.async_start_reauth(self.hass)

    @callback
    def async_reconnect(self) -> None:
        """Explicitly reopen the native reauth form, without requesting a code."""
        if self.reauth_pending:
            self.config_entry.async_start_reauth(self.hass)


    @callback
    def async_schedule_daily_refresh(self) -> None:
        """Schedule the next 05:15 in Paris independently of other refreshes."""
        now = dt_util.utcnow().astimezone(PARIS)
        next_refresh = datetime.combine(now.date(), DAILY_REFRESH_TIME, PARIS)
        if next_refresh <= now:
            next_refresh += timedelta(days=1)
        self._cancel_daily_refresh = async_track_point_in_utc_time(
            self.hass, self._async_daily_refresh, dt_util.as_utc(next_refresh)
        )

    async def _async_daily_refresh(self, _scheduled_time: datetime) -> None:
        if self._cancel_daily_refresh is None or self.hass.is_stopping:
            return
        self.async_schedule_daily_refresh()
        if self.config_entry.pref_disable_polling:
            return
        if not self.last_update_success and isinstance(self.last_exception, ConfigEntryAuthFailed):
            return
        await self.async_manual_refresh()

    async def _async_retry_refresh(self, _now: datetime) -> None:
        self._cancel_retry = None
        if (
            self._cancel_daily_refresh
            and not self.hass.is_stopping
            and not self.config_entry.pref_disable_polling
        ):
            await self.async_request_refresh()

    async def async_shutdown(self) -> None:
        """Stop the daily and retry timers when the entry unloads."""
        if self._cancel_daily_refresh:
            self._cancel_daily_refresh()
            self._cancel_daily_refresh = None
        if self._cancel_retry:
            self._cancel_retry()
            self._cancel_retry = None
        if self._cancel_reauth_reminder:
            self._cancel_reauth_reminder()
            self._cancel_reauth_reminder = None
        await super().async_shutdown()

    @property
    def latest(self) -> Reading | None:
        """Return the latest cached reading even during an outage."""
        return self._readings[-1] if self._readings else None

    @property
    def statistic_id(self) -> str:
        """Return the identifier displayed in the Energy setup."""
        return self._statistics.statistic_id

    @property
    def first_volume_day(self) -> date | None:
        """Return the first cached measurement that can be priced."""
        return next(
            (reading.day for reading in self._readings if reading.volume_litres is not None),
            None,
        )

    @property
    def calendar_totals(self) -> Periods:
        """Share a single calculation across sensors until local midnight or an update."""
        today = dt_util.utcnow().astimezone(PARIS).date()
        if self._period_cache is None or self._period_cache[0] != today:
            options = self.config_entry.options
            prices = (
                decode_tariffs(options.get(CONF_TARIFFS, []))
                if options.get(CONF_COST_ENABLED) else ()
            )
            self._period_cache = (today, periods(self._readings, today, prices))
        return self._period_cache[1]

    @callback
    def async_publish_costs(self) -> None:
        """Update estimated costs using cached readings and the stored tariff history."""
        self._period_cache = None
        options = self.config_entry.options
        if options.get(CONF_COST_ENABLED):
            tariffs = decode_tariffs(options.get(CONF_TARIFFS, []))
            self._cost_statistics.publish(estimate_costs(self._readings, tariffs))

    async def async_manual_refresh(self) -> None:
        """Respect the refresh cooldown and any server rate limit."""
        if self.reauth_pending:
            return
        if monotonic() >= self._next_attempt:
            await self.async_request_refresh()

    async def _async_setup(self) -> None:
        if (stored := await self._store.async_load()) is not None:
            self._readings = decode_history(stored)

    async def _async_update_data(self) -> tuple[Reading, ...]:
        # Keep the entry loaded and expose cached readings after a deferred
        # MFA repair, including after a cold HA restart. Reporting connection
        # status is independent of the coordinator's cached-data availability.
        if (self._client.session.requires_mfa
                and CONF_REAUTH_DEFERRED_UNTIL in self.config_entry.options):
            self.auth_pending = True
            return self._readings
        if monotonic() < self._next_attempt:
            if self.last_update_success:
                return self._readings
            raise UpdateFailed(
                "Portal retry is delayed", retry_after=max(1, self._next_attempt - monotonic())
            )

        self._next_attempt = monotonic() + MIN_REFRESH_INTERVAL
        if self._cancel_retry:
            self._cancel_retry()
            self._cancel_retry = None
        try:
            returned = await self._client.fetch_readings(self._contract)
        except MFARequired as err:
            await self._session_cache.save(self._client.session)
            raise ConfigEntryAuthFailed(str(err)) from None
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from None
        except TemporaryError as err:
            # 15, 30, 60, then 120 minutes unless the server asks for longer.
            self._failures = min(self._failures + 1, 4)
            delay = max(900 * 2 ** (self._failures - 1), err.retry_after or 0)
            self._next_attempt = monotonic() + delay
            if self._cancel_daily_refresh and not self.config_entry.pref_disable_polling:
                self._cancel_retry = async_call_later(
                    self.hass, delay, self._async_retry_refresh
                )
            raise UpdateFailed(str(err), retry_after=delay) from None
        except PortalError as err:
            self._failures = 0
            raise UpdateFailed(str(err)) from None

        self._failures = 0
        merged = merge_readings(self._readings, returned)
        if merged != self._readings:
            if suspected_duplicate(merged, self._readings):
                raise UpdateFailed(
                    "Repeated positive volume at an unchanged meter index. "
                    "Previous history retained pending verification."
                )
            await self._store.async_save(encode_history(merged))
            self._readings = merged
            self._needs_publish = True

        if self._needs_publish:
            self._statistics.publish(hourly_totals(self._readings))
            self._needs_publish = False

        self.async_publish_costs()
        self.last_sync = dt_util.utcnow()
        self.summary.schedule()
        return self._readings


WaterConfigEntry = ConfigEntry[WaterCoordinator]
