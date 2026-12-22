from datetime import datetime, timedelta, timezone

import pytest

from animal_tracker.movebank_feed.config import MIN_POINTS, WINDOW_DAYS
from animal_tracker.movebank_feed.quality import (
    BadReason,
    DropReason,
    filter_individual,
    group_by_individual,
    is_valid_row,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
WINDOW_START = NOW - timedelta(days=WINDOW_DAYS)


def fmt(timestamp: datetime) -> str:
    return timestamp.strftime("%Y-%m-%d %H:%M:%S.000")


def good_row(hours_ago: float = 1, **overrides: str) -> dict[str, str]:
    row = {
        "timestamp": fmt(NOW - timedelta(hours=hours_ago)),
        "individual_id": "101",
        "individual_local_identifier": "A",
        "location_lat": "52.5",
        "location_long": "13.4",
    }
    row.update(overrides)
    return row


def good_rows(count: int) -> list[dict[str, str]]:
    return [good_row(hours_ago=index + 1) for index in range(count)]


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (good_row(timestamp=""), BadReason.INVALID_TIMESTAMP),
        (good_row(timestamp=fmt(NOW + timedelta(hours=1))), BadReason.FUTURE_TIMESTAMP),
        (good_row(location_lat=""), BadReason.MISSING_COORDINATES),
        (good_row(location_long="n/a"), BadReason.MISSING_COORDINATES),
        (good_row(location_lat="nan"), BadReason.MISSING_COORDINATES),
        (good_row(location_lat="91.0"), BadReason.LATITUDE_OUT_OF_RANGE),
        (good_row(location_long="-180.5"), BadReason.LONGITUDE_OUT_OF_RANGE),
        (good_row(location_lat="0", location_long="0"), BadReason.NULL_ISLAND),
    ],
)
def test_is_valid_row_flags_each_bad_row_type(row: dict[str, str], reason: BadReason) -> None:
    assert is_valid_row(row, NOW) == reason


def test_is_valid_row_accepts_good_row() -> None:
    assert is_valid_row(good_row(), NOW) is None


def test_exactly_twenty_percent_bad_is_kept() -> None:
    rows = good_rows(40) + [good_row(location_lat="") for _ in range(10)]

    result = filter_individual(rows, NOW)

    assert result.drop_reason is None
    assert len(result.kept) == 40


def test_just_over_twenty_percent_bad_drops_individual() -> None:
    rows = good_rows(39) + [good_row(location_lat="") for _ in range(11)]

    result = filter_individual(rows, NOW)

    assert result.drop_reason == DropReason.TOO_MANY_BAD_ROWS
    assert result.kept == []


def test_five_points_after_filtering_is_dropped_and_six_is_kept() -> None:
    assert filter_individual(good_rows(MIN_POINTS - 1), NOW).drop_reason == (
        DropReason.TOO_FEW_POINTS
    )
    assert filter_individual(good_rows(MIN_POINTS), NOW).drop_reason is None


def test_rows_at_the_window_boundary_are_kept_and_older_rows_are_ignored() -> None:
    boundary_rows = [good_row(timestamp=fmt(WINDOW_START)) for _ in range(MIN_POINTS)]
    default_rows = [
        {
            "timestamp": "2000-01-01 00:00:00.000",
            "individual_id": "101",
            "location_lat": "95",
            "location_long": "200",
        }
    ]

    result = filter_individual(boundary_rows + default_rows, NOW)

    assert result.drop_reason is None
    assert len(result.kept) == MIN_POINTS
    assert not result.bad_counts


def test_ridgway_style_fixture_drops_out_of_range_rows_and_blank_individuals() -> None:
    rows = [
        *good_rows(MIN_POINTS),
        good_row(location_lat="-200", location_long="13.4"),
        {
            "timestamp": fmt(NOW - timedelta(hours=2)),
            "individual_id": "",
            "location_lat": "52.5",
            "location_long": "13.4",
        },
    ]

    grouped = group_by_individual(rows)
    result = filter_individual(grouped["101"], NOW)

    assert set(grouped) == {"101"}
    assert result.bad_counts == {BadReason.LATITUDE_OUT_OF_RANGE: 1}
    assert len(result.kept) == MIN_POINTS


def test_implausible_speed_jump_is_dropped() -> None:
    jump = good_row(hours_ago=0.5, location_lat="10.0", location_long="10.0")
    rows = good_rows(MIN_POINTS) + [jump]

    result = filter_individual(rows, NOW)

    assert result.bad_counts == {BadReason.SPEED_JUMP: 1}
    assert len(result.kept) == MIN_POINTS
