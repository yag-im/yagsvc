"""HTTP helpers with retries for calling external services (IGDB, Twitch)."""

import requests
from requests import Response
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

CONNECT_TIMEOUT = 3
READ_TIMEOUT = 120


def _get_requests_session(
    total: int = 5,
    backoff_factor: int = 3,
    allowed_methods: frozenset[str] = frozenset({"GET", "POST"}),
    status_forcelist: frozenset[int] = frozenset({429, 500, 502, 503, 504}),
) -> requests.Session:
    # backoff_factor = 3: 5, 10, 20, 40, 80, 160, 320, 640, 1280, 2560
    retries = Retry(
        total=total,
        backoff_factor=backoff_factor,
        allowed_methods=allowed_methods,
        status_forcelist=status_forcelist,
    )
    sess = requests.Session()
    sess.mount("http://", HTTPAdapter(max_retries=retries))
    sess.mount("https://", HTTPAdapter(max_retries=retries))
    return sess


def post_url(url: str, params: dict | None = None, headers: dict | None = None, data: str | None = None) -> Response:
    with _get_requests_session() as s:
        return s.post(url, params=params, headers=headers, data=data, timeout=(CONNECT_TIMEOUT, READ_TIMEOUT))
