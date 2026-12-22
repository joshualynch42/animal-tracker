from datetime import datetime, timezone

from animal_tracker.movebank_feed.config import MAX_ANIMALS
from animal_tracker.movebank_feed.selection import Candidate, select_slots, slot_id

NEW = datetime(2026, 12, 20, tzinfo=timezone.utc)
OLD = datetime(2026, 11, 1, tzinfo=timezone.utc)


def candidate(
    study_id: str = "1",
    species: str = "Ciconia ciconia",
    individual_id: str = "10",
    latest: datetime = NEW,
    points: int = 10,
) -> Candidate:
    return Candidate(study_id, species, individual_id, latest, points)


def test_ties_prefer_more_points_then_lower_individual_id() -> None:
    more_points = candidate(individual_id="20", points=12)
    fewer_points = candidate(individual_id="10", points=8)
    lower_id = candidate(individual_id="5", points=12)

    assert [s.candidate for s in select_slots([fewer_points, more_points])] == [more_points]
    assert [s.candidate for s in select_slots([more_points, lower_id])] == [lower_id]


def test_species_in_two_studies_gets_two_slots() -> None:
    slots = select_slots([candidate(study_id="1"), candidate(study_id="2", individual_id="11")])

    assert {slot.slot_id for slot in slots} == {
        "ciconia-ciconia-1",
        "ciconia-ciconia-2",
    }


def test_cap_represents_every_species_before_duplicates() -> None:
    singles = [
        candidate(study_id=f"s{index}", species=f"Species {index}", latest=OLD)
        for index in range(20)
    ]
    duplicates = [
        candidate(study_id=f"d{index}", species="Corvus corone", individual_id=str(index))
        for index in range(40)
    ]

    slots = select_slots(singles + duplicates, limit=MAX_ANIMALS)
    species = [slot.candidate.species for slot in slots]

    assert len(slots) == MAX_ANIMALS
    assert all(species.count(f"Species {index}") == 1 for index in range(20))
    assert species.count("Corvus corone") == MAX_ANIMALS - 20


def test_slot_ids_are_stable_across_calls() -> None:
    candidates = [candidate(), candidate(study_id="2", species="Anser anser")]

    first = [slot.slot_id for slot in select_slots(candidates)]
    second = [slot.slot_id for slot in select_slots(list(reversed(candidates)))]

    assert sorted(first) == sorted(second) == ["anser-anser-2", "ciconia-ciconia-1"]
    assert slot_id("Ciconia ciconia", "76367850") == "ciconia-ciconia-76367850"
