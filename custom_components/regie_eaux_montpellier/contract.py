"""Optional, isolated account queries after a successful meter refresh."""

import asyncio
from datetime import date, timedelta
import logging

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import TemporaryError
from .billing import FIELDS, enabled, normalize, snapshot
from .const import DOMAIN
from .history import PARIS

_LOGGER = logging.getLogger(__name__)


class ContractSummary:
    def __init__(self, owner, client, contract):
        self.owner = owner
        self.client = client
        self.contract = contract
        self.store = Store(owner.hass, 1, f"{DOMAIN}.billing.{owner.contract_key}",
                           private=True, atomic_writes=True)
        self.cache = {}
        self.loaded = False
        self.lock = asyncio.Lock()
        self.blocked_until = 0

    def active(self, source: str) -> bool:
        return enabled(self.owner.config_entry.options, source)

    def value(self, source: str, key: str) -> str | bool | None:
        data = self.cache.get(source, {})
        if not self.active(source) or not data.get("ok"):
            return None
        if source == "reading_kind" and data.get("measurement") != self.measurement():
            return None
        today = dt_util.utcnow().astimezone(PARIS).date()
        return snapshot(source, data["values"], today).get(key)

    def measurement(self):
        latest = self.owner.latest
        if latest:
            return [latest.measured_at.isoformat(), latest.index_litres]
        return None

    def schedule(self):
        if self.cache or any(self.active(s) for s in FIELDS):
            self.owner.config_entry.async_create_task(
                self.owner.hass, self.update(), "Water account summaries"
            )

    async def update(self):
        async with self.lock:
            try:
                await self._refresh()
            except Exception:
                _LOGGER.warning("Optional water account cache unavailable")
            finally:
                self.owner.async_update_listeners()

    async def _refresh(self):
        if not self.loaded:
            saved = await self.store.async_load() or {}
            self.cache = saved.get("sources", {})
            self.blocked_until = saved.get("blocked_until", 0)
            self.loaded = True
        now = dt_util.utcnow().astimezone(PARIS)
        # One billing cycle per local 05:15, including across HA restarts.
        cycle = (now - timedelta(hours=5, minutes=15)).date()
        previous = self.cache.copy()
        for source in FIELDS:
            if not self.active(source):
                self.cache.pop(source, None)
                continue
            if (self.owner.config_entry.pref_disable_polling or not self.owner.portal_connected
                    or self.blocked_until > now.timestamp()):
                continue
            old = self.cache.get(source, {})
            current = self.measurement() if source == "reading_kind" else None
            if source == "reading_kind" and current is None:
                continue
            if old.get("next", "") > cycle.isoformat() and current == old.get("measurement"):
                continue
            record = {"ok": False, "next": (cycle + timedelta(days=1)).isoformat()}
            try:
                if source == "reading_kind":
                    record["measurement"] = current
                    label = await self.client.fetch_kind(self.contract, self.owner.latest)
                    values = {"reading_kind": label}
                else:
                    payload = await self.client.fetch_summary(self.contract, source)
                    values = normalize(source, payload, self.contract)
                record.update(ok=True, values=values, fetched=now.isoformat())
                if source == "schedule":
                    expiry = cycle + timedelta(days=7)
                    if values and max(values) >= now.date().isoformat():
                        expiry = min(expiry, date.fromisoformat(max(values)) + timedelta(days=1))
                    record["next"] = expiry.isoformat()
            except TemporaryError as exc:
                self.blocked_until = now.timestamp() + max(900, exc.retry_after or 0)
            except Exception:
                # Responses and transport errors may contain personal data.
                _LOGGER.warning("Optional water summary unavailable (%s)", source)
            if self.active(source):
                self.cache[source] = record
            else:
                self.cache.pop(source, None)
        if previous != self.cache:
            if self.cache:
                await self.store.async_save({"sources": self.cache, "blocked_until": self.blocked_until})
            else:
                await self.store.async_remove()
