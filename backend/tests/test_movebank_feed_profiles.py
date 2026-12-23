import io
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from PIL import Image

from animal_tracker.models.tracking import Animal, Position
from animal_tracker.movebank_feed.config import IMAGE_RETRY_DAYS
from animal_tracker.movebank_feed.profiles import ProfileSource, build_profile, ensure_profiles
from animal_tracker.movebank_feed.selection import Candidate, Slot, slot_id
from animal_tracker.movebank_feed.store import FeedStore, SpeciesProfile

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
SPECIES = "Ciconia ciconia"
SLUG = "ciconia-ciconia"


def jpeg_bytes(size: tuple[int, int] = (2000, 1000)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "green").save(buffer, "JPEG")
    return buffer.getvalue()


def default_responses() -> dict:
    return {
        "gbif_match": {"matchType": "EXACT", "usageKey": 2481926, "canonicalName": SPECIES},
        "gbif_vernacular": {"results": [{"vernacularName": "White stork", "language": "eng"}]},
        "wikipedia": {
            "wikibase_item": "Q25352",
            "originalimage": {
                "source": "https://upload.wikimedia.org/wikipedia/commons/1/13/Stork%20A.jpg"
            },
        },
        "commons": {
            "query": {
                "pages": {
                    "1": {
                        "imageinfo": [
                            {
                                "thumburl": "https://upload.wikimedia.org/thumb/stork-800px.jpg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Stork_A.jpg",
                                "extmetadata": {
                                    "Artist": {"value": '<a href="x">Jane <b>Doe</b></a>'}
                                },
                            }
                        ]
                    }
                }
            }
        },
        "image": jpeg_bytes(),
        "wikidata_claims": {
            "entities": {
                "Q25352": {
                    "claims": {
                        "P1034": [
                            {"mainsnak": {"datavalue": {"value": {"id": "Q1"}}}},
                        ]
                    }
                }
            }
        },
        "wikidata_labels": {"entities": {"Q1": {"labels": {"en": {"value": "frog"}}}}},
    }


def fake_web(overrides: dict | None = None, requests: list | None = None) -> ProfileSource:
    responses = {**default_responses(), **(overrides or {})}

    def json_or_404(value):
        return httpx.Response(200, json=value) if value is not None else httpx.Response(404)

    def handler(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        host, path, params = request.url.host, request.url.path, request.url.params
        if host == "api.gbif.org" and path == "/v1/species/match":
            return json_or_404(responses["gbif_match"])
        if host == "api.gbif.org" and path.endswith("/vernacularNames"):
            return json_or_404(responses["gbif_vernacular"])
        if host == "en.wikipedia.org":
            return json_or_404(responses["wikipedia"])
        if host == "commons.wikimedia.org":
            return json_or_404(responses["commons"])
        if host == "upload.wikimedia.org":
            return httpx.Response(200, content=responses["image"])
        if host == "www.wikidata.org" and params.get("props") == "claims":
            return json_or_404(responses["wikidata_claims"])
        if host == "www.wikidata.org" and params.get("props") == "labels":
            return json_or_404(responses["wikidata_labels"])
        return httpx.Response(404)

    return ProfileSource(httpx.Client(transport=httpx.MockTransport(handler)), sleep=lambda _: None)


def test_full_profile_fills_name_diet_and_resized_image(tmp_path: Path) -> None:
    profile = build_profile(SPECIES, fake_web(), tmp_path)

    assert profile.display_name == "White stork"
    assert profile.diet == "frog"
    assert profile.native_range is None
    assert profile.image_url == f"images/{SLUG}.jpg"
    assert "Jane Doe" in profile.image_credit
    assert profile.needs_review is True
    with Image.open(tmp_path / f"{SLUG}.jpg") as saved:
        assert max(saved.size) <= 800


def test_english_name_is_the_most_common_english_vernacular_name(tmp_path: Path) -> None:
    names = {
        "results": [
            {"vernacularName": "Stork", "language": "eng"},
            {"vernacularName": "White Stork", "language": "eng"},
            {"vernacularName": "White Stork", "language": "eng"},
            {"vernacularName": "Storch", "language": "deu"},
        ]
    }

    profile = build_profile(SPECIES, fake_web({"gbif_vernacular": names}), tmp_path)

    assert profile.display_name == "White Stork"


def test_no_match_returns_empty_profile_without_failing(tmp_path: Path) -> None:
    source = fake_web({"gbif_match": {"matchType": "NONE"}, "wikipedia": None, "commons": None})

    profile = build_profile("Unknown species", source, tmp_path)

    assert profile.display_name is None
    assert profile.diet is None
    assert profile.image_url is None
    assert profile.needs_review is True
    assert list(tmp_path.iterdir()) == []


def test_missing_wikidata_item_keeps_the_image(tmp_path: Path) -> None:
    wikipedia = {k: v for k, v in default_responses()["wikipedia"].items() if k != "wikibase_item"}

    profile = build_profile(SPECIES, fake_web({"wikipedia": wikipedia}), tmp_path)

    assert profile.diet is None
    assert profile.image_url == f"images/{SLUG}.jpg"


def test_thumbnail_url_resolves_the_original_commons_file(tmp_path: Path) -> None:
    thumb = "https://upload.wikimedia.org/wikipedia/commons/thumb/1/13/Stork%20A.jpg/3840px-Stork%20A.jpg"
    requests: list[httpx.Request] = []

    build_profile(
        SPECIES, fake_web({"wikipedia": {"originalimage": {"source": thumb}}}, requests), tmp_path
    )

    [commons] = [request for request in requests if request.url.host == "commons.wikimedia.org"]
    assert commons.url.params["titles"] == "File:Stork A.jpg"


def test_wikipedia_title_override_is_used_for_genus_names(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []
    match = {"matchType": "GENUS", "usageKey": 1, "canonicalName": "Anser"}

    build_profile("Anser", fake_web({"gbif_match": match}, requests), tmp_path)

    summaries = [request.url.path for request in requests if request.url.host == "en.wikipedia.org"]
    assert summaries == ["/api/rest_v1/page/summary/Bean_goose"]


def make_store(data_dir: Path, state_dir: Path) -> FeedStore:
    store = FeedStore(data_dir, state_dir)
    candidate = Candidate("76367850", SPECIES, "10", NOW, 2)
    position = Position(timestamp=NOW - timedelta(hours=1), latitude=52.0, longitude=13.0)
    store.add_slot(Slot(slot_id(SPECIES, "76367850"), candidate), "Stork A", [position], NOW)
    return store


def test_profiles_are_built_only_for_species_without_one(tmp_path: Path) -> None:
    store = make_store(tmp_path / "data", tmp_path / "state")
    requests: list[httpx.Request] = []
    source = fake_web(requests=requests)

    assert ensure_profiles(store, source, now=NOW) == [SLUG]
    first_round = len(requests)
    assert ensure_profiles(store, source, now=NOW) == []

    assert first_round > 0
    assert len(requests) == first_round
    assert store.has_profile(SPECIES)


def test_missing_image_is_retried_after_one_day(tmp_path: Path) -> None:
    store = make_store(tmp_path / "data", tmp_path / "state")

    assert ensure_profiles(store, fake_web({"commons": None}), now=NOW) == [SLUG]
    assert store.get_profile(SPECIES).image_url is None

    assert ensure_profiles(store, fake_web(), now=NOW + timedelta(hours=12)) == []
    next_day = NOW + timedelta(days=IMAGE_RETRY_DAYS)
    assert ensure_profiles(store, fake_web(), now=next_day) == [SLUG]
    assert store.get_profile(SPECIES).image_url == f"images/{SLUG}.jpg"


def test_missing_image_flags_profile_for_review(tmp_path: Path) -> None:
    store = make_store(tmp_path / "data", tmp_path / "state")
    store.set_profile(
        SPECIES,
        SpeciesProfile(
            display_name="White stork",
            diet="Frogs",
            native_range="Europe",
            fun_fact="Migrates south in winter",
            needs_review=False,
        ),
    )

    assert ensure_profiles(store, fake_web({"commons": None}), now=NOW) == [SLUG]

    profile = store.get_profile(SPECIES)
    assert profile.image_url is None
    assert profile.needs_review is True


def test_failed_profile_lookup_is_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        build_profile(SPECIES, fake_web({"commons": None}), tmp_path / "images")

    assert f"no Commons image info for {SLUG}" in caplog.text
    assert "returned HTTP 404" in caplog.text


def test_animal_renders_with_only_name_and_species(tmp_path: Path) -> None:
    store = make_store(tmp_path / "data", tmp_path / "state")

    store.publish(NOW)

    [record] = json.loads((tmp_path / "data" / "animals.json").read_text(encoding="utf-8"))
    animal = Animal.model_validate(record)
    assert animal.name == "Stork A"
    assert animal.species == SPECIES
    assert animal.image_url is None
    assert "diet" not in record
