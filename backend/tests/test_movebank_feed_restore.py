import json
from pathlib import Path

import httpx
import pytest

from animal_tracker.models.tracking import Animal
from animal_tracker.movebank_feed.restore import RestoreError, feed_files_for, restore_feed

SITE = "https://example.github.io/animal-tracker/data/"
ANIMAL = {
    "id": "stork-1",
    "name": "Stork A",
    "species": "White stork",
    "last_updated": "2026-12-21T12:00:00Z",
    "latitude": 52.0,
    "longitude": 13.0,
    "position_file": "positions/stork-1.json",
    "image_url": "images/stork.jpg",
    "status": "recent",
    "source": "movebank",
    "fetched_at": "2026-12-21T12:00:00Z",
}


def site_with(files: dict[str, bytes]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/animal-tracker/data/")
        if path in files:
            return httpx.Response(200, content=files[path])
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(handler))


def published_files() -> dict[str, bytes]:
    return {
        "animals.json": json.dumps([ANIMAL]).encode(),
        "positions/stork-1.json": b"[]",
        "images/stork.jpg": b"jpeg",
        "state/slots.json": b"[]",
        "state/species_profiles.json": b"{}",
    }


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "data", tmp_path / "state"


def test_feed_files_for_lists_positions_and_relative_images_only() -> None:
    remote = {**ANIMAL, "id": "stork-2", "position_file": "positions/stork-2.json"}
    remote["image_url"] = "https://example.org/stork.jpg"
    animals = [Animal.model_validate(ANIMAL), Animal.model_validate(remote)]

    assert feed_files_for(animals) == [
        "images/stork.jpg",
        "positions/stork-1.json",
        "positions/stork-2.json",
    ]


def test_restore_writes_feed_and_state_locally(dirs) -> None:
    data_dir, state_dir = dirs

    written = restore_feed(
        SITE, data_dir, state_dir, bootstrap=False, http=site_with(published_files())
    )

    assert written == 5
    assert (data_dir / "positions" / "stork-1.json").read_bytes() == b"[]"
    assert (data_dir / "images" / "stork.jpg").read_bytes() == b"jpeg"
    assert (state_dir / "slots.json").read_bytes() == b"[]"
    assert json.loads((data_dir / "animals.json").read_text())[0]["id"] == "stork-1"


def test_missing_feed_file_fails_without_writing_anything(dirs) -> None:
    data_dir, state_dir = dirs
    files = published_files()
    del files["positions/stork-1.json"]

    with pytest.raises(RestoreError, match="HTTP 404"):
        restore_feed(SITE, data_dir, state_dir, bootstrap=False, http=site_with(files))

    assert not (data_dir / "animals.json").exists()
    assert not (state_dir / "slots.json").exists()


def test_missing_state_fails_even_when_feed_is_published(dirs) -> None:
    data_dir, state_dir = dirs
    files = published_files()
    del files["state/slots.json"]

    with pytest.raises(RestoreError, match="state/slots.json"):
        restore_feed(SITE, data_dir, state_dir, bootstrap=False, http=site_with(files))


def test_bootstrap_keeps_checkout_when_nothing_is_published(dirs) -> None:
    data_dir, state_dir = dirs

    written = restore_feed(SITE, data_dir, state_dir, bootstrap=True, http=site_with({}))

    assert written == 0
    assert not data_dir.exists()


def test_bootstrap_keeps_checkout_when_site_has_no_state_yet(dirs) -> None:
    data_dir, state_dir = dirs
    files = published_files()
    del files["state/slots.json"]
    del files["state/species_profiles.json"]

    written = restore_feed(SITE, data_dir, state_dir, bootstrap=True, http=site_with(files))

    assert written == 0
    assert not (data_dir / "animals.json").exists()


def test_bootstrap_still_fails_on_a_partial_site(dirs) -> None:
    data_dir, state_dir = dirs
    files = published_files()
    del files["images/stork.jpg"]

    with pytest.raises(RestoreError):
        restore_feed(SITE, data_dir, state_dir, bootstrap=True, http=site_with(files))


def test_restore_rejects_paths_outside_the_feed(dirs) -> None:
    data_dir, state_dir = dirs
    escaping = {**ANIMAL, "position_file": "../../etc/passwd"}
    files = published_files()
    files["animals.json"] = json.dumps([escaping]).encode()

    with pytest.raises(RestoreError, match="unsafe path"):
        restore_feed(SITE, data_dir, state_dir, bootstrap=False, http=site_with(files))
