import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from animal_tracker.models.tracking import Animal
from animal_tracker.movebank_feed.bootstrap import run_bootstrap, select_studies
from animal_tracker.movebank_feed.catalogue import Study
from animal_tracker.movebank_feed.client import MovebankClient
from animal_tracker.movebank_feed.profiles import ProfileSource
from animal_tracker.movebank_feed.store import FeedStore

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
STUDY_1 = Study("1", "Study one", (), 4, NOW - timedelta(days=1))
STUDY_2 = Study("2", "Study two", (), 2, NOW - timedelta(days=2))

STUDIES_CSV = (
    "id,name,taxon_ids,number_of_individuals,timestamp_last_deployed_location,"
    "i_have_download_access,i_can_see_data\n"
    "1,Study one,Ciconia ciconia,4,2026-12-20 18:00:00.000,true,true\n"
    "2,Study two,Ciconia ciconia,2,2026-12-20 10:00:00.000,true,true\n"
    "3,Future,Anser anser,5,2027-08-23 13:24:16.000,true,true\n"
    "4,Old,Milvus milvus,7,2026-06-01 10:00:00.000,true,true\n"
)
INDIVIDUALS_BY_STUDY = {
    "1": (
        "id,local_identifier,taxon_canonical_name\n"
        "101,Stork A,Ciconia ciconia\n"
        "102,Stork B,Ciconia ciconia\n"
        "103,Unknown,\n"
        "104,Silent,Ciconia ciconia\n"
    ),
    "2": "id,local_identifier,taxon_canonical_name\n201,Stork C,Ciconia ciconia\n",
}
EVENT_HEADER = "timestamp,individual_id,individual_local_identifier,location_long,location_lat\n"


def fmt(timestamp: datetime) -> str:
    return timestamp.strftime("%Y-%m-%d %H:%M:%S.000")


def event_lines(individual_id: str, count: int, latest_hours_ago: float) -> str:
    return "".join(
        f"{fmt(NOW - timedelta(hours=latest_hours_ago + index))},{individual_id},"
        f"Stork {individual_id},13.0,52.0\n"
        for index in range(count)
    )


def events_by_study(study_one_events: str | None = None) -> dict[str, str]:
    study_one = event_lines("101", 8, 1) + event_lines("102", 6, 5) + event_lines("103", 8, 1)
    study_two = event_lines("201", 7, 2) + event_lines("202", 3, 2)
    return {
        "1": EVENT_HEADER + (study_one_events or study_one),
        "2": EVENT_HEADER + study_two,
    }


def movebank_client(
    *,
    individuals: dict[str, str] = INDIVIDUALS_BY_STUDY,
    events: dict[str, str] | None = None,
    studies: str = STUDIES_CSV,
) -> MovebankClient:
    event_bodies = events if events is not None else events_by_study()

    def handler(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        entity = params["entity_type"]
        if entity == "study":
            body = studies
        elif entity == "individual":
            body = individuals[params["study_id"]]
        else:
            body = event_bodies[params["study_id"]]
        return httpx.Response(200, content=body.encode("utf-8"))

    return MovebankClient(
        username="user",
        password="secret",
        http=httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda _: None,
    )


def no_profiles() -> ProfileSource:
    transport = httpx.MockTransport(lambda request: httpx.Response(404))
    return ProfileSource(httpx.Client(transport=transport), sleep=lambda _: None)


def publish(tmp_path: Path, client: MovebankClient, studies=(STUDY_1, STUDY_2)) -> dict:
    data_dir, state_dir = tmp_path / "data", tmp_path / "state"
    return run_bootstrap(
        client,
        now=NOW,
        studies=list(studies),
        resume=False,
        cache_dir=tmp_path / "cache",
        store=FeedStore(data_dir, state_dir),
        profile_source=no_profiles(),
    )


def read_animals(tmp_path: Path) -> list[dict]:
    return json.loads((tmp_path / "data" / "animals.json").read_text(encoding="utf-8"))


def test_select_studies_takes_recent_accessible_studies_up_to_the_cap() -> None:
    client = movebank_client()

    capped = select_studies(client, now=NOW, max_studies=1, study_ids=[])
    everything = select_studies(client, now=NOW, max_studies=5, study_ids=[])

    assert [study.id for study in capped] == ["1"]
    assert [study.id for study in everything] == ["1", "2"]


def test_bootstrap_publishes_latest_individual_per_species_and_reports_drops(tmp_path) -> None:
    summary = publish(tmp_path, movebank_client())

    assert summary.drop_reasons() == {
        "no_species": 1,
        "no_fixes_in_window": 1,
        "too_few_points": 1,
    }
    assert summary.candidate_count == 3
    assert {slot.slot_id for slot in summary.selected} == {
        "ciconia-ciconia-1",
        "ciconia-ciconia-2",
    }
    animals = [Animal.model_validate(record) for record in read_animals(tmp_path)]
    assert sorted(animal.name for animal in animals) == ["Stork A", "Stork C"]


def test_rerunning_is_idempotent(tmp_path) -> None:
    publish(tmp_path, movebank_client())
    first = (tmp_path / "data" / "animals.json").read_text(encoding="utf-8")
    first_positions = (tmp_path / "data" / "positions" / "ciconia-ciconia-1.json").read_text()

    publish(tmp_path, movebank_client())

    assert (tmp_path / "data" / "animals.json").read_text(encoding="utf-8") == first
    assert (
        tmp_path / "data" / "positions" / "ciconia-ciconia-1.json"
    ).read_text() == first_positions


def test_dry_run_writes_no_files(tmp_path) -> None:
    summary = run_bootstrap(
        movebank_client(),
        now=NOW,
        studies=[STUDY_1, STUDY_2],
        resume=False,
        cache_dir=None,
        store=None,
        profile_source=None,
    )

    assert summary.candidate_count == 3
    assert list(tmp_path.iterdir()) == []


def test_resume_reuses_cached_study_results_without_network(tmp_path) -> None:
    publish(tmp_path, movebank_client())
    offline = movebank_client(individuals={}, events={})

    summary = run_bootstrap(
        offline,
        now=NOW,
        studies=[STUDY_1, STUDY_2],
        resume=True,
        cache_dir=tmp_path / "cache",
        store=None,
        profile_source=None,
    )

    assert summary.candidate_count == 3
    assert offline.request_count == 0


def test_slot_with_no_longer_selected_individual_is_dropped(tmp_path) -> None:
    publish(tmp_path, movebank_client())
    assert (tmp_path / "data" / "positions" / "ciconia-ciconia-1.json").exists()

    changed = events_by_study(study_one_events=event_lines("103", 8, 1))
    run_bootstrap(
        movebank_client(events=changed),
        now=NOW,
        studies=[STUDY_1, STUDY_2],
        resume=False,
        cache_dir=tmp_path / "cache",
        store=FeedStore(tmp_path / "data", tmp_path / "state"),
        profile_source=no_profiles(),
    )

    assert not (tmp_path / "data" / "positions" / "ciconia-ciconia-1.json").exists()
    assert [record["id"] for record in read_animals(tmp_path)] == ["ciconia-ciconia-2"]
