"""Pure data-quality rules for Movebank event rows (project plan decision 4)."""

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum

from animal_tracker.collectors.movebank import parse_float, parse_movebank_timestamp
from animal_tracker.models.tracking import Position
from animal_tracker.movebank_feed.config import (
    MAX_BAD_FRACTION,
    MAX_SPEED_KMH,
    MIN_POINTS,
    WINDOW_DAYS,
)
from animal_tracker.services.tracking import haversine_km

Row = Mapping[str, str]


class BadReason(str, Enum):
    INVALID_TIMESTAMP = "invalid_timestamp"
    FUTURE_TIMESTAMP = "future_timestamp"
    MISSING_COORDINATES = "missing_coordinates"
    LATITUDE_OUT_OF_RANGE = "latitude_out_of_range"
    LONGITUDE_OUT_OF_RANGE = "longitude_out_of_range"
    NULL_ISLAND = "null_island"
    SPEED_JUMP = "speed_jump"


class DropReason(str, Enum):
    TOO_MANY_BAD_ROWS = "too_many_bad_rows"
    TOO_FEW_POINTS = "too_few_points"


@dataclass(frozen=True)
class IndividualResult:
    kept: list[Position]
    drop_reason: DropReason | None
    bad_counts: Counter[BadReason] = field(default_factory=Counter)


def group_by_individual(rows: Iterable[Row]) -> dict[str, list[Row]]:
    """Group rows by numeric individual id, skipping rows with no individual."""
    groups: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        individual_id = (row.get("individual_id") or "").strip()
        if individual_id:
            groups[individual_id].append(row)
    return dict(groups)


def is_valid_row(row: Row, now: datetime) -> BadReason | None:
    """Check one row on its own (timestamp, coordinates, future date). Returns None if valid."""
    timestamp = _timestamp(row)
    if timestamp is None:
        return BadReason.INVALID_TIMESTAMP
    if timestamp > now:
        return BadReason.FUTURE_TIMESTAMP
    latitude, longitude = _coordinates(row)
    if latitude is None or longitude is None:
        return BadReason.MISSING_COORDINATES
    if abs(latitude) > 90:
        return BadReason.LATITUDE_OUT_OF_RANGE
    if abs(longitude) > 180:
        return BadReason.LONGITUDE_OUT_OF_RANGE
    if latitude == 0 and longitude == 0:
        return BadReason.NULL_ISLAND
    return None


def filter_individual(rows: Iterable[Row], now: datetime) -> IndividualResult:
    """Apply the quality rules to one individual's rows and return kept fixes and a drop reason.

    Rows older than the window are ignored entirely. The bad-row fraction is measured over the
    remaining rows, before filtering. Fixes are kept even when the individual has too few points,
    so an incremental update can still merge them into an existing slot.
    """
    window_start = now - timedelta(days=WINDOW_DAYS)
    bad_counts: Counter[BadReason] = Counter()
    population = 0
    valid: list[Position] = []

    for row in rows:
        timestamp = _timestamp(row)
        if timestamp is not None and timestamp < window_start:
            continue
        population += 1
        reason = is_valid_row(row, now)
        if reason is None:
            valid.append(_position(row))
        else:
            bad_counts[reason] += 1

    kept = _drop_speed_jumps(sorted(valid, key=lambda fix: fix.timestamp), bad_counts)

    if population and sum(bad_counts.values()) / population > MAX_BAD_FRACTION:
        return IndividualResult([], DropReason.TOO_MANY_BAD_ROWS, bad_counts)
    if len(kept) < MIN_POINTS:
        return IndividualResult(kept, DropReason.TOO_FEW_POINTS, bad_counts)
    return IndividualResult(kept, None, bad_counts)


def _drop_speed_jumps(fixes: list[Position], bad_counts: Counter[BadReason]) -> list[Position]:
    kept: list[Position] = []
    for fix in fixes:
        if kept and _is_speed_jump(kept[-1], fix):
            bad_counts[BadReason.SPEED_JUMP] += 1
        else:
            kept.append(fix)
    return kept


def _is_speed_jump(previous: Position, current: Position) -> bool:
    distance_km = haversine_km(
        (previous.latitude, previous.longitude),
        (current.latitude, current.longitude),
    )
    hours = (current.timestamp - previous.timestamp).total_seconds() / 3600
    if hours <= 0:
        return distance_km > 0
    return distance_km / hours > MAX_SPEED_KMH


def _timestamp(row: Row) -> datetime | None:
    return parse_movebank_timestamp(row.get("timestamp"))


def _coordinates(row: Row) -> tuple[float | None, float | None]:
    latitude = parse_float(row.get("location_lat"))
    longitude = parse_float(row.get("location_long"))
    if latitude is not None and not math.isfinite(latitude):
        latitude = None
    if longitude is not None and not math.isfinite(longitude):
        longitude = None
    return latitude, longitude


def _position(row: Row) -> Position:
    latitude, longitude = _coordinates(row)
    return Position(timestamp=_timestamp(row), latitude=latitude, longitude=longitude)
