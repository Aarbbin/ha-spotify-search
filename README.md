# Spotify Search for Home Assistant

Adds one action, `spotify_search.search`, that searches the Spotify catalogue (songs, albums, playlists, artists) using **your own** Spotify developer app, so searches don't share anyone else's rate limit.

## Set up
1. Create an app at https://developer.spotify.com/dashboard (any name; redirect URI can be anything, e.g. `https://music-assistant.io/callback`). Copy its **Client ID** and **Client secret**.
2. Marketplace (or HACS) → ⋮ → Custom repositories → add this repo as an **Integration** → install → restart Home Assistant.
3. Settings → Devices & services → Add integration → **Spotify Search** → enter the Client ID, secret and market (e.g. `GB`).

## Use
```yaml
action: spotify_search.search
data:
  query: christmas hits
  types: [playlist, track]
  limit: 10
response_variable: results
```
Each result has `name`, `uri`, `url` (open.spotify.com link), `image`, plus `artists`/`album` (songs), `artists`/`year` (albums), `owner` (playlists).
Play a result on Sonos with `media_player.play_media`, using the `url` as `media_content_id`.

## Now playing (one media control for your phone)

Since 1.1.0 the integration also adds `media_player.now_playing`. It follows
whichever Sonos speaker is playing (the group's main speaker when rooms are
grouped) and passes play/pause, skip, seek, shuffle, repeat and volume through
to it. Group volume keeps each speaker's balance. It shows as off when nothing
is playing, and hides 15 minutes after the music is paused. A soundbar that is
only playing the TV's sound is ignored (since 1.1.1).

On Android: Home Assistant app > Settings > Companion app > Media controls >
Add media player > **Now playing**.
