from datetime import datetime, timedelta, timezone

import pytest

from animal_tracker.models.settings import StatusThresholds
from animal_tracker.models.tracking import Position, TrackingStatus
from animal_tracker.services.tracking import (
    compute_distance_km,
    compute_status,
)

NOW = datetime(2026, 1, 31, tzinfo=timezone.utc)
THRESHOLDS = StatusThresholds(recent_days=3, stale_days=30)


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (timedelta(days=0), TrackingStatus.RECENT),
        (timedelta(days=3), TrackingStatus.RECENT),
        (timedelta(days=3, seconds=1), TrackingStatus.STALE),
        (timedelta(days=30), TrackingStatus.STALE),
        (timedelta(days=30, seconds=1), TrackingStatus.HISTORICAL),
    ],
)
def test_status_boundaries(age: timedelta, expected: TrackingStatus) -> None:
    assert compute_status(NOW - age, NOW, THRESHOLDS) == expected


def test_force_historical() -> None:
    assert compute_status(NOW, NOW, THRESHOLDS, force_historical=True) == TrackingStatus.HISTORICAL


def test_status_rejects_naive_timestamps() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        compute_status(datetime(2026, 1, 1), NOW, THRESHOLDS)


def test_single_position_has_zero_distance() -> None:
    position = Position(
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        latitude=51.0,
        longitude=-1.0,
    )

    assert compute_distance_km([position]) == 0.0


def test_known_distance_london_to_new_york() -> None:
    london = Position(
        timestamp=datetime(2026, 1, 1, 0, tzinfo=timezone.utc),
        latitude=51.5074,
        longitude=-0.1278,
    )
    new_york = Position(
        timestamp=datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
        latitude=40.7128,
        longitude=-74.0060,
    )

    distance = compute_distance_km([london, new_york])

    assert distance == pytest.approx(5570.0, rel=0.005)


def test_antimeridian_crossing_uses_shortest_path() -> None:
    west = Position(
        timestamp=datetime(2026, 1, 1, 0, tzinfo=timezone.utc),
        latitude=0,
        longitude=179,
    )
    east = Position(
        timestamp=datetime(2026, 1, 1, 1, tzinfo=timezone.utc),
        latitude=0,
        longitude=-179,
    )

    distance = compute_distance_km([west, east], max_speed_kmh=500)

    assert distance == pytest.approx(222.390, rel=0.01)


def test_implausible_jump_is_ignored() -> None:
    near = Position(
        timestamp=datetime(2026, 1, 1, 0, tzinfo=timezone.utc),
        latitude=0,
        longitude=0,
    )
    jump = Position(
        timestamp=datetime(2026, 1, 1, 1, tzinfo=timezone.utc),
        latitude=10,
        longitude=10,
    )
    near_again = Position(
        timestamp=datetime(2026, 1, 1, 2, tzinfo=timezone.utc),
        latitude=0.1,
        longitude=0.1,
    )

    distance = compute_distance_km([near, jump, near_again], max_speed_kmh=100)

    assert distance == 0.0
