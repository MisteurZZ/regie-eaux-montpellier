"""User interface configuration and reauthentication."""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from hashlib import sha256
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util import dt as dt_util

from .api import (
    CodeExpired,
    CodeRejected,
    ContractError,
    InvalidAuth,
    LoginProtocolError,
    MFARequired,
    MontpellierClient,
    PortalSession,
    ProtocolError,
    TemporaryError,
)
from .billing import BILLING, DEBITS, PROVIDER
from .const import (
    CONF_ALERT_PER_DAY,
    CONF_ALERT_THRESHOLD,
    CONF_CONTRACT,
    CONF_REAUTH_DEFERRED_UNTIL,
    REAUTH_IGNORED,
    CONF_COST_ENABLED,
    CONF_TARIFFS,
    DEFAULT_ALERT_THRESHOLD,
    DOMAIN,
    NAME,
)
from .history import PARIS
from .http import PortalTransport
from .session import SessionCache
from .tariffs import (
    DEFAULT_PRICE_PER_M3,
    InvalidPrice,
    RetroactiveTariff,
    Tariff,
    decode_tariffs,
    encode_tariffs,
    parse_price,
    set_estimated_tariff,
)

_LOGGER = logging.getLogger(__name__)
_PRICE_FIELD = "price_per_m3"
_EFFECTIVE_DATE_FIELD = "tariff_effective_from"
_CONTRACT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")


def _credentials_schema(*, include_contract: bool) -> vol.Schema:
    fields = {
        vol.Required(CONF_USERNAME): TextSelector(),
        vol.Required(CONF_PASSWORD): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
    }
    if include_contract:
        fields[vol.Required(CONF_CONTRACT)] = TextSelector()
    return vol.Schema(fields)


class WaterConfigFlow(ConfigFlow, domain=DOMAIN):
    """Use one config entry per contract."""

    VERSION = 1

    _entry: ConfigEntry | None = None
    _data: dict[str, str]
    _cache: SessionCache
    _session: PortalSession

    def _prepare(self, data: dict[str, str], key: str) -> None:
        self._data = data
        self._cache = SessionCache(self.hass, key, data[CONF_USERNAME])
        self._session = PortalSession()

    def _credentials_form(self, errors: dict[str, str]) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="reauth_confirm" if self._entry else "user",
            data_schema=_credentials_schema(include_contract=self._entry is None),
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add the number printed on a water bill."""
        if user_input is None:
            return self._credentials_form({})
        contract = user_input[CONF_CONTRACT].strip()
        if not _CONTRACT_PATTERN.fullmatch(contract):
            return self._credentials_form({CONF_CONTRACT: "invalid_contract"})
        key = sha256(contract.encode()).hexdigest()[:20]
        await self.async_set_unique_id(key)
        self._abort_if_unique_id_configured()
        return await self._credentials(user_input, contract, key)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Do not generate an email merely by opening the repair."""
        self._entry = self._get_reauth_entry()
        assert self._entry.unique_id
        self._prepare(dict(self._entry.data), self._entry.unique_id)
        self._session = await self._cache.load()
        if self._session.requires_mfa:
            if self._session.waiting:
                return self._code_form()
            return self._request_form()
        return self._credentials_form({})

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self._credentials_form({})
        assert self._entry and self._entry.unique_id
        return await self._credentials(
            user_input, self._entry.data[CONF_CONTRACT], self._entry.unique_id
        )

    async def _credentials(self, user_input, contract, key) -> ConfigFlowResult:
        username = user_input[CONF_USERNAME].strip()
        if not username or not user_input[CONF_PASSWORD]:
            return self._credentials_form({"base": "invalid_auth"})
        self._prepare({
            CONF_USERNAME: username,
            CONF_PASSWORD: user_input[CONF_PASSWORD],
            CONF_CONTRACT: contract,
        }, key)
        return await self._validate()

    def _reauth_actions(self) -> dict:
        if not self._entry or not self._session.requires_mfa:
            return {}
        return {
            vol.Optional("reauth_action", default="reconnect"): SelectSelector(
                SelectSelectorConfig(
                    options=["reconnect", "defer", "ignore"],
                    translation_key="reauth_action",
                )
            )
        }

    def _defer_reauth(self, user_input: dict[str, Any]) -> ConfigFlowResult | None:
        action = user_input.get("reauth_action")
        if not self._entry or not self._session.requires_mfa or action not in ("defer", "ignore"):
            return None
        until = (
            (dt_util.utcnow() + timedelta(hours=24)).timestamp()
            if action == "defer" else REAUTH_IGNORED
        )
        self.hass.config_entries.async_update_entry(
            self._entry,
            options={**self._entry.options, CONF_REAUTH_DEFERRED_UNTIL: until},
        )
        # Reload even if the entry failed setup, so its cached readings and
        # manual reconnect button remain accessible. No portal request is made.
        return self.async_update_reload_and_abort(
            self._entry, reason="reauth_deferred" if action == "defer" else "reauth_ignored"
        )

    def _code_form(self, error: str | None = None) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="mfa",
            data_schema=vol.Schema({
                vol.Optional("code"): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Optional("resend", default=False): BooleanSelector(),
                **self._reauth_actions(),
            }),
            errors={"base": error} if error else {},
        )

    def _request_form(self, error: str | None = None) -> ConfigFlowResult:
        return self.async_show_form(
            step_id="request_code", data_schema=vol.Schema(self._reauth_actions()),
            errors={"base": error} if error else {},
        )

    async def async_step_request_code(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self._request_form()
        if result := self._defer_reauth(user_input):
            return result
        return await self._validate()

    async def async_step_mfa(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self._code_form() if self._session.waiting else self._request_form()
        if result := self._defer_reauth(user_input):
            return result
        if user_input.get("resend"):
            return await self._validate()
        if not self._session.waiting:
            return self._request_form("expired_code")
        return await self._validate(user_input.get("code") or "")

    async def _validate(self, code: str | None = None) -> ConfigFlowResult:
        """A successful code must also grant access to this specific contract."""
        transport = PortalTransport(self.hass, self._cache.cookies)
        try:
            client = MontpellierClient(
                transport, self._data[CONF_USERNAME], self._data[CONF_PASSWORD], self._session
            )
            if code is None:
                await client.start_login()
            else:
                await client.submit_code(code)
            await client.fetch_readings(self._data[CONF_CONTRACT], allow_login=False)
        except CodeRejected:
            return self._code_form("invalid_code")
        except CodeExpired:
            return self._request_form("expired_code")
        except MFARequired:
            if self._session.waiting:
                if self._entry:
                    await self._cache.save(self._session)
                return self._code_form()
            return self._request_form("expired_code")
        except InvalidAuth:
            return self._credentials_form({"base": "invalid_auth"})
        except ContractError:
            return self._credentials_form({"base": "invalid_contract"})
        except TemporaryError:
            if self._session.waiting:
                return self._code_form("cannot_connect")
            if self._session.requires_mfa:
                return self._request_form("cannot_connect")
            return self._credentials_form({"base": "cannot_connect"})
        except LoginProtocolError as err:
            _LOGGER.warning("Portal login validation failed: %s", err)
            return self._credentials_form({"base": "unexpected_login_response"})
        except ProtocolError as err:
            _LOGGER.warning("Portal readings validation failed: %s", err)
            return self._credentials_form({"base": "unexpected_response"})
        finally:
            transport.close()

        if self._session.requires_mfa:
            await self._cache.save(self._session)
        elif self._entry:
            await self._cache.remove()
        if self._entry:
            if CONF_REAUTH_DEFERRED_UNTIL in self._entry.options:
                options = dict(self._entry.options)
                options.pop(CONF_REAUTH_DEFERRED_UNTIL)
                self.hass.config_entries.async_update_entry(self._entry, options=options)
            return self.async_update_reload_and_abort(self._entry, data_updates=self._data)
        self._abort_if_unique_id_configured()
        assert self.unique_id
        return self.async_create_entry(title=f"{NAME} ({self.unique_id[-6:]})", data=self._data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the per-contract alert and cost options."""
        return WaterOptionsFlow()


class WaterOptionsFlow(OptionsFlow):
    """Configure alerts and the optional dated price estimate."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Save cost options without reloading the integration or the portal."""
        entry = self.config_entry
        options = entry.options
        tariffs = decode_tariffs(options.get(CONF_TARIFFS, []))
        today = dt_util.utcnow().astimezone(PARIS).date()
        errors = {}

        if user_input is not None:
            updated = {
                **options,
                **{k: user_input.get(k, options.get(k, False)) for k in (BILLING, DEBITS, PROVIDER)},
                CONF_ALERT_PER_DAY: user_input.get(
                    CONF_ALERT_PER_DAY, options.get(CONF_ALERT_PER_DAY, False)
                ),
                CONF_ALERT_THRESHOLD: int(user_input[CONF_ALERT_THRESHOLD]),
                CONF_COST_ENABLED: user_input[CONF_COST_ENABLED],
            }
            if not updated[CONF_COST_ENABLED]:
                return self.async_create_entry(data=updated)

            try:
                price = parse_price(user_input[_PRICE_FIELD])
            except InvalidPrice:
                errors[_PRICE_FIELD] = "invalid_price"
            try:
                effective_from = date.fromisoformat(user_input[_EFFECTIVE_DATE_FIELD])
            except (ValueError, TypeError):
                errors[_EFFECTIVE_DATE_FIELD] = "invalid_tariff_date"

            if not errors:
                try:
                    tariffs = set_estimated_tariff(tariffs, Tariff(effective_from, price), today)
                except RetroactiveTariff:
                    errors[_EFFECTIVE_DATE_FIELD] = "retroactive_tariff"
                else:
                    updated[CONF_TARIFFS] = encode_tariffs(tariffs)
                    return self.async_create_entry(data=updated)

        if tariffs:
            price = tariffs[-1].price_per_m3
            effective_from = max(tariffs[-1].effective_from, today + timedelta(days=1))
        else:
            price = DEFAULT_PRICE_PER_M3
            coordinator = getattr(entry, "runtime_data", None)
            effective_from = getattr(coordinator, "first_volume_day", None) or today

        defaults = {
            CONF_ALERT_PER_DAY: options.get(CONF_ALERT_PER_DAY, False),
            CONF_ALERT_THRESHOLD: options.get(CONF_ALERT_THRESHOLD, DEFAULT_ALERT_THRESHOLD),
            CONF_COST_ENABLED: options.get(CONF_COST_ENABLED, False),
            _PRICE_FIELD: float(price),
            _EFFECTIVE_DATE_FIELD: effective_from.isoformat(),
            **(user_input or {}),
        }
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ALERT_THRESHOLD, default=defaults[CONF_ALERT_THRESHOLD]
                    ): NumberSelector(NumberSelectorConfig(min=0, step=1, mode=NumberSelectorMode.BOX)),
                    vol.Required(
                        CONF_ALERT_PER_DAY, default=defaults[CONF_ALERT_PER_DAY]
                    ): BooleanSelector(),
                    vol.Required(
                        CONF_COST_ENABLED, default=defaults[CONF_COST_ENABLED]
                    ): BooleanSelector(),
                    vol.Required(_PRICE_FIELD, default=defaults[_PRICE_FIELD]): NumberSelector(
                        NumberSelectorConfig(
                            min=0,
                            step="any",
                            mode=NumberSelectorMode.BOX,
                            unit_of_measurement="€/m³",
                        )
                    ),
                    vol.Required(
                        _EFFECTIVE_DATE_FIELD, default=defaults[_EFFECTIVE_DATE_FIELD]
                    ): DateSelector(),
                    **{
                        vol.Required(key, default=defaults.get(key, options.get(key, False))):
                            BooleanSelector()
                        for key in (BILLING, DEBITS, PROVIDER)
                    },
                }
            ),
            errors=errors,
        )
