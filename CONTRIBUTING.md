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
   and initializes the subset fingerprint for a new version with `derived_activation: true`.

   ```sh
   uv run kds scaffold local/your-device.knxprod \
     --app M-FFFF_A-0001-10-ABCD --variant example
   ```

2. **Reuse existing mappings.** Search with `uv run kds functions switch` or
   `uv run kds functions --domain light --lang de-DE`. Verify each `# suggest:`
   comment against ETS before choosing a function, point and side. Add the application, semantics and profile YAML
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
   just build
   just lint
   just test
   ```

5. **Open a PR.** Follow the [PR checklist](.github/pull_request_template.md). Commit the
   referenced subset fingerprint alongside the authored YAML. OpenKNX (`M-00FA`)
   publishes its full fingerprint. Keep product files and manufacturer text, including
   generated scaffold comments, out of Git.

## Describe physical outputs

Add these optional fields only with evidence from ETS or the cited manual.
Leave unresolved facts out and keep manufacturer object names local.

- On a block, list other supported functions in `alternative_functions`, for
  example `[energy.socket]` on a general-purpose `light.switch` relay. Each ID
  must be known, unique and different from `function`. Every mapped point must
  exist in each alternative, including inherited points. Check the actual load
  and mode. Shared points alone do not prove compatibility.
- For a physical output without an ETS channel, give its blocks the same
  application-local `output`, such as `motor-2`. Verify the object numbers and
  activation for every version. Separate paired modes from independent loads.
- Set `central: true` on a verified central block or an include whose selected
  blocks all serve a central function. Keep the ETS `channel` wherever known,
  including when central and individual commands share it. A central block
  cannot have an `output`. Verify scope from object names or documentation.

Set `output` on a block or its include. A module can use `output: motor-{n}`
or a selector such as `output: $motor` bound through `instance_bindings`.
An include can also supply one value per instance, for example
`output: [motor-1, motor-1, null, motor-2]` for four refs in ETS order.
A null entry leaves the output unknown. Include fields apply to every selected
block. For mixed central and individual refs, split the include into disjoint
instance ranges with the same alias and put `central: true` on the central
range. Keep the existing instance numbers and object refs.

## Walk through the worked example

The fictional [relay entry](examples/M-FFFF/0001-example) uses application `0001`, version
`10`. Its fingerprint ties `CH-1`, `O-10_R-1` and `P-1_R-1` to a small, hand-written
test application. The profile sets the native parameter to `1`, activating the
`contact-output` block and satisfying `input.push-button-raw`. The worked example also
includes one virtual-button module with a mode-specific communication-object reference.
The contact publishes `input.button/state` on the actuator side. The virtual
button consumes it on the control side.

```yaml
verification: inferred
blocks:
  - id: contact-output
    function: input.button
    side: actuator
    channel: CH-1
    when: {all: [{param: P-1_R-1, in: [1]}]}
    datapoints:
      - {com_object: O-10_R-1, point: state}
```

Use a datapoint `side` to override a block default. A datapoint `when` adds a
condition to the block guard. For a detector that switches lighting through a
master, see the [master and slave example](AGENTS.md#presence-master-and-slave).

To see the scaffolding step, generate an entry from the fixture.

```sh
mkdir -p local/walkthrough/vocab
cp vocab/{domains,functions}.yaml local/walkthrough/vocab/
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
Use a channel or module scope for a specific instance, or `scope: {application: true}`
for application-wide settings and devices without channels. Update the standard
vocabulary when the source `knx_master.xml` changes.

The published subset keeps the refs that the expanded semantics and profiles use, the
selectors their ETS activation depends on, and the channel and module identities needed
for expansion. OpenKNX (`M-00FA`) publishes the full fingerprint. CI reads fingerprints
from the repository and reports missing or unused subset records through R22.

For applications using derived activation, select the exact ETS references for
each block. The fingerprint supplies their visibility. Use an authored `when`
where a visible reference changes its meaning with a parameter value. R08 uses
settled parameter values after ETS assignments and withholds a failing preset. Bind the
concrete selectors in the module include. An include can select named `blocks`
from a shared module and specify the firmware `versions` that use its selectors.
Use profile prerequisites to preserve existing shared settings and prove that
the configured references are visible after the profile's writes.

Apply the relevant `library/families.yaml` checklist to each covered version.
Record `covered` after mapping the feature, `not_present` when the product lacks
the feature, and `{open: <reason>}` for a known review gap.

For a firmware update, generate the full fingerprint for each version with `kds fingerprint`
and run `kds diff` against the application directory. Review the reported changes and
provisionally add the new version to `application.yaml`.
Check the shared mappings against ETS activation for both builds, then validate both versions
in the combined entry and regenerate the published subset for the new version.
Use a separate product or layout variant if the shared mappings cannot
apply. A fingerprint-only entry can retain that version's identity while its semantics are pending.
Use `gzip -dc` to inspect a fingerprint.
With the same product archive and arguments, add `--check` to regenerate the published
fingerprint and compare its gzip bytes.
Before declaring an alternate build, use `kds fingerprint --compare <canonical-source>`
with the alternate source. The command checks the canonical fingerprint, compares the full expanded
records and normalized ETS activation facts, and prints the evidence for the version and build
hash. Add that evidence to `compatible_build_hashes`. Check each source with `--check` and repeat
the comparison after replacing the canonical fingerprint. [Firmware instructions](AGENTS.md#extend-firmware-coverage)

For native ETS module instances, select the ModuleDef or slot and bind local KO and
parameter refs. For regular flat IDs, bind a series with its first ref, count and
numeric stride. Use explicit selectors for irregular entries and review the R23 count
during validation. Repeated profiles can share a preset definition and supply an instance
and native settings per row. [Module and profile syntax](AGENTS.md#reuse-a-module)

Use `activation_conditions` for hardware or layout visibility in legacy mappings
and `profile_prerequisites` for preset-only checks. An `instance_count_param` applies
to a module instance and preserves the user's count when a profile is applied.

`kds build` writes `dist/knx-device-semantics.json.gz`. The 3.0 bundle shares
templates across applications. Its Python reader expands the bindings and
returns concrete blocks and profiles. [Release reader](README.md#use-the-release-bundle)

Review R05 by separating missing ETS typing from a declared subtype difference. A sourced
equivalence applies within the listed semantics file or local block and only to its
selected ref. A native ref can cover the same function in repeated ETS module instances.
Use a full ref pattern for a stable numbering template. Verify the ETS mode and provide
a rationale and public source for the function. Preserve evidence for objects whose DPT
is absent. [DPT equivalences](vocab/dpt-equivalences.yaml)
