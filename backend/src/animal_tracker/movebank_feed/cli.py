"""Helpers shared by the feed scripts: time parsing, client setup and optional facts."""

import os
from datetime import datetime, timezone

from animal_tracker.collectors.base import CollectorAuthError
from animal_tracker.collectors.movebank import load_movebank_env
from animal_tracker.movebank_feed.client import MovebankClient
from animal_tracker.movebank_feed.config import GEMINI_API_KEY_ENV
from animal_tracker.movebank_feed.facts import FactExtractor


def parse_now(value: str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise SystemExit("--now must include a timezone, for example 2026-12-21T12:00:00Z")
    return parsed.astimezone(timezone.utc)


def build_client() -> MovebankClient:
    try:
        return MovebankClient()
    except CollectorAuthError as exc:
        raise SystemExit(str(exc)) from exc


def build_fact_extractor() -> FactExtractor | None:
    load_movebank_env()
    api_key = os.getenv(GEMINI_API_KEY_ENV)
    if not api_key:
        print(
            f"{GEMINI_API_KEY_ENV} is not set in backend/.env: diet, native range and fun "
            "facts will be left empty"
        )
        return None
    return FactExtractor(api_key)
