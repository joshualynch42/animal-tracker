import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from animal_tracker.models.tracking import Animal
from animal_tracker.movebank_feed.client import MovebankClient
from animal_tracker.movebank_feed.profiles import ProfileSource
from animal_tracker.movebank_feed.store import FeedStore
from animal_tracker.movebank_feed.update import run_update

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
STUDY_CSV_HEADER = (
    "id,name,taxon_ids,number_of_individuals,timestamp_last_deployed_location,"
    "i_have_download_access,i_can_see_data\n"
)
EVENT_CSV_HEADER = (
    "timestamp,individual_id,individual_local_identifier,location_long,location_lat\n"
)
INDIVIDUAL_CSV_HEADER = "id,local_identifier,taxon_canonical_name\n"
STORK = "Ciconia ciconia"


class FakeMovebank:
    """Serves study, individual and event CSVs, honouring `timestamp_start` like Movebank does."""

    def __init__(
        self,
        *,
        studies: dict[str, datetime],
        individuals: dict[str, list[tuple[str, str]]],
        events: dict[str, list[tuple[datetime, str]]],
        failing: frozenset[str] = frozenset(),
    ) -> None:
        self._studies = studies
        self._individuals = individuals
        self._events = events
        self._failing = failing
        self.event_starts: list[datetime] = []
        self.client = MovebankClient(
            username="user",
            password="secret",
            http=httpx.Client(transport=httpx.MockTransport(self._handle)),
            sleep=lambda _: None,
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        entity = params["entity_type"]
        if entity == "study":
            body = _studies_csv(self._studies)
        elif entity == "individual":
            body = _individuals_csv(self._individuals[params["study_id"]])
        else:
            study_id = params["study_id"]
            if study_id in self._failing:
                return httpx.Response(500)
            start = datetime.strptime(params["timestamp_start"][:14], "%Y%m%d%H%M%S")
            start = start.replace(tzinfo=timezone.utc)
            self.event_starts.append(start)
            body = _events_csv(
                [(when, ind) for when, ind in self._events[study_id] if when >= start]
            )
        return httpx.Response(200, content=body.encode("utf-8"))


def _studies_csv(studies: dict[str, datetime]) -> str:
    return STUDY_CSV_HEADER + "".join(
        f"{study_id},Study {study_id},{STORK},1,{last:%Y-%m-%d %H:%M:%S}.000,true,true\n"
        for study_id, last in studies.items()
    )


def _individuals_csv(individuals: list[tuple[str, str]]) -> str:
    return INDIVIDUAL_CSV_HEADER + "".join(
        f"{individual_id},Local {individual_id},{species}\n"
        for individual_id, species in individuals
    )


def _events_csv(rows: list[tuple[datetime, str]]) -> str:
    return EVENT_CSV_HEADER + "".join(
        f"{when:%Y-%m-%d %H:%M:%S}.000,{individual_id},Local {individual_id},13.0,52.0\n"
        for when, individual_id in rows
    )


def hourly_fixes(individual_id: str, newest: datetime, count: int) -> list[tuple[datetime, str]]:
    return [(newest - timedelta(hours=hours), individual_id) for hours in range(count)]


def no_profiles() -> ProfileSource:
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    return ProfileSource(httpx.Client(transport=transport), sleep=lambda _: None)


def update(tmp_path: Path, fake: FakeMovebank, *, now: datetime = NOW, dry_run: bool = False):
    return run_update(
        fake.client,
        FeedStore(tmp_path / "data", tmp_path / "state"),
        now=now,
        dry_run=dry_run,
        profile_source=None if dry_run else no_profiles(),
    )


def published_ids(tmp_path: Path) -> list[str]:
    animals = json.loads((tmp_path / "data" / "animals.json").read_text(encoding="utf-8"))
    return sorted(Animal.model_validate(record).id for record in animals)


def positions_of(tmp_path: Path, slot_id: str) -> list[dict]:
    return json.loads((tmp_path / "data" / "positions" / f"{slot_id}.json").read_text())


def test_new_study_adds_slot_and_fetches_its_full_window(tmp_path) -> None:
    fake = FakeMovebank(
        studies={"1": NOW - timedelta(hours=1)},
        individuals={"1": [("101", STORK)]},
        events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
    )

    summary = update(tmp_path, fake)

    assert summary.added == ["ciconia-ciconia-1"]
    assert published_ids(tmp_path) == ["ciconia-ciconia-1"]
    assert fake.event_starts == [NOW - timedelta(days=60)]


def test_same_individual_appends_only_fixes_newer_than_its_last_fix(tmp_path) -> None:
    update(
        tmp_path,
        FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK)]},
            events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
        ),
    )
    later = NOW + timedelta(hours=1)
    fake = FakeMovebank(
        studies={"1": later - timedelta(minutes=30)},
        individuals={"1": [("101", STORK)]},
        events={
            "1": [
                *hourly_fixes("101", NOW - timedelta(hours=1), 8),
                (NOW + timedelta(minutes=30), "101"),
            ]
        },
    )

    summary = update(tmp_path, fake, now=later)

    assert fake.event_starts == [NOW - timedelta(hours=1)]
    assert summary.replaced == []
    assert len(positions_of(tmp_path, "ciconia-ciconia-1")) == 9


def test_different_individual_with_newer_fixes_replaces_slot_history(tmp_path) -> None:
    update(
        tmp_path,
        FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK), ("102", STORK)]},
            events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
        ),
    )
    later = NOW + timedelta(hours=1)
    fake = FakeMovebank(
        studies={"1": later - timedelta(minutes=30)},
        individuals={"1": [("101", STORK), ("102", STORK)]},
        events={
            "1": [
                *hourly_fixes("101", NOW - timedelta(hours=1), 8),
                *[(NOW - timedelta(minutes=10 * i), "102") for i in range(8)],
            ]
        },
    )

    summary = update(tmp_path, fake, now=later)

    assert summary.replaced == ["ciconia-ciconia-1"]
    positions = positions_of(tmp_path, "ciconia-ciconia-1")
    assert len(positions) == 8
    assert positions[-1]["timestamp"].startswith("2026-12-21T12:00")
    slots = json.loads((tmp_path / "state" / "slots.json").read_text(encoding="utf-8"))
    assert slots[0]["individual_id"] == "102"


def test_new_species_in_known_study_adds_slot(tmp_path) -> None:
    update(
        tmp_path,
        FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK)]},
            events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
        ),
    )
    later = NOW + timedelta(hours=1)
    kite = "Milvus milvus"
    fake = FakeMovebank(
        studies={"1": later - timedelta(minutes=30)},
        individuals={"1": [("101", STORK), ("201", kite)]},
        events={
            "1": [
                *hourly_fixes("101", NOW - timedelta(hours=1), 8),
                *hourly_fixes("201", later - timedelta(minutes=30), 8),
            ]
        },
    )

    summary = update(tmp_path, fake, now=later)

    assert summary.added == ["milvus-milvus-1"]
    assert published_ids(tmp_path) == ["ciconia-ciconia-1", "milvus-milvus-1"]


def test_trim_keeps_recent_fixes_and_drops_slot_left_under_six_points(tmp_path) -> None:
    update(
        tmp_path,
        FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK)]},
            events={
                "1": [
                    *hourly_fixes("101", NOW - timedelta(hours=1), 8),
                    *hourly_fixes("101", NOW - timedelta(days=50), 8),
                ]
            },
        ),
    )
    assert len(positions_of(tmp_path, "ciconia-ciconia-1")) == 16

    trimmed = update(
        tmp_path,
        FakeMovebank(studies={}, individuals={}, events={}),
        now=NOW + timedelta(days=15),
    )

    assert trimmed.dropped == []
    assert len(positions_of(tmp_path, "ciconia-ciconia-1")) == 8

    dropped = update(
        tmp_path,
        FakeMovebank(studies={}, individuals={}, events={}),
        now=NOW + timedelta(days=60) - timedelta(hours=2),
    )

    assert dropped.dropped == ["ciconia-ciconia-1"]
    assert published_ids(tmp_path) == []


def test_feed_is_capped_at_fifty_slots_by_recency(tmp_path) -> None:
    species = [(str(100 + i), f"Species {i:02d}") for i in range(51)]
    events = [
        row
        for i in range(51)
        for row in hourly_fixes(str(100 + i), NOW - timedelta(hours=i + 1), 8)
    ]
    fake = FakeMovebank(
        studies={"1": NOW - timedelta(hours=1)},
        individuals={"1": species},
        events={"1": events},
    )

    summary = update(tmp_path, fake)

    ids = published_ids(tmp_path)
    assert len(ids) == 50
    assert "species-50-1" not in ids
    assert summary.dropped == ["species-50-1"]


def test_failing_study_keeps_its_prior_data_and_run_continues(tmp_path) -> None:
    both = {"1": NOW - timedelta(hours=1), "2": NOW - timedelta(hours=1)}
    individuals = {"1": [("101", STORK)], "2": [("201", STORK)]}
    update(
        tmp_path,
        FakeMovebank(
            studies=both,
            individuals=individuals,
            events={
                "1": hourly_fixes("101", NOW - timedelta(hours=1), 8),
                "2": hourly_fixes("201", NOW - timedelta(hours=1), 8),
            },
        ),
    )
    before = positions_of(tmp_path, "ciconia-ciconia-2")
    later = NOW + timedelta(hours=1)

    summary = update(
        tmp_path,
        FakeMovebank(
            studies={"1": later - timedelta(minutes=30), "2": later - timedelta(minutes=30)},
            individuals=individuals,
            events={
                "1": [
                    *hourly_fixes("101", NOW - timedelta(hours=1), 8),
                    (later - timedelta(minutes=30), "101"),
                ],
                "2": hourly_fixes("201", NOW - timedelta(hours=1), 8),
            },
            failing=frozenset({"2"}),
        ),
        now=later,
    )

    assert list(summary.failures) == ["2"]
    assert not summary.all_failed
    assert positions_of(tmp_path, "ciconia-ciconia-2") == before
    assert len(positions_of(tmp_path, "ciconia-ciconia-1")) == 9


def test_all_studies_failing_publishes_nothing(tmp_path) -> None:
    update(
        tmp_path,
        FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK)]},
            events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
        ),
    )
    animals_before = (tmp_path / "data" / "animals.json").read_text(encoding="utf-8")
    later = NOW + timedelta(hours=1)

    summary = update(
        tmp_path,
        FakeMovebank(
            studies={"1": later - timedelta(minutes=30)},
            individuals={"1": [("101", STORK)]},
            events={},
            failing=frozenset({"1"}),
        ),
        now=later,
    )

    assert summary.all_failed
    assert (tmp_path / "data" / "animals.json").read_text(encoding="utf-8") == animals_before


def test_rerunning_with_the_same_input_changes_nothing(tmp_path) -> None:
    def fake() -> FakeMovebank:
        return FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK)]},
            events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
        )

    update(tmp_path, fake())
    first = (tmp_path / "data" / "animals.json").read_text(encoding="utf-8")
    first_positions = (tmp_path / "data" / "positions" / "ciconia-ciconia-1.json").read_text()

    summary = update(tmp_path, fake())

    assert (tmp_path / "data" / "animals.json").read_text(encoding="utf-8") == first
    assert (
        tmp_path / "data" / "positions" / "ciconia-ciconia-1.json"
    ).read_text() == first_positions
    assert summary.added == [] and summary.replaced == [] and summary.dropped == []


def test_dry_run_plans_without_writing(tmp_path) -> None:
    summary = update(
        tmp_path,
        FakeMovebank(
            studies={"1": NOW - timedelta(hours=1)},
            individuals={"1": [("101", STORK)]},
            events={"1": hourly_fixes("101", NOW - timedelta(hours=1), 8)},
        ),
        dry_run=True,
    )

    assert summary.added == ["ciconia-ciconia-1"]
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "state").exists()
