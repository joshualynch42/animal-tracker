import csv
import io
from datetime import datetime, timezone

import httpx

from animal_tracker.collectors.base import (
    Collector,
    CollectorHttpError,
    CollectorParseError,
)
from animal_tracker.collectors.movebank import MovebankCollector
from animal_tracker.models.settings import AnimalConfig
from animal_tracker.models.tracking import Position


class MovebankRepositoryCollector(Collector):
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch(self, animal_config: AnimalConfig, since: datetime | None = None) -> list[Position]:
        if not animal_config.csv_url or not animal_config.individual_local_identifier:
            raise CollectorParseError(
                "Repository animal config requires csv_url and individual_local_identifier"
            )

        client = self._client or httpx.Client(follow_redirects=True, timeout=60)
        try:
            response = client.get(animal_config.csv_url)
        except httpx.HTTPError as exc:
            raise CollectorHttpError(f"Movebank repository request failed: {exc}") from exc
        if not response.is_success:
            raise CollectorHttpError(f"Movebank repository returned HTTP {response.status_code}")
        if not response.text.strip():
            return []
        return self._parse_csv(
            response.text,
            animal_config.individual_local_identifier,
            since,
        )

    @staticmethod
    def _parse_csv(
        csv_text: str,
        individual_identifier: str,
        since: datetime | None,
    ) -> list[Position]:
        positions: list[Position] = []
        try:
            reader = csv.DictReader(io.StringIO(csv_text))
            for row in reader:
                individual = str(
                    row.get("individual-local-identifier")
                    or row.get("individual_local_identifier")
                    or ""
                ).strip()
                if individual != individual_identifier:
                    continue
                if str(row.get("visible", "")).strip().lower() in {"false", "0"}:
                    continue
                if str(row.get("algorithm-marked-outlier", "")).strip().lower() in {
                    "true",
                    "1",
                }:
                    continue
                if str(row.get("manually-marked-outlier", "")).strip().lower() in {
                    "true",
                    "1",
                }:
                    continue

                timestamp = MovebankCollector._parse_timestamp(row.get("timestamp"))
                latitude = MovebankCollector._parse_float(
                    row.get("location-lat") or row.get("location_lat")
                )
                longitude = MovebankCollector._parse_float(
                    row.get("location-long") or row.get("location_long")
                )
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
            raise CollectorParseError(f"Invalid Movebank repository CSV response: {exc}") from exc
        return sorted(positions, key=lambda position: position.timestamp)
