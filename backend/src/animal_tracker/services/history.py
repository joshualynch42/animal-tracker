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


def write_positions_atomic(
    path: str | Path,
    positions: list[Position],
) -> None:
    payload = [
        {
            "timestamp": position.timestamp.isoformat().replace("+00:00", "Z"),
            "latitude": position.latitude,
            "longitude": position.longitude,
        }
        for position in positions
    ]
    write_json_atomic(path, payload)


def write_json_atomic(path: str | Path, payload: object) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(payload, temporary_file, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.chmod(temporary_path, 0o644)
        os.replace(temporary_path, target)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
