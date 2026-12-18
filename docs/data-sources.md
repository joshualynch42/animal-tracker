# Data sources and selected animals (Task 1 findings)

> **Project decision (2026-12-18): the animal does not need to be marine. Prefer animals with recent (live) data.** Use the **live Movebank API (Source B)** and the "Live candidates" table as the primary source, and treat the Source A archival animals as optional Historical extras. Ignore the "marine only" framing elsewhere in this file. No further source searching is needed.

Research date: 2026-12-18. Every URL and number below was fetched and verified during the research unless marked **UNVERIFIED**.

## Key findings

1. **The Movebank Data Repository (MDR) is open.** Its datasets can be downloaded as CSV over plain HTTPS. No login, API key or licence-acceptance step is needed, and most datasets are CC0. This is the only source that was verified end to end.
2. **All MDR data is archival.** The newest fixes in the selected datasets are from 2013–2019. They must be shown as **Historical**, never as live.
3. **The live Movebank API (`direct-read`) needs an account.** Every unauthenticated call returned `401`, including requests for public studies. With an account (verified 2026-12-18) it works: 1,015 studies were downloadable, and both CC0 and CC BY studies could be downloaded with no human interaction (see Source B). **But almost no marine megafauna is live.** No shark, whale, seal or turtle study has fixes from the last 2 years except one single loggerhead (last fix 2024-07-25). The only studies with fixes in the last few days are **gulls** (see "Live candidates").
4. **No great white or whale shark data was found.** MDR searches for sharks returned no results. OCEARCH has no documented API or terms page (`api.ocearch.org` returns 403), so it must not be used without written permission.
5. The data is real, but the display is a look back at past journeys, not live tracking. The frontend must label it that way (Historical) and must not shift dates to fake recency.

## Source A: Movebank Data Repository (verified, archival extras only)

- Site: https://datarepository.movebank.org (DSpace 8.1).
- Terms: each item has a licence field, noted per dataset below. The general terms are linked from https://github.com/movebank/movebank-api-doc/blob/master/README.md. Cite the DOI for each dataset.
- Auth: none.
- Search (JSON): `https://datarepository.movebank.org/server/api/discover/search/objects?size=20&dsoType=ITEM&query=<term>`
- Item metadata, including the licence (`dc.rights`) and DOI: `https://datarepository.movebank.org/server/api/core/items/<uuid>`
- File list: follow `_links.bitstreams` on the item's `ORIGINAL` bundle (`/core/items/<uuid>/bundles`).
- Download the CSV: `https://datarepository.movebank.org/server/api/core/bitstreams/<bitstream-uuid>/content`. The URL redirects, so follow redirects. Files are 0.15–24 MB.
- Request used to verify (returned 200 and valid CSV):
  `curl -L "https://datarepository.movebank.org/server/api/core/bitstreams/ff4e0556-ddd6-49c7-8bb1-d5af9107984a/content"`
- CSV columns used: `timestamp` (`YYYY-MM-DD HH:MM:SS.mmm`, UTC), `location-lat`, `location-long`, `individual-local-identifier`, `individual-taxon-canonical-name`. Many files also have `visible`, and some have `algorithm-marked-outlier` or `manually-marked-outlier`. Drop rows with empty coordinates, `visible=false` or a marked outlier.
- Some files hold many individuals (group by `individual-local-identifier`). Identifiers are unique within a study only.
- Because the data never changes, the collector does not need to poll. The pipeline should download once, extract the chosen individuals and commit the result. Re-downloading on every scheduled run is unnecessary.

## Source B: Movebank live API (verified with an account)

- Endpoint: `https://www.movebank.org/movebank/service/direct-read?entity_type=<study|individual|event>&study_id=<id>`
- Docs: https://github.com/movebank/movebank-api-doc/blob/master/movebank-api.md
- Auth: HTTP Basic auth (`Authorization: Basic ...`) with a Movebank account. Locally the credentials are in `backend/.env` (gitignored) as `MOVEBANK_USER` and `MOVEBANK_PWD`. In GitHub Actions store them as secrets with the same names. Never put them in code or logs. The `.env` has spaces around `=`, so the loader must strip keys and values.
- List studies you can download: `entity_type=study&i_have_download_access=true&attributes=id,name,taxon_ids,license_type,timestamp_last_deployed_location,number_of_individuals,number_of_deployed_locations`. This returned 1,015 studies (175 KB of CSV).
- List individuals: `entity_type=individual&study_id=<id>` (default attributes). Use `id`, `local_identifier`, `nick_name`, `taxon_canonical_name`, `timestamp_end` (last fix) and `number_of_events`. Unknown attribute names cause a 500 error.
- Get recent fixes for one animal: `entity_type=event&study_id=<id>&individual_id=<numeric individual id>&sensor_type=gps&timestamp_start=<yyyyMMddHHmmssSSS>&attributes=timestamp,location_long,location_lat,visible`. **Use `individual_id` (the numeric id).** `individual_local_identifiers` and `individual_ids` were silently ignored and returned every individual. Add `visible` to filter out hidden or outlier points.
- Licence flow (works unattended, verified on a CC BY study): CC0 studies return data straight away. Other licences return an HTML licence page (status 200, no CSV content type). Take the MD5 of the whole page body, then repeat the same request with `&license-md5=<md5>` using the same session cookie (`http.cookiejar` or `requests.Session`). Terms only need accepting once per account per study, but doing it on every run is harmless.
- Alternative auth: token via `?service=request-token`, then `&api-token=<token>`.
- Keep requests small: always send `timestamp_start` and `individual_id`. One full study can hold millions of fixes (DELTATRACK has 16 million).

## Selected animals (all verified downloadable, all Historical)

Fix counts include all rows with coordinates. Expect fewer after dropping outliers. All have ≥ 30 positions.

| Id (suggested) | Species | MDR dataset (uuid) | Licence | Individual | Fixes | Date range | Bitstream uuid |
|---|---|---|---|---|---|---|---|
| `sperm-whale-001` | Sperm whale (*Physeter macrocephalus*) | Sperm whales Gulf of Mexico 2011-2013 FastLoc GPS (`a6f0c2e4-4ed5-446b-9238-48ea138e4b27`), doi:10.5441/001/1.44cb3946 | CC0 | `2003GoM-Pma-00843` | 1525 | 2013-07-10 → 2013-08-21 | `ff4e0556-ddd6-49c7-8bb1-d5af9107984a` |
| `blue-whale-001` | Blue whale (*Balaenoptera musculus*) | Blue and fin whales Southern California 2014-2015 Argos (`4bd42b30-98f4-473d-b931-4c13b4ed3481`), doi:10.5441/001/1.98f5r6d0 | CC0 | `2015CA-Bmu-00838` | 626 | 2015-07-07 → 2015-08-02 | `715d54f1-08ee-45eb-98a7-92c24026ae59` |
| `fin-whale-001` | Fin whale (*Balaenoptera physalus*) | same dataset as the blue whale | CC0 | `2015CA-Bph-05654` | 354 | 2015-07-17 → 2015-08-02 | `715d54f1-08ee-45eb-98a7-92c24026ae59` |
| `humpback-whale-001` | Humpback whale (*Megaptera novaeangliae*) | Australia's east coast humpback whales (`7fb8ee56-cb2d-4c4c-9456-166fc8e3ee6d`), doi:10.5441/001/1.294 | CC0 | `88741` | 3246 | 2008-11-02 → 2009-04-04 | `aca1254b-7574-4677-a4d0-5fc23415859f` |
| `loggerhead-turtle-001` | Loggerhead turtle (*Caretta caretta*) | Oceanic loggerhead turtles, Mediterranean (`9500806c-2712-4906-99d3-64a46c1f877b`), doi:10.5441/001/1.1f1h87r8 | CC0 | `244` | 1896 | 2016-11-04 → 2017-06-08 | `cd8fe255-d496-4a55-b6c6-e6953562386d` |
| `green-turtle-001` | Green turtle (*Chelonia mydas*) | Green turtles, Chagos Archipelago (`df53968d-4bcc-4dd7-9bb6-8358378836ec`), doi:10.5441/001/1.313 | CC0 | `52223` (GPS file) | 3644 | 2018-07-09 → 2019-07-28 | `f6a7d086-a4e3-434f-bbce-6ba9022543e3` |

That is 6 individuals across 6 species (5 genera). It meets the ≥ 5 individuals and ≥ 3 species target.

### Reserves (same files, same licences)

- Sperm whale `2013GoM-Pma-05640` (1407 fixes), blue whale `2015CA-Bmu-05650` (521), blue whale `2014CA-Bmu-05650` (393).
- Loggerhead `242` (1857), loggerhead `SZN140` (1080).
- Green turtle `52202` (3282), green turtle `52214` (3197).
- Humpback `96386` (2676).

### Other candidates (not selected)

| Candidate | Why not selected |
|---|---|
| Reef manta rays, Indonesia (`0425c92c-f157-4f92-88f1-f40de2e0405f`, doi:10.5441/001/1.626) | CC BY-NC 4.0 (non-commercial). Fine for a personal gift, but credit is required. Possible later addition. |
| Grey seals, Sable Island (`1a65b7b8-0773-4165-9d3a-93f35f98230e`, doi:10.5441/001/1.910p0c20) | CC0, but the file is 23 MB and was not analysed. |
| Fin whales, Gulf of California 2001 (`c21cdd71-8a0c-4123-86bd-8fae2055b2ed`) | CC0, small (147 KB) and very old. Not analysed. |
| Antarctic blue whale tags (`c220cb60-f186-4239-afaf-74c3906eec38`) | Deployment details only, no tracks. |
| OCEARCH sharks | No documented API or terms. Do not scrape. Contact OCEARCH for permission if sharks are wanted. |
| SEATURTLE.ORG, Wildlife Computers Portal | Not investigated beyond identifying them. Wildlife Computers needs API keys. |

## Images (not yet sourced)

Not done in this task. Suggested approach: Wikimedia Commons photos with a CC0, CC BY or CC BY-SA licence for each species. Record the author, licence and URL in the animal config's `image_credit`. Do not use photos from the dataset papers or from OCEARCH.

## Live candidates (Movebank, verified 2026-12-18)

Studies in the account's 1,015 downloadable set whose last fix is recent. None is a shark, whale, seal or turtle.

| Study (id) | Taxon | Licence | Individuals | Last fix | Notes |
|---|---|---|---|---|---|
| DELTATRACK herring gulls and lesser black-backed gulls (`1258895879`) | *Larus fuscus*, *L. argentatus* | CC0 | 99 | 2026-12-18 | Verified: downloaded events for lesser black-backed gull `5417006` ("Arvin", id `1774067789`), last fix 2026-12-12. Many migrate from the North Sea to West Africa, which makes good trails. |
| MEDGULL Antwerpen Mediterranean gulls (`1609400843`) | *Ichthyaetus melanocephalus* | CC0 | 20 | 2026-12-18 | Not individually checked. |
| Armenian gulls (`4194049025`) | *Larus armenicus* | CC0 | 40 | 2026-12-17 | Not individually checked. |
| Black-headed gull PP382 (`278258431`) | *Chroicocephalus ridibundus* | CC BY | 49 | 2026-12-18 | Needs the licence flow. |
| Brandt's cormorant, Salish Sea (`3066962629`) | *Phalacrocorax penicillatus* | CC0 | 30 | 2026-01-01 | Would show as Stale or Historical. |
| Emperor penguins, Southern Ocean (`1322558986`) | *Aptenodytes forsteri* | CC BY | 48 | 2025-02-14 | Verified with the licence flow (1,655 fixes since Jan 2025). Historical. |
| STRETCH MOANA KAI loggerhead (`4247144513`) | *Caretta caretta* | CC0 | 1 | 2024-07-25 | Only recent turtle. 106 fixes, Historical. |
| Other 2022–2023 studies | Manatee, harbour seal, gannets, Humboldt penguin, reef manta | mixed | – | 2022–2023 | All Historical. See the study list query above to rerun. |

**Recommended live set:** pick 5+ individuals from the CC0 gull studies (DELTATRACK, MEDGULL, Armenian gulls), choosing individuals whose `timestamp_end` is within the last few days and with at least 30 fixes. Add a black-headed gull (CC BY) if another species or study is wanted. Select individuals at implementation time with `entity_type=individual` (see Source B) and store their numeric ids in the animal config. Keep one or two archival animals from Source A for variety and Historical status.

## Open items

- Choose the exact live individuals (one query per study, see Source B). Source images later.
- Sharks and other marine megafauna are out of scope for now.

## Notes for later tasks

- **Task 4 (config):** the animal config needs a source type for static CSV (`movebank_repository` with a `csv_url`, `individual_id` column filter) as well as live `movebank` (study id, individual id).
- **Task 5 (collector):** build the live Movebank collector (Source B) and one for the repository CSVs (Source A). Credentials come from `MOVEBANK_USER` and `MOVEBANK_PWD`, which differ from the names in the plan (`MOVEBANK_USERNAME`, `MOVEBANK_PASSWORD`). Use the names in `.env` and update the plan and README to match.
- **Task 8 (status):** live gulls should resolve to Recent and archival animals to Historical with default thresholds.
- **Attribution:** show the dataset DOI and licence in each animal's `source` or credit field.
