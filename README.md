## Animal Tracker

Animal Tracker shows recent wildlife tracking data from public Movebank studies on a
touch-friendly Angular display. A Python backend builds static JSON in
`frontend/public/data/`, which the frontend reads directly.

## Backend setup

The backend requires Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv sync
```

Run the backend tests and linter:

```bash
cd backend
uv run ruff check .
uv run pytest
```

## Building the feed

Both scripts run from `backend/` and need Movebank credentials in `backend/.env` (see
[Movebank credentials](#movebank-credentials)).

```bash
cd backend
uv run python scripts/bootstrap_feed.py --dry-run   # collect and summarise only
uv run python scripts/bootstrap_feed.py             # build the feed from scratch
uv run python scripts/bootstrap_feed.py --resume    # rebuild from the tmp_data/ cache
uv run python scripts/restore_feed.py --site-url https://<owner>.github.io/<repo>/data/   # download the published feed first
uv run python scripts/update_feed.py --dry-run      # plan a daily update
uv run python scripts/update_feed.py                # merge new fixes into the feed
```

Both scripts accept `--now <ISO-8601 UTC timestamp>` for deterministic runs. Run the
bootstrap once on a clean clone. It takes the two most recently updated accessible studies
(`--max-studies` changes the count, `--study-id` picks specific studies) and is safe to re-run.

The daily update runs from GitHub Actions at 06:00 UTC (see [Deployment](#deployment)). To run it
locally, first download the published feed and state with `restore_feed.py`, which refuses to
continue if any file is missing. The update finds studies whose latest deployed location is in the
last 26 hours, downloads only the fixes it needs, and writes the feed. A study that fails keeps its
previous data and the run continues. The script exits non-zero only when every study fails, and then
nothing is published.

## Data layout and model

- `frontend/public/data/animals.json` lists the animals the browser shows. It is written last,
  so a crash leaves the previous feed valid.
- `frontend/public/data/positions/<slot-id>.json` holds each animal's 60-day history.
- `frontend/public/data/images/<species-slug>.jpg` holds the lead image for a species.
  Only CC0, CC BY, CC BY-SA and public-domain images are used, resized to 800 px or less.
- `backend/state/slots.json` records each slot's study, individual, last fix and last check.
  Each run publishes `slots.json` and `species_profiles.json` under `frontend/public/data/state/`,
  and the next run restores both from the live site.
- `backend/state/species_profiles.json` holds the species display name, diet, native range,
  fun fact, image credit and `needs_review` flag.
- `tmp_data/` is a gitignored cache of downloaded studies for the bootstrap.

A **slot** is one species within one study, with the id `<species-slug>-<study-id>`. It follows
the individual of that species with the newest fix. When another individual of the same species
becomes the newest, the slot switches to it and replaces its history. Each slot keeps 60 days of
positions, and a slot with fewer than 6 positions is dropped. At most 50 slots are published,
ranked by species diversity, then the newest data, then point count.

A **profile** is created once per species from GBIF, Wikipedia, Wikimedia Commons and Wikidata.
Anything those sources do not provide stays empty and is flagged `needs_review`. Facts are never
invented.

Diet, native range and fun facts can also be drafted by Google's Gemini API (free tier) from each
species' Wikipedia summary. A fact is kept only if the model quotes a sentence that appears
verbatim in the summary (recorded in `fact_sources`). If the summary doesn't cover it, the model
may answer from its own knowledge when it's at least 90% confident (recorded as "model judgement"
with the confidence). Only empty fields are filled, so hand-entered values are never overwritten.
Flagged profiles are re-checked at most once every 7 days, and profiles with no lead image are retried
daily. A profile with no image is flagged for review, and failed lookups are logged as warnings. Add
your key as `GEMINI_API_KEY=...` to
`backend/.env` (gitignored). Without it, those fields stay empty.

### Adding facts by hand

To list the profiles that still need facts, run from `backend/`:

```bash
uv run python scripts/edit_profiles.py
```

Edit `backend/state/species_profiles.json` and fill in the missing fields. When a profile is
complete, set its `needs_review` to `false` so it is no longer re-checked. **Caution:** each daily
run restores the profiles from the live site and overwrites this file, so a hand edit committed to
git is lost on the next run. Until hand edits have a route to the live copy, treat the profiles on
the site as the source of truth.

### Measured runtimes (2026-12-21)

| Run | Studies | Time | Requests |
| --- | --- | --- | --- |
| Bootstrap, first network run | 2 (150 and 74 individuals) | 47.5 s | 23 (includes profile lookups) |
| Bootstrap, `--resume` from cache | 2 | 11.2 s | 19 |
| Daily update, dry run | 25 updated in the last 26 h | 280.6 s | 56 |
| Daily update, real run (23 new slots) | 25 | 489.7 s | 146 (includes profile lookups) |

Most of the time is the request interval (3 s per Movebank request, 4 s per Gemini call).

## Frontend setup

The frontend requires Node.js 24 (the version in `.nvmrc`) and npm. Older Node
versions fail to run the Angular CLI.

The feed is not stored in git. Before starting the dev server, download the published feed into
`frontend/public/data/` with `backend/scripts/restore_feed.py` (see
[Building the feed](#building-the-feed)).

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

The frontend requests the feed relative to the page's base URL (`data/animals.json`,
`data/positions/<id>.json`, `data/images/<file>`), so the same build works at `/` locally and under
a sub-path on GitHub Pages. The Angular development server serves `frontend/public/data` at
`/data`. Production builds copy the same feed into `dist/frontend/browser/data`. There is no
separate copy to keep in sync.

## Deployment

The site deploys to GitHub Pages from `.github/workflows/deploy-pages.yml`, at
`https://<owner>.github.io/<repo-name>/`.

- **Pages source:** in *Settings > Pages > Build and deployment*, set Source to **GitHub Actions**
  before the first run. Pages on a private repository requires a paid GitHub plan.
- **Triggers:**
  - pushes to `main` that change `frontend/**` or the workflow file redeploy the site from the
    published feed;
  - a daily run at 06:00 UTC merges new fixes, then deploys;
  - manual runs from *Actions > Deploy frontend to GitHub Pages > Run workflow*. Set `bootstrap` for
    the first seed run, when nothing is published yet. Set `dry_run` to plan an update without
    publishing.
- **Daily update:** the `update` job restores the published feed and state from the live site,
  merges new fixes, and uploads the result as a one-day artifact. The `build` job builds from that
  artifact. If every study fails, the update job fails, nothing is built, and the site keeps the
  previous data.
- **Push deploys:** they restore the published feed from the live site before building. If the
  restore fails, the deploy stops rather than publishing without data.
- **Build:** the build job runs `npm run lint`, `npm test`, and
  `npm run build -- --base-href "/<repo-name>/"`. The base href comes from the repository name, so
  renaming the repository changes the site path.
- **Data:** the feed and its state are published to Pages, so the daily run makes no commits to
  `main`.
- **Secrets:** the daily update needs `MOVEBANK_USER` and `MOVEBANK_PWD`. `GEMINI_API_KEY` is
  optional (see [Movebank credentials](#movebank-credentials)).

## Frontend data and refresh state

The Angular frontend loads `animals.json` through `AnimalDataService`. Per-animal
position files are requested only after that animal is selected. Responses use typed
success/error results and cache-busting, no-cache requests.

`TrackerStore` keeps the selected animal, the last successfully loaded positions,
refresh timestamps, and offline/error state. It selects the newest non-historical
animal by default and refreshes every 20 minutes unless `refreshIntervalMs` is changed
in `src/environments/environment.ts`.

The main view includes a MapLibre globe drawn on Esri World Topo tiles (darkened to suit the
display), a blue-to-red trail (cold to latest) of about 15 sampled positions with capture-time
tooltips, a status-aware latest position marker, and an animal information panel. Trail points on
the far side of the globe are hidden. Map attribution remains visible, and historical or stale
markers do not pulse.

The main display includes a swipeable animal selector sorted by latest update. A
Live/Historical toggle sits to the left of the "Filter" card. Live shows animals whose
latest data point is within the last 2 months; all other animals are Historical. The
toggle decides which animals appear in the bottom bar and in the filter. The filter lets
you tick which of those animals appear; only ticked animals are shown and cycled through,
at least one must stay ticked, and the choice is saved in the browser. The information
panel shows each animal's diet, native range and a fun fact when configured. An optional
persisted "Auto-cycle" toggle and an unobtrusive last-refreshed/offline indicator are also
included. Auto-cycling moves to the next visible animal every 30 seconds after 60 seconds
without interaction, and pauses whenever the user touches or otherwise interacts with the
display.

## Movebank credentials

Set credentials only in `backend/.env` (gitignored) or GitHub Actions secrets:

```text
MOVEBANK_USER=username
MOVEBANK_PWD=password
GEMINI_API_KEY=optional-key
```

The client also accepts `MOVEBANK_USERNAME` and `MOVEBANK_PASSWORD`. Never commit the
`.env` file or credentials.