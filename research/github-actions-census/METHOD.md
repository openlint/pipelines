# Spectral in GitHub Actions — pipeline field study

A corpus of **real public GitHub repositories that run [Spectral](https://github.com/stoplightio/spectral) to lint APIs inside a `.github/workflows/` pipeline**, plus a characterization of *how* each one uses it. Raw material for guidance on how pipelines should run API linting.

Collected 2026-07-03 and expanded the same day to 1,005 repositories; a second expansion on 2026-07-16 brought the corpus to 1,087 (`stats_out.json`). The findings below are for the first 1,005. Scripts are in `scripts/`.

## What's here

| File | What it is |
|------|-----------|
| `corpus.md` | Human-readable list of all 1,005 repos → primary workflow file |
| `corpus.json` | Same, machine-readable (repo, url, all matched workflow paths) |
| `dataset.json` | **The enriched dataset** — every repo characterized across 18 dimensions (invocation, triggers, ruleset source, pinning, fail behavior, SARIF, maturity score, …). Sorted by maturity desc. |
| `stats_out.json` | Aggregate rollups used below |
| `workflows/` | The raw fetched workflow YAML for all 1,005 confirmed repos (`owner__repo.yml`) |
| `workflows-excluded/` | The 377 repos that matched a search fingerprint but failed content classification (see below) — kept for audit, not counted in the corpus |
| `dropped_false_positives.json` | Why each excluded repo was dropped |
| `characterize.py` | Parser that produced `dataset.json` from `workflows/` + `corpus.json` (re-runnable) |
| `classify.py` | Content classifier that separates genuine Stoplight Spectral usage from false positives (re-runnable) |
| `corpus_v1_405.json` | The original first-pass corpus, kept for provenance/diff |
| `raw.jsonl` / `fetchlist.tsv` | Raw GitHub code-search hits from the original first pass |

## How it was collected

Two passes, both via GitHub code search (`gh search code` / raw `search/code` API), scoped to `path:.github/workflows`, deduped by repo (forks excluded by search):

**Pass 1 (405 repos):** targeted fingerprints — `stoplightio/spectral-action`, `@stoplight/spectral-cli`, `spectral lint`, `npx @stoplight/spectral`, `stoplight/spectral`, filename matches.

**Pass 2, comprehensive expansion (→1,382 raw, 1,005 confirmed):** added the umbrella keyword `spectral` scoped to `.github/workflows`, which alone matches ~1,436 files — over GitHub's 1,000-results-per-query cap. Partitioned by **byte size** (`size:<600`, `600..1000`, `1000..1600`, `1600..3000`, `>3000`) so every partition query stayed under the cap, each pulled via the raw paginated `search/code` API (the `gh search code` CLI wrapper doesn't reliably parse inline `size:` qualifiers — a gotcha worth remembering). Also added `spectral:oas`, `spectral:asyncapi`, `spectral-owasp` fingerprints.

**Content classification (1,382 → 1,005):** the bare `spectral` keyword sweep pulled in false positives — most notably **[SpectralOps](https://spectralops.io)**, an unrelated secrets/credential-scanning product with its own "Spectral Scan" CLI, plus assorted repos where "spectral" was just part of an unrelated project/org name (astronomy spectral-analysis tools, a `SpectralChain` blockchain project, etc.). `classify.py` keeps a repo only if its workflow file contains either a strong Stoplight signal (`stoplight`, `@stoplight/spectral`, `spectral-cli`, `spectral-action`, `spectral lint`, `.spectral.yaml`, etc.) or the bare word "spectral" **plus** API-context (`openapi`, `asyncapi`, `swagger`, `oas`, `arazzo`) — while hard-excluding anything carrying a `spectralops`/`SPECTRAL_DSN` signal. 377 repos were excluded this way; spot-checked, this looks clean.

**Rate limits, for next time:** GitHub code search is capped at 10 req/min (resets every 60s) — the sweep scripts poll `gh api rate_limit` and self-pace against it, so re-running is just a matter of launching the script; it'll take as long as it takes and not error out. Core REST (file content fetches) is 5,000/hour, essentially never the bottleneck at this scale (1,382 fetches used ~28% of an hourly budget).

**Caveat / still a floor, not absolute ceiling:** 1,005 is comprehensive relative to GitHub's code-search index, but that index itself has known gaps (very large files, some old content, indexing lag on recent pushes) and only covers repos GitHub has indexed for search. Detection is heuristic — `characterize.py`'s dimension regexes are directional (the `other` bucket — 210 repos — is where the invocation method wasn't cleanly matched: composite/reusable-workflow calls, indirection through Makefiles/npm scripts, etc.). Treat percentages as directional, not exact.

## Headline findings (n = 1,005)

Validated at 2.5x the original sample size — every ratio from the first pass held within a couple points, which is a good sign the pattern is real and not a sampling artifact.

- **63% run Spectral with default/implicit rules** — 633/1,005 have **no custom ruleset** (`spectral:oas`/`spectral:asyncapi` only). 372 (37%) supply their own: 339 explicit, 25 in a dedicated ruleset dir, **8 pull a remote/shared org ruleset**.
- **The CLI dominates, not the Action.** ~621 invoke the Spectral CLI (494 install `spectral-cli` globally, 59 `npx`, 68 bare `spectral lint`); only **215 use `stoplightio/spectral-action`**.
- **Version pinning is poor.** Of 215 `spectral-action` users: **101 float on `@latest`**, 98 use a version tag, **only 14 pin by commit SHA** (mongodb/openapi is still the cleanest example).
- **67% lint on pull requests** (676/1,005). ~33% only run on push/post-merge — governance *after* the merge, not before.
- **Only 22% path-filter** the trigger (226/1,005) to the spec/ruleset dir. The rest re-lint on unrelated changes.
- **Security rules are a minority** — 144/1,005 (14%) reference OWASP/security rulesets.
- **SARIF → GitHub code-scanning is rare** — 34/1,005 (3.4%). reviewdog 10, PR-comment/step-summary 70.
- **13% are advisory-only** (`continue-on-error: true`) — Spectral runs but never gates the merge.
- **No exemplar does it all.** On the 8-point maturity heuristic, the distribution still peaks at 2–3; the ceiling is **6/8**, reached by just 2 repos (`rabateA30/BluePrintGenerator_v2.0`, `yhsomani/startup`) out of 1,005. **Nothing scores 7 or 8.** This gap is the blueprint opportunity — confirmed, not a fluke.

Maturity histogram (score → repos): `0:43  1:140  2:375  3:277  4:132  5:36  6:2`

## Pattern taxonomy (blueprint fuel)

| Dimension | Mature pattern (with real example) | Common / weak pattern |
|---|---|---|
| Invocation | `spectral-action` for native PR annotations; CLI when custom reporting is needed | — |
| Triggers | `pull_request` + `push` with `paths:` scoped to spec dir **and the ruleset file** — `mongodb/openapi`, `huggingface/dataset-viewer`, `openfoodfacts/openfoodfacts-server` | `on: [push]`, all branches, no path filter — `OpenBanking-Brasil/areadesenvolvedor-fase1`, `bcgov/api-specs` |
| Ruleset | Dedicated dir (`tools/spectral/`, `.config/spectral/`); **remote shared ruleset** — `teamdigitale/dati-semantic-backend` pulls Italy's national `italia/api-oas-checker` | Default `spectral:oas` only (63% of corpus) |
| Scope | Lint only changed files via `tj-actions/changed-files` + PR comment — `vtex/openapi-schemas` | Glob everything every run |
| Layering | Separate jobs per concern — `geobeyond/fastgeoapi` runs an OAS3 job **and** an OWASP Top-10 security job with a `$GITHUB_STEP_SUMMARY` report | Single style pass |
| Pinning | `spectral-action@<40-char SHA>` — `mongodb/openapi` | `@latest` (101 repos) |
| Fail behavior | Action fails the build on error (real gate) | `continue-on-error: true` — advisory only (134 repos) |

## Notable API programs in the corpus

MongoDB, Paystack, VTEX, HuggingFace, Whispir, Entur, Camunda, CamaraProject (14 repos), Open Banking Brasil, Italia / teamdigitale / PagoPA (national API guidelines), bcgov, HMCTS (UK courts, 22 repos), bundesAPI (German government, 32 repos — the single largest cluster), FOLIO (9 repos), Eclipse Tractus-X, GA4GH, OpenFoodFacts, adewg/ICAR (livestock data standard), maykinmedia + VNG-Realisatie (Dutch government/municipal APIs), cowprotocol.

(`api-evangelist` (12) is the researcher's own organization; `stoplightio` (4) is the vendor — both excluded/flagged as non-representative when reading owner-concentration stats.)
