from __future__ import annotations

import logging
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.asiapokemon import config

logger = logging.getLogger(__name__)


class ScraperClient:
    """HTTP client with rate limiting and retry logic."""

    def __init__(self) -> None:
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": config.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
        })

        retry_strategy = Retry(
            total=config.MAX_RETRIES,
            backoff_factor=config.RETRY_BASE_DELAY_SECONDS,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)

        self._last_request_time: float = 0

    def _rate_limit(self) -> None:
        elapsed = time.time() - self._last_request_time
        if elapsed < config.REQUEST_DELAY_SECONDS:
            time.sleep(config.REQUEST_DELAY_SECONDS - elapsed)

    def get(self, url: str) -> str:
        """Fetch a URL and return the HTML content."""
        self._rate_limit()
        logger.debug("Fetching %s", url)
        self._last_request_time = time.time()
        response = self._session.get(url, timeout=config.REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        return response.text

    def get_page(self, path: str, **params: str) -> str:
        """Fetch a page by path relative to the base URL."""
        url = config.BASE_URL + path
        self._rate_limit()
        logger.debug("Fetching %s with params %s", url, params)
        self._last_request_time = time.time()
        response = self._session.get(
            url, params=params, timeout=config.REQUEST_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        return response.text

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> ScraperClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
