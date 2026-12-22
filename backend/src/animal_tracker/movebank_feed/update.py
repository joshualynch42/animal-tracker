"""Daily update: merge fixes from recently updated Movebank studies into the feed (task 31).

Each study is planned before anything is written, so a study that fails to download keeps its
prior data. Slots are then pruned to the quality and cap rules, and the feed is published with
animals.json written last.
"""

import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from animal_tracker.collectors.base import CollectorError
from animal_tracker.models.tracking import Position
from animal_tracker.movebank_feed.bootstrap import (
    CachedIndividual,
    CachedStudy,
    candidate_for,
    fetch_study,
    study_candidates,
)
from animal_tracker.movebank_feed.catalogue import Study, recently_updated_studies
from animal_tracker.movebank_feed.client import MovebankClient
from animal_tracker.movebank_feed.config import MIN_POINTS, UPDATE_WINDOW_HOURS, WINDOW_DAYS
from animal_tracker.movebank_feed.facts import FactExtractor
from animal_tracker.movebank_feed.profiles import ProfileSource, ensure_profiles
from animal_tracker.movebank_feed.selection import (
    Candidate,
    Slot,
    best_per_species,
    select_slots,
    slot_id,
)
from animal_tracker.movebank_feed.store import FeedStore, SlotAction


@dataclass(frozen=True)
class Pick:
    """The individual to publish in one slot, with the fixes to merge into it."""

    slot: Slot
    local_identifier: str
    positions: list[Position]


@dataclass(frozen=True)
class UpdateSummary:
    studies_checked: int
    failures: dict[str, str]
    added: list[str]
    replaced: list[str]
    dropped: list[str]
    requests: int
    seconds: float

    @property
    def all_failed(self) -> bool:
        return self.studies_checked > 0 and len(self.failures) == self.studies_checked


def run_update(
    client: MovebankClient,
    store: FeedStore,
    *,
    now: datetime,
    dry_run: bool,
    profile_source: ProfileSource | None = None,
    extractor: FactExtractor | None = None,
) -> UpdateSummary:
    """Merge recent fixes into `store`. A dry run plans and prunes in memory but writes nothing."""
    started = time.monotonic()
    if not dry_run and profile_source is None:
        raise ValueError("profile_source is required when publishing")

    since = now - timedelta(hours=UPDATE_WINDOW_HOURS)
    studies = recently_updated_studies(client, now=now, since=since)
    failures: dict[str, str] = {}
    added: list[str] = []
    replaced: list[str] = []
    for study in studies:
        try:
            picks = plan_study(client, study, store, now)
        except CollectorError as exc:
            failures[study.id] = str(exc)
            continue
        for pick in picks:
            action = store.upsert_slot(pick.slot, pick.local_identifier, pick.positions, now)
            if action is SlotAction.ADDED:
                added.append(pick.slot.slot_id)
            elif action is SlotAction.REPLACED:
                replaced.append(pick.slot.slot_id)

    dropped = prune_slots(store, now)
    all_failed = bool(studies) and len(failures) == len(studies)
    if not dry_run and not all_failed:
        ensure_profiles(store, profile_source, extractor, now=now)
        store.publish(now)

    return UpdateSummary(
        studies_checked=len(studies),
        failures=failures,
        added=added,
        replaced=replaced,
        dropped=dropped,
        requests=client.request_count + (profile_source.request_count if profile_source else 0),
        seconds=time.monotonic() - started,
    )


def plan_study(
    client: MovebankClient,
    study: Study,
    store: FeedStore,
    now: datetime,
) -> list[Pick]:
    """Work out what to merge from one study, downloading only the fixes that are needed.

    Studies with slots first fetch fixes since their earliest slot's last fix. If the latest
    individual for a species is new or has changed, the full 60-day window is fetched instead,
    because a new or replacement individual needs its whole history to pass the quality rules.
    """
    if store.slots_for_study(study.id):
        incremental = fetch_study(client, study, now=now, since=_fetch_since(store, study, now))
        picks = _incremental_picks(incremental, store)
        if picks is not None:
            return picks
    return _full_picks(fetch_study(client, study, now=now))


def prune_slots(store: FeedStore, now: datetime) -> list[str]:
    """Trim to the window, drop slots under MIN_POINTS or beyond the cap. Returns dropped ids."""
    store.trim(now)
    candidates = []
    for slot_id_ in store.slot_ids():
        record = store.get_slot(slot_id_)
        positions = store.positions(slot_id_)
        if len(positions) >= MIN_POINTS:
            candidates.append(
                Candidate(
                    study_id=record.study_id,
                    species=record.species,
                    individual_id=record.individual_id,
                    latest_timestamp=positions[-1].timestamp,
                    point_count=len(positions),
                )
            )
    kept = {slot.slot_id for slot in select_slots(candidates)}
    dropped = [slot_id_ for slot_id_ in store.slot_ids() if slot_id_ not in kept]
    for slot_id_ in dropped:
        store.drop_slot(slot_id_)
    return dropped


def _fetch_since(store: FeedStore, study: Study, now: datetime) -> datetime:
    window_start = now - timedelta(days=WINDOW_DAYS)
    last_seen = [record.last_seen_ts or window_start for record in store.slots_for_study(study.id)]
    return max(min(last_seen), window_start)


def _incremental_picks(cached: CachedStudy, store: FeedStore) -> list[Pick] | None:
    """Picks from recent fixes only, or None if a full-window fetch is needed."""
    candidates = [
        candidate_for(cached.study_id, individual)
        for individual in cached.individuals
        if individual.species and individual.positions
    ]
    individuals = {individual.individual_id: individual for individual in cached.individuals}
    picks = []
    for species, candidate in best_per_species(candidates).items():
        record = store.get_slot(slot_id(species, cached.study_id))
        if record is None or record.individual_id != candidate.individual_id:
            return None
        picks.append(_pick(cached.study_id, individuals[candidate.individual_id]))
    return picks


def _full_picks(cached: CachedStudy) -> list[Pick]:
    individuals = {individual.individual_id: individual for individual in cached.individuals}
    best = best_per_species(study_candidates(cached))
    return [_pick(cached.study_id, individuals[c.individual_id]) for c in best.values()]


def _pick(study_id: str, individual: CachedIndividual) -> Pick:
    candidate = candidate_for(study_id, individual)
    return Pick(
        slot=Slot(slot_id(candidate.species, study_id), candidate),
        local_identifier=individual.local_identifier,
        positions=individual.positions,
    )
