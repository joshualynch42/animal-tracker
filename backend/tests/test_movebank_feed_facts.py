import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from animal_tracker.models.tracking import Position
from animal_tracker.movebank_feed.config import BASE_BACKOFF_SECONDS, FACT_RETRY_DAYS
from animal_tracker.movebank_feed.facts import FactExtractor, verified_facts
from animal_tracker.movebank_feed.profiles import ProfileSource, build_profile, ensure_profiles
from animal_tracker.movebank_feed.selection import Candidate, Slot, slot_id
from animal_tracker.movebank_feed.store import FeedStore, SpeciesProfile

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
SPECIES = "Ciconia ciconia"

EXTRACT = (
    "The white stork is a large bird. It feeds mainly on frogs, fish and insects in wet meadows. "
    "It is native to Europe, North Africa and parts of Asia. Storks are very long-lived birds."
)


def gemini_response(facts: dict) -> httpx.Response:
    text = json.dumps(facts)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def test_only_facts_with_a_verbatim_quote_are_accepted() -> None:
    raw = {
        "diet": {
            "text": "Eats frogs and fish.",
            "quote": "It feeds mainly on  FROGS, fish and insects in wet meadows.",
        },
        "native_range": {
            "text": "Native to Antarctica.",
            "quote": "It is native to Antarctica and the Arctic islands.",
        },
        "fun_fact": {"text": "Lives long.", "quote": "Storks are very long-lived birds."},
    }

    accepted = verified_facts(raw, EXTRACT)

    assert set(accepted) == {"diet", "fun_fact"}
    assert accepted["diet"].source.startswith("It feeds mainly")


def test_model_judgement_is_accepted_only_at_high_confidence() -> None:
    raw = {
        "diet": {"text": "Eats frogs.", "quote": None, "confidence": 0.95},
        "native_range": {
            "text": "Native to Europe.",
            "quote": "Not a sentence from the extract at all.",
            "confidence": 0.92,
        },
        "fun_fact": {"text": "Lives long.", "quote": None, "confidence": 0.85},
    }

    accepted = verified_facts(raw, EXTRACT)

    assert set(accepted) == {"diet", "native_range"}
    assert accepted["diet"].source == "model judgement, confidence 0.95"


def test_short_or_missing_quotes_are_rejected() -> None:
    raw = {
        "diet": {"text": "Eats frogs.", "quote": "frogs"},
        "native_range": None,
        "fun_fact": "not an object",
    }

    assert verified_facts(raw, EXTRACT) == {}


def test_rate_limited_request_is_retried_with_backoff() -> None:
    facts = {
        "native_range": {
            "text": "Native to Europe.",
            "quote": "It is native to Europe, North Africa and parts of Asia.",
        }
    }
    responses = iter([httpx.Response(429), gemini_response(facts)])
    sleeps: list[float] = []
    extractor = FactExtractor(
        "key",
        http=httpx.Client(transport=httpx.MockTransport(lambda request: next(responses))),
        sleep=sleeps.append,
    )

    result = extractor.extract("Ciconia ciconia", EXTRACT)

    assert result["native_range"].text == "Native to Europe."
    assert BASE_BACKOFF_SECONDS in sleeps


def test_unparseable_model_output_yields_no_facts() -> None:
    bad = httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "sorry"}]}}]})
    extractor = FactExtractor(
        "key",
        http=httpx.Client(transport=httpx.MockTransport(lambda request: bad)),
        sleep=lambda _: None,
    )

    assert extractor.extract("Ciconia ciconia", EXTRACT) == {}


def test_profile_prefers_wikidata_diet_and_records_quotes_for_llm_facts(tmp_path: Path) -> None:
    def web(request: httpx.Request) -> httpx.Response:
        host, path, params = request.url.host, request.url.path, request.url.params
        if host == "api.gbif.org" and path == "/v1/species/match":
            return httpx.Response(200, json={"matchType": "EXACT", "usageKey": 1})
        if host == "api.gbif.org":
            return httpx.Response(
                200, json={"results": [{"vernacularName": "White stork", "language": "eng"}]}
            )
        if host == "en.wikipedia.org":
            return httpx.Response(200, json={"wikibase_item": "Q1", "extract": EXTRACT})
        if host == "www.wikidata.org" and params["props"] == "claims":
            claims = {"P1034": [{"mainsnak": {"datavalue": {"value": {"id": "Q2"}}}}]}
            return httpx.Response(200, json={"entities": {"Q1": {"claims": claims}}})
        if host == "www.wikidata.org":
            return httpx.Response(
                200, json={"entities": {"Q2": {"labels": {"en": {"value": "frog"}}}}}
            )
        return httpx.Response(404)

    facts = {
        "diet": {"text": "Eats insects.", "quote": "It feeds mainly on frogs, fish and insects"},
        "native_range": {
            "text": "Native to Europe.",
            "quote": "It is native to Europe, North Africa and parts of Asia.",
        },
        "fun_fact": {"text": "Lives long.", "quote": "Storks are very long-lived birds."},
    }
    extractor = FactExtractor(
        "key",
        http=httpx.Client(transport=httpx.MockTransport(lambda r: gemini_response(facts))),
        sleep=lambda _: None,
    )
    source = ProfileSource(httpx.Client(transport=httpx.MockTransport(web)), sleep=lambda _: None)

    profile = build_profile("Ciconia ciconia", source, tmp_path, extractor)

    assert profile.diet == "frog"
    assert profile.native_range == "Native to Europe."
    assert profile.fun_fact == "Lives long."
    assert profile.fact_sources["diet"] == "wikidata"
    assert profile.fact_sources["native_range"].startswith("It is native to Europe")
    assert profile.image_url is None
    assert profile.needs_review is True


def test_refill_fills_only_empty_fields_and_rechecks_on_the_retry_interval(tmp_path: Path) -> None:
    def web(request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        if host == "api.gbif.org" and path == "/v1/species/match":
            return httpx.Response(200, json={"matchType": "EXACT", "usageKey": 1})
        if host == "api.gbif.org":
            return httpx.Response(
                200, json={"results": [{"vernacularName": "White stork", "language": "eng"}]}
            )
        if host == "en.wikipedia.org":
            return httpx.Response(200, json={"extract": EXTRACT})
        return httpx.Response(404)

    facts = {
        "diet": {"text": "Eats frogs.", "quote": None, "confidence": 0.5},
        "native_range": {"text": "LLM range.", "quote": None, "confidence": 0.99},
        "fun_fact": {
            "text": "Storks live long.",
            "quote": "Storks are very long-lived birds.",
            "confidence": 0.5,
        },
    }
    extractor = FactExtractor(
        "key",
        http=httpx.Client(transport=httpx.MockTransport(lambda r: gemini_response(facts))),
        sleep=lambda _: None,
    )
    source = ProfileSource(httpx.Client(transport=httpx.MockTransport(web)), sleep=lambda _: None)
    store = FeedStore(tmp_path / "data", tmp_path / "state")
    candidate = Candidate("1", SPECIES, "10", NOW, 6)
    position = Position(timestamp=NOW, latitude=52.0, longitude=13.0)
    store.add_slot(Slot(slot_id(SPECIES, "1"), candidate), "Stork", [position], NOW)
    store.set_profile(SPECIES, SpeciesProfile(native_range="Hand-entered range."))

    assert ensure_profiles(store, source, extractor, now=NOW) == ["ciconia-ciconia"]
    profile = store.get_profile(SPECIES)
    assert profile.native_range == "Hand-entered range."
    assert profile.diet is None
    assert profile.fun_fact == "Storks live long."
    assert profile.needs_review is True

    assert ensure_profiles(store, source, extractor, now=NOW) == []
    later = NOW + timedelta(days=FACT_RETRY_DAYS)
    assert ensure_profiles(store, source, extractor, now=later) == ["ciconia-ciconia"]
