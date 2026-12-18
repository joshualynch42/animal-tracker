import csv
import hashlib
import io
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

from animal_tracker.collectors.base import (
    Collector,
    CollectorAuthError,
    CollectorHttpError,
    CollectorParseError,
)
from animal_tracker.models.settings import AnimalConfig
from animal_tracker.models.tracking import Position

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


class MovebankCollector(Collector):
    def __init__(
        self,
        client: httpx.Client | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self._client = client
        self._username = username
        self._password = password

    def fetch(self, animal_config: AnimalConfig, since: datetime | None = None) -> list[Position]:
        load_movebank_env()
        username = self._username or os.getenv("MOVEBANK_USERNAME") or os.getenv("MOVEBANK_USER")
        password = self._password or os.getenv("MOVEBANK_PASSWORD") or os.getenv("MOVEBANK_PWD")
        if not username or not password:
            raise CollectorAuthError(
                "Movebank credentials are required "
                "(MOVEBANK_USERNAME/MOVEBANK_PASSWORD or MOVEBANK_USER/MOVEBANK_PWD)"
            )

        if animal_config.study_id is None or animal_config.individual_id is None:
            raise CollectorParseError("Movebank animal config requires study_id and individual_id")

        params = {
            "entity_type": "event",
            "study_id": str(animal_config.study_id),
            "individual_id": str(animal_config.individual_id),
            "sensor_type": "gps",
            "attributes": "timestamp,location_long,location_lat,visible",
        }
        if since is not None:
            params["timestamp_start"] = since.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S%f")[
                :-3
            ]

        client = self._client or httpx.Client(
            auth=(username, password),
            follow_redirects=True,
            timeout=60,
        )
        try:
            response = client.get(MOVEBANK_API_URL, params=params)
        except httpx.HTTPError as exc:
            raise CollectorHttpError(f"Movebank request failed: {exc}") from exc

        if response.status_code == 401:
            raise CollectorAuthError("Movebank authentication failed")
        if not response.is_success:
            raise CollectorHttpError(f"Movebank returned HTTP {response.status_code}")

        content_type = response.headers.get("content-type", "").lower()
        if "text/html" in content_type or "<html" in response.text[:1024].lower():
            licence_md5 = hashlib.md5(response.content).hexdigest()
            params["license-md5"] = licence_md5
            try:
                response = client.get(MOVEBANK_API_URL, params=params)
            except httpx.HTTPError as exc:
                raise CollectorHttpError(
                    f"Movebank licence acceptance request failed: {exc}"
                ) from exc
            if not response.is_success:
                raise CollectorHttpError(
                    f"Movebank returned HTTP {response.status_code} after licence acceptance"
                )

        if not response.text.strip():
            return []
        return self._parse_csv(response.text, since)

    @staticmethod
    def _parse_csv(
        csv_text: str,
        since: datetime | None = None,
    ) -> list[Position]:
        positions: list[Position] = []
        try:
            reader = csv.DictReader(io.StringIO(csv_text))
            for row in reader:
                if not row:
                    continue
                if str(row.get("visible", "")).strip().lower() in {"false", "0"}:
                    continue
                timestamp = MovebankCollector._parse_timestamp(row.get("timestamp"))
                latitude = MovebankCollector._parse_float(row.get("location_lat"))
                longitude = MovebankCollector._parse_float(row.get("location_long"))
                if timestamp is None or latitude is None or longitude is None:
                    continue
                if since is not None and timestamp < since.astimezone(timezone.utc):
                    continue
                try:
                    positions.append(
                        Position(
                            timestamp=timestamp,
                            latitude=latitude,
                            longitude=longitude,
                        )
                    )
                except (TypeError, ValueError):
                    continue
        except (csv.Error, KeyError) as exc:
            raise CollectorParseError(f"Invalid Movebank CSV response: {exc}") from exc
        return sorted(positions, key=lambda position: position.timestamp)

    @staticmethod
    def _parse_timestamp(value: str | None) -> datetime | None:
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

    @staticmethod
    def _parse_float(value: str | None) -> float | None:
        if not value:
            return None
        try:
            return float(value)
        except ValueError:
            return None
