"""Config flow for Spotify Search."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SpotifyAuthError, SpotifyError, SpotifySearchClient
from .const import CONF_CLIENT_ID, CONF_CLIENT_SECRET, CONF_MARKET, DEFAULT_MARKET, DOMAIN


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_CLIENT_ID, default=defaults.get(CONF_CLIENT_ID, "")): str,
            vol.Required(CONF_CLIENT_SECRET): str,
            vol.Required(CONF_MARKET, default=defaults.get(CONF_MARKET, DEFAULT_MARKET)): str,
        }
    )


class SpotifySearchConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the Spotify app's client ID and secret."""

    VERSION = 1

    async def _check(self, data: dict[str, Any]) -> str | None:
        client = SpotifySearchClient(
            async_get_clientsession(self.hass),
            data[CONF_CLIENT_ID].strip(),
            data[CONF_CLIENT_SECRET].strip(),
            data[CONF_MARKET].strip().upper(),
        )
        try:
            await client.validate()
        except SpotifyAuthError:
            return "invalid_auth"
        except SpotifyError:
            return "cannot_connect"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_CLIENT_ID: user_input[CONF_CLIENT_ID].strip(),
                CONF_CLIENT_SECRET: user_input[CONF_CLIENT_SECRET].strip(),
                CONF_MARKET: user_input[CONF_MARKET].strip().upper() or DEFAULT_MARKET,
            }
            await self.async_set_unique_id(DOMAIN)
            self._abort_if_unique_id_configured()
            if (err := await self._check(data)) is None:
                return self.async_create_entry(title="Spotify Search", data=data)
            errors["base"] = err
        return self.async_show_form(
            step_id="user", data_schema=_schema(user_input or {}), errors=errors
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {
                CONF_CLIENT_ID: user_input[CONF_CLIENT_ID].strip(),
                CONF_CLIENT_SECRET: user_input[CONF_CLIENT_SECRET].strip(),
                CONF_MARKET: user_input[CONF_MARKET].strip().upper() or DEFAULT_MARKET,
            }
            if (err := await self._check(data)) is None:
                return self.async_update_reload_and_abort(entry, data=data)
            errors["base"] = err
        return self.async_show_form(
            step_id="reconfigure", data_schema=_schema(dict(entry.data)), errors=errors
        )
