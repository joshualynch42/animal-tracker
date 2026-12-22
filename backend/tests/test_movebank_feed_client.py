import hashlib
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from animal_tracker.collectors import movebank as movebank_collector
from animal_tracker.collectors.base import CollectorAuthError
from animal_tracker.movebank_feed.catalogue import recently_updated_studies
from animal_tracker.movebank_feed.client import (
    LicenceNotAcceptedError,
    MovebankClient,
    format_movebank_timestamp,
)
from animal_tracker.movebank_feed.config import BASE_BACKOFF_SECONDS
from animal_tracker.movebank_feed.events import stream_event_rows

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
WINDOW_START = NOW - timedelta(days=60)

STUDIES_CSV = (
    "id,name,taxon_ids,number_of_individuals,timestamp_last_deployed_location,"
    "i_have_download_access,i_can_see_data\n"
    "1,In window,Ciconia ciconia,12,2026-12-20 18:00:53.000,true,true\n"
    "2,Future,Anser anser,5,2026-12-23 10:00:00.000,true,true\n"
    "3,Too old,Milvus milvus,7,2026-06-01 10:00:00.000,true,true\n"
    "4,No access,Corvus corone,9,2026-12-20 10:00:00.000,false,true\n"
)

EVENTS_CSV = (
    "timestamp,individual_id,individual_local_identifier,location_long,location_lat\n"
    "2000-01-01 00:00:00.000,101,Old,13.0,52.0\n"
    "2026-12-20 10:00:00.000,101,Stork A,13.0,52.0\n"
    ",102,Stork B,13.0,52.0\n"
    "2026-12-20 11:00:00.000,,Blank,13.0,52.0\n"
    "2026-12-20 12:00:00.000,103,Stork C,13.1,52.1\n"
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def monotonic(self) -> float:
        return self.now


def make_client(handler, clock: FakeClock | None = None) -> MovebankClient:
    clock = clock or FakeClock()
    return MovebankClient(
        username="user",
        password="secret",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=clock.sleep,
        clock=clock.monotonic,
    )


def csv_response(text: str) -> httpx.Response:
    return httpx.Response(200, content=text.encode("utf-8"))


def test_catalogue_keeps_accessible_recent_studies_only() -> None:
    client = make_client(lambda request: csv_response(STUDIES_CSV))

    studies = recently_updated_studies(client, now=NOW, since=WINDOW_START)

    assert [study.id for study in studies] == ["1"]
    assert studies[0].taxon_ids == ("Ciconia ciconia",)
    assert studies[0].number_of_individuals == 12


def test_event_request_carries_window_start_and_rows_are_filtered() -> None:
    requested: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url)
        return csv_response(EVENTS_CSV)

    rows = list(stream_event_rows(make_client(handler), "76367850", window_start=WINDOW_START))

    assert requested[0].params["timestamp_start"] == format_movebank_timestamp(WINDOW_START)
    assert "update_ts_start" not in requested[0].params
    assert [row["individual_local_identifier"] for row in rows] == ["Stork A", "Stork C"]


def test_updated_since_is_sent_when_given() -> None:
    requested: list[httpx.URL] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url)
        return csv_response(EVENTS_CSV)

    updated = NOW - timedelta(hours=26)
    list(
        stream_event_rows(
            make_client(handler), "1", window_start=WINDOW_START, updated_since=updated
        )
    )

    assert requested[0].params["update_ts_start"] == format_movebank_timestamp(updated)


class CountingStream(httpx.SyncByteStream):
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = chunks
        self.consumed = 0

    def __iter__(self) -> Iterator[bytes]:
        for chunk in self._chunks:
            self.consumed += 1
            yield chunk


def test_event_rows_stream_without_reading_the_whole_body() -> None:
    header = b"timestamp,individual_id,individual_local_identifier,location_long,location_lat\n"
    body = [f"2026-12-20 {hour:02d}:00:00.000,1,Stork,13.0,52.0\n".encode() for hour in range(10)]
    stream = CountingStream([header, *body])
    client = make_client(lambda request: httpx.Response(200, stream=stream))

    rows = stream_event_rows(client, "1", window_start=WINDOW_START)
    next(rows)

    assert stream.consumed < len(body)
    rows.close()


def test_licence_page_is_accepted_and_csv_is_read() -> None:
    licence_page = b"<html><body>Accept the licence terms</body></html>"
    expected_md5 = hashlib.md5(licence_page).hexdigest()
    seen_md5: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        md5 = request.url.params.get("license-md5")
        seen_md5.append(md5)
        if md5 is None:
            return httpx.Response(200, content=licence_page)
        return csv_response(EVENTS_CSV)

    rows = list(stream_event_rows(make_client(handler), "1", window_start=WINDOW_START))

    assert seen_md5 == [None, expected_md5]
    assert len(rows) == 2


def test_refused_licence_raises_typed_error() -> None:
    licence_page = httpx.Response(200, content=b"<html>Accept</html>")
    client = make_client(lambda request: licence_page)

    with pytest.raises(LicenceNotAcceptedError):
        list(stream_event_rows(client, "1", window_start=WINDOW_START))


def test_unauthorised_response_raises_auth_error() -> None:
    client = make_client(lambda request: httpx.Response(401))

    with pytest.raises(CollectorAuthError):
        list(recently_updated_studies(client, now=NOW, since=WINDOW_START))


def test_missing_credentials_raise_auth_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(movebank_collector, "load_movebank_env", lambda *args: None)
    for name in ("MOVEBANK_USERNAME", "MOVEBANK_USER", "MOVEBANK_PASSWORD", "MOVEBANK_PWD"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(CollectorAuthError):
        MovebankClient(http=httpx.Client(transport=httpx.MockTransport(lambda r: None)))


def test_rate_limit_is_retried_after_backoff() -> None:
    responses = iter([httpx.Response(429), csv_response(STUDIES_CSV)])
    clock = FakeClock()
    client = make_client(lambda request: next(responses), clock)

    studies = recently_updated_studies(client, now=NOW, since=WINDOW_START)

    assert [study.id for study in studies] == ["1"]
    assert clock.sleeps == [BASE_BACKOFF_SECONDS]
