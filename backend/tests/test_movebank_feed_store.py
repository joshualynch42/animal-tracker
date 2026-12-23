import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from animal_tracker.models.tracking import Animal, Position
from animal_tracker.movebank_feed import store as store_module
from animal_tracker.movebank_feed.selection import Candidate, Slot, slot_id
from animal_tracker.movebank_feed.store import FeedStore, SpeciesProfile, species_slug

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
STUDY = "76367850"
SPECIES = "Ciconia ciconia"


def position(hours_ago: float, latitude: float = 52.0, longitude: float = 13.0) -> Position:
    return Position(
        timestamp=NOW - timedelta(hours=hours_ago), latitude=latitude, longitude=longitude
    )


def slot(individual_id: str = "10", study_id: str = STUDY, species: str = SPECIES) -> Slot:
    candidate = Candidate(study_id, species, individual_id, NOW, 3)
    return Slot(slot_id(species, study_id), candidate)


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    data_dir = tmp_path / "data"
    state_dir = tmp_path / "state"
    (data_dir / "images").mkdir(parents=True)
    return data_dir, state_dir


def open_store(dirs: tuple[Path, Path]) -> FeedStore:
    return FeedStore(*dirs)


def read_animals(data_dir: Path) -> list[dict]:
    return json.loads((data_dir / "animals.json").read_text(encoding="utf-8"))


def test_append_dedupes_by_timestamp_and_keeps_positions_sorted(dirs) -> None:
    store = open_store(dirs)
    target = slot()
    store.add_slot(target, "Stork A", [position(2), position(1)], NOW)

    store.append_positions(target.slot_id, [position(1, latitude=50.0), position(3)], NOW)

    positions = store.positions(target.slot_id)
    assert [p.timestamp for p in positions] == sorted({p.timestamp for p in positions})
    assert len(positions) == 3
    assert positions[-1].latitude == 50.0


def test_replace_individual_swaps_positions_and_keeps_slot_id(dirs) -> None:
    store = open_store(dirs)
    target = slot()
    store.add_slot(target, "Stork A", [position(5)], NOW)

    store.replace_individual(target.slot_id, "99", "Stork Z", [position(1)], NOW)

    record = store._slots[target.slot_id]
    assert (record.individual_id, record.local_identifier) == ("99", "Stork Z")
    assert len(store.positions(target.slot_id)) == 1


def test_publish_writes_state_to_the_published_copy(dirs) -> None:
    store = open_store(dirs)
    store.add_slot(slot(), "Stork A", [position(2), position(1)], NOW)

    store.publish(NOW)

    data_dir, state_dir = dirs
    published = json.loads((data_dir / "state" / "slots.json").read_text(encoding="utf-8"))
    assert [record["slot_id"] for record in published] == [slot_id(SPECIES, STUDY)]
    assert (data_dir / "state" / "species_profiles.json").exists()
    assert (state_dir / "slots.json").read_text(encoding="utf-8") == (
        data_dir / "state" / "slots.json"
    ).read_text(encoding="utf-8")


def test_trim_removes_positions_older_than_sixty_days(dirs) -> None:
    store = open_store(dirs)
    target = slot()
    store.add_slot(target, "Stork A", [position(24 * 61), position(24 * 59)], NOW)

    store.publish(NOW)

    positions = store.positions(target.slot_id)
    assert len(positions) == 1
    assert positions[0].timestamp == NOW - timedelta(hours=24 * 59)


def test_published_feed_validates_against_animal_model(dirs) -> None:
    store = open_store(dirs)
    store.add_slot(slot(), "Stork A", [position(2), position(1)], NOW)
    store.set_profile(
        SPECIES,
        SpeciesProfile(display_name="White stork", diet="Frogs", needs_review=False),
    )

    store.publish(NOW)

    [record] = read_animals(dirs[0])
    animal = Animal.model_validate(record)
    assert animal.id == slot_id(SPECIES, STUDY)
    assert animal.species == "White stork"
    assert animal.diet == "Frogs"
    assert animal.status.value == "recent"
    assert animal.position_file == f"positions/{slot_id(SPECIES, STUDY)}.json"
    assert animal.distance_km == 0


def test_image_is_removed_only_when_no_slot_uses_the_species(dirs) -> None:
    data_dir, state_dir = dirs
    store = open_store(dirs)
    first = slot(individual_id="10", study_id="1")
    second = slot(individual_id="11", study_id="2")
    store.add_slot(first, "A", [position(1)], NOW)
    store.add_slot(second, "B", [position(1)], NOW)
    image = data_dir / "images" / f"{species_slug(SPECIES)}.jpg"
    image.write_bytes(b"jpg")
    store.set_profile(SPECIES, SpeciesProfile(image_url=f"images/{species_slug(SPECIES)}.jpg"))
    store.publish(NOW)

    store.drop_slot(first.slot_id)
    store.publish(NOW)
    assert image.exists()
    assert not (data_dir / "positions" / f"{first.slot_id}.json").exists()

    store.drop_slot(second.slot_id)
    store.publish(NOW)
    assert not image.exists()
    assert store._profiles[species_slug(SPECIES)].image_url is None
    reloaded = open_store(dirs)
    assert reloaded._profiles[species_slug(SPECIES)].image_url is None


def test_crash_while_writing_animals_keeps_previous_feed_valid(
    dirs, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, _ = dirs
    store = open_store(dirs)
    kept = slot(individual_id="10", study_id="1")
    dropped = slot(individual_id="11", study_id="2")
    store.add_slot(kept, "A", [position(2)], NOW)
    store.add_slot(dropped, "B", [position(2)], NOW)
    store.publish(NOW)
    previous = (data_dir / "animals.json").read_text(encoding="utf-8")

    store.drop_slot(dropped.slot_id)
    store.append_positions(kept.slot_id, [position(1)], NOW)
    real_write = store_module.write_json_atomic

    def fail_on_animals(path, payload):
        if Path(path).name == "animals.json":
            raise OSError("simulated crash")
        real_write(path, payload)

    monkeypatch.setattr(store_module, "write_json_atomic", fail_on_animals)
    with pytest.raises(OSError):
        store.publish(NOW)

    assert (data_dir / "animals.json").read_text(encoding="utf-8") == previous
    for record in read_animals(data_dir):
        Animal.model_validate(record)
        assert (data_dir / record["position_file"]).exists()
    assert (data_dir / "positions" / f"{dropped.slot_id}.json").exists()
