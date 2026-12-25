# KNX Device Semantics — Design

Updated for the MDT catalog integration and derived ETS activation.

## 1. Intent

ETS 6 can link a device channel to a building *function* in one drag: the KOs of the channel are matched to the function's group addresses by their *role*. That only works when the manufacturer has put semantic information into the product data (`Semantics` attributes on `Channel`, `ComObjectRef`, `ParameterRef`, …). Almost no manufacturer does (none of the ~20 applications the owner uses).

This project is a **community-maintained, tool-neutral database** that supplies this missing semantic information for KNX application programs, plus **profiles** (ready-made configurations of a channel). It is the foundation for a later "Gira One"-like, very simple editing surface in xKNX (xknx-editor), but it must be usable by any other tool (Home Assistant, other editors, converters) as well.

## 2. Goals, non-goals, anti-goals

Goals
- Describe, per application program, what its channels, communication objects (KOs) and parameters *mean*, expressed in the KNX standard vocabulary from `knx_master.xml` (FunctionalBlocks, DatapointRoles, FunctionTypes, FB property IDs).
- Maintain a small library of the extension blocks/roles and generic profile types that exist, so the same idea gets the same name across manufacturers.
- Describe profiles: named presets ("short press: light, long press: blind") that say which parameters to set and which semantics result.
- Be easy to contribute to, for humans and for coding agents: the repo itself contains every rule, a scaffolding tool, a validator that enforces the rules, CI, and a fully worked example.
- First release covers the owner's own devices as completely as possible (list in §9).

Non-goals (this project)
- No linking logic or UI. Creating group addresses, linking KOs, the simple UI — all of that lives in the consuming tools (xKNX integration is a separate, later project).
- No redistribution of manufacturer product data (`.knxprod` content, texts, images).
- No replacement for manufacturer semantics: when a product ships its own `Semantics`, consumers should prefer it; this DB is the fallback.

Anti-goals (failure even if it technically works)
- Inventing our own vocabulary where the standard already has a term.
- A format that only makes sense inside xKNX.
- Rules that exist only in prose and are not enforced by the validator.

## 3. Constraints and facts

- **English is the default everywhere**, as in KNX itself: all files, IDs, local ids, names, docs, AGENTS.md, commit messages and validator output. Every user-facing text (profile titles, extension names/descriptions) is required in English; other languages are optional `translations` keyed by KNX language code (`de-DE`, …), never a replacement for the English text.

- Standard vocabulary source: `knx_master.xml` (schema 23 has 11 FunctionTypes, 43 FunctionPoints, 17 DatapointRoles `DR-1…DR-17`, 8 FunctionalBlocks with parameter lists `PID-<objtype>-<n>`). The `Semantics` attribute is a free `xs:string` in the XSD; its intended content is specified in EN 50090-6-2 (KNX IoT semantic ontology), which we do not have. We therefore store standard **IDs** in our own structure and leave the exact `Semantics` string encoding to a later output format.
- Application IDs look like `M-00FA_A-A012-55-E5F5`: manufacturer, application number (`A012`), version (`55`), hash (`E5F5`). The hash changes between builds; keys must not depend on it. `ComObjectRef`/`ParameterRef` IDs are prefixed with the full application ID; we store them **relative** (prefix stripped, e.g. `O-1_R-1`, `P-12_R-34`).
- OpenKNX applications are built from shared modules (`ModuleDefs`); the same module (e.g. virtual button) appears in several applications (RaumController, Logic, Sensor-Wire…).
- What a channel means often depends on parameters (a button channel switches, dims or moves a blind depending on configuration; KOs appear/disappear).
- Sources of application XML for the owner: one `.knxprod` in the xKNX catalog, and the application XML stored in the owner's xKNX project file (`product_data` blobs). Tools must therefore accept `.knxprod`, unencrypted `.knxproj`, and a bare application XML file.
- Owner's global conventions: Nix flake dev shell + `justfile`, `uv`, ruff, pyright strict, pytest.

## 4. Approaches considered

- **A. Hand-written YAML sources + generator + validator + compiled release (chosen).** Human/agent-friendly source files, scaffolded from product data, enforced by a validator, compiled to one JSON bundle that consumers use. Trade-off: an own source format that must be documented.
- **B. XML overlay in product-data format** (ApplicationProgram fragments carrying only `Semantics`). Closest to the standard on paper, but hard to write and review, no place for profiles, and the `Semantics` encoding is unknown to us. Kept as a possible *additional output* of A later.
- **C. Maintain through the xKNX GUI** (tag KOs in the editor, export a PR). Convenient, but couples the DB to xKNX. Kept as a possible later tool that writes A's files.

The owner picked A, with the split into a standard-oriented semantics file and a separate profiles file.

## 5. Repository layout

```
AGENTS.md              # the single source of rules for contributors and agents (CLAUDE.md just points here)
CONTRIBUTING.md        # human walkthrough: scaffold → fill → validate → PR
README.md              # what it is, how consumers use the release bundle
LICENSE-DATA           # CC0-1.0 for authored data, excluding device fingerprints
LICENSE                # MIT for the tooling
flake.nix, justfile, pyproject.toml, uv.lock
schema/                # JSON Schemas for every source file type and for the bundle
vocab/
  standard.yaml        # GENERATED from knx_master.xml: IDs + English names only
  extensions.yaml      # our own roles/blocks/properties (namespace prefix "X"), hand-written
library/
  profiles.yaml        # the generic profile types devices implement (see 6.4), hand-written
  families.yaml        # user-visible feature checklists shared across manufacturers
modules/<org>/<module>/          # reusable semantics/profiles for shared modules (OpenKNX)
  module.yaml  semantics.yaml  profiles.yaml
devices/<manufacturer-id>/<app-number>-<variant>/   # e.g. devices/M-00FA/A012-raumcontroller/
  application.yaml     # identity, names, covered version range(s), module includes
  semantics.yaml
  profiles.yaml
  fingerprints/<version>.json.gz  # GENERATED published subset, or full OpenKNX fingerprint
local/devices/<manufacturer-id>/<app-number>-<variant>/fingerprints/   # ignored full fingerprints
tools/kds/             # the Python CLI (src layout), tests in tools/kds/tests
examples/              # one fully worked device (mirrors a real entry) used in docs and tests
docs/specs/            # this design
.github/workflows/     # CI
```

## 6. Data model

> The [community function vocabulary](2026-12-25-function-vocabulary-design.md)
> supersedes the vocabulary, semantics, profile requirements and release format
> in this section. Use the [current source schemas](../../schema/) for contributions.

### 6.1 Vocabulary
- `vocab/standard.yaml` is regenerated by `kds vocab update <knx_master.xml>`: DatapointRoles, FunctionTypes with FunctionPoints, FunctionalBlocks with their property IDs, and the DPTs needed for checks. Only IDs, numbers and the English name/text.
- `vocab/extensions.yaml`: our additions where the standard has no term, e.g. a raw push-button signal between an input device and a logic device. Every entry: `id` (prefix `XDR-`, `XFB-`, `XPID-`), `name`, `description`, `dpt` (roles), `rationale` (why no standard term fits), optional `standard_candidate` (closest standard ID). The validator rejects an extension whose name or DPT duplicates a standard role.
- `vocab/dpt-equivalences.yaml` declares documented subtype alternatives for a role at specific source semantics files or blocks and selects the evidenced refs. A native ref applies across module instances, and a pattern matches the complete expanded ref. It records
  the rationale and source. These declarations affect R05 only. The recorded DPT, FunctionType
  membership and main-type compatibility are unchanged. Missing ETS DPTs produce a separate
  warning and remain absent in the fingerprint.

### 6.1a The library: as small as possible, as large as necessary
The owner chose full coverage of the first devices, with our own extensions where the standard has nothing (presence, metering, ventilation, AC, DALI colour, logic, raw button signals). To keep that vocabulary from sprawling, extensions and generic profiles form one curated **library** (`vocab/extensions.yaml`, `library/profiles.yaml`) with these rules, enforced by the validator where possible:
- An entry exists only if at least one device in `devices/` or `modules/` uses it (unused entries fail validation).
- Prefer the standard; then reuse an existing library entry; add a new one only when neither fits, with `rationale` saying why.
- Entries are generic, never device-specific (no manufacturer or product names in ids or names).
- Near-duplicates are flagged: two roles with the same DPT and similar name, two blocks with the same set of roles.
- Each entry carries `standard_candidate` when a standard term is close, so it can be replaced once KNX defines one.

### 6.2 `application.yaml`
*(Builder-check call)* Key = manufacturer + application number + version. One directory holds the versions that share one structure; a manufacturer may reuse an application number for different products (OpenKNX A012 v42 = Sensor-Wire-PM-Logic-Button-BI, v55 = RaumController), so each such product gets its own `<app-number>-<variant>` directory. The validator checks a directory only against the versions it lists. Each version has one canonical fingerprint with its full application ID. A compatible build requires matching expanded records and matching normalized ETS activation facts from both sources. These facts cover dynamic reference paths and tests, repeat and assignment contexts, parameter defaults and untyped object sizes. Record the build hash with its canonical fingerprint SHA-256 and shared activation digest under `compatible_build_hashes`. Keep the canonical hash in the fingerprint. A write for a different build still raises a fingerprint conflict unless forced.

```yaml
manufacturer: M-00FA
application_number: "A012"
name: Room automation controller
variant: raumcontroller
versions:                       # application versions this entry covers; each needs a fingerprint
  - "55"
includes:                       # optional, shared module semantics
  - module: openknx/virtual-button
    instances: "1..10"
    addressing: name_template
```

### 6.3 `semantics.yaml` (standard-oriented)
```yaml
blocks:
  - id: ch1-light                       # local id, unique in the file, referenced by profiles
    block: FB-Light.20Switching.20Actuator.20Basic   # standard or X-extension
    channel: CH-1                       # optional: relative Channel ID
    when:                               # optional: condition on parameter values
      all: [{param: P-12_R-34, in: [1, 2]}]
    datapoints:
      - com_object: O-1_R-1             # relative ComObjectRef ID
        role: DR-1
      - com_object: O-2_R-2
        role: DR-2
    parameters:                         # device parameter → standard FB property
      - property: PID-417-5
        param: P-20_R-20
        map: {0: 0, 1: 1}               # optional value mapping; identity if omitted
verification: device                    # default for the file: device | documentation | inferred
```
- One channel may carry several blocks (a virtual button is both a light-switching sensor and a sunblind sensor).
- `when` supports `all` or `any` over conditions with `in`, `not_in`, or `at_least`.
- OpenKNX virtual buttons share one flattened channel (`CH-BTN`). Modules can select KOs through a name template such as `BTN_{n}In1` and parameters through relative ID templates. Numeric offsets are available for systematic layouts. `module_def` addressing selects an ETS instance prefix such as `MD-1_M-4_MI-{n}`. Each include declares a range and addressing method. An optional `alias` distinguishes independently numbered families that reuse one module. An include can bind a module parameter selector such as `$dt8-enable` to an application-relative ref through `parameter_bindings`. Instance bindings can resolve `$key` in ETS slot, channel, communication-object and parameter selectors. Values can be shared or listed in instance order. The build expands every selector to a concrete relative ID.
- Use an include's `activation_conditions` for the application parameter checks that govern the entire module. For example, `activation_conditions: [{param: $layout, in: [2, 3]}]` can bind `$layout` to a different application parameter per instance through `instance_bindings`. Expansion conjoins the conditions with each block's local `when.all` and copies them into each expanded profile's prerequisites. This composition supports unconditional blocks and conjunctions.
- *(Builder-check call)* FunctionTypes. A block may additionally name the FunctionType(s) it serves (`function_types: [FT-7]`), because ETS links channels to functions via FunctionTypes/FunctionPoints and FunctionalBlocks in the master carry parameters only. Role + FunctionType identifies the FunctionPoint; FunctionPoints are the source of the role→DPT compatibility check (extensions declare their DPT themselves).
- Every block and datapoint may override `verification`.

### 6.4 `profiles.yaml` (own concept)
```yaml
profiles:
  - id: btn3-short-light-long-blind
    implements: button.short-switch-long-blind   # generic profile type from library/profiles.yaml
    title: "Short press light, long press blind"
    translations:                           # optional, like KNX's language-dependent strings
      de-DE: {title: "Kurz Licht, lang Rollladen"}
    scope: {channel: CH-3}                  # alternatively module instance or application
    set:                                    # what to configure; prefer standard properties
      - property: XPID-button-mode          # via the parameter mapping in semantics.yaml
        value: 3
      - param: P-40_R-40                    # direct device parameter only when no property exists
        value: 1
    provides: [btn3-light, btn3-blind]      # block ids from semantics.yaml that are active afterwards
    verification: device
```
The validator checks that the `set` values and matching prerequisites activate every provided block and that the blocks
belong to the declared scope. Use `scope: {module: openknx/virtual-button, instance: 3}` for a
specific module instance and `scope: {application: true}` for application-wide settings.
Application scope includes outputs that have no declared channel or module.

Consumers check each profile's `prerequisites` against current application parameter values
before applying `set`. Include `profile_prerequisites` apply only to presets. An
`instance_count_param` adds an `at_least` condition to each block's activation and to
each profile's prerequisites. A profile leaves a higher count intact. The validator
checks that the conjunction of prerequisites has a value in each native parameter domain.

Generic profile types in `library/profiles.yaml` define what a consumer can offer independently of the device: `id` (dotted, e.g. `button.short-switch-long-blind`, `actuator.switch`, `blind.with-slats`), English `title` (+ optional `translations`), and the blocks/roles a device profile implementing it must provide (e.g. a light-switching sensor block with DR-1 and a sunblind sensor block with DR-5 and DR-6). The validator checks every device profile against its type. This lets a simple UI list "what can this button do" the same way for every manufacturer.

A source file can define shared `presets` and use them from individual profile
rows. The definition supplies the title, profile type and verification. Each row
supplies native parameter values, scope, prerequisites and applicable versions.
For a module preset, the row can name the instance ordinal and derive the provided
block ID from the definition. The source loader expands each row to a full profile
before checking settings or scope.

An application profile file can use `adjustments` for reviewed firmware differences.
Each adjustment names expanded `profiles`, with optional `versions`. Add
`prerequisites` for a reachable configuration that depends on the device's current
settings. Use `set` for additional native parameter writes owned by the preset,
such as the operation mode of a rocker it configures. A preset can write a value
that becomes available as its other writes activate the channel. Use an `omit`
reason when the named configuration cannot expose its objects. The application
expands the adjustment before validating or exporting the preset.

#### Applying first-use module writes

After checking the prerequisites, a consumer can merge the preset writes into
the current parameter snapshot and re-evaluate the application from that snapshot.
Use staged writes if the snapshot loader restores the initially active instances
before applying selectors that change which instances exist.
A live editor that applies writes incrementally must first apply the parent
selectors and settle ETS activation so the dependent module exists. It can then
write the instance parameters and re-evaluate the provided blocks. Repeat this
order for nested instances. When an instance count is a prerequisite, establish
it before offering the preset and preserve any higher count.

The following example uses `settle()` to re-evaluate the live editor's ETS state.

```pycon
>>> editor.apply_parameter_values(parent_writes)
>>> editor.settle()
>>> editor.apply_parameter_values(instance_writes)
>>> editor.settle()
```

Module includes select native ModuleDefs and slots and bind local ETS refs. Flat
layouts use regular numeric series with the format-2 fingerprint's stride arithmetic.
A series starts at `first` and advances each numeric token by the corresponding
`stride` for up to `count` offsets. `skip` and `repeat` handle gaps and repeated
values. Ordered slot groups combine native slot selectors and a short list of
relative refs. A binding can mix regular series with literal exceptions. Expansion
looks up all resulting identifiers in the full or subset fingerprint for the
version. Use `irregular_bindings` on an include to explain its remaining explicit
selectors. R23 reports the number of literals in an include that lacks a reason.

### 6.5 Release bundle

`kds build` produces `dist/knx-device-semantics.json.gz` with deterministic gzip
metadata. The JSON payload specifies `bundle_version` and the date-based
`data_version`. Validate the payload against the schema published with the release.
[Bundle JSON Schema](../../schema/bundle.schema.json)

Format 2.0 keeps `vocabulary`, `library` and `families` once. Each application's
identity is the triple of manufacturer, application number and version. Accept a
local build when it equals the application's `hash` or appears in its
`compatible_build_hashes`. An application also carries its family and per-feature
coverage when available.

`block_templates` and `profile_templates` are ordered global tables. A block
template contains a typed block and its derived activation, with local slot
references in place of concrete IDs. A profile template contains a typed profile
with slots for its identity, title, scope channel, parameter refs and provided block
IDs. Typed KO references, channels, parameter mappings and authored guards on a
block use the same local slots. A string slot `@0` addresses the first binding in
an instance row. A template's integer profile scope instance is the corresponding
one-based slot position. Static roles, function types, verification and profile
values live in the templates.

An application's `blocks` and `profiles` are ordered instance tables. Each row
holds a zero-based template index and a vector of zero-based indexes into the
application's `bindings` strings. A persisted template activation is a normal
activation table with the empty ref key for its single block. An empty table
represents an inactive block. `has_activation` records whether the old application
view had an activation table.

Consumers migrating from 1.x can pass the release gzip file to
`kds.bundle.load(path)`. The reader substitutes the bindings, rebuilds each
application's activation index and returns the expanded 1.2 application view.
It also reads plain 1.x JSON. Consumers implementing their own reader can resolve
the ordered templates and rows directly using the published schema. Release tags
pin the format and the catalog data, so the editable YAML can evolve independently.

The JSON Schema checks record shape and numeric types. The reference reader also checks
that each template, slot and binding index addresses its table, every local slot has the
`@<index>` spelling, and a module instance binds to a positive decimal integer.
Reader errors identify the application and its block or profile row.

### 6.6 Derived activation

The importer walks ETS Dynamic and records where every communication-object reference
and parameter reference occurs. A path inherits enclosing choices, channel and block
visibility, module placement and repeat counts. Multiple paths to the same reference
are alternatives. Default branches exclude the values of their explicit siblings.
Selectors use relative parameter refs, qualified with their concrete module instance
where necessary. Conditions are normalized, sorted and deduplicated.

The format-2 fingerprint stores a shared expression table and reference-to-expression
indexes under `activation`. A missing table identifies an older fingerprint. New
fingerprints distinguish an inactive reference from one with unconditional visibility.
The compatible-build check uses the same normalized ETS input and retains evidence for
assignments, defaults and object sizes.

An expression is a boolean, a leaf such as `["in", "P-7_R-1", [1, 2]]`,
or a branch such as `["all", [0, 3]]`. Branches reference earlier expression indexes.
`in` and `not_in` test a set of values. `at_least` and `below` compare against an
integer threshold. Each ETS module definition stores its local expressions once.
The placement records bind those selectors to each concrete instance and give that
instance's visibility guard. A fingerprint `refs` entry addresses a flat ref or a
placement guard. The expanded bundle view projects module refs into application-relative
selectors and indexes them by expanded block ID.

A value-dependent choose inherits the availability of its selector, including on
its default branch. A default-only choose acts as a layout container. For mutually
dependent placements, the concrete value tests determine the branch inside the
group and independent placements constrain it from outside. An ETS assignment records its target, guard and literal or source reference
in the fingerprint. Module placements bind those identifiers to concrete refs. R08
compares native parameter IDs, retains settings that cannot be overridden, and
proves definite settled values when the guards and writes allow it. It reports a
preset whose provided blocks cannot be proved under the remaining uncertainty.

New entries scaffold with derived activation enabled. The existing legacy entries
remain explicit migration work. Migrate their authored guards and presets against
their full fingerprints, change the default when every entry passes derived
validation, and then remove the legacy validation path.

A block is active when all its mapped datapoint refs are visible. An authored `when`
can further constrain the meaning of visible refs. R25 requires a satisfying
configuration for the authored and ETS conditions. When the initial proof reaches
its search limit, the exact solver groups native values that agree on all visibility
predicates and checks one representative of each group. R25 reports both an
impossible configuration and an inconclusive proof as errors.
When assignments can affect a selector, R25 uses the same settlement model as
R08. It checks possible initial values of assignment inputs and verifies the
guard against effective values. An unknown domain or an unresolved assignment
can leave reachability inconclusive.

R24 requires a block to export its channel when all its refs share one known ETS
placement in a reachable configuration. Aggregate membership can establish
this when every ref has the same singleton placement. Use a relative channel ID,
a named include binding backed by a selector series, or `channel: auto` to resolve
these placements from the fingerprint.
Command and feedback refs available together for one function belong in one
block. For pairs specific to an application layout, `block_merges` joins expanded
command and feedback IDs with matching scope and visibility. The command ID
survives and profile `provides` entries follow that ID.

In migrated applications, R20
flags an authored guard or conjunct when it is redundant in every expansion.
Shared guards retain the mode distinction wherever the ETS visibility differs. Include
selectors bind layout-specific refs to a shared module. Profile conditions that
govern when users may apply a preset stay in `prerequisites`.

R08 proves ref visibility after applying the preset, under every combination of
parameter values consistent with its settings, prerequisites and native domains.
The bundle exports the resulting visibility expression per block so consumers can
evaluate it without the ETS source. Existing fingerprints and authored guards remain
usable during the family-by-family migration.

Expressions use effective ETS values. Compatibility evidence captures assignments
and defaults. R08 conservatively proves the effect of applicable assignments and
withholds a preset when uncertainty prevents a visibility proof. The importer
continues to report module instances in repeat layouts it cannot bound.

### 6.7 Family feature checklists

`library/families.yaml` enumerates user-visible features for a product family in
generic terms. An application review records each feature as `covered`,
`not_present` or `open` with an English reason. Coverage is assessed for each
published firmware version. R21 rejects missing entries, unknown features and
missing reasons for open entries. Standard vocabulary remains the first choice
for coverage. Shared extensions record the rationale and closest standard candidate.

Run `uv run python -m kds.coverage_audit` with local full fingerprints to review
each reachable ETS reference that might contradict `not_present`. The command
accepts the published build identity or a compatible alternate with current
evidence. Add `--source <path>` for each local archive or directory to include
the ETS function labels in the review. A source-informed run reports and fails
on each audited build whose exact application XML is missing. Run without
`--source` for a fingerprint-only review. Map verified features and mark them
`covered`. For candidates that implement a different function, add
`absence_evidence` under the quoted firmware version and feature ID. Give a
single relative `ref` and an original English `reason`, or list review rows with
`refs` and a shared reason for refs with the same ETS function. A `refs` list
accepts exact relative IDs, selector series and ordered module-slot groups.
The evidence stays in the source catalog.

## 7. Tooling: `kds` CLI (Python, standalone)

Standalone parser (lxml + zipfile), **not** depending on xknxeditor packages (GPL-2.0-only), so the tooling can stay MIT and neutral.

- `kds fingerprint <source>` writes the full format-2 fingerprint under
  `local/devices/<m>/<app>/fingerprints/<version>.json.gz`. `--subset` writes the
  publishable fingerprint under `devices/`. Gzip uses mtime zero, compression level 6
  and an empty header filename.
- `kds fingerprint --check` regenerates the publishable fingerprint from the source
  and compares the bytes. A declared alternate checks the recorded canonical
  fingerprint digest, the activation digest and equality of the published records
  after removing build-specific identity fields. `--compare <canonical-source>`
  checks the committed bytes against the canonical source and compares the full
  expanded records and activation evidence of both ETS sources. Both checks are read-only.
- `kds scaffold <source>` creates or extends application metadata, a commented
  semantics skeleton and an empty profiles file. It writes the full local fingerprint
  and initializes the published fingerprint for a new version. KO comments carry
  the relative ID, number, short name and DPT. Full help text goes to ignored
  `local/scaffold/<app-id>.txt`.
- `kds validate [paths]` checks the schemas, vocabulary, profiles and repository
  fingerprints. `--full` uses the full local fingerprints to review draft contributions.
  Findings identify the file, YAML path and numbered rule.
- `kds diff <app> <old> <new>` compares full fingerprints for both versions, using
  published full fingerprints where available.
- `kds build` → release bundle.
- `kds vocab update <knx_master.xml>`.

Sources accepted everywhere: `.knxprod`, unencrypted `.knxproj`, bare application XML.

A profile can establish a block's activation condition through a setting or a prerequisite.
Consumers check the prerequisites against current values before applying the profile settings.

### 7.1 Fingerprint storage

The full fingerprint keeps all relative references, known KO numbers, DPTs, flags,
parameter domains and KO names of at most 60 characters. It stays in the ignored
`local/` tree. OpenKNX (`M-00FA`) publishes this form.

A format-2 record with `scope: "subset"` keeps the KOs and parameter refs used by
the expanded catalogue semantics and profiles, including the transitive parameter
dependencies of their activation conditions. It retains the cited channels and
module instances. KO names are retained when a name selector uses them. The subset
stores selected module refs with their concrete instance prefixes and stores
shared activation expressions and regular ref series once. R22 checks that the
committed fingerprint covers the required refs and omits unused records. Each derived
subset keeps an explicit expression for every retained KO and parameter, including
`false`. Its source-generated activation manifest covers the expression index and
assignment closure. The validator also checks authored channel membership against
the known ETS placements. A channel-independent placement can serve multiple channels.

In the full form, each `module_defs` entry contains a definition's channels, KOs and parameters once, with
IDs relative to the definition. Each `module_instances` row records its ETS instance ID, the
definition, numeric arguments and an optional parent channel. A module KO's `base` references
the numeric argument added to its declared number. An allocator-dependent argument and its
resolved KO number are null. A bounded repeat records possible instance IDs, which consumers
match against the local project's active KOs.
Nested instances carry their enclosing instance ID and the ETS submodule counters. Their
element IDs retain the submodule segments. A submodule's numeric argument includes any
inherited `BaseValue` offset and remains null if that offset depends on an allocator.
The importer reports repeat layouts it cannot bound.

`com_object_series` and `parameter_series` store regular flat sequences using the first
instance index, count, first record and per-field strides. A string stride contains one
delta for each decimal token. Optional zero-based `skip` offsets cover gaps and irregular
instances held as explicit rows. Parameter `values` indexes the
shared `enum_values` table. The reader always returns expanded, relative records.
The CLI summarizes complete template changes in version diffs and reports concrete exceptions.

## 8. Quality, CI, agent context

- CI (GitHub Actions): ruff, pyright strict, pytest, `kds validate`, `kds build` and a schema check of the bundle.
- `AGENTS.md` holds the complete contribution rules (naming, when an extension is allowed, verification levels, how to handle versions and modules), the numbered validator rules, and the exact command sequence for adding a device. `examples/` contains one complete device used by tests and docs.
- `just` recipes: `just validate`, `just build`, `just scaffold <file>`, `just test`.
- Releases: tag → GitHub release with the bundle as asset.

## 9. First content: the owner's devices

From the owner's xKNX catalog/project (dummy applications excluded):

| Manufacturer | Application |
|---|---|
| M-00FA (OpenKNX) | RaumController A012 v55; Sensor-Wire-PM-Logic-Button-BI A012 v42; Logic A030 v35; OpenKnxMeter A304 v03 & v10 |
| M-0077 (Intesis) | PAACKNX1i A000C v15 (incl. its binary inputs) |
| M-0083 (MDT) | switch actuators A0011, A00C0, A0211, A0317; blind actuators A0029, A0128; presence/motion detectors A006C, A006D, A006E; glass push-button A018A; IP interfaces A0137, A0138 |
| M-0085 | Smart Touch A0063, push-button LCD A007D |
| M-0008 | DALI Gateway Colour A-C030 |
| M-009E | 2-channel motion sensor A1000 |
| M-015B (Zehnder) | ComfoConnect KNX C A0200 |

Priority order: the chain of the reference scenario first — Intesis binary input → OpenKNX virtual button (short press: switch light, long press: move blind) → MDT switch and blind actuators — then the rest. Interfaces/routers get application.yaml + fingerprint only (no semantics needed). The reference scenario becomes an end-to-end test: the bundle must let a consumer find, for that chain, which KOs carry the raw button signal, SwitchOnOff/InfoOnOff and MoveUpDown/StopStepUpDown, and which profile sets the virtual button up that way.

## 10. Left to the builder

Exact JSON Schema wording, CLI internals, test structure, how the owner's application XML is pulled out of the xKNX project file (a one-off local script, not part of the repo), naming of extension IDs beyond the prefix rule, CI details.
