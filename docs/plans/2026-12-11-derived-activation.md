# Derived activation and family coverage

## 1. Capture the baseline

Build the starting catalog and record module directories and actual YAML bytes.
Use manufacturer, application number and version to compare bundles, counting
each block type, FunctionType, channel, and concrete datapoint role and ref tuple.
Keep local archives and extracted manufacturer text out of Git.

## 2. Derive and store activation

Write fictional tests for nested choices, defaults, duplicate placements, absent
refs, and count-limited module repeats. Normalize the Dynamic tree once and share
its input with the compatible-build evidence check. Project visibility through
the instance expansion already used for fingerprint records. Use integer
predicates and boolean conjunctions and disjunctions, with explicit true and false.
Store deduplicated expressions and sparse ref indexes for format 2. Test legacy
loading, determinism and alternate-build checks.

## 3. Validate and export

Exercise profile implication with interacting branches and native parameter aliases.
R08 combines the profile's resolved settings, prerequisites and domains to prove
every provided block's ref visibility. R20 detects redundant authored guards for
migrated applications. Extend the bundle schema and test extraction through
`kds build`. Keep legacy guards available for pending families.

## 4. Review the pilot

Add family definitions and version-specific coverage with R21 tests for missing
features and reasons. Collapse switch actuator, blind actuator and glass control
layouts through existing include bindings. Preserve expanded block IDs and profile
behavior where possible. Review the concrete alternatives when a profile needs a
hardware or layout prerequisite. Audit both Glass Push Button II Smart versions
against ETS refs and add generic vocabulary when standard roles do not represent
the feature.

## 5. Verify the migration

Regenerate canonical fingerprints from the local sources and recheck compatible
hash evidence. Run `nix develop -c just lint test validate build`, including
`test_reference_chain`. Compare old and new release semantics for every application,
and report intentional additions and removals. Check the MDT sources and the owner
archive through the fingerprint CLI. Report total fingerprint bytes, pilot module
and YAML reductions, checklist results, and remaining families.

## Pilot results

The pilot uses one module per family. An include selects a semantic block template
and binds its concrete refs. Firmware-specific includes share the same application
entry and use independent bindings where the ETS layout changes. The fingerprint
deduplicates boolean expressions and keeps local activation expressions once per
ETS module definition. The bundle resolves them to concrete block expressions.

| Family | Firmware versions | Modules before → after | Module YAML bytes before → after | Covered | Not present | Open |
|---|---:|---:|---:|---:|---:|---:|
| Switch actuators | 45 | 3 → 1 | 2,217 → 2,132 | 268 | 35 | 12 |
| Blind actuators | 7 | 2 → 1 | 1,312 → 2,557 | 49 | 0 | 0 |
| Glass controls | 19 | 120 → 1 | 864,885 → 11,737 | 148 | 4 | 133 |
| Pilot total | 71 | 125 → 3 | 868,414 → 16,426 | 465 | 39 | 145 |

Across MDT the count fell from 526 to 404 modules, and their YAML fell from
3,069,474 to 2,217,486 bytes. Counts use file byte lengths and exclude device
bindings. Device profiles retain their concrete settings and prerequisites.
Blind data grew as the shared module gained position, scene, weather and lock
functions.

The per-application bundle comparison used `587e25e` as the baseline. All 328
release keys match. All 257 entries outside the pilot retained their blocks and
profiles. Across the 71 pilot versions, the comparison retained every baseline
block tuple of block type, FunctionTypes, channel, roles and concrete refs. It
also retained every baseline profile's type, title, settings and provided block
tuples. Expanded IDs and module scopes follow the shared modules. The pilot added
8,014 block instances and 14 presets. A separate satisfiability check found an
ETS configuration for each of the 15,827 pilot block instances.

An assignment-path review identified 496 presets in `0090`, `0091` and `04C1`
where changing the button orientation can make ETS rewrite a selector from the
preset. These presets check the matching orientation before applying their writes.

Both versions of `018A` cover 14 features. The integrated-proximity feature records
`not_present` for the glass hardware. The common ETS program also serves the
Smart 86, whose integrated sensor is documented separately. The glass panel's
writable presence input is covered. Display text and alarm inputs, status LEDs,
setpoint adjustment, day/night, brightness and locks are mapped in both versions.
The v31 indicator preset keeps the existing key layout through a prerequisite.
[Glass Push-button II Smart and Push-button Smart 86 technical manual](https://www.mdt-group.com/fileadmin/user_upload/user_upload/download/MDT_TM_BE_02_Glass_Push_Button_II_Smart_Push_Button_Smart_86_V10.pdf#page=19).

The shared vocabulary gained nine roles and five blocks for display text,
message triggers, indicator values, presence, brightness, locks, scene recall,
staircase timing and blind position targets. It reuses the established day/night,
room setpoint, position feedback and metering roles. The seven new profile types
are `control.lock`, `display.presence`, `display.message`, `display.status-text`,
`display.day-night`, `display.brightness` and `indicator.show-status`.

Before limiting publication to the referenced records, the 328 full device
fingerprints occupied 24,355,066 gzip bytes, up from 5,799,019 before derived activation.
The fingerprint CLI reproduced all 379 public MDT source occurrences and all 23
catalogued occurrences in the owner archive. Two owner archive applications are
outside the catalog.

`nix develop -c just lint test validate build` passed with 173 tests, including
`test_reference_chain`. Validation reported 272 DPT warnings and 16 vocabulary
similarity warnings. The gate produced a byte-identical bundle to the one used
for the semantic comparison.

### Published fingerprint scope

| Published fingerprints | Count | Full activation snapshots (bytes) | Scoped snapshots (bytes) |
|---|---:|---:|---:|
| MDT | 317 | 18,149,688 | 2,701,227 |
| All manufacturers other than OpenKNX | 323 | 19,631,344 | 2,801,865 |
| OpenKNX | 5 | 4,723,722 | 4,723,722 |
| All devices | 328 | 24,355,066 | 7,525,587 |

The fictional example shrank from 681 to 612 bytes. Figures cover the current
checked-out files. Prior snapshots remain in the existing Git history. The
scoped fingerprints produced a byte-identical release bundle.

## Remaining MDT migration

The other 15 families retain their authored activation during the transition.
Their fingerprints already carry the derived facts. Effort estimates cover
binding consolidation, family reviews and verification against the local sources.

| Effort | Families |
|---|---|
| About half to one day per family | IP, USB and line devices. Analog I/O. Weather and environmental sensors. Power supplies and energy meters. |
| About one to two days per family | Universal and room actuators. Dimmers and LED controllers. Heating actuators. Displays and visualization. Binary inputs and interfaces. Logic, timers, safety and system gateways. |
| About two to four days per family | DALI gateways. Wired push buttons. Presence and motion. Room climate and HVAC. RF+ devices. |
