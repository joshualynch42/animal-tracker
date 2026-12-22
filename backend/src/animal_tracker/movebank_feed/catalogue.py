"""Movebank study catalogue: which studies we can download and when they were last updated."""

import csv
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime

from animal_tracker.collectors.movebank import parse_movebank_timestamp
from animal_tracker.movebank_feed.client import MovebankClient


@dataclass(frozen=True)
class Study:
    id: str
    name: str
    taxon_ids: tuple[str, ...]
    number_of_individuals: int
    last_deployed: datetime


def list_accessible_studies(client: MovebankClient) -> Iterator[dict[str, str]]:
    with client.open_csv({"entity_type": "study"}) as lines:
        for row in csv.DictReader(lines):
            if row.get("i_have_download_access") == "true" and row.get("i_can_see_data") == "true":
                yield row


def recently_updated_studies(
    client: MovebankClient,
    *,
    now: datetime,
    since: datetime,
) -> list[Study]:
    """Accessible studies whose last deployed location falls in [since, now], newest first."""
    studies = []
    for row in list_accessible_studies(client):
        study = _study_from_row(row)
        if study is not None and since <= study.last_deployed <= now:
            studies.append(study)
    return sorted(studies, key=lambda study: study.last_deployed, reverse=True)


def find_studies(client: MovebankClient, study_ids: Iterable[str]) -> list[Study]:
    """Look up specific accessible studies, in the order requested."""
    wanted = list(study_ids)
    found = {}
    for row in list_accessible_studies(client):
        if row.get("id") in wanted:
            study = _study_from_row(row)
            if study is not None:
                found[study.id] = study
    missing = [study_id for study_id in wanted if study_id not in found]
    if missing:
        raise ValueError(f"studies not accessible or missing a deployment date: {missing}")
    return [found[study_id] for study_id in wanted]


def list_individuals(client: MovebankClient, study_id: str) -> dict[str, tuple[str, str]]:
    """Map numeric individual id to (local identifier, canonical taxon name)."""
    params = {"entity_type": "individual", "study_id": study_id}
    with client.open_csv(params) as lines:
        return {
            row["id"]: (row.get("local_identifier", ""), row.get("taxon_canonical_name", ""))
            for row in csv.DictReader(lines)
        }


def _study_from_row(row: dict[str, str]) -> Study | None:
    last_deployed = parse_movebank_timestamp(row.get("timestamp_last_deployed_location"))
    if last_deployed is None:
        return None
    return Study(
        id=row["id"],
        name=row.get("name", ""),
        taxon_ids=_split_taxon_ids(row.get("taxon_ids")),
        number_of_individuals=int(row.get("number_of_individuals") or 0),
        last_deployed=last_deployed,
    )


def _split_taxon_ids(value: str | None) -> tuple[str, ...]:
    return tuple(name.strip() for name in (value or "").split(",") if name.strip())
