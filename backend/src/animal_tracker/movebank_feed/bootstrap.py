"""One-off bootstrap: build the first feed from the most recently updated Movebank studies.

Each study is collected once and cached under tmp_data/bootstrap/ so an interrupted run can
resume with --resume. Publishing is idempotent: re-running updates existing slots instead of
adding duplicates.
"""

import time
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from animal_tracker.models.tracking import Position
from animal_tracker.movebank_feed.catalogue import (
    Study,
    find_studies,
    list_individuals,
    recently_updated_studies,
)
from animal_tracker.movebank_feed.client import MovebankClient
from animal_tracker.movebank_feed.config import BOOTSTRAP_RECENT_DAYS, WINDOW_DAYS
from animal_tracker.movebank_feed.events import stream_event_rows
from animal_tracker.movebank_feed.facts import FactExtractor
from animal_tracker.movebank_feed.profiles import ProfileSource, ensure_profiles
from animal_tracker.movebank_feed.quality import filter_individual
from animal_tracker.movebank_feed.selection import Candidate, Slot, select_slots
from animal_tracker.movebank_feed.store import FeedStore
from animal_tracker.services.history import write_json_atomic

NO_SPECIES = "no_species"
NO_FIXES_IN_WINDOW = "no_fixes_in_window"
EVENT_FIELDS = ("timestamp", "location_lat", "location_long")


class CachedIndividual(BaseModel):
    individual_id: str
    local_identifier: str
    species: str
    drop_reason: str | None
    bad_counts: dict[str, int]
    positions: list[Position]


class CachedStudy(BaseModel):
    study_id: str
    name: str
    individual_count: int
    individuals: list[CachedIndividual]


@dataclass(frozen=True)
class BootstrapSummary:
    studies: list[CachedStudy]
    selected: list[Slot]
    candidate_count: int
    seconds: float
    requests: int

    def drop_reasons(self) -> Counter[str]:
        reasons: Counter[str] = Counter()
        for study in self.studies:
            for individual in study.individuals:
                if individual.drop_reason is not None:
                    reasons[individual.drop_reason] += 1
        return reasons

    def bad_row_counts(self) -> Counter[str]:
        counts: Counter[str] = Counter()
        for study in self.studies:
            for individual in study.individuals:
                counts.update(individual.bad_counts)
        return counts


def select_studies(
    client: MovebankClient,
    *,
    now: datetime,
    max_studies: int,
    study_ids: Iterable[str],
) -> list[Study]:
    ids = list(study_ids)
    if ids:
        return find_studies(client, ids)
    since = now - timedelta(days=BOOTSTRAP_RECENT_DAYS)
    return recently_updated_studies(client, now=now, since=since)[:max_studies]


def collect_study(
    client: MovebankClient,
    study: Study,
    *,
    now: datetime,
    resume: bool,
    cache_dir: Path | None,
) -> CachedStudy:
    cache_path = cache_dir / f"{study.id}.json" if cache_dir is not None else None
    if resume and cache_path is not None and cache_path.exists():
        return CachedStudy.model_validate_json(cache_path.read_text(encoding="utf-8"))

    cached = fetch_study(client, study, now=now)
    if cache_path is not None:
        write_json_atomic(cache_path, cached.model_dump(mode="json"))
    return cached


def run_bootstrap(
    client: MovebankClient,
    *,
    now: datetime,
    studies: list[Study],
    resume: bool,
    cache_dir: Path | None,
    store: FeedStore | None,
    profile_source: ProfileSource | None,
    extractor: FactExtractor | None = None,
) -> BootstrapSummary:
    """Collect, select and (if a store is given) publish. A None store is a dry run."""
    started = time.monotonic()
    if store is not None and profile_source is None:
        raise ValueError("profile_source is required when publishing")
    cached_studies = [
        collect_study(client, study, now=now, resume=resume, cache_dir=cache_dir)
        for study in studies
    ]
    candidates = [c for cached in cached_studies for c in study_candidates(cached)]
    selected = select_slots(candidates)

    if store is not None and profile_source is not None:
        _publish(store, cached_studies, selected, now)
        ensure_profiles(store, profile_source, extractor, now=now)
        store.publish(now)

    return BootstrapSummary(
        studies=cached_studies,
        selected=selected,
        candidate_count=len(candidates),
        seconds=time.monotonic() - started,
        requests=client.request_count + (profile_source.request_count if profile_source else 0),
    )


def fetch_study(
    client: MovebankClient,
    study: Study,
    *,
    now: datetime,
    since: datetime | None = None,
) -> CachedStudy:
    """Download a study's fixes since `since` (default: 60-day window) and apply quality rules."""
    window_start = now - timedelta(days=WINDOW_DAYS)
    listed = list_individuals(client, study.id)
    rows_by_individual: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in stream_event_rows(client, study.id, window_start=since or window_start):
        rows_by_individual[row["individual_id"]].append({k: row[k] for k in EVENT_FIELDS})

    individuals = []
    for individual_id, rows in rows_by_individual.items():
        local_identifier, species = listed.get(individual_id, ("", ""))
        result = filter_individual(rows, now)
        drop_reason = result.drop_reason.value if result.drop_reason else None
        if drop_reason is None and not species:
            drop_reason = NO_SPECIES
        individuals.append(
            CachedIndividual(
                individual_id=individual_id,
                local_identifier=local_identifier,
                species=species,
                drop_reason=drop_reason,
                bad_counts={reason.value: n for reason, n in result.bad_counts.items()},
                positions=result.kept,
            )
        )

    for individual_id, (local_identifier, species) in listed.items():
        if individual_id not in rows_by_individual:
            individuals.append(
                CachedIndividual(
                    individual_id=individual_id,
                    local_identifier=local_identifier,
                    species=species,
                    drop_reason=NO_FIXES_IN_WINDOW,
                    bad_counts={},
                    positions=[],
                )
            )

    return CachedStudy(
        study_id=study.id,
        name=study.name,
        individual_count=len(listed),
        individuals=individuals,
    )


def candidate_for(study_id: str, individual: CachedIndividual) -> Candidate:
    return Candidate(
        study_id=study_id,
        species=individual.species,
        individual_id=individual.individual_id,
        latest_timestamp=individual.positions[-1].timestamp,
        point_count=len(individual.positions),
    )


def study_candidates(cached: CachedStudy) -> list[Candidate]:
    return [
        candidate_for(cached.study_id, individual)
        for individual in cached.individuals
        if individual.drop_reason is None
    ]


def _publish(
    store: FeedStore,
    cached_studies: list[CachedStudy],
    selected: list[Slot],
    now: datetime,
) -> None:
    individuals = {
        (cached.study_id, individual.individual_id): individual
        for cached in cached_studies
        for individual in cached.individuals
    }
    chosen = {slot.slot_id for slot in selected}

    for slot in selected:
        candidate = slot.candidate
        individual = individuals[(candidate.study_id, candidate.individual_id)]
        store.upsert_slot(slot, individual.local_identifier, individual.positions, now)

    processed = {cached.study_id for cached in cached_studies}
    for slot_id in store.slot_ids():
        record = store.get_slot(slot_id)
        if record is not None and record.study_id in processed and slot_id not in chosen:
            store.drop_slot(slot_id)
