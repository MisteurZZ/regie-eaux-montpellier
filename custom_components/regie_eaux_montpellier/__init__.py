"""Home Assistant integration for the Montpellier water utility."""

from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import WaterConfigEntry

PLATFORMS = ("sensor", "binary_sensor", "button")


async def async_setup_entry(hass: HomeAssistant, entry: WaterConfigEntry) -> bool:
    """Validate the portal connection and set up the contract platforms."""
    # The client and history helpers can also be imported without Home Assistant.
    await hass.async_add_import_executor_job(import_module, ".coordinator", __name__)
    from homeassistant.const import CONF_USERNAME
    from .coordinator import WaterCoordinator
    from .session import SessionCache
    from .http import PortalTransport

    assert entry.unique_id
    cache = SessionCache(hass, entry.unique_id, entry.data[CONF_USERNAME])
    session = await cache.load()
    transport = PortalTransport(hass, cache.cookies)
    coordinator = WaterCoordinator(hass, entry, transport, cache, session)
    entry.async_on_unload(transport.close)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.async_schedule_daily_refresh()
    coordinator.async_schedule_reauth_reminder()
    if coordinator.auth_pending:
        coordinator.summary.schedule()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WaterConfigEntry) -> bool:
    """Unload the platforms and let HA run the entry cleanup callbacks."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_entry_updated(hass: HomeAssistant, entry: WaterConfigEntry) -> None:
    """Apply alert and cost options using the cached readings."""
    entry.runtime_data.summary.schedule()
    entry.runtime_data.async_publish_costs()
    entry.runtime_data.async_update_listeners()


async def async_remove_entry(hass: HomeAssistant, entry: WaterConfigEntry) -> None:
    """Discard optional financial snapshots on contract removal."""
    from homeassistant.const import CONF_USERNAME
    from homeassistant.helpers.storage import Store

    from .const import DOMAIN
    from .session import SessionCache

    if entry.unique_id:
        await SessionCache(hass, entry.unique_id, entry.data[CONF_USERNAME]).remove()
        await Store(hass, 1, f"{DOMAIN}.billing.{entry.unique_id}", private=True).async_remove()
