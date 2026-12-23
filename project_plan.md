# Animal Tracker: Remaining Work Plan

## Overview

Two items remain before the project is complete:

- **Phase 1: GitHub Pages deployment** (this plan, fully specified).
- **Phase 2: Daily data-update workflow** (planned; Phase 1 has shipped).

Phase 1 must not depend on Phase 2. In Phase 1 the feed under `frontend/public/data/` is committed to
git and deployed as-is. Phase 2 moves the published feed to Pages (see Phase 2 decisions).

## Current state (verified)

- Angular 22 app in `frontend/`, built with `@angular/build:application`. Output is
  `frontend/dist/frontend/browser/`, including the copied `data/` feed.
- `frontend/src/index.html` has `<base href="/">`.
- `frontend/src/environments/environment.ts` and `environment.development.ts` set
  `dataBaseUrl: '/data'`, an **absolute** path. This breaks on a project Pages site, which is served
  from `https://<owner>.github.io/<repo>/`.
- `AnimalDataService.loadJson` in
  `frontend/src/app/services/animal-data.service.ts` builds URLs as `${dataBaseUrl}/${path}`.
- The app has no router routes, so no SPA 404 fallback is needed.
- Node version is in `.nvmrc` (Node 24). Lint, test, and build scripts exist in `frontend/package.json`.
- No `.github/workflows/` directory exists yet.
- `.gitignore` excludes `.env` and `tmp_data/` only, so `frontend/public/data/` is tracked.
- No `project.md` exists in the repo root (see task 1.9).

## Manual steps (repository owner)

1. **Check repository visibility and plan.** GitHub Pages on a *private* repo requires GitHub Pro,
   Team, or Enterprise. On a public repo it is free. If the repo is private on a free plan, make it
   public or stop here.
2. **Enable Pages with the Actions source.** Go to *Settings > Pages > Build and deployment >
   Source* and choose **GitHub Actions**. Do this before the first deploy run.
3. **Confirm the default branch is `main`.** The workflow triggers on `main`. If the branch has a
   different name, tell the agent.
4. **No secrets are needed for Phase 1.** The deploy uses the built-in `GITHUB_TOKEN` through the
   `pages` and `id-token` permissions.
5. **Optional:** set a custom domain under *Settings > Pages*. If you do, the base href in task 1.4
   must become `/`, and the workflow variable must change.
6. **Phase 2 only (later):** add repository secrets under *Settings > Secrets and variables >
   Actions*: `MOVEBANK_USER`, `MOVEBANK_PWD`, and optionally `GEMINI_API_KEY`. Do not add them for
   Phase 1.
All manual steps are done

## Phase 1: GitHub Pages deployment

### Task 1.1: Confirm the build works locally (baseline)

- Run `cd frontend && npm ci && npm run lint && npm test && npm run build`.
- Record any pre-existing failures. Do not fix unrelated ones.
- **Acceptance:** all four commands exit 0, or failures are documented.

### Task 1.2: Make the data URL base-aware

- In `environment.ts` and `environment.development.ts`, change `dataBaseUrl` from `'/data'` to
  `'data'` (no leading slash).
- In `AnimalDataService.loadJson`, resolve the URL against the document base:
  `new URL(`${baseUrl}/${relativePath}`, document.baseURI)`. Keep the cache-busting query
  parameter. Build the `URL` and use `url.toString()` for the request.
- Use one shared helper for URL building if more than one call site needs it.
- **Acceptance:** requests resolve to `<base>/data/animals.json` and
  `<base>/data/positions/<id>.json` with the base taken from `document.baseURI`.

### Task 1.3: Remove other absolute asset paths

- Search `frontend/src` for hard-coded absolute paths such as `/data/`, `/favicon`, or `url(/`.
  Known candidates: `animal-selector.component.ts`, `animal-info-panel.component.ts`, and the
  specs that mention `data/`. Image paths built from `position_file` or the species image field
  must also be relative.
- Update only paths that would break under a sub-path. Leave test fixtures alone unless they assert
  on a URL that changed.
- **Acceptance:** `grep -rn "'/data\|\"/data\|\`/data" frontend/src` returns no matches.

### Task 1.4: Set the base href at build time, not in source

- Keep `<base href="/">` in `index.html` as the dev default.
- In the workflow, pass `--base-href "/${REPO_NAME}/"` where `REPO_NAME` comes from
  `${{ github.event.repository.name }}`. Do not hard-code the repo name.
- **Acceptance:** `dist/frontend/browser/index.html` contains
  `<base href="/animal-tracker/">` when built with that argument.

### Task 1.5: Add the Pages workflow

Create `.github/workflows/deploy-pages.yml`:

- **Triggers:** `push` to `main` with paths `frontend/**` and `.github/workflows/deploy-pages.yml`,
  and `workflow_dispatch`.
- **Permissions:** `contents: read`, `pages: write`, `id-token: write`.
- **Concurrency:** group `pages`, `cancel-in-progress: false`.
- **Build job** (`runs-on: ubuntu-latest`):
  1. `actions/checkout`
  2. `actions/setup-node` with `node-version-file: .nvmrc` and
     `cache: npm` with `cache-dependency-path: frontend/package-lock.json`
  3. `npm ci` in `frontend/`
  4. `npm run lint`, then `npm test`, then `npm run build -- --base-href "/${{ github.event.repository.name }}/"`.
     Pass the base href with a shell variable to avoid quoting problems.
  5. `actions/configure-pages`
  6. `actions/upload-pages-artifact` with `path: frontend/dist/frontend/browser`
- **Deploy job:** `needs: build`, `environment: { name: github-pages, url: ${{ steps.deployment.outputs.page_url }} }`,
  runs `actions/deploy-pages` with `id: deployment`.
- Pin actions to a major version tag. Use the latest major of each action at implementation time.
- **Acceptance:** the workflow passes `actionlint` (or the GitHub UI shows no syntax errors) and the
  run on `main` completes both jobs.

### Task 1.6: Verify the built site under a sub-path

- Build with `--base-href /animal-tracker/`, serve `dist/frontend/browser` under that prefix
  (for example, a temp directory containing `animal-tracker/` and a static server), and open it in
  the browser.
- Check that the map loads, the animal list populates from `data/animals.json`, selecting an animal
  fetches `data/positions/*.json`, and the network tab shows no 404s.
- **Acceptance:** all three checks pass under the sub-path. Remove the temporary serve directory
  afterward.

### Task 1.7: Add or adjust a unit test for URL building

- Add one focused test in `animal-data.service.spec.ts` that asserts the requested URL resolves
  against `document.baseURI` and keeps the cache-busting parameter. Do not test constants.
- **Acceptance:** the test fails on the old `'/data'` behaviour and passes now.

### Task 1.8: Update documentation

- In `README.md`:
  - Replace the statement that the dev server serves the feed "at `/data`" with the new relative
    behaviour.
  - Add a **Deployment** section covering the Pages source setting, the workflow trigger, and
    the fact that the feed is deployed from git.
  - Note that Phase 2 will add secrets; list them there when that work lands.
- **Acceptance:** README matches the actual behaviour.

### Task 1.9: Project notes file

- The planner instructions reference `project.md`, which does not exist. Do not create it as part of
  Phase 1 unless the owner asks. Record Phase 1 decisions in this file instead.

### Phase 1 acceptance (end to end)

- Workflow green on `main`.
- `https://<owner>.github.io/animal-tracker/` loads with data, with no console errors or 404s.
- `npm run lint`, `npm test`, and `npm run build` pass locally.

### Phase 1 decisions

- Baseline (task 1.1) ran on Node 24.15.0 from `.nvmrc`. The default `node` on the machine was v12 and
  fails in the Angular CLI. The existing build warns that the initial bundle is 1.23 MB against a
  1.10 MB budget. That warning is pre-existing and does not fail the build.
- Root-absolute image URLs (starting with `/`) are still passed through unchanged. All feed image paths
  are relative, so this only affects hand-edited data.
- The data base is resolved in `AnimalDataService` with `document.baseURI`. Image paths use the
  shared helper in `frontend/src/app/utils/data-paths.ts`.
- Sub-path check (task 1.6): the build with `--base-href /animal-tracker/` loaded the animal list, the
  positions, and the images under that prefix, with no non-200 responses.

## Phase 2: Daily data-update workflow (planned)

### Phase 2 decisions

- **Schedule:** daily at 06:00 UTC, as a single job (no matrix). The last measured real run took
  about 490 s with 146 requests, well within GitHub-hosted limits.
- **Publishing (option A): Pages is the store.** The daily job restores the current feed and state
  from the live site, merges new fixes, builds the frontend with the feed inside, and deploys to
  Pages. Nothing from the feed or state is committed to `git`.
- **Why not git or releases:** the feed is about 12 MB and changes almost entirely each day, so
  committing it grows the repo quickly. A release-asset store was rejected because its CORS and
  caching behaviour is unverified. Artifacts expire and cannot be read by the site.
- **Failure policy (unchanged):** the update exits non-zero only when every study fails. In that
  case the workflow stops before the build, so the live site keeps the previous data.
- **Fail closed on restore:** if the live feed or state cannot be downloaded, the run stops. It
  must never start from empty state, because that would drop the 60-day history.
- **Hand-edited profiles:** `backend/state/species_profiles.json` stays in git as the seed for
  hand-entered facts (see manual step 2.M4). Automated changes are published to the site only.

### Design

- **Published state.** `slots.json` and `species_profiles.json` are published with the feed under
  `frontend/public/data/state/`. Both change daily, so they can't be committed without recreating
  the repo growth problem. The site copy is the source of truth for each run.
- **Restore step.** `backend/scripts/restore_feed.py` downloads `animals.json`, every referenced
  position and image file, and the state files from `https://<owner>.github.io/<repo>/data/` into
  `frontend/public/data/` and `backend/state/`. It fails if `animals.json` is missing, unless
  `--bootstrap` is given for the first seed run.
- **Single pipeline.** `deploy-pages.yml` runs the daily update (`update` job), then builds and
  deploys (`build` and `deploy` jobs). A scheduled or manual run builds from the artifact the update
  job produced. A push deploy restores the feed from the live site instead. A separate reusable
  workflow was rejected: called workflows run on fresh runners, so the daily update's output would be
  lost, and a restore step would overwrite it with older data.
- **Shared Pages concurrency.** The `pages` concurrency group serialises every run, so a daily run
  and a push deploy never overlap.

### Manual steps (owner) and pause points

- **2.M1 (pause): confirm secrets.** `MOVEBANK_USER` and `MOVEBANK_PWD` must be set (see manual
  step 6). Add `GEMINI_API_KEY` if you want fact drafting. Reply when done.
- **2.M2 (pause, before the seed run): seed run.** Run *Actions > Deploy frontend to GitHub Pages >
  Run workflow* once with `bootstrap` set to true. The first run seeds from the checked-out feed and
  publishes state. Until this runs, push deploys stop at the restore step, because the site has no
  state yet. The site itself stays on the Phase 1 data. Check that the site loads with data, then
  reply so the feed can be untracked (task 2.6).
- **2.M3 (pause, after task 2.6): verify the live site.** Load `https://<owner>.github.io/<repo>/`
  and check the data and browser console. Then trigger a daily run manually and confirm it updates
  the site without a git commit.
- **2.M4 (decided): profile source.** `site_wins`. The daily run restores `species_profiles.json`
  from the live site and overwrites the git copy. Hand edits committed to git do not survive a run.
  The README says so. Hand-edit route to the live copy is still open.
- **2.M5 (after deploy): scheduled-run check.** Confirm the schedule appears under *Actions* in
  the daily workflow. Also check *Settings > Actions* for any "disabled due to inactivity" notice,
  because GitHub can disable scheduled workflows on quiet repositories.

### Tasks

- **2.1 Record decisions.** Done (this section).
- **2.2 Add the restore script. Done.** `backend/src/animal_tracker/movebank_feed/restore.py` and
  `backend/scripts/restore_feed.py`. Everything is downloaded into memory before any write, and
  `animals.json` is written last. Paths outside the feed are rejected.
  - **Acceptance (met):** with `--bootstrap`, the restore keeps the checkout when the site has no
    state yet. Without it, any missing file stops the run. Checked against a local server: the
    fail-closed case and the bootstrap case both leave the working tree unchanged.
- **2.3 Publish state with the feed. Done.** `FeedStore` writes `slots.json` and
  `species_profiles.json` to both `backend/state/` and `frontend/public/data/state/`.
  - **Acceptance (met):** `test_publish_writes_state_to_the_published_copy` passes, and the existing
    update tests still pass.
- **2.4 Pages deploy with restore. Done, merged into 2.5.** The push deploy restores the feed from
  the live site before building (see Design).
  - **Acceptance:** verify the push deploy at 2.M2 and 2.M3.
- **2.5 Daily workflow. Done, in `deploy-pages.yml`.** Triggers: `schedule` (`0 6 * * *`) and
  `workflow_dispatch` with `bootstrap` and `dry_run` inputs. `update`, `build` and `deploy` jobs.
  Secrets are passed as env vars.
  - **Acceptance (met):** `actionlint` passes.
- **2.6 Untrack the published data. Done (commit cf7fd0e, local only).** `frontend/public/data/` and
  `backend/state/slots.json` are untracked and gitignored; files stay on disk. `species_profiles.json`
  stays tracked as the seed copy.
  - **Acceptance (met):** the restore from the live site works locally, and the daily run commits
    nothing to git.
- **2.7 Tests. Done.** `backend/tests/test_movebank_feed_restore.py` covers the file list, the
  restore, fail-closed on missing feed or state, bootstrap, and unsafe paths.
- **2.8 Documentation. Done, except the untracking note.** `README.md` covers the daily run, the
  restore step, the data layout, and deployment. The "Data" bullet describes the end state, which
  is reached after 2.6.
- **2.9 Dry run.** Trigger the daily workflow with `dry_run` set to true. Confirm it runs the update,
  skips the deploy, and reports no failures.
- **2.10 Phase 2 acceptance (end to end).**
  - The daily workflow is green on `main` both on schedule and on manual dispatch.
  - The live site updates after a daily run with no commit on `main`.
  - A push to `frontend/**` redeploys the site with the current data.
  - `npm run lint`, `npm test`, `npm run build`, and the backend `ruff check` and `pytest` pass.

## Risks

- **Private repo + free plan:** Pages will not deploy (manual step 1).
- **Bundle budget:** the production build has a 1.30 MB initial-bundle error budget. The feed is
  not bundled, so it should not affect the budget, but check on the first build.
- **Lost state on restore failure:** if the restore silently produces empty state, the next daily
  run would drop all history. The restore must fail closed (task 2.2).
- **Scheduled workflow disabled:** GitHub can disable scheduled workflows on quiet repositories
  (manual step 2.M5).
- **Pages overlap:** a daily run and a push deploy must not overlap. The shared `pages`
  concurrency group prevents this (see Design).
