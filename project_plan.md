# Animal Tracker – Project Plan

Source: [project_description.md](./project_description.md). Each task is sized for one small agent session, is numbered, lists its dependencies, and has measurable acceptance criteria ("Done when").

## Ground rules for every task

- Follow the structure in the description: `backend/`, `frontend/`, `data/`, `.github/workflows/`.
- Clean, readable code; no hardcoded values (use config/constants); reuse helpers; comments only for complex logic.
- Never commit secrets. Movebank credentials come from environment variables / GitHub Secrets only.
- Backend never depends on Angular; map code never depends on the data provider.
- Update [README.md](./README.md) whenever a task changes how to run or use the project.
- Each task finishes with its linters/tests passing (`ruff` + `pytest` for backend; `ng lint`/`ng test`/`ng build` for frontend).

## Assumptions / decisions

1. Hosting: **GitHub Pages** (one artifact containing the Angular build + `data/`), which satisfies the "one consistent deployment" requirement. Cloudflare Pages is an optional later swap.
2. The existing [backend/pyproject.toml](./backend/pyproject.toml) lists unrelated dependencies (fastapi, uvicorn, rapidfuzz, send2trash, pyinstaller). Task 2 replaces them; the backend is a batch pipeline, not a server.
3. Python 3.10+ is kept (matches the existing config). HTTP via `httpx` or `requests`; validation via `pydantic`.
4. Status thresholds (Recent / Stale / Historical) are configurable per animal with global defaults (default: Recent ≤ 3 days, Stale ≤ 30 days, otherwise Historical; `Historical` can also be forced via config).
5. Data feed is the contract between backend and frontend. It is defined once in Task 3 and mirrored in the frontend models in Task 14.
6. Auto-cycling is off by default.
7. `animals.json` fields: those in the example record plus `status`, `source`, `distance_km`, `image_credit`, `fetched_at`.

---

## Phase 0 – Research (must complete before committing to animals)

### Task 1: Investigate available marine tracking data
- **Status:** Partly done. See [docs/data-sources.md](./docs/data-sources.md). Six archival (Historical) individuals across six species were verified from the open Movebank Data Repository. No live (Recent) animal or shark was found, and the live Movebank API needs a Movebank account (open item).
- **Depends on:** none
- **Do:** Using the Movebank public API/docs (and a Movebank account if needed), find publicly downloadable studies containing marine animals (sharks, turtles, whales, dolphins, seals, etc.). If too few, identify other legitimate documented-API providers (e.g. OBIS-SEAMAP, WildlifeComputers, Ocearch only if its terms/API permit). Do not scrape undocumented APIs. Write findings to `docs/data-sources.md`.
- **Output:** a table of ≥ 10 candidate individuals: study ID, individual ID, species, animals given name (if possible), license/terms, most recent fix date, number of fixes, update frequency, whether download needs login/licence acceptance, image source + licence.
- **Done when:**
  - ≥ 3 species and ≥ 5 individuals are marked "selected" with reasons; each has ≥ 30 positions and public, automatable access verified by an actual successful request (include the exact request used).
  - Terms of use of each source are quoted/linked, and image licences are noted.
  - Any individual with no recent data is flagged as a Historical candidate.
  - The feasibility of Movebank auth in a non-interactive GitHub Action is explicitly documented.

---

## Phase 1 – Backend foundations

### Task 2: Scaffold the Python package
- **Depends on:** none
- **Do:** Create `backend/src/animal_tracker/{collectors,models,services}/`, `main.py`, `backend/tests/`. Rewrite `pyproject.toml` deps (`pydantic`, `httpx`; dev: `pytest`, `pytest-httpx`/`respx`, `ruff`), keep ruff config, add a console entry point `animal-tracker`.
- **Done when:** `uv sync` (or pip install -e) succeeds; `animal-tracker --help` runs; `ruff check` and `pytest` (with one smoke test) pass.

### Task 3: Define data models and the JSON contract
- **Depends on:** 2
- **Do:** Pydantic models: `Position(timestamp, latitude, longitude)`, `Animal` (fields per assumption 7), `TrackingStatus` enum (`recent|stale|historical`). Validate lat ∈ [-90, 90], lon ∈ [-180, 180], timestamps are timezone-aware UTC. Document the schema in `docs/data-contract.md` and export JSON Schema files to `data/schema/`.
- **Done when:** unit tests cover valid and invalid records; serialising the models reproduces the examples in the project description (ISO‑8601 `Z` timestamps); the schema docs exist.

### Task 4: Configuration file for animals
- **Depends on:** 1, 3
- **Do:** Create `backend/config/animals.yaml` (or JSON) listing each selected animal: id, display name, species, source, source-specific identifiers, image URL/credit, optional status thresholds, optional `force_historical`. Add a loader with validation and global defaults (`settings.py`).
- **Done when:** the loader rejects duplicate ids, missing fields, and invalid thresholds (tested); contains all animals selected in Task 1.

### Task 5: Collector interface and Movebank collector
- **Depends on:** 3, 4
- **Do:** Define an abstract `Collector` (`fetch(animal_config, since) -> list[Position]`). Implement `MovebankCollector` with authentication from env vars (`MOVEBANK_USERNAME`, `MOVEBANK_PASSWORD`), handling the licence-acceptance flow documented in Task 1, CSV parsing, sorting, and removal of invalid fixes. Add a collector registry keyed by `source`.
- **Done when:** tests against recorded fixture responses (no network in tests) verify parsing, `since` filtering, auth failure, empty response, and HTTP errors raising a typed `CollectorError`; no credentials in the repo.

### Task 6: Additional collector(s) (only if Task 1 required them)
- **Status:** N/A. Task 1 verified Movebank live and Movebank Data Repository access; no additional provider is required.
- **Depends on:** 5
- **Do:** Implement one collector per extra provider using the same interface. Skip this task (mark N/A) if Movebank alone covers the selection.
- **Done when:** same criteria as Task 5, plus registry entry.

### Task 7: Position history service
- **Depends on:** 3
- **Do:** Load existing `data/positions/<id>.json`, merge new positions, deduplicate on timestamp (and identical coordinates), sort chronologically, and write atomically. Never delete previously stored positions. Optionally cap stored points per animal by config via down-sampling older points only.
- **Done when:** tests prove: duplicates are dropped; old data is retained when the new batch is empty or a source failed; output is sorted; timestamps reflect the tracking time, not the run time; interrupted writes do not corrupt the file.

### Task 8: Status and distance services
- **Depends on:** 3
- **Do:** `compute_status(last_timestamp, now, thresholds, force_historical)` and `compute_distance_km(positions)` using the haversine formula, handling antimeridian crossings (±180° longitude), ignoring implausible jumps (configurable max speed) and zero/one-point histories.
- **Done when:** tests cover status boundaries (exactly at each threshold), forced historical, antimeridian crossing, a single point (0 km), and a known-distance sample within 0.5 % of the expected value.

### Task 9: Pipeline orchestration (`main.py`)
- **Status:** Complete.
- **Depends on:** 4, 5, 7, 8
- **Do:** For each configured animal: fetch → merge → compute status/distance → write `data/positions/<id>.json`; then write `data/animals.json`. If one animal's/source's fetch fails, log it, keep prior data, continue with the others, and exit non-zero only if every source fails or the output is invalid. Add `--data-dir`, `--dry-run`, `--now` options. Validate output against the schemas before writing.
- **Done when:** an integration test with mocked collectors verifies: normal run, one failing source (prior data preserved), all failing (non-zero exit), and idempotency (two runs with the same input produce byte-identical files except `fetched_at`). Running it against real data for the selected animals produces valid files committed under `data/`.

### Task 10: Seed data and images
- **Status:** Complete.
- **Depends on:** 9
- **Do:** Generate the initial real `data/` output. Add animal images (licence-compatible, resized, e.g. ≤ 800 px, WebP/JPEG) under `data/images/` or the frontend assets, with credits in `animals.json`.
- **Done when:** every animal has an image, a credit/licence line, and ≥ 30 positions; total `data/` size is documented and < 10 MB.

---

## Phase 2 – Frontend

### Task 11: Scaffold the Angular app
- **Status:** Complete.
- **Depends on:** none
- **Do:** Create `frontend/` using Angular (latest stable), standalone components, strict TypeScript, signals. Install PrimeNG, PrimeIcons, MapLibre GL JS. Configure a dark custom theme (CSS variables for navy palette, accent colours, typography) in a global stylesheet. Add `environment`/config for the data base URL and the refresh interval.
- **Done when:** `ng build`, `ng lint`, `ng test` pass; the app serves a blank themed page; the PrimeNG theme is applied only where used.

### Task 12: Frontend models and data service
- **Status:** Complete.
- **Depends on:** 3, 11
- **Do:** TypeScript interfaces matching the contract (`Animal`, `Position`, `TrackingStatus`). `AnimalDataService` using `HttpClient` to load `animals.json` and per-animal position files lazily, with cache-busting/`no-cache` handling and a typed error result.
- **Done when:** unit tests (HttpTestingController) verify the happy path, a 404, malformed JSON, and that positions load only when requested.

### Task 13: Application state store (signals)
- **Status:** Complete.
- **Depends on:** 12
- **Do:** A `TrackerStore` with signals: `animals`, `selectedAnimalId`, `positions`, `lastRefreshed`, `isOffline/error`. Select a featured animal by default (the most recent non-historical animal; configurable). Periodic refresh (15–30 min, configurable) that preserves the selection and keeps the last good data on failure.
- **Done when:** tests (fake timers) verify: default selection, selection retained after refresh, last good data retained after a failed refresh, `lastRefreshed` updated only on success.

### Task 14: Map component
- **Status:** Complete.
- **Depends on:** 11
- **Do:** A `MapComponent` wrapping MapLibre. Inputs: positions array, latest position, status. Features: muted navy ocean style (a free vector/raster source with attribution, defined in one style config file), trail line with a fading gradient for older points (line-gradient or segmented opacity), highlighted/pulsing marker for the latest position (pulse reduced or disabled for Stale/Historical), `flyTo`/`fitBounds` on animal change, handles antimeridian-crossing trails, no heavy controls, map instance created once and sources updated rather than recreated.
- **Done when:** the component renders without console errors in a browser against sample data; changing inputs updates the layers without re-creating the map (verified by a test spy or manual check); attribution visible; works with touch pan/zoom.

### Task 15: Information panel and status badge
- **Status:** Complete.
- **Depends on:** 12
- **Do:** Components `AnimalInfoPanel` and `StatusBadge`. Show photo, name, species, status (Recent/Stale/Historical with distinct subtle colours and wording that never implies "live" for old data, e.g. "Last seen 12 days ago"), latest lat/lon, formatted last recorded timestamp, optional distance, source, image credit. Hide missing optional fields cleanly.
- **Done when:** component tests verify each status renders its label/class, missing image/distance fallback, and relative-time wording for each status.

### Task 16: Animal selector
- **Status:** Complete.
- **Depends on:** 12
- **Do:** A horizontally swipeable/scrollable list of animal cards (PrimeIcons or thumbnails, name), with a visibly active item, ≥ 44 px touch targets, and a "Back to featured" control.
- **Done when:** component tests verify selection emits the id, the active state, and the reset action; manual check shows swipe scrolling works with touch emulation.

### Task 17: Main layout and composition
- **Status:** Complete.
- **Depends on:** 13, 14, 15, 16
- **Do:** Compose the page as in the concept image: header (title, animal name/species, status badge), map taking ~70–80 % of the height, info row, selector. Responsive for 10.1" tablet (landscape and portrait, ~1280×800 and 800×1280) and other touch sizes; full-screen kiosk-friendly (no scrollbars, no text selection, safe-area handling). Show "last refreshed" and an unobtrusive offline indicator. Optional settings dialog (PrimeNG Dialog) for auto-cycle toggle and interval.
- **Done when:** with the seeded data, selecting an animal updates the map and the panel; the map occupies 70–80 % of the viewport in both orientations (screenshot check at 1280×800, 800×1280, 1920×1080); no horizontal overflow; Lighthouse accessibility score ≥ 90.

### Task 18: Auto-cycle and offline robustness
- **Status:** Complete.
- **Depends on:** 17
- **Do:** Optional auto-cycling after an inactivity period (off by default, persisted in `localStorage`, paused on touch). Offline handling: keep showing the last data, display the offline indicator and the last-refreshed time; resume on reconnect. Optionally add an Angular service worker to cache the app shell and last data.
- **Done when:** tests verify cycling starts only when enabled, stops on interaction, and resumes after inactivity; simulating offline in dev tools keeps the UI populated with the indicator shown, and it recovers when back online.

---

## Phase 3 – Automation and deployment

### Task 19: CI workflow
- **Depends on:** 9, 17
- **Do:** `.github/workflows/ci.yml` for pull requests: backend `ruff` + `pytest`; frontend install, lint, test, build.
- **Done when:** the workflow passes on a PR and fails when a test is deliberately broken.

### Task 20: Scheduled collection and atomic deploy
- **Depends on:** 10, 19
- **Do:** Single workflow (`collect-data.yml` that includes the deploy job, or `deploy.yml` invoked via `workflow_call`) triggered by `schedule` (every 6–12 h), `workflow_dispatch`, and pushes to `main`. Steps: run the collector with Secrets; commit updated `data/` back to the repo only if it changed (so history persists between runs); build Angular; copy `data/` into the build output; upload one Pages artifact; deploy with `actions/deploy-pages`. Use a `concurrency` group to prevent overlapping runs and `permissions` minimised. If the collector fails entirely, still deploy the previous data or fail without deploying a half-state.
- **Done when:** a manual run succeeds end to end; the deployed site loads both the app and `/data/animals.json` from the same deployment; a run with invalid credentials leaves the previously deployed data intact; secrets are not printed in the logs.

### Task 21: Caching and freshness
- **Depends on:** 20
- **Do:** Ensure the tablet gets fresh data: the frontend requests data JSON with a cache-busting query or `cache: 'no-cache'`; document Pages' cache headers (GitHub Pages cannot set custom headers; a Cloudflare `_headers` file can) and handle accordingly.
- **Done when:** after a new deployment, the tablet/browser reflects the new `last_updated` within one refresh interval without a manual hard reload (verified and documented).

---

## Phase 4 – Finish

### Task 22: Documentation
- **Depends on:** 20
- **Do:** Update [README.md](./README.md): project overview, screenshot, architecture/data-flow diagram, prerequisites, local backend run (`animal-tracker`), local frontend run, adding a new animal (config + image), required GitHub Secrets and Pages setup, status thresholds, tablet kiosk setup tips (full-screen Chrome/Samsung Internet, keep-awake, auto-launch), troubleshooting.
- **Done when:** a new person can follow the README from clean clone to a running local app and to a deployed site without other help.

### Task 23: Final acceptance check on a tablet
- **Depends on:** 20, 21, 22
- **Do:** Load the deployed site on a 10.1" tablet (or emulation at 1280×800) and walk through the checklist below.
- **Done when (all must be true):**
  - [ ] Opens straight to a featured animal with trail, latest-position highlight, name, species, status and last update.
  - [ ] ≥ 5 animals across ≥ 3 species, all with real data, all selectable by touch.
  - [ ] Old data is labelled Stale/Historical and never described as live.
  - [ ] Selection survives a data refresh; the map doesn't reload or flicker.
  - [ ] Offline: last data is kept and the offline state is indicated.
  - [ ] A scheduled collector run updates the site with no manual steps; a failed source doesn't lose data.
  - [ ] No credentials in the repo or frontend bundle (`git grep` and bundle search).
  - [ ] Ongoing cost is £0.

---

## Dependency overview

```
1 ─┬─> 4 ─┬─> 5 ─> 6
   │      │
2 ─> 3 ───┼─> 7 ─────┐
          └─> 8 ─────┼─> 9 ─> 10 ─┐
        5,7,8 ───────┘            │
11 ─> 12 ─> 13 ─┐                  ├─> 20 ─> 21 ─┐
11 ─> 14 ───────┼─> 17 ─> 18       │  └─> 22 ────┴─> 23
12 ─> 15 ───────┤                  │
12 ─> 16 ───────┘     9,17 ─> 19 ──┘
```

Phases 1 and 2 can run in parallel after the contract (Task 3) is agreed; the frontend can use hand-written sample data matching the contract until Task 10 lands.

## Risks

| Risk | Mitigation |
|---|---|
| Too few public, recent marine datasets | Task 1 first; allow Historical animals; add other providers (Task 6) |
| Movebank licence acceptance blocks automation | Verified in Task 1; fall back to other sources/studies |
| Frontend/data out of sync | Single atomic Pages artifact (Task 20) |
| Stale data presented as live | Status service + wording rules (Tasks 8, 15) + acceptance check |
| Repo growth from committed data | Size cap/down-sampling (Task 7), size noted in Task 10 |
| Map tile terms/cost | Use a free source with attribution; style isolated in one config file (Task 14) |
