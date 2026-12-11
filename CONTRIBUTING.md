# Contributing KNX device semantics

Enter the development shell with `nix develop`, then run `uv sync --locked`. The
[contributor rules](AGENTS.md) define the source formats, naming, vocabulary and validator rules.
Keep your ETS product files in the ignored `local/` directory.

## Add your own device

The catalog grows one owned device at a time. Contribute the functions and
versions you can verify for a device you use.

1. **Scaffold from your own `.knxprod`.** Save it under `local/`, identify the full
   ETS application ID, and choose a short product variant. Substitute your values
   in the example. Scaffold stores the full working fingerprint under `local/devices/`
   and initializes the subset fingerprint for a new version.

   ```sh
   uv run kds scaffold local/your-device.knxprod \
     --app M-FFFF_A-0001-10-ABCD --variant example
   ```

2. **Reuse existing mappings.** Add the application, semantics and profile YAML
   under `devices/`. Reuse an existing [module](modules/) where the ETS layout and
   active references match. Choose types from the [profile library](library/profiles.yaml)
   and record how you verified the mapping. Cite a public product or application source.
3. **Fill the family checklist.** In `application.yaml`, choose an applicable `family`
   from `library/families.yaml`. Under `coverage`, mark every feature for each covered
   version `covered`, `not_present`, or `{open: <reason>}`. If there is no matching
   family definition, mention the gap in the PR and describe what you verified.
4. **Validate and generate the subset.** Run these commands from the repository
   root. Repeat the subset command with the source and full ID for each affected version.

   ```sh
   uv run kds validate --full devices/M-FFFF/0001-example
   uv run kds fingerprint local/your-device.knxprod \
     --app M-FFFF_A-0001-10-ABCD --variant example --subset
   uv run kds validate
   ```

5. **Open a PR.** Follow the [PR checklist](.github/pull_request_template.md). Commit only
   the referenced subset fingerprint alongside the authored YAML. Keep product
   files and manufacturer text, including generated scaffold comments, out of Git.

This workflow depends on the
[derived-activation branch](https://github.com/kreativmonkey/knx-device-semantics/tree/kreativmonkey/kds-derived).
Use a checkout that includes its family checklist, local full validation and subset writer.
The published subset keeps referenced communication objects and parameters, their ETS
activation selectors, and channel and module identities required for expansion. R22 checks
this subset. The branch has a separate full-fingerprint exception for OpenKNX (`M-00FA`).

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

## Application and firmware details

Add `--channel <relative-id>` to limit local scaffold comments for a large
device. Use the fingerprint to check relative IDs, DPTs and parameter domains.

For a firmware update, fingerprint the new version in a local working copy and run `kds diff`
against a covered version. Apply the same referenced subset requirement to the published
fingerprint. Review the reported changes and provisionally add the version to `application.yaml`.
Check the shared mappings against ETS activation for both builds, then validate both versions
in the combined entry. Use a separate product or layout variant if the shared mappings cannot
apply. A fingerprint-only entry can retain that version's identity while its semantics are pending.
Use `gzip -dc` to inspect a fingerprint.
With the same product archive and arguments, add `--check` to compare the stored gzip bytes.
Before declaring an alternate build, use `kds fingerprint --compare <canonical-source>`
with the alternate source. The command checks the canonical fingerprint, compares the expanded
records and normalized ETS activation facts, and prints the evidence for the version and build
hash. Add that evidence to `compatible_build_hashes`. Check each source with `--check` and repeat
the comparison after replacing the canonical fingerprint. [Firmware instructions](AGENTS.md#extend-firmware-coverage)

For reuse across native ETS module instances, select the exact instance path, including any
nested submodule segments. Use `$key` bindings for slots, channels, object refs or
application parameters. List bindings follow the include's instance range. Use
`activation_conditions` for hardware or layout settings that control ETS visibility, and
`profile_prerequisites` for preset-only checks. An `instance_count_param` adds a
per-instance visibility condition and a prerequisite that preserves the user's count. [Module instructions](AGENTS.md#reuse-a-module)

Review R05 by separating missing ETS typing from a declared subtype difference. A sourced
equivalence applies within the listed semantics file or local block and only to its
selected ref. A native ref can cover the same function in repeated ETS module instances.
Use a full ref pattern for a stable numbering template. Verify the ETS mode and provide
a rationale and public source for the function. Preserve evidence for objects whose DPT
is absent. [DPT equivalences](vocab/dpt-equivalences.yaml)
