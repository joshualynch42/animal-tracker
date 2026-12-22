"""Choose one individual per species per study and cap the feed (project plan decisions 2 and 6)."""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from animal_tracker.movebank_feed.config import MAX_ANIMALS


@dataclass(frozen=True)
class Candidate:
    study_id: str
    species: str
    individual_id: str
    latest_timestamp: datetime
    point_count: int


@dataclass(frozen=True)
class Slot:
    slot_id: str
    candidate: Candidate


def species_slug(species: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", species.lower()).strip("-")


def slot_id(species: str, study_id: str) -> str:
    return f"{species_slug(species)}-{study_id}"


def best_per_species(candidates: Iterable[Candidate]) -> dict[str, Candidate]:
    """The best-ranked candidate for each species, keyed by species."""
    best: dict[str, Candidate] = {}
    for candidate in candidates:
        current = best.get(candidate.species)
        if current is None or rank_key(candidate) < rank_key(current):
            best[candidate.species] = candidate
    return best


def select_slots(candidates: Iterable[Candidate], limit: int = MAX_ANIMALS) -> list[Slot]:
    """Return at most `limit` slots, ranked by species diversity, then recency, then point count.

    Diversity comes first: every species' best slot ranks before any species' second slot.
    """
    best_per_study_species: dict[tuple[str, str], Candidate] = {}
    for candidate in candidates:
        key = (candidate.study_id, candidate.species)
        current = best_per_study_species.get(key)
        if current is None or rank_key(candidate) < rank_key(current):
            best_per_study_species[key] = candidate

    by_species: dict[str, list[Candidate]] = defaultdict(list)
    for candidate in best_per_study_species.values():
        by_species[candidate.species].append(candidate)

    ranked: list[tuple[int, tuple, Candidate]] = []
    for species_candidates in by_species.values():
        for round_index, candidate in enumerate(sorted(species_candidates, key=rank_key)):
            ranked.append((round_index, rank_key(candidate), candidate))
    ranked.sort(key=lambda item: (item[0], item[1]))

    return [
        Slot(slot_id(candidate.species, candidate.study_id), candidate)
        for _, _, candidate in ranked[:limit]
    ]


def rank_key(candidate: Candidate) -> tuple[float, int, int]:
    """Sort key: newest data, then more points, then numeric individual id as a stable tie-break."""
    return (
        -candidate.latest_timestamp.timestamp(),
        -candidate.point_count,
        int(candidate.individual_id),
    )
