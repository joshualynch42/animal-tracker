import json
from datetime import datetime, timezone

import pytest

from animal_tracker.models.tracking import Position
from animal_tracker.services.history import (
    load_positions,
    write_positions_atomic,
)


def position(hour: int, latitude: float = 1.0, longitude: float = 2.0) -> Position:
    return Position(
        timestamp=datetime(2026, 1, 1, hour, tzinfo=timezone.utc),
        latitude=latitude,
        longitude=longitude,
    )


def test_tracking_timestamp_is_preserved(tmp_path) -> None:
    path = tmp_path / "positions.json"
    original = position(10)

    write_positions_atomic(path, [original])
    loaded = load_positions(path)

    assert loaded[0].timestamp == original.timestamp
    assert json.loads(path.read_text(encoding="utf-8"))[0]["timestamp"].endswith("Z")


def test_interrupted_write_does_not_replace_existing_file(tmp_path, monkeypatch) -> None:
    path = tmp_path / "positions.json"
    write_positions_atomic(path, [position(10)])
    original = path.read_bytes()

    def fail_replace(source, destination) -> None:
        raise OSError("simulated interrupted write")

    monkeypatch.setattr("os.replace", fail_replace)
    with pytest.raises(OSError, match="interrupted"):
        write_positions_atomic(path, [position(11)])

    assert path.read_bytes() == original
    assert not list(tmp_path.glob(".positions.json.*.tmp"))
