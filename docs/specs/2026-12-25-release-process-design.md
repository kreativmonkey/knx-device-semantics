# Release process — Design

Status: approved by the owner's request · 2026-12-25

## 1. Intent

Releasing must be a single command or a single button, with every gate CI already runs, and
consumers must be able to tell from the version alone whether data or the bundle format changed.
Today a `v*` tag push builds and attaches the bundle, but nothing defines the tag scheme, the
`data_version` comes from the commit date, and there has been no release yet.

## 2. Versions

| What | Scheme | Where |
|---|---|---|
| Release / data | CalVer `YYYY.MM.DD`, optional `.N` (N ≥ 1) for a second release on the same day | Git tag `v<data_version>`, bundle `data_version` |
| Bundle format | SemVer `MAJOR.MINOR.PATCH` | bundle `bundle_version`, `schema/bundle.schema.json` |
| CLI (`kds`) | not published; follows the repository | `pyproject.toml` stays `0.1.0` |

- The tag *is* the data version: the release workflow passes the tag (without `v`) as
  `--data-version`. The `data_version` pattern in the bundle model and schema gains the optional
  `.N` suffix.
- `bundle_version` changes only with the format: MAJOR for breaking changes to the JSON shape,
  MINOR for additive fields, PATCH for clarifications without shape change. A format change is a
  deliberate code change in the same PR as the schema change; release tooling never bumps it.

## 3. Assets per release

- `knx-device-semantics.json.gz` — the bundle (stable name for `releases/latest/download/…`).
- `knx-device-semantics-bundle-v<MAJOR>.json.gz` — the same bytes under a format-pinned name, so a
  consumer can follow new data without silently crossing a breaking format change.
- `bundle.schema.json` — the schema the bundle was validated against.
- `SHA256SUMS` — checksums of the three files above.

## 4. Process

### 4.1 Local: `just release [N]`

1. Refuse unless on `main`, the tree is clean, and `main` equals `origin/main` after a fetch.
2. Compute the tag `vYYYY.MM.DD` from today's UTC date, or `vYYYY.MM.DD.N` when that tag exists
   (next free `N`; an explicit argument overrides).
3. Run `just lint`, `just test`, `uv run kds schema export --check`, `just validate`, and
   `uv run kds build --data-version <version>`.
4. Create an annotated tag with the version and push it. The workflow does the rest.

### 4.2 GitHub: `Release` workflow

Triggers: tag push `v*`, and `workflow_dispatch` (button) which computes the next tag exactly as
4.1 step 2 on `main` and creates it. Steps:

1. Verify the tag matches the CalVer pattern and points at a commit on `main`.
2. Run the same gates as CI.
3. Build with `--data-version` from the tag; validate against the bundle schema.
4. Read `bundle_version` from the built bundle and from the previous release's bundle; if MAJOR
   differs, prepend a "Breaking bundle format change" notice to the release notes.
5. Create the release with generated notes and the assets of §3. Re-running for an existing
   release uploads only missing assets (current behaviour).

### 4.3 Release notes

`.github/release.yml` groups generated notes by PR label: `data` (devices and modules),
`vocabulary`, `format` (bundle or schema), `tooling`, `docs`; unlabeled PRs fall under "Other".

## 5. When to release

No fixed cadence. Release after a merged PR that changes data, vocabulary or format; batching
several merged PRs is fine. A scheduled run is not added: a release should be a decision.

## 6. Documentation

- `RELEASING.md`: the two ways to release, what each gate checks, how to fix a failed release
  (delete the draft release and the tag, fix, release again with the next `.N`).
- README "Use the release bundle": version semantics of §2, the pinned asset name, checksum
  verification.
- AGENTS.md: "Format changes bump `bundle_version` in the same PR; never tag by hand."

## 7. Left to the builder

- Implementation language of the tag computation (a `kds release next-version` subcommand is
  preferred over shell, so it is testable and shared by the recipe and the workflow).
- How the workflow fetches the previous release's bundle.
