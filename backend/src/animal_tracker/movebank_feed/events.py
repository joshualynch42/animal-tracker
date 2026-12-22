"""Movebank event rows for one study, filtered to the requested window while streaming."""

import csv
from collections.abc import Iterator
from datetime import datetime

from animal_tracker.collectors.movebank import parse_movebank_timestamp
from animal_tracker.movebank_feed.client import MovebankClient, format_movebank_timestamp

EVENT_ATTRIBUTES = "timestamp,individual_id,individual_local_identifier,location_long,location_lat"


def stream_event_rows(
    client: MovebankClient,
    study_id: str,
    *,
    window_start: datetime,
    updated_since: datetime | None = None,
) -> Iterator[dict[str, str]]:
    """Yield rows with an individual and a timestamp inside the window, one at a time.

    The request always carries `timestamp_start` so Movebank never sends older rows. Rows are
    not collected, so memory stays bounded by one line regardless of study size.
    """
    params = {
        "entity_type": "event",
        "study_id": study_id,
        "timestamp_start": format_movebank_timestamp(window_start),
        "attributes": EVENT_ATTRIBUTES,
    }
    if updated_since is not None:
        params["update_ts_start"] = format_movebank_timestamp(updated_since)

    with client.open_csv(params) as lines:
        for row in csv.DictReader(lines):
            if not row.get("individual_id"):
                continue
            timestamp = parse_movebank_timestamp(row.get("timestamp"))
            if timestamp is None or timestamp < window_start:
                continue
            yield row
