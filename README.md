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
historical or image settings. Optional `diet`, `native_range` and `fun_fact` text is
shown in the frontend information panel.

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

## Frontend setup

The frontend requires Node.js 24 (the version in `.nvmrc`) and npm. Older Node
versions fail to run the Angular CLI.

```bash
nvm use
cd frontend
npm install
npm start
```

Run the frontend build, lint, and unit tests with:

```bash
cd frontend
npm run build
npm run lint
npm test
```

The Angular development server serves the committed static feed from `data/` at
`/data` through the frontend public assets. Production builds copy the same feed
into `dist/frontend/browser/data`.

## Frontend data and refresh state

The Angular frontend loads `animals.json` through `AnimalDataService`. Per-animal
position files are requested only after that animal is selected. Responses use typed
success/error results and cache-busting, no-cache requests.

`TrackerStore` keeps the selected animal, the last successfully loaded positions,
refresh timestamps, and offline/error state. It selects the newest non-historical
animal by default and refreshes every 20 minutes unless `refreshIntervalMs` is changed
in `src/environments/environment.ts`.

The main view includes a MapLibre map, a blue-to-red trail (cold to latest) of about 15
sampled positions with capture-time tooltips, a status-aware latest position marker, and
an animal information panel. The map cannot zoom out past the whole world width, so
countries are never duplicated. Map attribution remains visible, and historical or stale
markers do not pulse.

The main display includes a swipeable animal selector sorted by latest update, with a
"Filter" card that lets you tick which animals appear in the bottom bar. Only ticked
animals are shown and cycled through; at least one animal must stay ticked, and the
choice is saved in the browser. The information panel shows each animal's diet, native
range and a fun fact when configured. An optional persisted "Auto-cycle" toggle and an
unobtrusive last-refreshed/offline indicator are also included. Auto-cycling moves to the
next visible animal every 30 seconds after 60 seconds without interaction, and pauses
whenever the user touches or otherwise interacts with the display.

## Movebank credentials

Set credentials only in `backend/.env` or GitHub Actions secrets:

```text
MOVEBANK_USER = username
MOVEBANK_PWD = password
```

The collector also accepts `MOVEBANK_USERNAME` and `MOVEBANK_PASSWORD`. Never commit
the `.env` file or credentials.