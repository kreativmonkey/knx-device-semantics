# Phase 9c-1 integration

The four 9b branches were merged into `kreativmonkey/kds-derived` in the requested order.

| Branch | Merge | Resolution |
| --- | --- | --- |
| Actuators | `19139fe` | Clean merge. |
| Inputs | `1e2d3d8` | Combined family checklists and extension definitions by ID. |
| Sensors | `bde3923` | Combined family checklists and extension definitions by ID. The MDT tests and subtype equivalences auto-merged. |
| Infrastructure | `e47918b` | Combined family checklists and extension definitions by ID. Reused the canonical switch override and day/night vocabulary. |

The merged RF modules use `XDR-ForcedSwitch`. Transmitting refs use
`XFB-ForcedSwitchSender`, and writable receiving refs use `XFB-ForcedSwitchControl`.
The receive variant has a distinct local block ID. RF day/night refs use
`XFB-DayNightSignal` and the existing `XDR-DayNightState`. The library retains the
shared generic profile types. The equivalence baseline includes these merge decisions.

Device includes use local ETS refs within native slots and numeric series for repeated
flat refs. Compact profile rows share preset definitions and preserve the original
scope, writes and prerequisites. The release stores shared block and profile templates,
derived activation and ordered application instance tables. `kds.bundle.load()`
reconstructs the 1.2 application view.

## Sizes

All sizes below are on-disk bytes. The device and module figures include YAML files only.

| Revision | Device YAML | Module YAML | Total YAML | MDT modules |
| --- | ---: | ---: | ---: | ---: |
| Phase 9a baseline `673a52d` | 3,056,991 | 2,227,223 | 5,284,214 | 404 |
| Phase 9b merged `e47918b` | 6,802,539 | 657,715 | 7,460,254 | 19 |
| Phase 9c-1 | 4,484,990 | 657,715 | 5,142,705 | 19 |

The YAML is 141,509 bytes smaller than the `673a52d` baseline. Structural bindings
reduced explicit selector occurrences from 128,544 to 67,975. The source loader
still reports the remaining exceptions, including separately configured layouts
with irregular ETS refs.

The merged 1.2 bundle was 139,486,267 bytes as JSON, or 4,300,271 bytes with
level-9 gzip. The 2.0 bundle is 26,165,203 bytes as JSON and 2,636,488 bytes
as the shipped gzip. It stores 16,465 block templates
and 1,479 profile templates for 119,470 block rows and 12,021 profile rows.
The 328 committed fingerprints total 8,498,659 bytes after the merges.
The binding and bundle changes leave those fingerprint bytes unchanged.

## Bundle equivalence

The expanded 2.0 bundle matches the 1.2 bundle for all 328 application versions.
The comparison covers ordered blocks and roles, concrete refs, normalized activation,
ordered profiles and settings, identity, coverage and shared vocabulary and library data.
It disregards the release date.

```sh
nix develop -c uv run python tools/kds/check_bundle.py \
  local/9c-merged-1.2.json dist/knx-device-semantics.json.gz
```

## Feature checklists

All 18 families use the same `name` and `features` shape and appear in 317 application versions.
The checklists contain 2,604 `covered`, 1,427 `not_present` and 64 `open` entries.
The other manufacturers account for all 11 application versions without an assigned checklist.

| Family and feature | Open reason | Application variants and versions |
| --- | --- | --- |
| `analog-io/difference` | The difference channel can compare independent sources and scale its result in project-specific units. | `005A-analog-io-2` 12, `005B-analog-io-4` 12 |
| `dali-gateway/environment` | Verify the commissioned input-device mapping and payloads for these sensor slots. | `0153-dali-pro64-legacy-layout` 10 |
| `dali-gateway/individual` | Verify the individual control refs and operating modes with commissioned devices for this firmware. | `0153-dali-pro64-legacy-layout` 10, `0154-dali-2x64-legacy-layout` 11, `0155-dali-64-legacy-layout` 11 |
| `dimmer-actuator/diagnostics` | Verify the payload and polarity of the untyped one-bit fault objects on hardware. | `001B-dimmer-4f-legacy-layout` 13, `001C-dimmer-2f-legacy-layout` 13, `001D-dimmer-2f-600w` 13, `001E-dimmer-1f-600w` 13 |
| `display-visualization/dimming` | The flat legacy slots share object numbers across modes. Verify the corresponding mode and feedback refs in a configured ETS project. | `0070-visualization-object-server-legacy-layout` 20 |
| `display-visualization/project-objects` | Generic object slots acquire their building function from the visualization project and group-address links. | `0070-visualization-object-server` 32, `0070-visualization-object-server-legacy-layout` 20, `0180-visualization-plus` 10 |
| `display-visualization/room-climate` | The flat legacy slots share object numbers across modes. Verify the corresponding mode and feedback refs in a configured ETS project. | `0070-visualization-object-server-legacy-layout` 20 |
| `display-visualization/scenes` | The flat legacy slots share object numbers across modes. Verify the corresponding mode and feedback refs in a configured ETS project. | `0070-visualization-object-server-legacy-layout` 20 |
| `display-visualization/shading` | The flat legacy slots share object numbers across modes. Verify the corresponding mode and feedback refs in a configured ETS project. | `0070-visualization-object-server-legacy-layout` 20 |
| `display-visualization/switching` | The flat legacy slots share object numbers across modes. Verify the corresponding mode and feedback refs in a configured ETS project. | `0070-visualization-object-server-legacy-layout` 20 |
| `logic-and-timing/gateway-data` | Each register has project-specific meaning, data type, scaling and direction. A register map is needed to assign a building function. | `0150-modbus-rtu` 10, `0150-modbus-rtu` 12 |
| `network-infrastructure/hvac-report` | The report field uses an untyped HVAC status byte. Verify the packed status against a configured sender. | `0133-ip-interface-router` 10, `0137-ip-interface-router` 20 |
| `power-and-energy/costs` | The tariff rate and cost refs have no DPT. Verify the configured scale and cent or euro encoding. | `0112-energy-meter-20a` 10, `0112-energy-meter-20a` 11, `0113-energy-meter-63a` 10, `0113-energy-meter-63a` 11 |
| `presence-detector/scenes` | Confirm whether the untyped scene output sends a scene number or scene control. | `0064-presence-ceiling-4s-legacy-layout` 24, `0065-presence-ceiling-cl-4s-legacy-layout` 24, `0066-presence-ceiling-3s-legacy-layout` 24, `0067-presence-ceiling-cl-3s-legacy-layout` 24, `0068-presence-ceiling-mini` 24 |
| `rf-devices/contact-alarm` | The separate alarm output has no cause in its ETS label. Exercise the handle to identify the event that triggers it. | `00F4-rf-fg` 10 |
| `rf-devices/keys` | The legacy key and output modes reuse object numbers with different selectors. Verify the configured pair and its feedback in ETS. | `00C9-rf-gta8-legacy-layout` 10, `00CA-rf-gtt8-legacy-layout` 10 |
| `rf-devices/measurement` | Verify the temperature output branch and any untyped telegram against the legacy firmware in ETS. | `00CA-rf-gtt8-legacy-layout` 10 |
| `rf-devices/shading` | The legacy key and output modes reuse object numbers with different selectors. Verify the configured pair and its feedback in ETS. | `00C9-rf-gta8-legacy-layout` 10, `00CA-rf-gtt8-legacy-layout` 10 |
| `rf-devices/switching` | The legacy key and output modes reuse object numbers with different selectors. Verify the configured pair and its feedback in ETS. | `00C9-rf-gta8-legacy-layout` 10, `00CA-rf-gtt8-legacy-layout` 10 |
| `room-climate/changeover` | Verify heat/cool polarity and automatic changeover behavior on this firmware. | `0041-room-controller-up` 14, `0044-room-controller-dial` 14, `0046-air-quality-controller` 10, `0047-glass-room-controller` 12 |
| `room-climate/faults` | Verify the relevant fault payload and distinguish sensor failure from equipment diagnostics. | `0041-room-controller-up` 14, `0042-temperature-controller-6f-din` 13, `0043-temperature-controller-6f` 13, `0044-room-controller-dial` 14, `0045-temperature-sensor-up` 14, `0047-glass-room-controller` 12, `0049-temperature-controller-2f` 13, `004A-temperature-controller-4f` 13 |
| `switch-actuator/status` | This firmware has no reviewed mapping for its relay feedback reference. | `0007-switch-24f-legacy-layout` 22, `0008-switch-2f-legacy-layout` 21, `0009-switch-16f-legacy-layout` 21, `000A-switch-16f-legacy-layout` 21, `000B-switch-8f-legacy-layout` 21, `000C-switch-4f-legacy-layout` 21, `000D-switch-2f-legacy-layout` 21, `000E-switch-1f-legacy-layout` 21, `0013-switch-20f-legacy-layout` 21, `0014-switch-12f-legacy-layout` 21, `0015-switch-8f-legacy-layout` 21, `0016-switch-4f-legacy-layout` 21 |
| `weather-sensor/scenes` | Verify whether the untyped facade output sends a scene number or scene control. | `004D-weather-station` 13 |

## Verification and warnings

- `nix develop -c just lint test validate build` passed after each merge and on the
  compact branch. The final run passed 182 tests, including `test_reference_chain`.
  Schema export and full release JSON Schema validation also passed.
- `kds fingerprint --check` passed for all 379 application occurrences in the MDT
  source archives and 23 catalogued application occurrences in the owner's archive.
  The owner's archive also contains two applications without catalog entries,
  `M-0004_A-0000-01-0F25` and `M-0004_A-9021-21-74ED-O000A`.
- R05 reports 353 communication refs without a declared DPT and three subtype
  differences. R12 reports 19 vocabulary similarities, including the direction-specific
  forced-switching blocks. R23 reports the remaining explicit selectors across
  241 device entries.
