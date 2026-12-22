"""Merge fixes from recently updated Movebank studies into the feed (project plan task 31).

Run from backend/:

    uv run python scripts/update_feed.py --dry-run   # plan and summarise without writing
    uv run python scripts/update_feed.py             # update frontend/public/data
"""

import argparse

from animal_tracker.movebank_feed.cli import build_client, build_fact_extractor, parse_now
from animal_tracker.movebank_feed.config import FEED_DATA_DIR, STATE_DIR
from animal_tracker.movebank_feed.profiles import ProfileSource
from animal_tracker.movebank_feed.store import FeedStore
from animal_tracker.movebank_feed.update import UpdateSummary, run_update


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="plan and summarise without writing")
    parser.add_argument("--now", help="ISO-8601 UTC timestamp to treat as the current time")
    return parser.parse_args(argv)


def format_summary(summary: UpdateSummary) -> str:
    lines = [f"studies checked: {summary.studies_checked}"]
    for study_id, message in sorted(summary.failures.items()):
        lines.append(f"  failed {study_id} (previous data kept): {message}")
    lines.append(f"added slots: {', '.join(summary.added) or 'none'}")
    lines.append(f"replaced individuals: {', '.join(summary.replaced) or 'none'}")
    lines.append(f"dropped slots: {', '.join(summary.dropped) or 'none'}")
    lines.append(f"time: {summary.seconds:.1f}s, requests: {summary.requests}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    now = parse_now(args.now)
    client = build_client()
    summary = run_update(
        client,
        FeedStore(FEED_DATA_DIR, STATE_DIR),
        now=now,
        dry_run=args.dry_run,
        profile_source=None if args.dry_run else ProfileSource(),
        extractor=None if args.dry_run else build_fact_extractor(),
    )
    if args.dry_run:
        print("dry run: nothing was written")
    print(format_summary(summary))
    if summary.all_failed:
        raise SystemExit("every study failed to update; the previous feed was kept")


if __name__ == "__main__":
    main()
