from animal_tracker.main import build_parser


def test_build_parser() -> None:
    parser = build_parser()

    args = parser.parse_args(
        ["--dry-run", "--data-dir", "custom-data", "--now", "2026-12-18T12:00:00Z"]
    )

    assert args.dry_run is True
    assert args.data_dir == "custom-data"
    assert args.now == "2026-12-18T12:00:00Z"
