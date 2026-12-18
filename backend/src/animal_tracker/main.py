import argparse
from collections.abc import Sequence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="animal-tracker",
        description="Collect and process animal tracking data.",
    )
    parser.add_argument(
        "--data-dir",
        default="data",
        help="Directory for generated tracking data (default: data)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and validate data without writing output",
    )
    parser.add_argument(
        "--now",
        help="ISO-8601 timestamp to use instead of the current time",
    )
    return parser


def cli(argv: Sequence[str] | None = None) -> None:
    parser = build_parser()
    parser.parse_args(argv)
