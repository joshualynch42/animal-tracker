"""Restore the published feed and state from the live site before a daily update.

The Pages site is the only store for the feed, so each run starts from what is published there.
Everything is downloaded into memory before anything is written, and `animals.json` is written
last. A missing or failed file therefore leaves the local copy untouched, and publishing from
partial state (which would drop history) is impossible.

The exception is a first seed run (`bootstrap`) when nothing is published yet. Then the feed
already in the checkout is the starting point.
"""

import json
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import httpx

from animal_tracker.models.tracking import Animal
from animal_tracker.movebank_feed.store import (
    ANIMALS_FILE,
    PROFILES_FILE,
    PUBLISHED_STATE_DIR,
    SLOTS_FILE,
)

STATE_FILES = (SLOTS_FILE, PROFILES_FILE)


class RestoreError(RuntimeError):
    pass


def feed_files_for(animals: list[Animal]) -> list[str]:
    """Relative paths of the position and image files that `animals.json` points at."""
    files = set()
    for animal in animals:
        files.add(_safe_relative(animal.position_file))
        if animal.image_url and _is_relative(animal.image_url):
            files.add(_safe_relative(animal.image_url))
    return sorted(files)


def restore_feed(
    site_url: str,
    data_dir: Path,
    state_dir: Path,
    *,
    bootstrap: bool,
    http: httpx.Client,
) -> int:
    """Download the published feed and state. Returns the number of files written (0 if skipped)."""
    base = site_url.rstrip("/") + "/"
    index = _download(http, base + ANIMALS_FILE)
    state = {name: _download(http, f"{base}{PUBLISHED_STATE_DIR}/{name}") for name in STATE_FILES}
    responses = [index, *state.values()]
    if bootstrap and any(response.status_code == 404 for response in responses):
        return 0
    for response in responses:
        _require_ok(response)
    animals = _parse_animals(index.content)

    downloads = [
        (data_dir / relative, _fetch_ok(http, base + relative))
        for relative in feed_files_for(animals)
    ]
    downloads += [(state_dir / name, state[name].content) for name in STATE_FILES]
    for path, content in downloads:
        _write(path, content)
    _write(data_dir / ANIMALS_FILE, index.content)
    return len(downloads) + 1


def _parse_animals(content: bytes) -> list[Animal]:
    try:
        return [Animal.model_validate(item) for item in json.loads(content)]
    except ValueError as exc:
        raise RestoreError(f"published {ANIMALS_FILE} is not a valid feed: {exc}") from exc


def _is_relative(reference: str) -> bool:
    parts = urlsplit(reference)
    return not parts.scheme and not parts.netloc and not reference.startswith("/")


def _safe_relative(path: str) -> str:
    pure = PurePosixPath(path)
    if pure.is_absolute() or ".." in pure.parts:
        raise RestoreError(f"unsafe path in published feed: {path}")
    return path


def _download(http: httpx.Client, url: str) -> httpx.Response:
    try:
        return http.get(url)
    except httpx.HTTPError as exc:
        raise RestoreError(f"could not download {url}: {exc}") from exc


def _require_ok(response: httpx.Response) -> None:
    if response.status_code != 200:
        raise RestoreError(f"could not download {response.url}: HTTP {response.status_code}")


def _fetch_ok(http: httpx.Client, url: str) -> bytes:
    response = _download(http, url)
    _require_ok(response)
    return response.content


def _write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
