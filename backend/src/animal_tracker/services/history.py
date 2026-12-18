import json
import os
import tempfile
from pathlib import Path

from pydantic import ValidationError

from animal_tracker.models.tracking import Position


class HistoryError(ValueError):
    pass


def load_positions(path: str | Path) -> list[Position]:
    history_path = Path(path)
    if not history_path.exists():
        return []
    try:
        raw_positions = json.loads(history_path.read_text(encoding="utf-8"))
        return [Position.model_validate(position) for position in raw_positions]
    except json.JSONDecodeError as exc:
        raise HistoryError(f"Invalid position JSON: {history_path}") from exc
    except ValidationError as exc:
        raise HistoryError(f"Invalid position record: {exc}") from exc


def merge_positions(
    existing: list[Position],
    incoming: list[Position],
    *,
    max_points: int | None = None,
) -> list[Position]:
    merged: dict[tuple[str, float, float], Position] = {}
    for position in [*existing, *incoming]:
        key = (
            position.timestamp.isoformat(),
            position.latitude,
            position.longitude,
        )
        merged[key] = position

    positions = sorted(merged.values(), key=lambda position: position.timestamp)
    if max_points is not None:
        if max_points < 1:
            raise ValueError("max_points must be at least 1")
        if len(positions) > max_points:
            positions = downsample_old_positions(positions, max_points)
    return positions


def downsample_old_positions(
    positions: list[Position],
    max_points: int,
) -> list[Position]:
    if len(positions) <= max_points:
        return list(positions)
    if max_points == 1:
        return [positions[-1]]

    newest_count = max(1, max_points // 2)
    keep_newest = positions[-newest_count:]
    oldest = positions[:-newest_count]
    oldest_slots = max_points - newest_count
    if oldest_slots == 0:
        return keep_newest

    stride = max(1, len(oldest) / oldest_slots)
    sampled_oldest = [
        oldest[min(int(index * stride), len(oldest) - 1)] for index in range(oldest_slots)
    ]
    combined = [*sampled_oldest, *keep_newest]

    deduplicated: dict[tuple[str, float, float], Position] = {}
    for position in combined:
        key = (
            position.timestamp.isoformat(),
            position.latitude,
            position.longitude,
        )
        deduplicated[key] = position
    return sorted(deduplicated.values(), key=lambda position: position.timestamp)[:max_points]


def write_positions_atomic(
    path: str | Path,
    positions: list[Position],
) -> None:
    history_path = Path(path)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [
        {
            "timestamp": position.timestamp.isoformat().replace("+00:00", "Z"),
            "latitude": position.latitude,
            "longitude": position.longitude,
        }
        for position in positions
    ]

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=history_path.parent,
            prefix=f".{history_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(payload, temporary_file, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, history_path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
