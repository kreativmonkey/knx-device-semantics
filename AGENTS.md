# KNX Device Semantics contributor rules

This repository describes what KNX application channels, communication objects and parameters mean.
It also supplies ready-made channel configurations called profiles. Consumers can use this data when
a manufacturer supplies no semantics. The standalone `kds` CLI reads local ETS data, validates
contributions, and builds the release bundle.

## Golden rules

- Write IDs, names, descriptions, documentation and commit messages in English. Add optional
  translations under language codes such as `de-DE`. Keep the English fields populated.
- Use relative application element IDs such as `O-10_R-1`, `P-1_R-1`, `CH-1` and `MD-1`.
  Strip the full application ID and its following underscore from each element ID.
- Write the application number and version as quoted uppercase hexadecimal strings of four and two
  digits respectively, for example `"A012"` and `"55"`. The fingerprint records the full
  application ID and build hash.
- Place device entries in `devices/<manufacturer>/<number>-<variant>/`. Use a short product
  variant slug and put it in `application.yaml`. Keep one fingerprint per covered version under
  `fingerprints/<version>.json.gz`. A number can have several product variants with disjoint versions.
- Commit the referenced subset for each version. Keep full fingerprints under the mirrored
  `local/devices/` tree. OpenKNX (`M-00FA`) publishes full fingerprints.
- Keep tooling standalone and MIT-licensed. Production code has no xknxeditor dependency. Data
  under `vocab/`, `library/`, `devices/`, `modules/` and the fictional worked example is CC0-1.0,
  except for the matching fingerprints under `devices/*/*/fingerprints/`.
- Run Python commands through `uv run` inside `nix develop` and recurring commands through `just`.
  Python uses two-space indentation, double quotes, a 100-character line limit, Ruff rules
  E/W/F/I/UP/B/SIM/RUF and strict Pyright. Type public functions.

## Add your own device

1. Scaffold from your own `.knxprod`. Keep it in ignored `local/`. Identify the
   full application ID and choose a variant that identifies the product across versions.

   ```sh
   nix develop
   uv sync --locked
   uv run kds scaffold local/your-device.knxprod \
     --app M-FFFF_A-0001-10-ABCD --variant example
   ```

   Replace the fictional ID and variant. The tool also accepts unencrypted `.knxproj`
   and bare application XML. Use `--channel` to limit local stubs. Scaffold stores the full
   fingerprint under `local/devices/` and initializes the subset for a new version.
   Keep the scaffolded `derived_activation: true` so R08 checks presets against ETS
   visibility and settled assignments.
2. Add the authored YAML under `devices/`. Reuse existing [family modules](modules/) with
   verified ETS selectors and [library profiles](library/profiles.yaml) that match the required
   points and sides. Cite the source and evidence. Follow the [worked example](examples/M-FFFF/0001-example)
   and [source schemas](schema/) for file structure.
3. Fill the family checklist in `application.yaml`. Set `family` to the applicable ID in
   `library/families.yaml`. Mark every feature for each covered version in `coverage` as
   `covered`, `not_present`, or `{open: <reason>}`. Note a missing family definition in the PR.
4. Validate the full local data, regenerate the published subset for each affected version,
   then validate the repository. Run the [build and test recipes](justfile).

   ```sh
   uv run kds validate --full devices/M-FFFF/0001-example
   uv run kds fingerprint local/your-device.knxprod \
     --app M-FFFF_A-0001-10-ABCD --variant example --subset
   uv run kds validate
   just build
   just lint
   just test
   ```

5. Open a PR using the [PR checklist](.github/pull_request_template.md). Commit the referenced
   subset fingerprint alongside the authored YAML. OpenKNX (`M-00FA`) publishes its full
   fingerprint. Keep the ETS product file and manufacturer text, including generated comments,
   out of Git.

The subset preserves the refs used by expanded semantics and profiles, their activation
selectors, and the channel and module identities needed for expansion. R22 checks for
missing or unused subset records.

Run `uv run kds vocab update` on your local source only when its `knx_master.xml`
has changed since the last vocabulary export. Full `Text` and `FunctionText` remain
in the ignored `local/scaffold/` directory.
The build writes `dist/knx-device-semantics.json.gz`. The bundle schema covers its
decompressed content.
Use `kds validate <path>` from the repository root for a targeted check and run
full validation before opening a PR.

## Vocabulary and source files

Search the [function vocabulary](vocab/functions.yaml) before adding a mapping.

```sh
uv run kds functions blind
uv run kds functions --domain light --lang de-DE
```

1. Reuse an existing function and its points for the same behaviour. Check DPT, flow,
   side and parameter mode. Scaffold suggestions use short names, flags and DPTs.
   Verify each suggestion against ETS and remove generated comments before committing.
2. Add a function only when a real device or module needs it. Choose a lowercase
   `domain.name` with kebab-case segments from the [reviewed domains](vocab/domains.yaml).
   Give it a generic English name, description and points. Each point needs a local
   kebab-case ID, English name, preferred DPT first in `dpt`, and `flow` of
   `control-to-actuator`, `actuator-to-control` or `both`. Use `senders: one` for a
   single permitted sender per group address. The default is `many`.
3. Map each behaviour covered by [the standard](vocab/standard.yaml). Set
   `standard.function_type` and the applicable `standard.actuator` and
   `standard.control` block IDs on the function, and `standard` on each matching
   point. Omit unavailable mappings. Explain similar functions with `distinct_from`.
4. Compose functions with `extends`. A parent ID or a list of IDs is valid.
   For example, `climate.indoor` inherits from both `climate.room-temperature` and
   `climate.humidity`. Keep inherited point IDs and origins. A child may narrow
   DPTs or restrict the number of senders to one.

In `semantics.yaml`, give each block a unique local `id`, a `function`, a `side`
and `datapoints` pairing relative `com_object` IDs with points. Add a channel
when known. The actuator owns a state or measurement. The control side issues
commands or consumes measurements. A datapoint can override its block's side.
For example, a thermostat owns its setpoint and consumes the temperature.

```yaml
verification: inferred
blocks:
  - id: thermostat
    function: climate.thermostat
    side: actuator
    channel: CH-1
    datapoints:
      - {com_object: O-10_R-1, point: setpoint}
      - com_object: O-11_R-1
        point: temperature
        side: control
        when: {all: [{param: P-1_R-1, in: [1]}]}
```

A point with its own `when` requires both the block and the point conditions.
Keep an optional point in its block when only its visibility changes.

### Presence master and slave

A master owns occupancy and accepts slave motion triggers. A slave sends triggers.
Only the master sends the light command. In separate device entries the blocks
can look like these examples.

```yaml
verification: inferred
blocks:
  - id: master
    function: presence.occupancy
    side: actuator
    datapoints:
      - {com_object: O-1_R-1, point: occupancy}
      - {com_object: O-2_R-1, point: trigger}
  - id: automatic-light
    function: presence.light-control
    side: control
    datapoints:
      - {com_object: O-3_R-1, point: switch}
```

```yaml
verification: inferred
blocks:
  - id: slave
    function: presence.occupancy
    side: control
    datapoints:
      - {com_object: O-4_R-1, point: trigger}
```

`presence.light-control` inherits `light.switch/switch` with `senders: one`.
This prevents one detector from turning a light off while another still detects
movement. Its command can pair with a `light.dim` actuator through the same origin.

### Selecting objects and configuring profiles

Several ComObjectRefs can share one object number. Use the ref ETS exposes for the parameter
settings assumed by the block or profile, and add a YAML comment explaining that choice. For
Intesis input 1, `O-120_R-14` is the binary switching ref. ETS uses `O-120_R-16` for dimming
and `O-120_R-76` for blind control.

A block's optional `when` uses one of `all` and `any`, containing clauses with a relative
`param` and `in`, `not_in` or `at_least`. The validator uses explicit profile settings or
matching profile prerequisites to establish whether a clause holds.
A preset can preserve the existing value of a shared selector by using a matching prerequisite.

In `profiles.yaml`, give each profile a unique local `id`, an English `title`, the generic
`implements` ID, and a `scope` for a channel, module instance, or whole application.
Use `scope: {application: true}` for application-wide presets and outputs without channel
or module IDs. Each `set` entry supplies a relative `param` and integer `value`.
Set `provides` to the local block IDs the configured channel implements.
Every required function, side and point must be active after the settings and
ETS assignments take effect. In `library/profiles.yaml`, use generic dotted
lowercase IDs and `requires` entries such as
`{function: light.switch, side: actuator, points: [switch, status]}`.
A child function satisfies a parent requirement through its inherited points.
Every provided block must belong to the
specified scope. Whole-application scope can provide any block in the application.

When an application repeats the same native preset across many instances, give it a
`presets` definition with `implements`, `title` and `verification`. A `profiles` entry
with `preset` supplies the profile `id`, a `scope` and a `set` mapping from parameter
refs to values. If the definition has `module` and a local `block`, the entry can use
the instance number as its scope and derive `provides`. A channel ID can also be used
as scope, with an explicit `provides` list. Use a full profile for per-profile text. Both forms expand before validation and packaging.

## Extend firmware coverage

Generate both full local fingerprints before comparing versions. Update the YAML and generate
the new version's published subset with `kds fingerprint --subset` once the mappings are ready.

```sh
uv run kds fingerprint local/new-version.knxprod --app M-FFFF_A-0001-11-EEEE --variant example
uv run kds diff devices/M-FFFF/0001-example 10 11
```

Substitute the device's IDs and versions. Review added and removed IDs, DPT, flag and parameter
domain changes, and YAML paths reported for removed references. Provisionally add the new version
to `application.yaml`, then validate both versions with the shared semantics and profiles.
Keep the version listed only if validation passes and its ETS activation agrees with the shared
mappings. A version with a different layout can have its own product variant and fingerprint.

Keep one canonical fingerprint per version. Compare a same-version alternate with both local ETS
sources before adding it. The comparison requires matching full expanded fingerprint records and
normalized activation facts. The facts cover dynamic reference paths, guards, repeats, assignments,
parameter defaults, and the size of untyped communication objects.

```sh
uv run kds fingerprint local/alternate.knxprod --app M-FFFF_A-0001-10-BEEF \
  --variant example --compare local/canonical.knxprod
```

Copy the reported version/build mapping into `compatible_build_hashes` in `application.yaml`.
Each build's evidence contains the SHA-256 of the reviewed canonical fingerprint and the shared
activation digest. Run `kds fingerprint --check` for both builds. The canonical build compares
gzip bytes of the regenerated subset. An alternate checks the recorded evidence and the expanded
subset records. OpenKNX runs these checks over its full fingerprint. Reapprove all
alternates after changing the canonical fingerprint. For a build that fails comparison, write its
fingerprint in a separate catalog root for review. Review both builds before deliberately replacing
the published canonical with `kds fingerprint --subset --force`. Then re-run validation and build.

## Reuse a module

Put reusable definitions in `modules/<org>/<module>/`. Its `module.yaml` gives the
`org/module` ID and English name. The semantics and profile files use the same schemas as
device files. Declare a module include and a quoted inclusive instance range in the device's
`application.yaml`. For example, an OpenKNX virtual-button application with eight flattened
buttons can use this include.

```yaml
includes:
  - module: openknx/virtual-button
    instances: "1..8"
    addressing: name_template
```

In that module's semantics, `com_object: "name:BTN_{n}In1"` resolves to the fingerprint name
for each instance, such as `BTN_3In1`. Use relative ID templates for parameters. An optional
datapoint `ref: R-2` selects a specific reference when an object has several. Without a selector,
R16 reports the first chosen reference in ID order as a warning. The [worked example](examples/M-FFFF/0001-example)
includes the [virtual-button module](modules/openknx/virtual-button/semantics.yaml), whose input
selector picks the 1-bit input ref exposed by the profile's raw input mode. Use concrete relative
IDs for application-wide channels such as `CH-BTN`.

Use `{n:02d}` in a relative ID or ref selector when the application pads the instance number
to two decimal digits. Select the ref for the same parameter configuration as the profile.

Use `addressing: offset` when numbers are systematic. A selector such as `O-1_R-1` uses the
object number plus `ko_offset` plus `(instance - 1) * stride`. A parameter selector such as
`P-1` uses `param_offset` and the same stride. Supply a reference suffix when several refs
share a number. With `addressing: module_def`, use `module_def: MD-1` for fixed module slots
`MD-1_M-{n}_MI-1`, or supply an explicit selector such as `MD-1_M-3_MI-{n}` when the fingerprint
contains multiple instances of one slot. Module-relative selectors resolve within the selected
instance. Use an include `alias` when the same reusable module appears in independently
numbered families. The alias forms the expanded block ID prefix and becomes the module ID in
expanded profile scopes. Bind a module selector such as `$dt8-enable` to an application-relative
parameter ref through the include's `parameter_bindings` mapping. Use this for conditions
shared by multiple module instances on the same line. Use `instance_bindings` to supply a
shared selector or a list of concrete selectors ordered by the inclusive instance range.
Bindings for parameters use application-relative refs.

Set a datapoint's `side` in the module's `semantics.yaml` when it differs from the
block default in every include. If the same valve demand point receives commands in
one include and sends them in another, keep the receiving block's `side: actuator`
and add `datapoint_sides: {demand: control}` to the sending include. For a datapoint
with `com_object: $demand`, use the `instance_bindings` key `demand` without the
`$` prefix. This override takes precedence over the datapoint and block sides.

Use an ETS ModuleDef with local KO and parameter selectors when the layout repeats.
`local_parameter_bindings` maps a module's named parameter selector to a native ref in
the selected slot. Use `instance_bindings` with a series for regular flat IDs and slot
IDs. The series uses the format-2 fingerprint's numeric stride convention. For example,
`{first: O-10_R-1, count: 8, stride: [100, 0]}` advances the object number by 100 for
each instance and keeps the ref number fixed. `skip` omits zero-based offsets, and
`repeat` repeats each retained value.

A column can combine series and individual exceptions in order. A segment
`{slots: <slot series or list>, refs: [O-4_R-1, O-4_R-2]}` appends the local refs to
each slot. For a qualified KO selector emitted by such a segment use
`addressing: name_template`. Use a literal list for irregular IDs. R23 reports the
number of explicit entries per application. Every resolved ref must be in the fingerprint
for the covered version.

Bind a block's ETS channel whenever all its refs share one known placement. A
reusable block can use a bound channel selector or opt into `channel: auto` when
its placement varies with the fingerprint. Expansion resolves `auto` when every
ref has the same singleton ETS membership. An application can place a ref in
different channels in different modes. Aggregate membership cannot establish a
joint placement for such a block. Application-level channel bindings such
as `CH-2` also work in module slots that have no matching local channel.

The fingerprint contains concrete instance IDs for fixed slots and possible instance IDs for
bounded repeats. Nested submodules retain their ETS paths. For example, an include can select
`MD-1_M-{n}_MI-1_SM-1_M-1_MI-1` and use the selector `SM-1_O-2_R-1` inside that instance.
Numeric `BaseValue` arguments inherit the parent value. Allocator-dependent KO numbers are
null. Consumers match possible IDs against active objects in their project. The fingerprint
command warns on unsupported layouts, including nested repeats it cannot bound.

Expansion qualifies module block IDs as `<module-id>#<instance>/<local-id>`. A device
profile can set `scope: {module: openknx/virtual-button, instance: 3}` and provide an
expanded block such as `openknx/virtual-button#3/input`. Verify every instance across all
covered versions.

Place a command and its feedback in the same block when both refs describe one
function in the same ETS mode. For independently expanded blocks that only pair
on specific applications, use `block_merges` in `application.yaml`. Each row pairs
expanded `command` and `feedback` block IDs or equally sized series of IDs and can
limit the pair to listed versions. Expansion retains the command block's ID and
rewrites profile `provides` references to that ID.

Use `activation_conditions` when an ETS selector determines the presence of the module or
its refs. Expansion adds these conditions to each block's `when.all` and each profile's
`prerequisites`. Use `profile_prerequisites` for preconditions that apply only to using
the preset. Consumers check the prerequisites against current values before applying `set`.

When an ETS count enables the first N instances, set `instance_count_param`. Expansion
adds `at_least: <instance>` on that parameter to both the block's `when.all` and the
profile's `prerequisites`. Keep the count out of the preset's writes so a higher
configured count remains intact. Use local `when.all` conditions with either include guard.

The include below selects two native slots. The list supplies one slot per ordinal in
`instances`. A module can use `$channel` in a channel field and `$command` in a
communication-object selector. The `$layout` parameter selector resolves application-wide.

```yaml
manufacturer: M-FFFF
application_number: "0001"
name: Example input module
variant: example
versions: ["10"]
includes:
  - module: example/button
    instances: "1..2"
    addressing: module_def
    module_def: $slot
    instance_bindings:
      slot: [MD-1_M-2_MI-1, MD-1_M-7_MI-1]
      channel: CH-1
      command: O-2_R-1
      layout: P-7_R-1
    activation_conditions: [{param: $layout, in: [1]}]
    profile_prerequisites: [{param: P-8_R-1, in: [1]}]
    instance_count_param: P-9_R-1
```

## Verification levels

| Level | Use |
|---|---|
| `device` | Confirmed by exercising the device with the specified application and settings. |
| `documentation` | Confirmed by authoritative device or application documentation. |
| `inferred` | Inferred from IDs, names, parameter structure or related applications. |

Set the default in `semantics.yaml`. A block or datapoint can override it where the evidence
differs. Set verification explicitly on each profile. For `documentation`, add a public HTTP(S)
`source` URL to the file, block or profile. A file-level source applies to its entries unless
they cite a more specific source.

## Validator rules

Findings identify a file, YAML path and numbered rule. For example, a duplicate ID appears as
`devices/M-FFFF/0001-example/semantics.yaml:blocks[1].id: R07 error: Duplicate ID switch`.
Warnings allow validation and builds to complete. Resolve errors before contributing.
Use [the DPT equivalences](vocab/dpt-equivalences.yaml) for established differences between
a point's preferred subtype and the subtype declared in ETS. Each entry lists the function, point, accepted
subtypes, a rationale and a public source. In `contexts`, use the source device or module's
`semantics.yaml` path. Append `#<block-id>` to limit the entry to one local block.
List exact relative refs for flattened applications. Use `native:O-…_R-…` for the
same verified ref across ETS module instances. A `pattern:` selector matches the
entire expanded ref and can cover stable reference-number templates. Anchor a repeated
pattern to the specific function ref, such as a distinctive `R-` suffix.

Add an equivalence only for a documented function with the same DPT main type. Check in
ETS that the selected ref belongs to the configured mode, especially when switch, dimming
and blind modes share an object number. Keep a reference-selection comment where the
active ref still needs explanation. If ETS omits the DPT, leave it empty in the fingerprint and keep the
local evidence for the point assignment. The bundle records the selected point alongside
`dpt: null`. R05 checks the wire type when ETS supplies one.

| Rule | Check |
|---|---|
| R01 | Files parse and match their schemas. |
| R02 | Every referenced channel, KO, parameter and module instance exists in the fingerprint for each covered version. |
| R03 | Versions match the fingerprints and the application path matches its manufacturer, application number and variant. |
| R04 | Function, point and standard references exist. Include the DPT of the mapped standard point. |
| R05 | The KO and point must share a DPT main number. Unlisted subtypes warn outside documented equivalence contexts. |
| R06 | Native profile settings fit the parameter domain and agree across aliases. |
| R07 | Source IDs are unique and reserve `#` for expansion. Expanded IDs are unique per application and version, and `provides` and `when.param` reference existing items. |
| R08 | Profile prerequisites have a common value in each native parameter domain. Profile settings and prerequisites must activate every provided block after ETS assignments. The release withholds presets whose physical visibility cannot be proved. |
| R09 | Each profile provides the required functions or descendants with matching effective sides and active points. |
| R10 | Real devices or modules use each function and profile type. |
| R11 | Function IDs use a reviewed domain and kebab-case segments. Generic names and IDs exclude brands and products. |
| R12 | Duplicate normalized names and standard block/side mappings are errors. Explain similar names with overlapping DPTs through `distinct_from`. |
| R13 | Required English text fields are populated and translation keys use KNX language codes. |
| R14 | Short names have at most 60 characters and text fields follow the source schemas. |
| R15 | Each version has one canonical fingerprint, and any compatible hashes are uniquely listed for that version. |
| R16 | Each declared module instance resolves. Reference ambiguity that uses a deterministic fallback warns. |
| R17 | Every provided block belongs to the profile's channel, module instance, or application. |
| R18 | Each datapoint belongs to its function, including inherited points. |
| R19 | Documentation verification has an HTTP(S) source URL. |
| R20 | Derived activation requires fingerprint activation facts and reports guards or individual conjuncts already implied by ETS visibility. |
| R21 | Family reviews cover every checklist feature for each published firmware. |
| R22 | A committed subset contains the references required by semantics, profiles and activation. OpenKNX keeps full fingerprints. |
| R23 | Explicit instance selectors are counted per application. Prefer a native module or regular series when the ETS layout supports it. |
| R24 | An authored channel must match ETS placement. A block whose refs share a unique known channel must export that channel. |
| R25 | A block's ETS visibility and authored conditions must be proved reachable together with effective ETS values after assignments and within the native parameter domains. Check guarded points individually. An inconclusive proof is an error. |
| R26 | Warn if flags disagree with the effective side and flow. Senders need transmit and receivers need write. |
| R27 | Inheritance is acyclic. Parent points with the same ID share an origin. Restrictions can only narrow DPTs and sender count. |

When reviewing generic entries, check IDs and display names for brand and model names.
R11 uses manufacturer names when supplied in the standard vocabulary and application names
from the catalog. Review the contribution for aliases and model names.

## Keep manufacturer material local

Never commit manufacturer `.knxprod`, `.knxproj`, application XML, or `knx_master.xml`.
Keep raw files in `local/`. Never commit manufacturer descriptions, help text, parameter
value labels, images, or scaffold comments containing them. Write original English application
names. A committed subset retains a KO name only when a selector uses it. Full fingerprints
retain short KO names of at most 60 characters and use `null` for longer names. Treat a function
text as a name only when the KO itself uses it as its name.
Channel, module and parameter names stay local. Tests and worked examples use hand-written
fictional manufacturer `M-FFFF` data.
