"""IGDB API client (https://api-docs.igdb.com)."""

import logging
import threading
import time

import requests

from yagsvc.core.config import get_settings
from yagsvc.errors import require_setting, upstream_errors
from yagsvc.port.errors import IgdbFailed
from yagsvc.port.http import post_url

HOST_URL = "https://api.igdb.com/v4"
MIN_SLEEP = 0.25
ACCESS_TOKEN_TTL = 24 * 60 * 60  # seconds

log = logging.getLogger(__name__)


class _AccessTokenCache:
    token: str | None = None
    expires_at = 0.0
    lock = threading.Lock()


def _client_credentials() -> tuple[str, str]:
    settings = get_settings()
    client_id = require_setting(settings.igdb_client_id, "APP_IGDB_CLIENT_ID")
    client_secret = require_setting(settings.igdb_client_secret, "APP_IGDB_CLIENT_SECRET")
    return client_id, client_secret.get_secret_value()


def _fetch_access_token() -> str:
    # POST: https://id.twitch.tv/oauth2/token?client_id=abcde&client_secret=fghijk&grant_type=client_credentials
    client_id, client_secret = _client_credentials()
    res = post_url(
        "https://id.twitch.tv/oauth2/token",
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
        },
    )
    payload = res.json()
    if "access_token" not in payload:
        log.error("Failed to obtain IGDB access token: %s", payload)
        raise IgdbFailed()
    return payload["access_token"]


def get_access_token() -> str:
    c = _AccessTokenCache
    with c.lock:
        if c.token is None or time.monotonic() >= c.expires_at:
            c.token = _fetch_access_token()
            c.expires_at = time.monotonic() + ACCESS_TOKEN_TTL
        return c.token


def _post_url(url: str, data: str | None = None) -> requests.Response:
    client_id, _ = _client_credentials()
    return post_url(
        url,
        headers={"Client-ID": client_id, "Authorization": f"Bearer {get_access_token()}", "Accept": "application/json"},
        data=data,
    )


def get_data(url: str, data: str) -> list[dict]:
    with upstream_errors(IgdbFailed, requests.RequestException):
        return _get_data(url, data)


def _get_data(url: str, data: str) -> list[dict]:
    offset = 0
    limit = 500
    res = []
    while True:
        query = data + f"offset {offset};limit {limit};"
        cur_res = _post_url(url=url, data=query).json()
        if not isinstance(cur_res, list) or not cur_res:
            if cur_res:
                log.error("IGDB error for %s query=%s: %s", url, query, cur_res)
                raise IgdbFailed()
            break
        if "id" not in cur_res[0] and "status" in cur_res[0] and cur_res[0]["status"] != 200:
            log.error("IGDB error for %s query=%s: %s", url, query, cur_res)
            raise IgdbFailed()
        res += cur_res
        offset += limit
        time.sleep(MIN_SLEEP)
    return res


def get_game_by_slug(slug: str) -> dict | None:
    res = get_data(
        f"{HOST_URL}/games",
        data=f"""
        fields
            *,
            alternative_names.name,
            bundles.name,
            cover.image_id,
            franchises.name,
            game_modes.name,
            genres.name,
            involved_companies.*,
            game_engines.name,
            release_dates.human,
            release_dates.region,
            age_ratings.category,
            age_ratings.rating,
            age_ratings.synopsis,
            age_ratings.content_descriptions.description,
            screenshots.image_id,
            screenshots.height,
            screenshots.width;
        where slug = "{slug}";
        sort id asc;
    """,
    )
    if not res:
        return None
    return res[0]
