# Contributing KNX device semantics

Enter the development shell with `nix develop`, then run `uv sync --locked`. The
[contributor rules](AGENTS.md) define the source formats, naming, vocabulary and validator rules.
Keep your ETS product files in the ignored `local/` directory.

## Walk through the worked example

The fictional [relay entry](examples/M-FFFF/0001-example) uses application `0001`, version
`10`. Its fingerprint ties `CH-1`, `O-10_R-1` and `P-1_R-1` to a small, hand-written
test application. The profile sets the native parameter to `1`, activating the
`contact-output` block and satisfying `input.push-button-raw`. The worked example also
includes one virtual-button module with a mode-specific communication-object reference.

To see the scaffolding step, generate an entry from the fixture.

```sh
mkdir -p local/walkthrough
uv run kds scaffold tools/kds/tests/fixtures/M-FFFF_A-0001-10-ABCD.xml \
  --app M-FFFF_A-0001-10-ABCD --variant example --root local/walkthrough
```

Open `local/walkthrough/devices/M-FFFF/0001-example/` and compare the comments with the
worked example. Read full help text in `local/walkthrough/local/scaffold/`. In the
repository, validate the worked example against the shared catalog and build the bundle.

```sh
uv run kds validate examples/M-FFFF/0001-example
uv run kds build
```

## Add a real application

1. Confirm the full application ID and choose a stable variant slug. Update the standard
   vocabulary when the source `knx_master.xml` changes.
2. Run `uv run kds scaffold <source> --app <full-id> --variant <variant>`. Add
   `--channel <relative-id>` to limit the local scaffold comments for a large device.
3. Fill in the usable blocks and profiles. Check roles against the standard first, then reuse
   the existing extensions and generic profile types. Use the fingerprint to check relative
   IDs, DPTs and parameter domains. Use a channel or module scope for a specific instance,
   or `scope: {application: true}` for application-wide settings and devices without channels.
   Record the evidence with an appropriate verification level and source.
4. Delete generated scaffold comments and inspect the diff for manufacturer material.
5. Run `just validate`, `just build`, `just lint` and `just test` before opening a PR.
   Describe the application versions covered and the evidence for the semantics.

For a firmware update, fingerprint the new version and run `kds diff` against a covered
version. Review the reported changes and provisionally add the new version to `application.yaml`.
Validate both versions with the shared YAML and retain the new version only if validation passes.
Use `gzip -dc` to inspect a fingerprint.
With the same product archive and arguments, add `--check` to compare the stored gzip bytes.
An alternate build can share a version through `compatible_build_hashes` when the expanded
fingerprint records match. Verify both sources with `--check` and preserve the canonical file.
[Firmware instructions](AGENTS.md#extend-firmware-coverage)

For reuse across native ETS module instances, select the exact instance path, including any
nested submodule segments. Use include `activation_conditions` when the module depends on a
shared hardware or layout setting. Check that the generated profiles preserve that setting
through prerequisites. [Module instructions](AGENTS.md#reuse-a-module)

Review R05 by separating missing ETS typing from a declared subtype difference. An existing
equivalence applies to the listed role only. New equivalences need a rationale and a public
source. Preserve evidence for objects whose DPT is absent. [DPT equivalences](vocab/dpt-equivalences.yaml)

For a second build with the same version, keep the canonical fingerprint. Add the
second build hash under that version in `compatible_build_hashes` in `application.yaml`.
Run `kds fingerprint --check` with the second build's archive and application ID.
Keep the hash only if the check confirms that the expanded fingerprints agree.
Recheck the compatible builds when the canonical fingerprint changes.
