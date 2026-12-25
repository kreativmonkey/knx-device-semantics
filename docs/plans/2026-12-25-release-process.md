# Release Process Implementation Plan

> **For agentic workers:** Implement task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command (`just release`) or one button (`workflow_dispatch`) publishes a CalVer
release with the bundle, a format-pinned copy, the schema and checksums.

**Architecture:** A testable `kds release next-version` subcommand computes the tag; the justfile
recipe and the GitHub workflow both call it. The workflow passes the tag as `--data-version`.

**Tech Stack:** Python 3.12 via `uv run` in `nix develop`, pytest, GitHub Actions, `gh`.

**Spec:** `docs/specs/2026-12-25-release-process-design.md`

## Global Constraints

- English everywhere; two-space indentation, double quotes, 100-char lines; Ruff E/W/F/I/UP/B/SIM/RUF; strict Pyright.
- Tag pattern: `v` + `YYYY.MM.DD` with optional `.N`, N ≥ 1; data_version regex `^[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[1-9][0-9]*)?$`.
- Date is UTC.
- Release tooling never changes `bundle_version`.
- Actions stay pinned by commit SHA as in the existing workflows.
- Gates: `just lint`, `just test`, `uv run kds schema export --check`, `just validate`, `just build`.

## Review Focus

- Two releases on one day: second gets `.1`, third `.2` — test in Task 1.
- Tag exists only remotely (not fetched): recipe fetches tags before computing — Task 2 recipe step.
- Dirty tree or `main` behind `origin/main`: recipe refuses with a clear message — Task 2.
- Re-run of the workflow for an existing release: uploads only missing assets — Task 2.
- Previous release missing (first release ever): breaking-format check is skipped, not failed — Task 2.

---

### Task 1: Version computation and data_version suffix

**Files:**
- Create: `tools/kds/src/kds/release.py`, `tools/kds/src/kds/commands/release.py`
- Modify: `tools/kds/src/kds/cli.py` (register subcommand), `tools/kds/src/kds/build.py:59` and `tools/kds/src/kds/bundle.py` (data_version pattern), `schema/bundle.schema.json` via `kds schema export`
- Test: `tools/kds/tests/test_release.py`

**Interfaces:**
- Produces: `next_version(today: datetime.date, existing_tags: Iterable[str]) -> str` returning e.g. `"2026.12.25"` or `"2026.12.25.1"` (no `v`); CLI `kds release next-version [--date YYYY-MM-DD]` reads `git tag --list 'v*'` and prints `v<version>`.

- [ ] **Step 1: Write failing tests** `test_first_release_of_day` (`next_version(date(2026,12,25), []) == "2026.12.25"`), `test_second_and_third_release_same_day` (`["v2026.12.25"] → "2026.12.25.1"`, `["v2026.12.25","v2026.12.25.1"] → "2026.12.25.2"`), `test_ignores_other_days_and_non_calver_tags` (`["v2026.12.24", "v1.0"] → "2026.12.25"`), `test_bundle_accepts_suffixed_data_version` (build model with `"2026.12.25.1"` validates; `"2026.12.25.0"` is rejected).
- [ ] **Step 2: Run** `uv run pytest tools/kds/tests/test_release.py -v` — expect FAIL.
- [ ] **Step 3: Implement** `next_version`, the subcommand, and the pattern change in both bundle models; regenerate schemas with `uv run kds schema export`.
- [ ] **Step 4: Run** the test file and `uv run kds schema export --check` — expect PASS.
- [ ] **Step 5: Commit** `feat: compute CalVer release versions`.

### Task 2: Recipe and workflow

**Files:**
- Modify: `justfile` (add `release *n` in group `release`), `.github/workflows/release.yml`
- Create: `.github/release.yml`

**Interfaces:**
- Consumes: `kds release next-version`.

- [ ] **Step 1: Recipe** — refuse unless branch is `main`, `git status --porcelain` empty, and `HEAD == origin/main` after `git fetch --tags origin`; version from `next-version` (or `v<today>.<n>` if given); run all gates with `--data-version`; `git tag -a <tag> -m "Release <tag>"`; `git push origin <tag>`.
- [ ] **Step 2: Workflow** — triggers `push: tags: ["v*"]` and `workflow_dispatch`. Dispatch job computes the tag on `main`, creates and pushes it (needs `contents: write`), then the publish job runs on that tag. Publish job: verify pattern and `git merge-base --is-ancestor $GITHUB_SHA origin/main`; run gates; build with `--data-version ${tag#v}`; validate against schema; copy to `knx-device-semantics-bundle-v<MAJOR>.json.gz`; copy `schema/bundle.schema.json`; write `SHA256SUMS`; fetch previous release's bundle with `gh release download` (skip if none) and prepend a breaking-change notice when MAJOR differs; create release with `--generate-notes` or upload missing assets (keep current idempotent logic).
- [ ] **Step 3: `.github/release.yml`** — categories `data`, `vocabulary`, `format`, `tooling`, `docs`, then `*` as "Other".
- [ ] **Step 4: Verify** — `just --dry-run release` shows the steps; `actionlint` (add to `flake.nix` devShell if missing) passes on both workflows; run the publish build steps locally with `--data-version 2026.12.25` and check the four assets and `sha256sum -c SHA256SUMS`.
- [ ] **Step 5: Commit** `ci: release with one command or one button`.

### Task 3: Documentation and PR

**Files:**
- Create: `RELEASING.md`
- Modify: `README.md` ("Use the release bundle"), `AGENTS.md` (one line under golden rules)

- [ ] **Step 1:** Write per spec §6. README links `RELEASING.md`, explains CalVer vs `bundle_version`, the pinned asset URL `https://github.com/<owner>/<repo>/releases/latest/download/knx-device-semantics-bundle-v2.json.gz`, and checksum verification.
- [ ] **Step 2:** Run all gates.
- [ ] **Step 3: Commit** `docs: describe the release process`, push the branch, open a PR against `main`. The PR body lists the labels to create (`data`, `vocabulary`, `format`, `tooling`, `docs`) — do not create them.
