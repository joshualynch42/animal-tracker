"""Download the published feed and state from the live site before a daily update (phase 2).

Run from backend/:

    uv run python scripts/restore_feed.py --site-url https://<owner>.github.io/<repo>/data/
    uv run python scripts/restore_feed.py --site-url <url> --bootstrap   # first seed run only
"""

import argparse

import httpx

from animal_tracker.movebank_feed.config import FEED_DATA_DIR, RESTORE_TIMEOUT_SECONDS, STATE_DIR
from animal_tracker.movebank_feed.restore import RestoreError, restore_feed


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site-url", required=True, help="URL of the published data/ folder")
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="if nothing is published yet, keep the feed already in the checkout",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    with httpx.Client(timeout=RESTORE_TIMEOUT_SECONDS, follow_redirects=True) as http:
        try:
            written = restore_feed(
                args.site_url,
                FEED_DATA_DIR,
                STATE_DIR,
                bootstrap=args.bootstrap,
                http=http,
            )
        except RestoreError as exc:
            raise SystemExit(f"restore failed, nothing was changed: {exc}") from exc
    if written == 0:
        print("nothing is published yet; keeping the feed already in the checkout")
    else:
        print(f"restored {written} files from {args.site_url}")


if __name__ == "__main__":
    main()
