import json
from datetime import datetime, timezone

from animal_tracker.collectors.base import CollectorError
from animal_tracker.collectors.registry import CollectorRegistry
from animal_tracker.main import run_pipeline
from animal_tracker.models.settings import AnimalConfig
from animal_tracker.models.tracking import Position


class StaticCollector:
    def __init__(self, positions: list[Position] | None = None, error: Exception | None = None):
        self.positions = positions or []
        self.error = error

    def fetch(self, animal_config: AnimalConfig, since=None) -> list[Position]:
        if self.error:
            raise self.error
        return self.positions


class StaticCollectorType:
    def __init__(self, positions: list[Position] | None = None, error: Exception | None = None):
        self.positions = positions
        self.error = error

    def fetch(self, animal_config: AnimalConfig, since=None) -> list[Position]:
        if self.error:
            raise self.error
        return self.positions or []


def write_config(path, animals: list[dict]) -> None:
    path.write_text(
        json.dumps(
            {
                "thresholds": {"recent_days": 3, "stale_days": 30},
                "animals": animals,
            }
        ),
        encoding="utf-8",
    )


def animal_record(
    animal_id: str = "test-animal",
    *,
    source: str = "movebank",
) -> dict:
    return {
        "id": animal_id,
        "display_name": "Test Animal",
        "species": "Test species",
        "source": source,
        "study_id": 1,
        "individual_id": 2,
        "force_historical": True,
    }


def position(hour: int) -> Position:
    return Position(
        timestamp=datetime(2026, 1, 1, hour, tzinfo=timezone.utc),
        latitude=51.0,
        longitude=-1.0,
    )


def test_normal_run_writes_history_and_animals(tmp_path) -> None:
    config_path = tmp_path / "animals.json"
    data_dir = tmp_path / "data"
    write_config(config_path, [animal_record()])

    class NormalCollector(StaticCollectorType):
        def __init__(self) -> None:
            super().__init__(positions=[position(10)])

    registry = CollectorRegistry()
    registry.register("movebank", NormalCollector)

    exit_code = run_pipeline(
        config_path=config_path,
        data_dir=data_dir,
        now=datetime(2026, 1, 31, tzinfo=timezone.utc),
        registry=registry,
    )

    assert exit_code == 0
    assert (data_dir / "positions" / "test-animal.json").exists()
    animals = json.loads((data_dir / "animals.json").read_text(encoding="utf-8"))
    assert animals[0]["status"] == "historical"
    assert animals[0]["position_file"] == "positions/test-animal.json"


def test_animal_facts_are_written_to_output(tmp_path) -> None:
    config_path = tmp_path / "animals.json"
    data_dir = tmp_path / "data"
    facts = {"diet": "Krill", "native_range": "All oceans", "fun_fact": "Sings songs."}
    write_config(config_path, [{**animal_record(), **facts}])

    class NormalCollector(StaticCollectorType):
        def __init__(self) -> None:
            super().__init__(positions=[position(10)])

    registry = CollectorRegistry()
    registry.register("movebank", NormalCollector)

    exit_code = run_pipeline(
        config_path=config_path,
        data_dir=data_dir,
        now=datetime(2026, 1, 31, tzinfo=timezone.utc),
        registry=registry,
    )

    assert exit_code == 0
    animals = json.loads((data_dir / "animals.json").read_text(encoding="utf-8"))
    assert {key: animals[0][key] for key in facts} == facts


def test_one_fetch_failure_preserves_prior_history(tmp_path) -> None:
    config_path = tmp_path / "animals.json"
    data_dir = tmp_path / "data"
    failing_record = animal_record("failing-animal")
    successful_record = {
        "id": "successful-animal",
        "display_name": "Successful Animal",
        "species": "Test species",
        "source": "movebank_repository",
        "csv_url": "https://example.test/tracking.csv",
        "individual_local_identifier": "successful-001",
        "force_historical": True,
    }
    write_config(config_path, [failing_record, successful_record])
    position_dir = data_dir / "positions"
    position_dir.mkdir(parents=True)
    prior = [position(10)]
    from animal_tracker.services.history import write_positions_atomic

    write_positions_atomic(position_dir / "failing-animal.json", prior)

    class FailingCollector(StaticCollectorType):
        def fetch(self, animal_config: AnimalConfig, since=None) -> list[Position]:
            raise CollectorError("provider unavailable")

    class RepositoryCollector(StaticCollectorType):
        def __init__(self) -> None:
            super().__init__(positions=[position(11)])

    registry = CollectorRegistry()
    registry.register("movebank", FailingCollector)
    registry.register("movebank_repository", RepositoryCollector)

    exit_code = run_pipeline(
        config_path=config_path,
        data_dir=data_dir,
        now=datetime(2026, 1, 31, tzinfo=timezone.utc),
        registry=registry,
    )

    assert exit_code == 0
    assert len(json.loads((position_dir / "failing-animal.json").read_text(encoding="utf-8"))) == 1


def test_all_fetch_failures_return_nonzero(tmp_path) -> None:
    config_path = tmp_path / "animals.json"
    data_dir = tmp_path / "data"
    write_config(config_path, [animal_record()])

    class FailingCollector(StaticCollectorType):
        def fetch(self, animal_config: AnimalConfig, since=None) -> list[Position]:
            raise CollectorError("provider unavailable")

    registry = CollectorRegistry()
    registry.register("movebank", FailingCollector)

    exit_code = run_pipeline(
        config_path=config_path,
        data_dir=data_dir,
        now=datetime(2026, 1, 31, tzinfo=timezone.utc),
        registry=registry,
    )

    assert exit_code == 1


def test_all_fetch_failures_with_prior_history_still_return_nonzero(tmp_path) -> None:
    config_path = tmp_path / "animals.json"
    data_dir = tmp_path / "data"
    write_config(config_path, [animal_record()])
    position_dir = data_dir / "positions"
    position_dir.mkdir(parents=True)
    from animal_tracker.services.history import write_positions_atomic

    write_positions_atomic(position_dir / "test-animal.json", [position(10)])

    class FailingCollector(StaticCollectorType):
        def fetch(self, animal_config: AnimalConfig, since=None) -> list[Position]:
            raise CollectorError("provider unavailable")

    registry = CollectorRegistry()
    registry.register("movebank", FailingCollector)

    exit_code = run_pipeline(
        config_path=config_path,
        data_dir=data_dir,
        now=datetime(2026, 1, 31, tzinfo=timezone.utc),
        registry=registry,
    )

    assert exit_code == 1


def test_pipeline_output_is_idempotent_except_fetched_at(tmp_path) -> None:
    config_path = tmp_path / "animals.json"
    data_dir = tmp_path / "data"
    write_config(config_path, [animal_record()])

    class CollectorFactory(StaticCollectorType):
        def __init__(self) -> None:
            super().__init__(positions=[position(10)])

    registry = CollectorRegistry()
    registry.register("movebank", CollectorFactory)

    first_now = datetime(2026, 1, 31, 10, tzinfo=timezone.utc)
    second_now = datetime(2026, 1, 31, 11, tzinfo=timezone.utc)
    assert (
        run_pipeline(
            config_path=config_path,
            data_dir=data_dir,
            now=first_now,
            registry=registry,
        )
        == 0
    )
    first_animals = json.loads((data_dir / "animals.json").read_text(encoding="utf-8"))
    first_positions = (data_dir / "positions" / "test-animal.json").read_text(encoding="utf-8")

    assert (
        run_pipeline(
            config_path=config_path,
            data_dir=data_dir,
            now=second_now,
            registry=registry,
        )
        == 0
    )
    second_animals = json.loads((data_dir / "animals.json").read_text(encoding="utf-8"))
    second_positions = (data_dir / "positions" / "test-animal.json").read_text(encoding="utf-8")

    first_animals[0]["fetched_at"] = "2026-01-31T10:00:00Z"
    second_animals[0]["fetched_at"] = "2026-01-31T10:00:00Z"
    assert first_animals == second_animals
    assert first_positions == second_positions
