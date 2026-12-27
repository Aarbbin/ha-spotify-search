"""Spotify Search: search the Spotify catalogue from Home Assistant.

Registers the action ``spotify_search.search``, which returns songs, albums,
playlists and artists. It uses your own Spotify developer app (client
credentials), so it does not share anyone else's rate limit.
"""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SpotifyError, SpotifySearchClient
from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_MARKET,
    DEFAULT_MARKET,
    DOMAIN,
    MAX_LIMIT,
    SEARCH_TYPES,
)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = ["media_player"]

SEARCH_SCHEMA = vol.Schema(
    {
        vol.Required("query"): vol.All(cv.string, vol.Length(min=1, max=200)),
        vol.Optional("types", default=SEARCH_TYPES): vol.All(
            cv.ensure_list, [vol.In(SEARCH_TYPES)]
        ),
        vol.Optional("limit", default=MAX_LIMIT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=MAX_LIMIT)
        ),
    }
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Spotify Search from a config entry."""
    client = SpotifySearchClient(
        async_get_clientsession(hass),
        entry.data[CONF_CLIENT_ID],
        entry.data[CONF_CLIENT_SECRET],
        entry.data.get(CONF_MARKET, DEFAULT_MARKET),
    )
    entry.runtime_data = client
    hass.data.setdefault(DOMAIN, {})["client"] = client

    async def handle_search(call: ServiceCall) -> ServiceResponse:
        current = hass.data.get(DOMAIN, {}).get("client")
        if current is None:
            raise HomeAssistantError("Spotify Search is not set up")
        try:
            return await current.search(
                call.data["query"], call.data["types"], call.data["limit"]
            )
        except SpotifyError as err:
            raise HomeAssistantError(str(err)) from err

    if not hass.services.has_service(DOMAIN, "search"):
        hass.services.async_register(
            DOMAIN,
            "search",
            handle_search,
            schema=SEARCH_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data.get(DOMAIN, {}).pop("client", None)
    hass.services.async_remove(DOMAIN, "search")
    return True
