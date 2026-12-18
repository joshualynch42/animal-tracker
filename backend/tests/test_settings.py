import json

import pytest

from animal_tracker.services.settings import ConfigurationError, load_animals_config


def test_load_selected_animals_config() -> None:
    settings = load_animals_config("config/animals.json")

    assert len(settings.animals) == 7
    assert len({animal.id for animal in settings.animals}) == 7
    assert settings.thresholds.recent_days == 3
    assert settings.thresholds.stale_days == 30


def test_duplicate_ids_rejected(tmp_path) -> None:
    path = tmp_path / "animals.json"
    path.write_text(
        json.dumps(
            {
                "animals": [
                    {
                        "id": "duplicate",
                        "display_name": "One",
                        "species": "Test",
                        "source": "movebank",
                        "study_id": 1,
                        "individual_id": 2,
                    },
                    {
                        "id": "duplicate",
                        "display_name": "Two",
                        "species": "Test",
                        "source": "movebank",
                        "study_id": 1,
                        "individual_id": 3,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="must be unique"):
        load_animals_config(path)


@pytest.mark.parametrize(
    "thresholds",
    [
        {"recent_days": 0, "stale_days": 30},
        {"recent_days": 30, "stale_days": 30},
        {"recent_days": 31, "stale_days": 30},
    ],
)
def test_invalid_thresholds_rejected(tmp_path, thresholds) -> None:
    path = tmp_path / "animals.json"
    path.write_text(
        json.dumps(
            {
                "thresholds": thresholds,
                "animals": [],
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="Invalid animal config"):
        load_animals_config(path)


def test_missing_source_fields_rejected(tmp_path) -> None:
    path = tmp_path / "animals.json"
    path.write_text(
        json.dumps(
            {
                "animals": [
                    {
                        "id": "missing",
                        "display_name": "Missing",
                        "species": "Test",
                        "source": "movebank",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="study_id and individual_id"):
        load_animals_config(path)
