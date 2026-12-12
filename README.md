# KNX Device Semantics

KNX Device Semantics is a tool-neutral database of channel functions, communication-object
roles, parameter mappings and ready-made configuration profiles. It supplies fallback
metadata for application programs whose manufacturer provides no semantics.

The bundle contains 328 application versions from seven manufacturers. Its 317 MDT versions
cover all 232 entries in the current inventory, the two retained owner versions and 83
additional older versions distributed in the same ETS archives. Of the 83, 54 share their
product variant and 29 have fingerprint-only entries for different products or layouts. All MDT versions have an assigned family checklist across
18 families. [MDT coverage plan](docs/plans/2026-12-11-mdt-family-coverage.md)

## Use the release bundle

Download `knx-device-semantics.json.gz` from GitHub Releases and pin the release you
ship. The gzip payload is JSON with a semantic `bundle_version` and a date-based
`data_version`. Validate the decompressed JSON against the schema from the same
release. [Bundle JSON Schema](schema/bundle.schema.json)

Format 2.0 stores shared block and profile templates at the top level and instance
tables in each application. Python consumers can load either a 2.0 gzip bundle or
a 1.x JSON bundle with the same API. The reader returns the expanded 1.2 view for a
2.0 bundle.

```python
from kds.bundle import load

bundle = load("knx-device-semantics.json.gz")
```

Find an application by its manufacturer ID, four-digit application number and two-digit
version. These hexadecimal codes are strings. Before applying a profile, verify that
the local build hash equals `hash` or is listed in `compatible_build_hashes` for that
entry. The expanded blocks and profiles contain concrete relative refs. A reviewed
application also publishes its family and firmware feature coverage. [Worked example](examples/M-FFFF/0001-example)

In the expanded view, `activation.refs` maps block IDs to expression indexes.
An absent block ID in that table means the block is inactive. A null
`activation` identifies an older fingerprint. Evaluate the expression against
current ETS parameter values and apply any authored block `when` as an additional
condition. [Bundle format and expressions](docs/specs/2026-12-10-knx-device-semantics-design.md#65-release-bundle)

## Build and contribute

```sh
nix develop
just validate
just build
```

The build writes `dist/knx-device-semantics.json.gz`. See [CONTRIBUTING.md](CONTRIBUTING.md)
for a walkthrough and [AGENTS.md](AGENTS.md) for the complete contribution rules.

Tooling uses the [MIT license](LICENSE). Authored catalog data and the fictional
example use CC0 1.0. Files under `devices/*/*/fingerprints/` contain interoperability
facts derived from manufacturer product data. Those files are provided for matching
only and carry no CC0 grant. [Data licence](LICENSE-DATA)

Fingerprints are reproducible gzip files. Module templates, regular flat sequences and
shared enum lists are stored once. Published fingerprints cover the references
used by the catalog and their activation dependencies. OpenKNX publishes full
fingerprints. Run `kds fingerprint` to generate a full fingerprint under `local/devices/`
and `kds fingerprint --subset` to regenerate the published fingerprint.
Use `kds fingerprint --check` with the matching
product archive to verify the canonical file or a declared compatible build. Alternate builds
carry evidence that binds their ETS activation facts to the reviewed canonical fingerprint.
Whole-application profiles use
`scope: {application: true}`. For applications with configurable module repeats, match the
bundle's relative instance IDs against active objects in the local project.


To review feature absence claims locally, generate full fingerprints and run
`uv run python -m kds.coverage_audit`. It reports reachable candidates selected
by role vocabulary, DPT or object names. A match calls for review because a DPT
can serve several unrelated functions.
