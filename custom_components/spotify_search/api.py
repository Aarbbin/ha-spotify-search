"""Small Spotify Web API client using the client credentials flow.

Only catalogue search is needed, so no user login is involved: the app's own
client ID and secret get a short-lived token, which is cached and renewed.
"""
from __future__ import annotations

import asyncio
import base64
import time
from typing import Any

import aiohttp

from .const import API_URL, MAX_LIMIT, TOKEN_URL


class SpotifyError(Exception):
    """A Spotify request failed; the message is safe to show to the user."""


class SpotifyAuthError(SpotifyError):
    """The client ID or secret was refused."""


class SpotifySearchClient:
    """Search the Spotify catalogue with an app token."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        client_id: str,
        client_secret: str,
        market: str,
        token_url: str = TOKEN_URL,
        api_url: str = API_URL,
    ) -> None:
        self._session = session
        self._auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
        self._market = market
        self._token_url = token_url
        self._api_url = api_url
        self._token: str | None = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    async def _get_token(self, force: bool = False) -> str:
        async with self._lock:
            if not force and self._token and time.monotonic() < self._expires - 60:
                return self._token
            try:
                async with self._session.post(
                    self._token_url,
                    data={"grant_type": "client_credentials"},
                    headers={"Authorization": f"Basic {self._auth}"},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status in (400, 401):
                        raise SpotifyAuthError(
                            "Spotify refused the client ID or secret"
                        )
                    if resp.status == 429:
                        raise SpotifyError(_busy(resp))
                    if resp.status != 200:
                        raise SpotifyError(f"Spotify login failed (HTTP {resp.status})")
                    data = await resp.json()
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise SpotifyError(f"Could not reach Spotify: {err}") from err
            self._token = data["access_token"]
            self._expires = time.monotonic() + float(data.get("expires_in", 3600))
            return self._token

    async def validate(self) -> None:
        """Check the credentials by fetching a fresh token."""
        await self._get_token(force=True)

    async def search(self, query: str, types: list[str], limit: int) -> dict[str, Any]:
        """Search Spotify and return simplified results per type."""
        limit = max(1, min(MAX_LIMIT, int(limit)))
        params = {
            "q": query,
            "type": ",".join(types),
            "limit": str(limit),
            "market": self._market,
        }
        raw: dict[str, Any] | None = None
        renew = False
        for _ in range(3):
            token = await self._get_token(force=renew)
            try:
                async with self._session.get(
                    f"{self._api_url}/search",
                    params=params,
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status == 401 and not renew:
                        renew = True  # token expired early: renew once
                        continue
                    if resp.status == 400 and int(params["limit"]) > 5:
                        params["limit"] = "5"  # some app tiers cap the limit lower
                        continue
                    if resp.status == 429:
                        raise SpotifyError(_busy(resp))
                    if resp.status != 200:
                        text = (await resp.text())[:200]
                        raise SpotifyError(
                            f"Spotify search failed (HTTP {resp.status}) {text}"
                        )
                    raw = await resp.json()
                    break
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise SpotifyError(f"Could not reach Spotify: {err}") from err
        if raw is None:
            raise SpotifyError("Spotify search failed")
        return simplify(raw)


def _busy(resp: aiohttp.ClientResponse) -> str:
    wait = resp.headers.get("Retry-After")
    return f"Spotify is busy, try again in {wait} seconds" if wait else "Spotify is busy, try again shortly"


def _image(images: list[dict] | None) -> str | None:
    """Pick an image around 300px (Spotify lists them largest first)."""
    imgs = [i for i in (images or []) if i and i.get("url")]
    if not imgs:
        return None
    for img in reversed(imgs):
        if (img.get("width") or 0) >= 200:
            return img["url"]
    return imgs[0]["url"]


def _base(item: dict, kind: str) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": item.get("id"),
        "name": item.get("name") or "",
        "uri": item.get("uri"),
        "url": (item.get("external_urls") or {}).get("spotify"),
    }


def simplify(raw: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Turn Spotify's search answer into small, card-friendly lists."""
    out: dict[str, list[dict[str, Any]]] = {
        "tracks": [], "albums": [], "playlists": [], "artists": []
    }
    for item in ((raw.get("tracks") or {}).get("items") or []):
        if not item:
            continue
        album = item.get("album") or {}
        out["tracks"].append({
            **_base(item, "track"),
            "artists": [a.get("name") for a in item.get("artists") or [] if a],
            "album": album.get("name"),
            "image": _image(album.get("images")),
            "duration_ms": item.get("duration_ms"),
            "explicit": item.get("explicit"),
        })
    for item in ((raw.get("albums") or {}).get("items") or []):
        if not item:
            continue
        out["albums"].append({
            **_base(item, "album"),
            "artists": [a.get("name") for a in item.get("artists") or [] if a],
            "image": _image(item.get("images")),
            "year": (item.get("release_date") or "")[:4],
        })
    for item in ((raw.get("playlists") or {}).get("items") or []):
        if not item:  # Spotify returns null entries for hidden playlists
            continue
        out["playlists"].append({
            **_base(item, "playlist"),
            "owner": (item.get("owner") or {}).get("display_name"),
            "image": _image(item.get("images")),
            "tracks": (item.get("tracks") or item.get("items") or {}).get("total"),
        })
    for item in ((raw.get("artists") or {}).get("items") or []):
        if not item:
            continue
        out["artists"].append({
            **_base(item, "artist"),
            "image": _image(item.get("images")),
        })
    return out
