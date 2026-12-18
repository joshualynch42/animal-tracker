import json
from pathlib import Path

from pydantic import ValidationError

from animal_tracker.models.settings import AnimalsSettings


class ConfigurationError(ValueError):
    pass


def load_animals_config(path: str | Path) -> AnimalsSettings:
    config_path = Path(path)
    try:
        raw_config = json.loads(config_path.read_text(encoding="utf-8"))
        return AnimalsSettings.model_validate(raw_config)
    except FileNotFoundError as exc:
        raise ConfigurationError(f"Animal config not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigurationError(f"Invalid JSON in animal config: {config_path}") from exc
    except ValidationError as exc:
        raise ConfigurationError(f"Invalid animal config: {exc}") from exc
