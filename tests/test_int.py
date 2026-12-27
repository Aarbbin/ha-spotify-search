from unittest.mock import patch
import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from custom_components.spotify_search.const import DOMAIN
from custom_components.spotify_search.api import SpotifyAuthError, SpotifyError

RES={"tracks":[{"name":"Song","url":"u"}],"albums":[],"playlists":[],"artists":[]}

async def test_flow_and_service(hass):
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert r["type"] == FlowResultType.FORM
    with patch("custom_components.spotify_search.api.SpotifySearchClient.validate", side_effect=SpotifyAuthError("x")):
        r2 = await hass.config_entries.flow.async_configure(r["flow_id"], {"client_id":"a","client_secret":"b","market":"gb"})
    assert r2["errors"] == {"base":"invalid_auth"}
    with patch("custom_components.spotify_search.api.SpotifySearchClient.validate", return_value=None):
        r3 = await hass.config_entries.flow.async_configure(r["flow_id"], {"client_id":" a ","client_secret":"b","market":"gb"})
    assert r3["type"] == FlowResultType.CREATE_ENTRY and r3["data"] == {"client_id":"a","client_secret":"b","market":"GB"}
    await hass.async_block_till_done()
    assert hass.services.has_service(DOMAIN, "search")
    with patch("custom_components.spotify_search.api.SpotifySearchClient.search", return_value=RES) as m:
        out = await hass.services.async_call(DOMAIN, "search", {"query":"xmas","types":["track"]}, blocking=True, return_response=True)
    assert out == RES and m.call_args.args == ("xmas",["track"],10)
    with patch("custom_components.spotify_search.api.SpotifySearchClient.search", side_effect=SpotifyError("Spotify is busy")):
        with pytest.raises(HomeAssistantError, match="busy"):
            await hass.services.async_call(DOMAIN, "search", {"query":"xmas"}, blocking=True, return_response=True)
    # second entry aborted
    r4 = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    with patch("custom_components.spotify_search.api.SpotifySearchClient.validate", return_value=None):
        r5 = await hass.config_entries.flow.async_configure(r4["flow_id"], {"client_id":"a","client_secret":"b","market":"GB"})
    assert r5["type"] == FlowResultType.ABORT
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, "search")
