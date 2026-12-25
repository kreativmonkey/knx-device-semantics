# Releasing KNX Device Semantics

Release after merging changes to data, vocabulary or the bundle format. You can group
several pull requests in one release. There is no scheduled release.

## Prepare the release

Label merged pull requests so GitHub can group the generated notes. Use `data` for
devices and modules, `vocabulary` for vocabulary changes, `format` for the bundle or
schema, `tooling` for tools and `docs` for documentation. Other entries appear under
**Other**.

The tag records the UTC release date. The first release on 25 December 2026 is
`v2026.12.25`, followed by `v2026.12.25.1`, then `v2026.12.25.2`. Both release paths
use `kds release next-version` to find the first free tag. The bundle's `data_version`
is the tag without the leading `v`.

Change `bundle_version` in the same PR as a format change and regenerate the schema
with `uv run kds schema export`. Bump MAJOR for breaking JSON changes, MINOR for
additive fields and PATCH for clarifications that leave the shape unchanged. Release
automation preserves this version. The unpublished CLI follows the repository and
keeps its own package version.

## Choose one release path

- **GitHub** — Open **Actions → Release → Run workflow**, select `main` and run it.
  The workflow selects a version, runs the gates and validates the built bundle
  against its schema before creating and pushing the annotated tag. A failed
  check leaves the version available for another run.
- **Local** — Start on a clean `main` matching `origin/main`. Run the following commands
  with push access to the repository.

  ```sh
  nix develop
  uv sync --locked
  just release
  ```

  The recipe fetches tags, checks that the commits match and runs the local gates
  before pushing an annotated tag. The push starts **Release**. Use `just release 2`
  to select today's `.2` explicitly if that tag is free. Never tag by hand.

## Checks and publication

The workflow checks the tag syntax, calendar date and commit ancestry on `main`.
It runs the local gates on the selected commit. For a tag push, this is the
tagged commit. For a manual run, this is the commit on `main` at dispatch time.

| Gate | What it checks |
| --- | --- |
| `just lint` | Ruff rules, formatting and strict Pyright types |
| `just test` | The pytest suite |
| `uv run kds schema export --check` | Committed schemas match the models |
| `just validate` | Catalog rules, including reference and activation checks |
| `uv run kds build --data-version <version>` | The validated catalog packs into a compressed bundle with the tag's data version |

The workflow validates the decompressed JSON against the bundled schema. It publishes
the [four release assets](README.md#use-the-release-bundle) with generated notes. When
the previous published bundle has a different major version, the notes start with
**Breaking bundle format change**. The first release skips this comparison.

## Recover from failure

Check the failed step in **Actions → Release**. If a local check failed before tagging,
fix the cause and retry. For a transient workflow failure, re-run the failed jobs.
For an existing release the workflow uploads only missing assets. Verify the checksums
and publish the draft if GitHub left it in draft state.

If the tagged content needs correction before publication, delete the failed draft
and its tag on GitHub. Remove any matching local tag, merge the fix into `main` and
sync your checkout. Use the next unused suffix for a same-day retry, for example
`just release 1` after a failed unsuffixed release. Leave published releases intact
and ship corrections under a new version.
