from unittest.mock import patch
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.spotify_search.const import DOMAIN

NP = "media_player.now_playing"

def _reg(hass):
    reg = er.async_get(hass)
    for n in ("kitchen", "loft", "bedroom"):
        assert reg.async_get_or_create("media_player", "sonos", "uid_"+n, suggested_object_id=n).entity_id == f"media_player.{n}"

async def _setup(hass):
    e = MockConfigEntry(domain=DOMAIN, data={"client_id": "a", "client_secret": "b", "market": "GB"}, unique_id=DOMAIN)
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    return e

def S(hass, n, state, **a):
    a.setdefault("supported_features", 0xFFFFFF)
    hass.states.async_set(f"media_player.{n}", state, a)

async def test_follow_and_hide(hass):
    _reg(hass)
    for n in ("kitchen", "loft", "bedroom"): S(hass, n, "idle")
    e = await _setup(hass)
    assert hass.states.get(NP).state == "off"
    S(hass, "loft", "playing", media_title="Song A", media_artist="Art", volume_level=0.4)
    await hass.async_block_till_done()
    st = hass.states.get(NP)
    assert st.state == "playing" and st.attributes["media_title"] == "Song A" and st.attributes["source_entity"] == "media_player.loft"
    # kitchen starts later, grouped with bedroom as leader -> follows the leader
    S(hass, "bedroom", "playing", media_title="Song B", group_members=["media_player.bedroom", "media_player.kitchen"], volume_level=0.2)
    S(hass, "kitchen", "playing", media_title="Song B", group_members=["media_player.bedroom", "media_player.kitchen"], volume_level=0.4)
    await hass.async_block_till_done()
    st = hass.states.get(NP)
    assert st.attributes["source_entity"] == "media_player.bedroom" and abs(st.attributes["volume_level"] - 0.3) < 1e-6
    # commands and proportional volume go to the right speakers
    calls = []
    async def fake(self, domain, service, data, **kw): calls.append((service, data))
    with patch("homeassistant.core.ServiceRegistry.async_call", new=fake):
        ent = hass.data["entity_components"]["media_player"].get_entity(NP)
        await ent.async_media_next_track()
        await ent.async_set_volume_level(0.6)
    assert calls[0] == ("media_next_track", {"entity_id": "media_player.bedroom"})
    vols = {c[1]["entity_id"]: c[1]["volume_level"] for c in calls[1:]}
    assert vols == {"media_player.bedroom": 0.4, "media_player.kitchen": 0.8}
    # everything stops -> off
    for n in ("kitchen", "loft", "bedroom"): S(hass, n, "idle")
    await hass.async_block_till_done()
    assert hass.states.get(NP).state == "off"
    assert await hass.config_entries.async_unload(e.entry_id)

async def test_paused_stays_then_hides(hass):
    import custom_components.spotify_search.media_player as mp
    _reg(hass)
    S(hass, "kitchen", "playing", media_title="X")
    with patch.object(mp, "PAUSED_HOLD", 0.05):
        await _setup(hass)
        assert hass.states.get(NP).state == "playing"
        S(hass, "kitchen", "paused", media_title="X")
        await hass.async_block_till_done()
        assert hass.states.get(NP).state == "paused"
        import asyncio; await asyncio.sleep(0.2); await hass.async_block_till_done()
        assert hass.states.get(NP).state == "off"

async def test_tv_sound_is_ignored(hass):
    _reg(hass)
    for n in ("kitchen", "loft", "bedroom"): S(hass, n, "idle")
    await _setup(hass)
    # a soundbar playing the TV's sound does not show up
    S(hass, "kitchen", "playing", source="TV", media_content_id="x-sonos-htastream:RINCON_X01400:spdif")
    await hass.async_block_till_done()
    assert hass.states.get(NP).state == "off"
    # music elsewhere still shows, even while the TV keeps playing
    S(hass, "loft", "playing", media_title="Song A")
    await hass.async_block_till_done()
    assert hass.states.get(NP).attributes["source_entity"] == "media_player.loft"
    # music on the soundbar, then it switches to TV: hidden again
    S(hass, "loft", "idle")
    S(hass, "kitchen", "playing", media_title="Song B", media_content_id="x-sonos-spotify:abc")
    await hass.async_block_till_done()
    assert hass.states.get(NP).attributes["source_entity"] == "media_player.kitchen"
    S(hass, "kitchen", "playing", source="TV", media_content_id="x-sonos-htastream:RINCON_X01400:spdif")
    await hass.async_block_till_done()
    assert hass.states.get(NP).state == "off"
