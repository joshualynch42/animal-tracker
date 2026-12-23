"""Species profiles and lead images, fetched once per species (project plan task 29).

Facts come only from the sources below. Anything a source does not provide stays null and is
flagged with `needs_review`, so no text is ever invented.
"""

import html
import io
import logging
import re
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import httpx
from PIL import Image

from animal_tracker.movebank_feed.config import (
    FACT_RETRY_DAYS,
    IMAGE_JPEG_QUALITY,
    IMAGE_MAX_PX,
    IMAGE_RETRY_DAYS,
    PROFILE_REQUEST_INTERVAL_SECONDS,
    PROFILE_REQUEST_TIMEOUT_SECONDS,
    USER_AGENT,
    WIKIPEDIA_TITLE_OVERRIDES,
)
from animal_tracker.movebank_feed.facts import FACT_FIELDS, FactExtractor
from animal_tracker.movebank_feed.selection import species_slug
from animal_tracker.movebank_feed.store import IMAGES_DIR, FeedStore, SpeciesProfile

logger = logging.getLogger(__name__)

GBIF_MATCH_URL = "https://api.gbif.org/v1/species/match"
GBIF_VERNACULAR_URL = "https://api.gbif.org/v1/species/{usage_key}/vernacularNames"
GBIF_VERNACULAR_LIMIT = 1000
WIKIPEDIA_SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"
WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
DIET_PROPERTY = "P1034"  # "main food source"
GBIF_LANGUAGE = "eng"
WIKIDATA_LANGUAGE = "en"
HTML_TAG = re.compile(r"<[^>]+>")


class ProfileSource:
    """Paced, polite GET access to the public profile sources. Failures return None."""

    def __init__(
        self,
        http: httpx.Client | None = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = http or httpx.Client(
            follow_redirects=True,
            timeout=PROFILE_REQUEST_TIMEOUT_SECONDS,
            headers={"User-Agent": USER_AGENT},
        )
        self._sleep = sleep
        self.request_count = 0

    def get_json(self, url: str, params: dict[str, str] | None = None) -> dict | None:
        response = self._get(url, params)
        if response is None:
            return None
        try:
            return response.json()
        except ValueError:
            return None

    def get_bytes(self, url: str) -> bytes | None:
        response = self._get(url)
        return response.content if response is not None else None

    def _get(self, url: str, params: dict[str, str] | None = None) -> httpx.Response | None:
        self._sleep(PROFILE_REQUEST_INTERVAL_SECONDS)
        self.request_count += 1
        try:
            response = self._http.get(url, params=params)
        except httpx.HTTPError as exc:
            logger.warning("profile request failed for %s: %s", url, exc)
            return None
        if not response.is_success:
            logger.warning("profile request for %s returned HTTP %s", url, response.status_code)
            return None
        return response


def build_profile(
    species: str,
    source: ProfileSource,
    images_dir: Path,
    extractor: FactExtractor | None = None,
    now: datetime | None = None,
) -> SpeciesProfile:
    slug = species_slug(species)
    usage_key, canonical_name = _match_species(species, source)
    title = _wikipedia_title(slug, canonical_name or species)
    display_name = _english_name(usage_key, source) if usage_key is not None else None
    summary = _wikipedia_summary(title, source)
    image_url, image_credit = _lead_image(summary, slug, source, images_dir)
    profile = SpeciesProfile(
        display_name=display_name,
        image_url=image_url,
        image_credit=image_credit,
    )
    return fill_missing_facts(profile, title, summary, source, extractor, now)


def refresh_profile(
    species: str,
    source: ProfileSource,
    profile: SpeciesProfile,
    images_dir: Path,
    extractor: FactExtractor | None,
    now: datetime,
) -> SpeciesProfile:
    """Re-check an existing profile and fill only the fields that are still empty."""
    slug = species_slug(species)
    usage_key, canonical_name = _match_species(species, source)
    title = _wikipedia_title(slug, canonical_name or species)
    if profile.display_name is None and usage_key is not None:
        profile = profile.model_copy(update={"display_name": _english_name(usage_key, source)})
    summary = _wikipedia_summary(title, source)
    if profile.image_url is None:
        image_url, image_credit = _lead_image(summary, slug, source, images_dir)
        profile = profile.model_copy(update={"image_url": image_url, "image_credit": image_credit})
    return fill_missing_facts(profile, title, summary, source, extractor, now)


def fill_missing_facts(
    profile: SpeciesProfile,
    name: str,
    summary: dict | None,
    source: ProfileSource,
    extractor: FactExtractor | None,
    now: datetime | None,
) -> SpeciesProfile:
    """Fill empty diet, native range and fun fact fields. Existing values are never replaced."""
    updated = profile.model_copy(deep=True)
    candidates: dict[str, tuple[str, str]] = {}
    diet = _diet(summary.get("wikibase_item") if summary else None, source)
    if diet:
        candidates["diet"] = (diet, "wikidata")
    if extractor is not None and summary is not None and _missing_facts(updated):
        for field, fact in extractor.extract(name, summary.get("extract", "")).items():
            candidates.setdefault(field, (fact.text, fact.source))

    for field, (text, origin) in candidates.items():
        if getattr(updated, field) is None:
            setattr(updated, field, text)
            updated.fact_sources[field] = origin
    updated.facts_checked_at = now
    updated.needs_review = updated.image_url is None or any(
        getattr(updated, field) is None for field in ("display_name", *FACT_FIELDS)
    )
    return updated


def ensure_profiles(
    store: FeedStore,
    source: ProfileSource,
    extractor: FactExtractor | None = None,
    *,
    now: datetime,
) -> list[str]:
    """Build missing profiles and re-check flagged ones that are due. Returns the slugs touched.

    A flagged profile is re-checked at most once every FACT_RETRY_DAYS, so daily runs do not
    spend free-tier quota on the same gaps every day.
    """
    touched = []
    for species in store.species_names():
        profile = store.get_profile(species)
        if profile is None:
            updated = build_profile(species, source, store.images_dir, extractor, now)
        elif _incomplete(profile) and _due_for_recheck(profile, now):
            updated = refresh_profile(species, source, profile, store.images_dir, extractor, now)
        else:
            continue
        store.set_profile(species, updated)
        touched.append(species_slug(species))
    return touched


def _incomplete(profile: SpeciesProfile) -> bool:
    return profile.needs_review or profile.image_url is None


def _due_for_recheck(profile: SpeciesProfile, now: datetime) -> bool:
    """A missing image is retried daily; other gaps wait FACT_RETRY_DAYS between checks."""
    if profile.facts_checked_at is None:
        return True
    interval = timedelta(days=IMAGE_RETRY_DAYS if profile.image_url is None else FACT_RETRY_DAYS)
    return now - profile.facts_checked_at >= interval


def _wikipedia_title(slug: str, default: str) -> str:
    return WIKIPEDIA_TITLE_OVERRIDES.get(slug, default)


def _missing_facts(profile: SpeciesProfile) -> bool:
    return any(getattr(profile, field) is None for field in FACT_FIELDS)


def save_resized_jpeg(data: bytes, path: Path) -> None:
    with Image.open(io.BytesIO(data)) as source_image:
        image = source_image.convert("RGB")
    image.thumbnail((IMAGE_MAX_PX, IMAGE_MAX_PX))
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "JPEG", quality=IMAGE_JPEG_QUALITY)


def _match_species(species: str, source: ProfileSource) -> tuple[int | None, str | None]:
    match = source.get_json(GBIF_MATCH_URL, {"name": species}) or {}
    if match.get("matchType") in (None, "NONE"):
        return None, None
    return match.get("usageKey"), match.get("canonicalName")


def _english_name(usage_key: int, source: ProfileSource) -> str | None:
    data = (
        source.get_json(
            GBIF_VERNACULAR_URL.format(usage_key=usage_key),
            {"limit": str(GBIF_VERNACULAR_LIMIT)},
        )
        or {}
    )
    names = Counter(
        result["vernacularName"].strip()
        for result in data.get("results", [])
        if result.get("language") == GBIF_LANGUAGE and result.get("vernacularName")
    )
    return names.most_common(1)[0][0] if names else None


def _wikipedia_summary(title: str, source: ProfileSource) -> dict | None:
    url = WIKIPEDIA_SUMMARY_URL.format(title=quote(title.replace(" ", "_")))
    return source.get_json(url)


def _lead_image(
    summary: dict | None,
    slug: str,
    source: ProfileSource,
    images_dir: Path,
) -> tuple[str | None, str | None]:
    original = ((summary or {}).get("originalimage") or {}).get("source")
    if not original:
        logger.warning("no Wikipedia lead image for %s", slug)
        return None, None
    filename = _original_filename(original)
    info = source.get_json(
        COMMONS_API_URL,
        {
            "action": "query",
            "titles": f"File:{filename}",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
            "iiurlwidth": str(IMAGE_MAX_PX),
            "format": "json",
        },
    )
    imageinfo = _first_imageinfo(info)
    if imageinfo is None or "thumburl" not in imageinfo:
        logger.warning("no Commons image info for %s (%s)", slug, filename)
        return None, None
    data = source.get_bytes(imageinfo["thumburl"])
    if data is None:
        logger.warning("could not download the lead image for %s", slug)
        return None, None
    try:
        save_resized_jpeg(data, images_dir / f"{slug}.jpg")
    except OSError:
        logger.warning("could not save the lead image for %s", slug)
        return None, None

    extmetadata = imageinfo.get("extmetadata") or {}
    artist = _plain_text(extmetadata.get("Artist", {}).get("value", "")) or "Unknown author"
    credit = f"{artist}, Wikimedia Commons ({imageinfo.get('descriptionurl', '')})"
    return f"{IMAGES_DIR}/{slug}.jpg", credit


def _diet(wikibase_item: str | None, source: ProfileSource) -> str | None:
    if not wikibase_item:
        return None
    entity = source.get_json(
        WIKIDATA_API_URL,
        {"action": "wbgetentities", "ids": wikibase_item, "props": "claims", "format": "json"},
    )
    claims = ((entity or {}).get("entities") or {}).get(wikibase_item, {}).get("claims", {})
    food_ids = [
        claim["mainsnak"]["datavalue"]["value"]["id"]
        for claim in claims.get(DIET_PROPERTY, [])
        if claim.get("mainsnak", {}).get("datavalue")
    ]
    if not food_ids:
        return None
    labels = source.get_json(
        WIKIDATA_API_URL,
        {
            "action": "wbgetentities",
            "ids": "|".join(food_ids),
            "props": "labels",
            "languages": WIKIDATA_LANGUAGE,
            "format": "json",
        },
    )
    entities = (labels or {}).get("entities") or {}
    names = [
        entities[food_id]["labels"][WIKIDATA_LANGUAGE]["value"]
        for food_id in food_ids
        if WIKIDATA_LANGUAGE in entities.get(food_id, {}).get("labels", {})
    ]
    return ", ".join(names) or None


def _original_filename(url: str) -> str:
    """Commons file name behind an image URL. Thumbnail URLs nest it as `thumb/<a>/<b>/<name>/`."""
    parts = unquote(urlparse(url).path).split("/")
    if "thumb" in parts:
        return parts[parts.index("thumb") + 3]
    return parts[-1]


def _first_imageinfo(info: dict | None) -> dict | None:
    for page in ((info or {}).get("query") or {}).get("pages", {}).values():
        if page.get("imageinfo"):
            return page["imageinfo"][0]
    return None


def _plain_text(value: str) -> str:
    return " ".join(html.unescape(HTML_TAG.sub("", value)).split())
