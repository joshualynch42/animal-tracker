import argparse
import json
import logging
import os
import tempfile
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from animal_tracker.collectors.base import CollectorError
from animal_tracker.collectors.registry import CollectorRegistry, default_collector_registry
from animal_tracker.models.tracking import Animal
from animal_tracker.services.history import (
    HistoryError,
    load_positions,
    merge_positions,
    write_positions_atomic,
)
from animal_tracker.services.settings import ConfigurationError, load_animals_config
from animal_tracker.services.tracking import compute_distance_km, compute_status

LOGGER = logging.getLogger("animal-tracker")

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_PATH = REPOSITORY_ROOT / "backend" / "config" / "animals.json"
DEFAULT_DATA_DIR = REPOSITORY_ROOT / "data"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="animal-tracker",
        description="Collect and process animal tracking data.",
    )
    parser.add_argument(
        "--data-dir",
        default=str(DEFAULT_DATA_DIR),
        help="Directory for generated tracking data",
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG_PATH),
        help="Animal configuration JSON",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and validate data without writing output",
    )
    parser.add_argument(
        "--now",
        help="ISO-8601 timestamp to use instead of the current time",
    )
    return parser


def parse_now(value: str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    timestamp = datetime.fromisoformat(text)
    if timestamp.tzinfo is None:
        raise ValueError("--now must include a timezone offset")
    return timestamp.astimezone(timezone.utc)


def write_json_atomic(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(payload, temporary_file, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def serialize_animal(animal: Animal) -> dict[str, object]:
    return {
        "id": animal.id,
        "name": animal.name,
        "species": animal.species,
        "image_url": animal.image_url,
        "last_updated": animal.last_updated.isoformat().replace("+00:00", "Z"),
        "latitude": animal.latitude,
        "longitude": animal.longitude,
        "position_file": animal.position_file,
        "status": animal.status.value,
        "source": animal.source,
        "distance_km": animal.distance_km,
        "image_credit": animal.image_credit,
        "diet": animal.diet,
        "native_range": animal.native_range,
        "fun_fact": animal.fun_fact,
        "fetched_at": animal.fetched_at.isoformat().replace("+00:00", "Z"),
    }


def run_pipeline(
    *,
    config_path: str | Path,
    data_dir: str | Path,
    now: datetime,
    registry: CollectorRegistry,
    dry_run: bool = False,
) -> int:
    try:
        settings = load_animals_config(config_path)
    except ConfigurationError as exc:
        LOGGER.error("%s", exc)
        return 1

    data_path = Path(data_dir)
    animals_payload: list[dict[str, object]] = []
    successful_sources = 0
    failed_sources = 0

    for animal_config in settings.animals:
        position_path = data_path / "positions" / f"{animal_config.id}.json"
        try:
            existing = load_positions(position_path)
        except HistoryError as exc:
            LOGGER.error("Cannot load existing history for %s: %s", animal_config.id, exc)
            failed_sources += 1
            continue

        try:
            collector = registry.get(animal_config.source)
            incoming = collector.fetch(animal_config)
            successful_sources += 1
        except CollectorError as exc:
            LOGGER.warning("Fetch failed for %s: %s", animal_config.id, exc)
            incoming = []
            failed_sources += 1
        except Exception as exc:
            LOGGER.warning("Unexpected fetch failure for %s: %s", animal_config.id, exc)
            incoming = []
            failed_sources += 1

        merged = merge_positions(
            existing,
            incoming,
            max_points=animal_config.max_points,
        )
        if not merged:
            LOGGER.warning("No usable positions available for %s", animal_config.id)
            continue

        latest = merged[-1]
        thresholds = animal_config.thresholds or settings.thresholds
        status = compute_status(
            latest.timestamp,
            now,
            thresholds,
            animal_config.force_historical,
        )
        animal = Animal(
            id=animal_config.id,
            name=animal_config.display_name,
            species=animal_config.species,
            image_url=animal_config.image_url,
            last_updated=latest.timestamp,
            latitude=latest.latitude,
            longitude=latest.longitude,
            position_file=f"positions/{animal_config.id}.json",
            status=status,
            source=animal_config.source,
            distance_km=compute_distance_km(merged),
            image_credit=animal_config.image_credit,
            diet=animal_config.diet,
            native_range=animal_config.native_range,
            fun_fact=animal_config.fun_fact,
            fetched_at=now,
        )
        animals_payload.append(serialize_animal(animal))

        if not dry_run:
            write_positions_atomic(position_path, merged)

    if successful_sources == 0:
        LOGGER.error("All animal sources failed")
        return 1
    if not animals_payload:
        LOGGER.error("All animal sources produced no valid positions")
        return 1

    try:
        for record in animals_payload:
            Animal.model_validate(record)
    except ValidationError as exc:
        LOGGER.error("Generated animal data is invalid: %s", exc)
        return 1

    if not dry_run:
        write_json_atomic(data_path / "animals.json", animals_payload)

    if failed_sources:
        LOGGER.warning(
            "Completed with %d source failure(s); previous positions were preserved",
            failed_sources,
        )
    return 0


def cli(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        now = parse_now(args.now)
    except (TypeError, ValueError) as exc:
        LOGGER.error("%s", exc)
        raise SystemExit(1) from exc

    exit_code = run_pipeline(
        config_path=args.config,
        data_dir=args.data_dir,
        now=now,
        registry=default_collector_registry(),
        dry_run=args.dry_run,
    )
    if exit_code:
        raise SystemExit(exit_code)
