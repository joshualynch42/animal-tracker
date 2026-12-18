import math
from datetime import datetime, timezone

from animal_tracker.models.settings import StatusThresholds
from animal_tracker.models.tracking import Position, TrackingStatus

EARTH_RADIUS_KM = 6371.0088
DEFAULT_MAX_SPEED_KMH = 1000.0


def compute_status(
    last_timestamp: datetime,
    now: datetime,
    thresholds: StatusThresholds,
    force_historical: bool = False,
) -> TrackingStatus:
    if force_historical:
        return TrackingStatus.HISTORICAL
    if last_timestamp.tzinfo is None or now.tzinfo is None:
        raise ValueError("last_timestamp and now must be timezone-aware")

    elapsed = now.astimezone(timezone.utc) - last_timestamp.astimezone(timezone.utc)
    age_days = elapsed.total_seconds() / 86400
    if age_days < 0:
        age_days = 0
    if age_days <= thresholds.recent_days:
        return TrackingStatus.RECENT
    if age_days <= thresholds.stale_days:
        return TrackingStatus.STALE
    return TrackingStatus.HISTORICAL


def haversine_km(
    first: tuple[float, float],
    second: tuple[float, float],
) -> float:
    latitude_1 = math.radians(first[0])
    latitude_2 = math.radians(second[0])
    longitude_delta = math.radians(second[1] - first[1])
    longitude_delta = (longitude_delta + math.pi) % (2 * math.pi) - math.pi

    latitude_delta = latitude_2 - latitude_1
    haversine = (
        math.sin(latitude_delta / 2) ** 2
        + math.cos(latitude_1) * math.cos(latitude_2) * math.sin(longitude_delta / 2) ** 2
    )
    central_angle = 2 * math.atan2(math.sqrt(haversine), math.sqrt(1 - haversine))
    return EARTH_RADIUS_KM * central_angle


def compute_distance_km(
    positions: list[Position],
    *,
    max_speed_kmh: float = DEFAULT_MAX_SPEED_KMH,
) -> float:
    if len(positions) < 2:
        return 0.0
    if max_speed_kmh <= 0:
        raise ValueError("max_speed_kmh must be greater than zero")

    ordered = sorted(positions, key=lambda position: position.timestamp)
    total = 0.0
    previous = ordered[0]
    for current in ordered[1:]:
        elapsed_hours = (current.timestamp - previous.timestamp).total_seconds() / 3600
        if elapsed_hours <= 0:
            continue
        segment = haversine_km(
            (previous.latitude, previous.longitude),
            (current.latitude, current.longitude),
        )
        if segment / elapsed_hours <= max_speed_kmh:
            total += segment
        previous = current
    return total
