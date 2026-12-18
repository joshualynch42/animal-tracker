## Animal Tracker

Animal Tracker publishes static marine and wildlife tracking data to a touch-friendly
Angular display. The Python backend collects provider data and writes JSON consumed by
the frontend.

## Backend setup

The backend requires Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv sync
uv run animal-tracker --help
```

Run the backend tests and linter:

```bash
cd backend
uv run ruff check .
uv run pytest
```

Animal configuration is stored in `backend/config/animals.json`. Each entry defines
its provider identifiers, display name, species, status thresholds, and optional
historical or image settings.

Position history is merged and written atomically by the backend, preserving previous
tracking data while removing duplicate timestamp/coordinate records. Tracking status
and travel distance are derived from UTC tracking timestamps, with configurable status
thresholds and implausible-jump filtering.

Generate the static data feed with:

```bash
cd backend
uv run animal-tracker
```

Use `--dry-run` to validate the configured sources without writing files. Use `--now`
with an ISO-8601 UTC timestamp for deterministic status and output validation.

The committed seed under `data/` contains 7 animals with 354–5,000 positions each and
is approximately 1.9 MB, including the image assets.

## Movebank credentials

Set credentials only in `backend/.env` or GitHub Actions secrets:

```text
MOVEBANK_USER = username
MOVEBANK_PWD = password
```

The collector also accepts `MOVEBANK_USERNAME` and `MOVEBANK_PASSWORD`. Never commit
the `.env` file or credentials.