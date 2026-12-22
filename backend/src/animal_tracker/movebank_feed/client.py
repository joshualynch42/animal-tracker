"""Authenticated, rate-limited, streaming access to the Movebank direct-read API."""

import codecs
import hashlib
import itertools
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timezone

import httpx

from animal_tracker.collectors.base import CollectorAuthError, CollectorHttpError
from animal_tracker.collectors.movebank import (
    MOVEBANK_API_URL,
    resolve_movebank_credentials,
)
from animal_tracker.movebank_feed.config import (
    BASE_BACKOFF_SECONDS,
    MAX_ATTEMPTS,
    REQUEST_INTERVAL_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    RETRYABLE_STATUSES,
)

MOVEBANK_TIME_FORMAT = "%Y%m%d%H%M%S"
LICENCE_PAGE_MARKER = b"<html"


class LicenceNotAcceptedError(CollectorHttpError):
    pass


def format_movebank_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime(MOVEBANK_TIME_FORMAT) + "000"


class MovebankClient:
    def __init__(
        self,
        *,
        username: str | None = None,
        password: str | None = None,
        http: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._auth = resolve_movebank_credentials(username, password)
        self._http = http or httpx.Client(follow_redirects=True, timeout=REQUEST_TIMEOUT_SECONDS)
        self._sleep = sleep
        self._clock = clock
        self._last_request_at: float | None = None
        self.request_count = 0

    @contextmanager
    def open_csv(self, params: Mapping[str, str]) -> Iterator[Iterator[str]]:
        """Yield the text lines of a direct-read CSV, accepting the licence when asked to."""
        response = self._send(params)
        try:
            chunks = response.iter_bytes()
            first = next(chunks, b"")
            if _is_licence_page(first):
                page = first + b"".join(chunks)
                response.close()
                licence_md5 = hashlib.md5(page).hexdigest()
                response = self._send({**params, "license-md5": licence_md5})
                chunks = response.iter_bytes()
                first = next(chunks, b"")
                if _is_licence_page(first):
                    raise LicenceNotAcceptedError(
                        "Movebank licence terms were not accepted for this request"
                    )
            yield _text_lines(itertools.chain([first], chunks))
        except httpx.HTTPError as exc:
            raise CollectorHttpError(f"Movebank stream failed: {exc}") from exc
        finally:
            response.close()

    def _send(self, params: Mapping[str, str]) -> httpx.Response:
        """Send a GET with interval pacing and 429/503 backoff. The body is left unread."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self._pause_for_interval()
            self.request_count += 1
            request = self._http.build_request("GET", MOVEBANK_API_URL, params=dict(params))
            try:
                response = self._http.send(request, stream=True, auth=self._auth)
            except httpx.HTTPError as exc:
                raise CollectorHttpError(f"Movebank request failed: {exc}") from exc
            if response.status_code not in RETRYABLE_STATUSES or attempt == MAX_ATTEMPTS:
                return _ensure_success(response)
            response.close()
            self._sleep(BASE_BACKOFF_SECONDS * 2 ** (attempt - 1))
        raise CollectorHttpError("Movebank request retries exhausted")

    def _pause_for_interval(self) -> None:
        if self._last_request_at is not None:
            remaining = REQUEST_INTERVAL_SECONDS - (self._clock() - self._last_request_at)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at = self._clock()


def _ensure_success(response: httpx.Response) -> httpx.Response:
    if response.status_code == 401:
        response.close()
        raise CollectorAuthError("Movebank authentication failed")
    if not response.is_success:
        status = response.status_code
        response.close()
        raise CollectorHttpError(f"Movebank returned HTTP {status}")
    return response


def _is_licence_page(chunk: bytes) -> bool:
    return LICENCE_PAGE_MARKER in chunk[:1024].lower()


def _text_lines(chunks: Iterable[bytes]) -> Iterator[str]:
    """Decode byte chunks into lines one at a time, so the body is never held whole."""
    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    pending = ""
    for chunk in chunks:
        *lines, pending = (pending + decoder.decode(chunk)).split("\n")
        for line in lines:
            yield line.rstrip("\r")
    pending += decoder.decode(b"", final=True)
    if pending:
        yield pending.rstrip("\r")
