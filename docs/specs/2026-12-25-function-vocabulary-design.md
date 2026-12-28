# Function vocabulary — Design

Status: approved · 2026-12-25 · rebased on main after PRs #3–#7 · revises §6 of
[2026-12-10-knx-device-semantics-design.md](2026-12-10-knx-device-semantics-design.md)

## 1. Intent

The first version describes devices directly in KNX standard IDs (`FB-…`, `DR-n`, `FT-n`) and adds
`X…` extensions where the standard has no term. In practice the standard is thin (8 functional
blocks, 17 datapoint roles, 11 function types) and evolves much more slowly than the community. The
result is that device files are hard to read (`role: DR-5`, `block: FB-Sunblind.20Actuator.20Basic`)
and every future standard term would force rewriting every device file that used an extension.

This revision introduces a **community function vocabulary** as the single layer device files refer
to. Each function and each of its points carries an *optional* mapping to the standard. When the
standard grows, only the mapping changes; device data stays untouched.

Intended contributors: many people and coding agents, most without deep knowledge of the KNX
standard. Intended consumers: xKNX and other KNX programming tools, and systems that make automatic
suggestions (e.g. which group address connects which objects).

Baseline (main at `129907b`): 272 device applications, 15 shared modules, 136 extension roles and
50 extension blocks in `vocab/extensions.yaml`, 55 profile types, 85 family checklists, scoped DPT
equivalences, derived activation and validator rules R01–R25. Device and module semantics use 57
distinct blocks in 218 block/role pairs; every extension entry is used.

## 2. Goals, non-goals, anti-goals

Goals
- Device files are readable without a lookup table: functions and points have descriptive IDs.
- Supporting the standard and going beyond it are equally normal: a function without a standard
  mapping is a first-class entry, not a workaround.
- A new standard term means editing one vocabulary entry, never device files.
- The data is sufficient for a consumer to pair a control channel (button) with an actuator channel
  on a group address: same function, same point, opposite sides, compatible DPT, known direction.
- Low entry barrier: the CLI proposes functions while scaffolding and lists the vocabulary.

Non-goals
- Linking or group address generation logic. That remains in consumers (unchanged from v1).
- Encoding the ETS `Semantics` attribute string (unchanged from v1).
- FB property IDs (`PID-…`/`XPID-…`). No device uses them today. They are removed from schemas,
  validator, bundle and docs, together with block `parameters` maps and `set: {property: …}` in
  profiles, which only exist to target them. They return when a device needs them.

Anti-goals
- Duplicate functions for the same behaviour (`blind`, `shading.blind`, `shutter`).
- A function that maps to a standard term in a way that would make the bundle's standard export
  wrong for ETS-oriented consumers.
- Device files that need editing when the standard adds a term.

The v1 anti-goal "inventing our own vocabulary where the standard already has a term" is replaced by:
*every function whose behaviour the standard covers must carry that standard mapping.*

## 3. Approaches

- **A. Community function layer with standard mapping (chosen).** Device files reference only
  function and point IDs; the vocabulary maps them to `FB`/`FT`/`DR`. Trade-off: the project owns a
  naming space and must keep it free of duplicates (naming rules, validator, review); all existing
  device files are migrated once.
- **B. Standard IDs stay primary, with readable aliases and a `kds migrate` codemod.** Smallest
  change, but every standard extension rewrites many device files, and two naming worlds remain.
- **Adopt an external ontology** (Matter clusters, Brick, Haystack). Rejected as the model: they do
  not fit KNX specifics such as separate sensor/actuator blocks or step/stop telegrams, and would add
  a third naming world. They remain useful inspiration for names.

The owner picked A, with one function per building function and the device side stated on the
device block.

## 4. Vocabulary model

### 4.1 Files

```
vocab/
  standard.yaml     # GENERATED from knx_master.xml, unchanged
  functions.yaml    # NEW, hand-written: the community function vocabulary
  domains.yaml      # NEW, hand-written: the closed list of ID domains
```

`vocab/extensions.yaml` is removed. Its roles and blocks become functions and points (see §7).

### 4.2 Function

```yaml
- id: light.switch
  name: Switch light
  description: Turns a light on or off and reports its state.
  translations:
    de-DE: {name: Licht schalten, description: …}
  standard:                       # optional, may be partial
    function_type: FT-1
    actuator: FB-Light.20Switching.20Actuator.20Basic
    control: FB-Light.20Switching.20Sensor.20Basic
  points:
    - id: switch
      name: Switch command
      dpt: [DPST-1-1]
      flow: control-to-actuator
      standard: DR-1
    - id: status
      name: Switch state
      dpt: [DPST-1-1, DPST-1-11]
      flow: actuator-to-control
      standard: DR-2
```

- `id`: `<domain>.<name>` in lowercase kebab-case segments. `<domain>` must be listed in
  `vocab/domains.yaml` (initial list: `light`, `shading`, `climate`, `ventilation`, `presence`,
  `energy`, `input`, `system`, `time`, `weather`, `diagnostics`, `safety`). New domains are added by review.
- Every function has exactly two sides. `actuator` is the side that **owns** the state or value:
  it executes a command, measures a quantity, or holds a setpoint. `control` is the side that
  **operates or uses** it: it sends commands, or consumes and displays the value. Examples: a
  temperature sensor is `climate.room-temperature` `actuator`; a thermostat or display reading that
  temperature is `control`. An HVAC unit that accepts a setpoint is `climate.room-setpoint`
  `actuator`; the room controller sending it is `control`. A meter is `energy.electricity-meter`
  `actuator`; a logic module reading it is `control`. This keeps pairing uniform for every
  function.
- `standard`: every key optional. `function_type` references an `FT-n`; `actuator` and `control`
  reference `FB-…` per side.
- `extends` (optional): a list of parent function IDs. A single string denotes a one-element list.
  Composition preserves each point’s origin, e.g. `climate.indoor` extends
  `[climate.room-temperature, climate.humidity]` and pairs with both parents.
  For example, `light.dim` extends `light.switch`. Inherited points pair across functions, so a
  control-side `light.switch/switch` pairs with an actuator-side `light.dim/switch`. An extending
  function may restate an inherited point to **narrow** it (a subset of `dpt`, `senders: one`),
  never to widen it.
- The side names `actuator`/`control` follow the standard's Actuator/Sensor block split. Neutral
  alternatives (`provider`/`consumer`) were considered; the names stay unless review finds them
  confusing in practice. Renaming is a mechanical change.

### 4.3 Point

- `id`: kebab-case, unique within the function including inherited points.
- `dpt`: allowed DPSTs or DPTs. The first entry is the preferred one. Main-number mismatch is an
  error, subtype mismatch a warning (as R05 today).
- `flow`: `control-to-actuator`, `actuator-to-control`, or `both` (e.g. a value both sides may
  write). Measurements use `actuator-to-control`.
- `standard`: optional `DR-n`.
- `senders`: `many` (default) or `one`. Says how many blocks may send this point on one group
  address. Two buttons may both send `light.switch/switch`; two motion detectors must not send
  switching telegrams to the same light in parallel, because one detector's OFF overrides the
  other's ongoing detection. Consumers that generate links must respect it.
- `name`, `description`, `translations` as for functions.

### 4.5 Example: presence detectors with master and slave

Master/slave operation uses two pairings, both following the normal rule (same function, same
point, opposite sides):

```yaml
# vocab/functions.yaml
- id: presence.occupancy
  points:
    - id: occupancy            # occupied state, published by the owner of the state
      dpt: [DPST-1-18, DPST-1-1]
      flow: actuator-to-control
    - id: trigger              # motion detected by an extension unit, sent to the master
      dpt: [DPST-1-1]
      flow: control-to-actuator
- id: presence.light-control
  extends: light.switch        # pairs with every switching or dimming actuator
  points:
    - id: switch
      senders: one             # narrows the inherited point
```

The master's presence channel is `presence.occupancy` `actuator` (it owns the occupied state) and
provides `trigger` as its slave input. Each slave is `presence.occupancy` `control` and provides
`trigger` as its output. Only the master has a `presence.light-control` `control` block that
switches the light. Device profiles such as "operate as master" and "operate as slave" set the
parameters for each role.

### 4.4 Mapping constraints

- A standard `FB` + side pair is used by at most one function. A `DR-n` is used by at most one point
  per function.
- A point's `dpt` list must include the DPT of its standard function point where one exists.
- Adding or changing a `standard` mapping is a vocabulary-only change and must not require device
  file edits. The validator re-checks every device against the new mapping (DPT compatibility).

## 5. Device and module semantics

```yaml
verification: documentation
source: https://…
blocks:
  - id: output-a
    function: light.dim
    side: actuator
    channel: CH-1
    when: {all: [{param: P-11_R-13, in: [0]}]}
    datapoints:
      - {com_object: O-5-0_R-1, point: switch}
      - {com_object: O-5-3_R-2, point: dim-relative}
      - {com_object: O-5-1_R-4, point: status,
         when: {all: [{param: P-107_R-198, in: [1]}]}}
```

- `block`/`role`/`function_types` are replaced by `function`/`point`/`side`.
- Each block requires `side`. A datapoint can override it with its own `side` for pairing, R09 and R26.
  A thermostat can own its setpoint while consuming temperature as `control`.
- Use a module datapoint's `side` for a fixed override. When the side depends on the bound
  communication object, an include may set `datapoint_sides`. This maps keys from
  `instance_bindings` to `control` or `actuator`. For example, `datapoint_sides: {demand: control}`
  sets the side for `com_object: $demand` in that include. Expansion looks up the binding name
  after instance substitution. The include override takes precedence over the datapoint's
  `side`, which takes precedence over the block's `side`.
- New: an optional `when` on a datapoint, combined with the block's `when` by AND. A function
  instance on a channel thus stays one block, even when individual objects depend on extra
  parameters. Today such cases are split into several blocks with the same standard block
  (e.g. Gira DALI `group-dimming`, `group-switch-status`).
- A block need not provide every point of its function.
- Block `parameters` maps are removed (see §2). Everything else (`channel`, module addressing, `verification`,
  `source`, YAML comments for ref choice and accepted DPT subtype deviations) is unchanged.

## 6. Profiles

Profile types in `library/profiles.yaml` reference functions instead of blocks and roles:

```yaml
- id: actuator.switch
  title: Switch an output
  requires:
    - {function: light.switch, side: actuator, points: [switch, status]}
```

A provided block satisfies a requirement when its function equals or extends the required function,
the effective side of each required point matches and all required points are active after
applying the settings. Device
profiles (`profiles.yaml`) are unchanged apart from this.

## 7. Migration of existing data

There is no release yet; the format breaks without a transition period.

### 7.1 Mapping table

The migration is driven by a reviewed table `tools/migrate/function-mapping.yaml` with one entry
per (block, role) pair found in the data (218 at baseline):

```yaml
- block: FB-Sunblind.20Actuator.20Basic
  role: DR-5
  function: shading.blind
  point: move
  side: actuator
```

Rules for drafting it:

- One function per building function. Standard actuator/sensor block pairs collapse into one
  function with `side: actuator` / `side: control` (e.g. `FB-Light.20Switching.20Actuator.20Basic`
  and `FB-Light.20Switching.20Sensor.20Basic` → `light.switch`).
- A role used by several blocks (39 at baseline, e.g. scene recall, function lock) becomes its own
  function, not a duplicated point, unless its meaning differs per block.
- Measured or held values (temperature, humidity, meters, occupancy, raw button state) are
  `side: actuator` for the device that owns them.
- `XDR-ExternalMotion` becomes `presence.occupancy/trigger` (§4.5). Switching-sensor blocks on
  presence detector channels become `presence.light-control`; these entries are keyed by device
  path and block ID because the table key alone cannot tell them apart.
- Copy standard mappings only when their semantics match. Review legacy `standard_candidate`
  values as related terms. Keep distinctions in function-level `distinct_from` entries or in
  descriptions when the points now share a function.
- Names follow §4.2; descriptions and rationale are carried over from the extension entries,
  rewritten where a function now covers several former blocks.

The table is a review gate: it is committed and reviewed before any data is rewritten.

### 7.2 Rewrite

A one-off script `tools/migrate/to_functions.py` (not part of the CLI, removed after the migration
PR) generates `vocab/functions.yaml` from the table and rewrites:

- `semantics.yaml` in `devices/`, `modules/`, `examples/`: `block`/`role`/`function_types` →
  `function`/`point`/`side`.
- `library/profiles.yaml`: `requires` entries → `{function, side, points}`.
- `vocab/dpt-equivalences.yaml`: `role` → `function` + `point`; `contexts` keys unchanged.
- `vocab/extensions.yaml` is deleted. `library/families.yaml`, `coverage` and `absence_evidence`
  reference features and refs, not vocabulary, and stay unchanged.

The script performs no block merges. Merging blocks with the datapoint-level `when` is optional
follow-up hand work; channels whose function changes with a parameter remain separate blocks.
Slave inputs and outputs of presence devices whose fingerprints contain them are mapped as
`trigger` datapoints where `XDR-ExternalMotion` did not already cover them.

### 7.3 Acceptance

- Correspondence: every v1 (`file`, block ID, `com_object`, block, role) maps to exactly one v2
  (`file`, block ID, `com_object`, function, point, side) per the table. Block IDs and therefore
  profile `provides`, equivalence contexts and expanded IDs do not change.
- `kds validate` reports zero errors. Warnings are allowed only from the new rule R26 and from
  warnings present at baseline.
- The bundle builds and validates against the new bundle schema; tests, lint and `schema export
  --check` pass.

## 8. Tooling

- `kds functions [QUERY] [--domain D] [--lang de-DE]`: lists functions, points, DPTs, flows and the
  standard mapping, readable without opening YAML.
- `kds scaffold` adds a suggestion comment per KO: candidate `function/point (side)` derived from DPT,
  KO flags (transmit → sender of the point's flow) and KO short name. Suggestions are comments only.
- The bundle exports each resolved point’s `origin` as `<defining-function-id>/<point-id>`.
- Bundle: each function and point carries both its community ID and its resolved standard IDs, so
  ETS-oriented consumers can read standard IDs directly and others the community IDs. Both bundle
  models (`build.py` 1.2.0, compact `bundle.py` 2.0.0) move to `3.0.0`.

## 9. Validator changes

| Rule | Change |
|---|---|
| R04 | Functions and points exist; property checks are removed; standard references in `functions.yaml` exist in `standard.yaml`. |
| R05 | KO DPT checked against the point's `dpt` list and scoped equivalences (main number error, subtype warning). |
| R06 | Only parameter settings remain to check (property resolution removed). |
| R09 | Profile requirements checked as in §6. |
| R10 | Every function is used by a real device or module (was: every extension). |
| R11 | Reject unknown domains and malformed function IDs. Function and point IDs and names must be generic, including translated point names. |
| R12 | Error: two functions with the same standard FB + side, or same normalized name. Warning: similar names with overlapping point DPTs unless `distinct_from` explains the difference. |
| R18 | Replaced: points belong to the function (incl. `extends`). |
| R26 (new) | KO flags agree with the point's flow from the effective datapoint side (sender has transmit, receiver has write). Warning. |
| R27 (new) | `extends` is acyclic, shared point IDs must have the same origin across all parents, and a restated point only narrows `dpt` and `senders`. |

R20–R25 keep their meaning and operate on blocks as before. Remaining rules are unchanged.

## 10. Documentation

AGENTS.md "Vocabulary and source files" is rewritten around functions: look up with
`kds functions`, reuse, add a function only with a real device, map to the standard when it covers
the behaviour. The worked example, CONTRIBUTING.md and README follow the new format.

## 11. Left to the builder

- Final function and point names, within §4 and §7.1, settled in the mapping review.
- Initial `de-DE` translations for function and point names.
- Heuristics and ranking for scaffold suggestions.
- Bundle schema details within the constraint of §8.
