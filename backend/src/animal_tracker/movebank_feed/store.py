"""Feed state and output: slots, species profiles, per-slot positions and animals.json.

Publishing writes positions, then backend state, then animals.json last. Files belonging to
dropped slots are removed only after animals.json has been replaced, so a crash at any point
leaves the previously published feed valid.
"""

import json
from collections.abc import Iterable
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, Field

from animal_tracker.models.settings import StatusThresholds
from animal_tracker.models.tracking import Animal, Position
from animal_tracker.movebank_feed.config import MAX_SPEED_KMH, WINDOW_DAYS
from animal_tracker.movebank_feed.selection import Slot, species_slug
from animal_tracker.services.history import (
    load_positions,
    write_json_atomic,
    write_positions_atomic,
)
from animal_tracker.services.tracking import compute_distance_km, compute_status

ANIMALS_FILE = "animals.json"
SLOTS_FILE = "slots.json"
PROFILES_FILE = "species_profiles.json"
POSITIONS_DIR = "positions"
IMAGES_DIR = "images"
PUBLISHED_STATE_DIR = "state"
SOURCE = "movebank"

ModelT = TypeVar("ModelT", bound=BaseModel)


class SlotAction(str, Enum):
    ADDED = "added"
    REPLACED = "replaced"
    APPENDED = "appended"


class SpeciesProfile(BaseModel):
    display_name: str | None = None
    diet: str | None = None
    native_range: str | None = None
    fun_fact: str | None = None
    image_url: str | None = None
    image_credit: str | None = None
    fact_sources: dict[str, str] = Field(default_factory=dict)
    facts_checked_at: datetime | None = None
    needs_review: bool = True


class SlotRecord(BaseModel):
    slot_id: str
    study_id: str
    individual_id: str
    local_identifier: str
    species: str
    last_seen_ts: datetime | None = None
    last_checked: datetime | None = None


def merge_by_timestamp(
    existing: Iterable[Position],
    incoming: Iterable[Position],
) -> list[Position]:
    """Combine positions keyed by timestamp (incoming wins), sorted ascending."""
    by_timestamp: dict[datetime, Position] = {}
    for position in [*existing, *incoming]:
        by_timestamp[position.timestamp] = position
    return sorted(by_timestamp.values(), key=lambda position: position.timestamp)


class FeedStore:
    def __init__(self, data_dir: Path, state_dir: Path) -> None:
        self._data_dir = data_dir
        self._state_dir = state_dir
        self._slots = {
            record.slot_id: record for record in _read_models(state_dir / SLOTS_FILE, SlotRecord)
        }
        self._profiles = {
            slug: SpeciesProfile.model_validate(profile)
            for slug, profile in _read_json(state_dir / PROFILES_FILE, {}).items()
        }
        self._positions: dict[str, list[Position]] = {}
        self._orphaned_species: set[str] = set()

    def slot_ids(self) -> list[str]:
        return sorted(self._slots)

    def get_slot(self, slot_id: str) -> SlotRecord | None:
        return self._slots.get(slot_id)

    def slots_for_study(self, study_id: str) -> list[SlotRecord]:
        return [record for record in self._slots.values() if record.study_id == study_id]

    def species_names(self) -> list[str]:
        return sorted({record.species for record in self._slots.values()})

    def has_profile(self, species: str) -> bool:
        return species_slug(species) in self._profiles

    def get_profile(self, species: str) -> SpeciesProfile | None:
        return self._profiles.get(species_slug(species))

    def set_profile(self, species: str, profile: SpeciesProfile) -> None:
        self._profiles[species_slug(species)] = profile

    def flagged_profiles(self) -> list[tuple[str, SpeciesProfile]]:
        return [
            (slug, profile)
            for slug, profile in sorted(self._profiles.items())
            if profile.needs_review
        ]

    @property
    def images_dir(self) -> Path:
        return self._data_dir / IMAGES_DIR

    def positions(self, slot_id: str) -> list[Position]:
        if slot_id not in self._positions:
            loaded = load_positions(self._position_path(slot_id))
            self._positions[slot_id] = merge_by_timestamp([], loaded)
        return self._positions[slot_id]

    def add_slot(
        self,
        slot: Slot,
        local_identifier: str,
        positions: Iterable[Position],
        checked_at: datetime,
    ) -> None:
        if slot.slot_id in self._slots:
            raise ValueError(f"slot already exists: {slot.slot_id}")
        candidate = slot.candidate
        self._slots[slot.slot_id] = SlotRecord(
            slot_id=slot.slot_id,
            study_id=candidate.study_id,
            individual_id=candidate.individual_id,
            local_identifier=local_identifier,
            species=candidate.species,
        )
        self._positions[slot.slot_id] = merge_by_timestamp([], positions)
        self._refresh(slot.slot_id, checked_at)

    def append_positions(
        self,
        slot_id: str,
        incoming: Iterable[Position],
        checked_at: datetime,
    ) -> None:
        self._positions[slot_id] = merge_by_timestamp(self.positions(slot_id), incoming)
        self._refresh(slot_id, checked_at)

    def upsert_slot(
        self,
        slot: Slot,
        local_identifier: str,
        positions: Iterable[Position],
        checked_at: datetime,
    ) -> SlotAction:
        """Add the slot, replace its individual, or append to it, depending on what exists."""
        record = self.get_slot(slot.slot_id)
        if record is None:
            self.add_slot(slot, local_identifier, positions, checked_at)
            return SlotAction.ADDED
        if record.individual_id != slot.candidate.individual_id:
            self.replace_individual(
                slot.slot_id,
                slot.candidate.individual_id,
                local_identifier,
                positions,
                checked_at,
            )
            return SlotAction.REPLACED
        self.append_positions(slot.slot_id, positions, checked_at)
        return SlotAction.APPENDED

    def replace_individual(
        self,
        slot_id: str,
        individual_id: str,
        local_identifier: str,
        positions: Iterable[Position],
        checked_at: datetime,
    ) -> None:
        record = self._slots[slot_id]
        record.individual_id = individual_id
        record.local_identifier = local_identifier
        self._positions[slot_id] = merge_by_timestamp([], positions)
        self._refresh(slot_id, checked_at)

    def trim(self, now: datetime) -> None:
        cutoff = now - timedelta(days=WINDOW_DAYS)
        for slot_id in self._slots:
            kept = [p for p in self.positions(slot_id) if p.timestamp >= cutoff]
            self._positions[slot_id] = kept
            self._refresh(slot_id)

    def drop_slot(self, slot_id: str) -> None:
        record = self._slots.pop(slot_id)
        self._positions.pop(slot_id, None)
        self._orphaned_species.add(species_slug(record.species))

    def build_animals(self, now: datetime) -> list[Animal]:
        thresholds = StatusThresholds()
        animals = []
        for slot_id in self.slot_ids():
            positions = self.positions(slot_id)
            if not positions:
                continue
            record = self._slots[slot_id]
            profile = self._profiles.get(species_slug(record.species), SpeciesProfile())
            latest = positions[-1]
            animals.append(
                Animal(
                    id=slot_id,
                    name=record.local_identifier,
                    species=profile.display_name or record.species,
                    image_url=profile.image_url,
                    last_updated=latest.timestamp,
                    latitude=latest.latitude,
                    longitude=latest.longitude,
                    position_file=f"{POSITIONS_DIR}/{slot_id}.json",
                    status=compute_status(latest.timestamp, now, thresholds),
                    source=SOURCE,
                    distance_km=compute_distance_km(positions, max_speed_kmh=MAX_SPEED_KMH),
                    image_credit=profile.image_credit,
                    diet=profile.diet,
                    native_range=profile.native_range,
                    fun_fact=profile.fun_fact,
                    fetched_at=now,
                )
            )
        return animals

    def publish(self, now: datetime) -> list[Animal]:
        self.trim(now)
        for slot_id in self.slot_ids():
            write_positions_atomic(self._position_path(slot_id), self.positions(slot_id))
        self._write_state()
        animals = self.build_animals(now)
        write_json_atomic(
            self._data_dir / ANIMALS_FILE,
            [animal.model_dump(mode="json", exclude_none=True) for animal in animals],
        )
        self._remove_orphans()
        return animals

    def _refresh(self, slot_id: str, checked_at: datetime | None = None) -> None:
        positions = self._positions[slot_id]
        record = self._slots[slot_id]
        record.last_seen_ts = positions[-1].timestamp if positions else None
        if checked_at is not None:
            record.last_checked = checked_at

    def _remove_orphans(self) -> None:
        positions_dir = self._data_dir / POSITIONS_DIR
        if positions_dir.exists():
            for path in positions_dir.glob("*.json"):
                if path.stem not in self._slots:
                    path.unlink()

        profiles_changed = False
        for slug in self._orphaned_species:
            if any(species_slug(r.species) == slug for r in self._slots.values()):
                continue
            (self._data_dir / IMAGES_DIR / f"{slug}.jpg").unlink(missing_ok=True)
            profile = self._profiles.get(slug)
            if profile is not None and profile.image_url is not None:
                self._profiles[slug] = profile.model_copy(
                    update={"image_url": None, "image_credit": None}
                )
                profiles_changed = True
        self._orphaned_species.clear()
        if profiles_changed:
            self._write_state()

    def _write_state(self) -> None:
        """Write slots and profiles to the working state dir and the published copy under data/."""
        slots = [self._slots[slot_id].model_dump(mode="json") for slot_id in self.slot_ids()]
        profiles = {slug: p.model_dump(mode="json") for slug, p in self._profiles.items()}
        for directory in (self._state_dir, self._data_dir / PUBLISHED_STATE_DIR):
            write_json_atomic(directory / SLOTS_FILE, slots)
            write_json_atomic(directory / PROFILES_FILE, profiles)

    def _position_path(self, slot_id: str) -> Path:
        return self._data_dir / POSITIONS_DIR / f"{slot_id}.json"


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _read_models(path: Path, model: type[ModelT]) -> list[ModelT]:
    return [model.model_validate(item) for item in _read_json(path, [])]
