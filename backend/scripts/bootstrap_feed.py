"""Build the first feed from the most recently updated Movebank studies (project plan task 30).

Run from backend/:

    uv run python scripts/bootstrap_feed.py --dry-run     # collect and summarise only
    uv run python scripts/bootstrap_feed.py               # write frontend/public/data
    uv run python scripts/bootstrap_feed.py --resume      # reuse tmp_data/bootstrap/ cache
"""

import argparse

from animal_tracker.movebank_feed.bootstrap import (
    NO_FIXES_IN_WINDOW,
    BootstrapSummary,
    run_bootstrap,
    select_studies,
)
from animal_tracker.movebank_feed.cli import build_client, build_fact_extractor, parse_now
from animal_tracker.movebank_feed.config import (
    BOOTSTRAP_MAX_STUDIES,
    FEED_DATA_DIR,
    STATE_DIR,
    TMP_DATA_DIR,
)
from animal_tracker.movebank_feed.profiles import ProfileSource
from animal_tracker.movebank_feed.store import FeedStore

CACHE_DIR = TMP_DATA_DIR / "bootstrap"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="summarise without writing")
    parser.add_argument(
        "--max-studies",
        type=int,
        default=BOOTSTRAP_MAX_STUDIES,
        help="cap on studies picked by recency (review output before raising)",
    )
    parser.add_argument(
        "--study-id",
        action="append",
        default=[],
        help="bootstrap this study instead of the most recent ones (repeatable)",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse cached per-study results in tmp_data/bootstrap/ instead of downloading",
    )
    parser.add_argument("--now", help="ISO-8601 UTC timestamp to treat as the current time")
    return parser.parse_args(argv)


def format_summary(summary: BootstrapSummary) -> str:
    lines = []
    for study in summary.studies:
        with_fixes = sum(
            1 for individual in study.individuals if individual.drop_reason != NO_FIXES_IN_WINDOW
        )
        kept = sum(1 for individual in study.individuals if individual.drop_reason is None)
        lines.append(
            f"{study.name} ({study.study_id}): listed {study.individual_count}, "
            f"with fixes in window {with_fixes}, kept {kept}"
        )

    lines.append(f"kept individuals: {summary.candidate_count}")
    lines.append("dropped individuals by reason:")
    for reason, count in summary.drop_reasons().most_common():
        lines.append(f"  {reason}: {count}")
    lines.append("bad rows by reason:")
    for reason, count in summary.bad_row_counts().most_common():
        lines.append(f"  {reason}: {count}")

    lines.append(f"published slots: {len(summary.selected)}")
    for slot in summary.selected:
        candidate = slot.candidate
        lines.append(
            f"  {slot.slot_id}: {candidate.species}, individual {candidate.individual_id}, "
            f"{candidate.point_count} points, latest {candidate.latest_timestamp:%Y-%m-%d %H:%M}Z"
        )
    not_selected = summary.candidate_count - len(summary.selected)
    lines.append(f"kept but not selected (cap or lower-ranked for species): {not_selected}")
    lines.append(f"time: {summary.seconds:.1f}s, requests: {summary.requests}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    now = parse_now(args.now)
    client = build_client()

    studies = select_studies(
        client,
        now=now,
        max_studies=args.max_studies,
        study_ids=args.study_id,
    )
    if not studies:
        raise SystemExit("no accessible studies were updated in the recent window")

    mode = "dry run" if args.dry_run else "writing"
    print(f"selected {len(studies)} studies ({mode}):")
    for study in studies:
        print(
            f"  {study.id}  {study.name}  last deployed {study.last_deployed:%Y-%m-%d}, "
            f"{study.number_of_individuals} individuals"
        )

    summary = run_bootstrap(
        client,
        now=now,
        studies=studies,
        resume=args.resume,
        cache_dir=None if args.dry_run else CACHE_DIR,
        store=None if args.dry_run else FeedStore(FEED_DATA_DIR, STATE_DIR),
        profile_source=None if args.dry_run else ProfileSource(),
        extractor=None if args.dry_run else build_fact_extractor(),
    )
    print(format_summary(summary))


if __name__ == "__main__":
    main()
