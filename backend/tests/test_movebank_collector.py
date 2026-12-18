from datetime import datetime, timezone

import httpx
import pytest

from animal_tracker.collectors.base import (
    CollectorAuthError,
    CollectorHttpError,
)
from animal_tracker.collectors.movebank import MovebankCollector
from animal_tracker.collectors.movebank_repository import MovebankRepositoryCollector
from animal_tracker.collectors.registry import default_collector_registry
from animal_tracker.models.settings import AnimalConfig

LIVE_ANIMAL = AnimalConfig(
    id="test-gull",
    display_name="Test Gull",
    species="Test gull",
    source="movebank",
    study_id=123,
    individual_id=456,
)


def test_registry_contains_movebank_collectors() -> None:
    registry = default_collector_registry()

    assert isinstance(registry.get("movebank"), MovebankCollector)
    assert isinstance(
        registry.get("movebank_repository"),
        MovebankRepositoryCollector,
    )


def test_live_csv_parsing_sorting_and_since_filter() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["individual_id"] == "456"
        assert "timestamp_start" in request.url.params
        return httpx.Response(
            200,
            text=(
                "timestamp,location_long,location_lat,visible\n"
                "2026-12-18 12:00:00.000,-2.0,51.0,true\n"
                "2026-12-17 12:00:00.000,-1.0,50.0,true\n"
                "2026-12-16 12:00:00.000,-99.0,500.0,true\n"
                "2026-12-15 12:00:00.000,-1.5,50.5,false\n"
            ),
        )

    collector = MovebankCollector(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        username="test",
        password="test",
    )
    positions = collector.fetch(
        LIVE_ANIMAL,
        since=datetime(2026, 12, 17, tzinfo=timezone.utc),
    )

    assert [position.latitude for position in positions] == [50.0, 51.0]
    assert positions[0].timestamp == datetime(
        2026,
        12,
        17,
        12,
        tzinfo=timezone.utc,
    )


def test_empty_response_returns_empty_list() -> None:
    collector = MovebankCollector(
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, text=""))
        ),
        username="test",
        password="test",
    )

    assert collector.fetch(LIVE_ANIMAL) == []


def test_auth_failure_raises_typed_error() -> None:
    collector = MovebankCollector(
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(401, text="Unauthorized"))
        ),
        username="bad",
        password="bad",
    )

    with pytest.raises(CollectorAuthError, match="authentication failed"):
        collector.fetch(LIVE_ANIMAL)


def test_http_failure_raises_typed_error() -> None:
    collector = MovebankCollector(
        client=httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(503, text="Unavailable"))
        ),
        username="test",
        password="test",
    )

    with pytest.raises(CollectorHttpError, match="503"):
        collector.fetch(LIVE_ANIMAL)


def test_repository_csv_parsing_filters_individual_and_outliers() -> None:
    animal = AnimalConfig(
        id="test-whale",
        display_name="Test Whale",
        species="Test whale",
        source="movebank_repository",
        csv_url="https://example.test/tracking.csv",
        individual_local_identifier="whale-001",
        force_historical=True,
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            text=(
                "timestamp,location-lat,location-long,"
                "individual-local-identifier,visible,algorithm-marked-outlier\n"
                "2018-07-09 10:00:00.000,-10.5,20.5,whale-001,true,false\n"
                "2018-07-10 10:00:00.000,-11.5,21.5,other-whale,true,false\n"
                "2018-07-11 10:00:00.000,-12.5,22.5,whale-001,true,true\n"
            ),
        )

    collector = MovebankRepositoryCollector(
        client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    positions = collector.fetch(animal)

    assert len(positions) == 1
    assert positions[0].latitude == -10.5
    assert positions[0].longitude == 20.5
