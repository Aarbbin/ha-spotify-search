"""A single "Now playing" player that follows whichever Sonos room is playing.

Add ``media_player.now_playing`` under the Android app's Media controls to get
one control in the notification shade, instead of one per speaker.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.media_player import (
    DOMAIN as MP_DOMAIN,
    MediaPlayerEntity,
    MediaPlayerEntityFeature as F,
    MediaPlayerState,
    RepeatMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID, EVENT_STATE_CHANGED
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

SOURCE_PLATFORM = "sonos"
# How long a paused room keeps the control on screen before it hides.
PAUSED_HOLD = 15 * 60


def _is_tv(state: Any) -> bool:
    """True when a soundbar is only playing the TV's sound (not music)."""
    attrs = state.attributes
    return attrs.get("source") == "TV" or str(
        attrs.get("media_content_id") or ""
    ).startswith("x-sonos-htastream:")

PASS_FEATURES = (
    F.PLAY
    | F.PAUSE
    | F.STOP
    | F.NEXT_TRACK
    | F.PREVIOUS_TRACK
    | F.SEEK
    | F.VOLUME_SET
    | F.VOLUME_STEP
    | F.VOLUME_MUTE
    | F.SHUFFLE_SET
    | F.REPEAT_SET
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the Now playing player."""
    async_add_entities([NowPlayingPlayer(hass, entry)])


class NowPlayingPlayer(MediaPlayerEntity):
    """Mirror of the Sonos speaker that is playing right now."""

    _attr_should_poll = False
    _attr_name = "Now playing"
    _attr_icon = "mdi:music-circle"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self._attr_unique_id = f"{entry.entry_id}_now_playing"
        self.entity_id = f"{MP_DOMAIN}.now_playing"
        self._source: str | None = None
        self._paused_since: datetime | None = None
        self._hide_timer = None

    # ----- choosing the speaker -------------------------------------------
    def _candidates(self) -> list[str]:
        reg = er.async_get(self.hass)
        return [
            e.entity_id
            for e in reg.entities.values()
            if e.domain == MP_DOMAIN and e.platform == SOURCE_PLATFORM and not e.disabled_by
        ]

    def _leader(self, entity_id: str) -> str:
        st = self.hass.states.get(entity_id)
        members = (st.attributes.get("group_members") or []) if st else []
        return members[0] if members and self.hass.states.get(members[0]) else entity_id

    @callback
    def _pick(self) -> None:
        playing = [
            s
            for e in self._candidates()
            if (s := self.hass.states.get(e))
            and s.state == MediaPlayerState.PLAYING
            and not _is_tv(s)
        ]
        if playing:
            # Most recently started wins; use the group's main speaker.
            newest = max(playing, key=lambda s: s.last_changed)
            self._source = self._leader(newest.entity_id)
            self._paused_since = None
            self._cancel_hide()
            return
        src = self.hass.states.get(self._source) if self._source else None
        if src and src.state == MediaPlayerState.PAUSED and not _is_tv(src):
            if self._paused_since is None:
                self._paused_since = datetime.now()
                self._cancel_hide()
                self._hide_timer = async_call_later(self.hass, PAUSED_HOLD, self._hide)
            return
        self._source = None
        self._paused_since = None
        self._cancel_hide()

    @callback
    def _hide(self, _now: Any) -> None:
        self._hide_timer = None
        self._source = None
        self._paused_since = None
        self.async_write_ha_state()

    def _cancel_hide(self) -> None:
        if self._hide_timer:
            self._hide_timer()
            self._hide_timer = None

    async def async_added_to_hass(self) -> None:
        @callback
        def _changed(event: Event) -> None:
            eid = event.data.get(ATTR_ENTITY_ID, "")
            if not eid.startswith(MP_DOMAIN + ".") or eid == self.entity_id:
                return
            if eid != self._source and eid not in self._candidates():
                return
            self._pick()
            self.async_write_ha_state()

        self.async_on_remove(self.hass.bus.async_listen(EVENT_STATE_CHANGED, _changed))
        self.async_on_remove(self._cancel_hide)
        self._pick()

    # ----- mirrored state ---------------------------------------------------
    def _src_entity(self) -> MediaPlayerEntity | None:
        comp = self.hass.data.get("entity_components", {}).get(MP_DOMAIN)
        return comp.get_entity(self._source) if comp and self._source else None

    def _get(self, name: str, default: Any = None) -> Any:
        ent = self._src_entity()
        if ent is not None:
            return getattr(ent, name, default)
        st = self.hass.states.get(self._source) if self._source else None
        return st.attributes.get(name, default) if st else default

    def _group(self) -> list[str]:
        st = self.hass.states.get(self._source) if self._source else None
        members = (st.attributes.get("group_members") or []) if st else []
        members = [m for m in members if self.hass.states.get(m)]
        return members or ([self._source] if self._source else [])

    @property
    def state(self) -> MediaPlayerState:
        st = self.hass.states.get(self._source) if self._source else None
        if st is None or st.state not in (MediaPlayerState.PLAYING, MediaPlayerState.PAUSED):
            return MediaPlayerState.OFF
        return MediaPlayerState(st.state)

    @property
    def supported_features(self) -> F:
        if self.state == MediaPlayerState.OFF:
            return F(0)
        return F(int(self._get("supported_features", 0) or 0)) & PASS_FEATURES | F.VOLUME_SET

    @property
    def media_title(self): return self._get("media_title")
    @property
    def media_artist(self): return self._get("media_artist")
    @property
    def media_album_name(self): return self._get("media_album_name")
    @property
    def media_content_type(self): return self._get("media_content_type")
    @property
    def media_duration(self): return self._get("media_duration")
    @property
    def media_position(self): return self._get("media_position")
    @property
    def media_position_updated_at(self): return self._get("media_position_updated_at")
    @property
    def shuffle(self): return self._get("shuffle")
    @property
    def repeat(self): return self._get("repeat")
    @property
    def is_volume_muted(self): return self._get("is_volume_muted")

    @property
    def media_image_url(self): return self._get("media_image_url")

    @property
    def media_image_remotely_accessible(self) -> bool:
        return False  # always served through Home Assistant, so the phone can load it

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        ent = self._src_entity()
        if ent is not None:
            return await ent.async_get_media_image()
        return None, None

    @property
    def volume_level(self) -> float | None:
        vols = [
            self.hass.states.get(m).attributes.get("volume_level")
            for m in self._group()
        ]
        vols = [v for v in vols if v is not None]
        return sum(vols) / len(vols) if vols else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        st = self.hass.states.get(self._source) if self._source else None
        name = st.attributes.get("friendly_name") if st else None
        return {"source_entity": self._source, "room": name, "rooms": len(self._group())}

    # ----- commands ------------------------------------------------------------
    async def _call(self, service: str, **data: Any) -> None:
        if not self._source:
            return
        await self.hass.services.async_call(
            MP_DOMAIN, service, {ATTR_ENTITY_ID: self._source, **data}, blocking=True
        )

    async def async_media_play(self) -> None: await self._call("media_play")
    async def async_media_pause(self) -> None: await self._call("media_pause")
    async def async_media_stop(self) -> None: await self._call("media_stop")
    async def async_media_next_track(self) -> None: await self._call("media_next_track")
    async def async_media_previous_track(self) -> None: await self._call("media_previous_track")
    async def async_media_seek(self, position: float) -> None: await self._call("media_seek", seek_position=position)
    async def async_set_shuffle(self, shuffle: bool) -> None: await self._call("shuffle_set", shuffle=shuffle)
    async def async_set_repeat(self, repeat: RepeatMode) -> None: await self._call("repeat_set", repeat=repeat)

    async def async_mute_volume(self, mute: bool) -> None:
        group = self._group()
        if group:
            await self.hass.services.async_call(
                MP_DOMAIN, "volume_mute", {ATTR_ENTITY_ID: group, "is_volume_muted": mute}, blocking=True
            )

    async def async_set_volume_level(self, volume: float) -> None:
        """Set the group's volume, keeping each speaker's balance (like the dashboard)."""
        group = self._group()
        if not group:
            return
        olds = {m: self.hass.states.get(m).attributes.get("volume_level") or 0 for m in group}
        avg = sum(olds.values()) / len(olds)
        step = volume - avg
        for m, old in olds.items():
            if volume <= 0:
                new = 0.0
            elif avg < 0.005:
                new = volume
            else:
                new = min(1.0, max(0.01, old * volume / avg))
                # every speaker moves at least 1 in the pressed direction
                if step > 0 and new < old + 0.01:
                    new = min(1.0, old + 0.01)
                if step < 0 and new > old - 0.01:
                    new = max(0.0, old - 0.01)
            await self.hass.services.async_call(
                MP_DOMAIN, "volume_set", {ATTR_ENTITY_ID: m, "volume_level": round(new, 2)}, blocking=False
            )

    async def async_volume_up(self) -> None:
        if (v := self.volume_level) is not None:
            await self.async_set_volume_level(min(1.0, v + 0.02))

    async def async_volume_down(self) -> None:
        if (v := self.volume_level) is not None:
            await self.async_set_volume_level(max(0.0, v - 0.02))
