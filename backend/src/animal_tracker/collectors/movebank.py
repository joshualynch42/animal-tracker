import os
from datetime import datetime, timezone
from pathlib import Path

from animal_tracker.collectors.base import CollectorAuthError

MOVEBANK_API_URL = "https://www.movebank.org/movebank/service/direct-read"


def load_movebank_env(env_path: str | Path | None = None) -> None:
    path = Path(env_path) if env_path is not None else Path(__file__).resolve().parents[3] / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def resolve_movebank_credentials(
    username: str | None = None,
    password: str | None = None,
) -> tuple[str, str]:
    load_movebank_env()
    username = username or os.getenv("MOVEBANK_USERNAME") or os.getenv("MOVEBANK_USER")
    password = password or os.getenv("MOVEBANK_PASSWORD") or os.getenv("MOVEBANK_PWD")
    if not username or not password:
        raise CollectorAuthError(
            "Movebank credentials are required "
            "(MOVEBANK_USERNAME/MOVEBANK_PASSWORD or MOVEBANK_USER/MOVEBANK_PWD)"
        )
    return username, password


def parse_movebank_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    try:
        if text.endswith("Z"):
            text = f"{text[:-1]}+00:00"
        timestamp = datetime.fromisoformat(text)
    except ValueError:
        try:
            timestamp = datetime.strptime(text, "%Y-%m-%d %H:%M:%S.%f")
        except ValueError:
            try:
                timestamp = datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc)


def parse_float(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        return None
