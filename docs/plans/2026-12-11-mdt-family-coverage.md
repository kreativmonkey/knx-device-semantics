# MDT family coverage

The 2026-12-11 inventory has 232 application rows across 231 application numbers. It uses
the latest available builds from the public product pages and the complete ETS database.
The complete database also carries older product lines. The table includes them where
the complete database supplies the latest build found for that number. Application `0023`
has a relay program at version `20` and a blind program at version `39`, both published as
current downloads. The local checklist has 246 numbers. It matches 229 numbers in the
public downloads, and the downloads add `0402` and `0457`. The inventory keeps source
filenames, versions, product short names and module counts in ignored `local/`.
[Public ETS downloads](https://www.mdt-group.com/for-professionals/downloads/ets-product-data.html)

## Families

The ModuleDef IDs below are relative to the example application. Confirm the label, flags,
DPT, reference and active parameter conditions in ETS data before reusing a mapping. The
FunctionTypes and reusable entries in the last column are starting points for that review.

| Family | Apps | Repeated layout and example | FunctionTypes and reuse |
| --- | ---: | --- | --- |
| Switch actuators | 30 | Flat first output and repeated switching, staircase and pulse ModuleDefs in `0004`. `0211` and `0317` also have repeated measurement or synchronization modes. `0400` and `0402` share one program per range of hardware sizes. | `FT-1`, `actuator.switch`, `mdt/switch`. Review measurement separately with `XFB-ElectricalMeter`. |
| Blind actuators | 7 | Fixed object groups without Channels in `0028`/ `0029`. `0128` starts with a flat output and repeats blind `MD-1` and shutter `MD-2` for the other outputs. | `FT-7`, `actuator.blind`, `mdt/blind`, `mdt/blind-flat`. |
| Universal and room actuators | 9 | Repeated output pairs in `MD-1`/ `MD-2` and relay modes in `MD-3`/ `MD-5`–`MD-7` in `00C0`. `0213` and `0214` add inputs and nested definitions. | `FT-1`, `FT-7`, `mdt/switch-paired`, `actuator.switch`, `actuator.blind`. |
| Dimmers and LED controllers | 10 | Flat, numbered output groups in `001B`. Other builds use different channel layouts for multichannel loads and combined colour outputs. | `FT-1`, `FT-6`, standard dimming blocks and `XFB-ColourActuator`. |
| DALI gateways | 7 | Flat group channels in `0051`. Repeated lines, groups and devices are nested under `MD-1`–`MD-4` in `0154`. | `FT-1`, `FT-6`, standard dimming blocks and `XFB-ColourActuator`. Use `gira/dali-output` as a model for per-line prerequisites and verify MDT selectors independently. |
| Heating actuators | 6 | Flat zones in `003A` and eight `MD-2` zone slots in `013A`. | `FT-8`/ `FT-9` when the selected valve mode and available roles fit. |
| Wired push buttons | 33 | Repeated rockers and single keys in `0220` `MD-1`/ `MD-2`. Earlier generations use flat channels. | `FT-1`, `FT-6`, `FT-7`, `input.light-switch` and `input.push-button-raw` when supported. |
| Glass buttons and touch panels | 14 | `018A` uses repeated `MD-1` and `MD-2` slots for configurable controls. Other panels use flat channels or parameterized controls. | Same switch, dimming and blind roles as wired buttons. Reuse the owner `018A` mapping as the reference for mode guards. |
| Displays and visualization | 5 | Display entries, navigation and group-address links repeat within `0048` and `0180`. Channel declarations vary by device. | `FT-1`/ `FT-6`/ `FT-7` for exposed controls. Use fingerprint-only entries for interfaces without applicable functions. |
| Binary inputs and interfaces | 16 | Flat contacts in `012F`. `0476` repeats input modes across `MD-1`, `MD-2`, `MD-8` and `MD-9`. | `input.push-button-raw` for raw forwarding. `FT-1`, `FT-6`, `FT-7` for the corresponding evaluated modes. |
| Presence and motion | 23 | Parallel detector channels in `006C`. Some smaller variants use flat object clusters without Channels. | `sensor.occupancy`, `XFB-PresenceSensor`, brightness blocks and `FT-1` for switching outputs. |
| Weather and environmental sensors | 4 | Flat source channels in `004D`. Sensors report different sets of weather alarms and measurements. | `FT-7` for wind/rain alarm roles, room-temperature and brightness roles where applicable. |
| Room climate and HVAC | 20 | Mostly flat room measurements and control channels. `0140` repeats controller channels. The AC gateways expose one main equipment channel each. | `FT-8`/ `FT-9`, `XFB-IndoorClimateSensor`, `XFB-HvacUnit`. |
| IP, USB and line devices | 11 | Mostly application-level transport data. Some IP programs have flat auxiliary channels. | Start with fingerprints as for `0137` and `0138`. Review exposed auxiliary functions separately. |
| Power supplies and energy meters | 5 | Per-phase `MD-1` and `MD-2` in `0112`. `0457` has three device-mode ModuleDefs. | Reuse `XFB-ElectricalMeter` and `meter.electricity-import` where energy and instantaneous active power are both available. |
| RF+ devices | 24 | Flat keys, contacts and outputs in typical apps, for example `00E6`. Keep transport-only entries distinct from functions. | Reuse switch, blind, dimmer, heating and input roles by behaviour. `FT-10` applies to switchable sockets. |
| Logic, timers, safety and system gateways | 6 | `044B` repeats `MD-2` logic slots. Timer and gateway data use separate configurable channels. | `FT-0` for custom ETS functions. Reuse standard switch roles for binary outputs with known behaviour. |
| Analog I/O | 2 | Flat input/output object groups in `005A` and `005B`. | Choose roles by configured signal and direction. Add an extension only when a specific supported signal needs one. |

## Pilot

Switch profiles configure independent binary switching with normal feedback. Blind profiles
configure movement and slat step/stop. The selected refs follow the ETS branches for
those settings. Metering, pulse and staircase modes, synchronized outputs, shutter-specific
stop modes, and binary inputs on combined devices remain separate mappings. The published
switch and blind applications covered are listed below.

- Switch applications `0004/32`, `0007–0008/23`, `0009/32`, `000A–000E/23`, `0011–0012/12`,
  `0013–0016/32`, `001A/20`, `0023/20`, `00A4–00A9/32`, `0211–0212/31`,
  `0317–0319/31`, `0400/10`, `0402/10`.
- Blind applications `0023/39`, `0028–002B/38`, `0128–0129/43`.
- The pilot also retains owner coverage for `00C0/41` switching and `0317/30`. Existing profiles retain
  their scopes, settings, titles and evidence. Migrated IDs and `provides` references use the
  shared module namespace.

An application includes the shared module over the applicable instance range. Use
`module_def` for native instances and `name_template` with exact refs when the flat
layout has multiple mode-specific refs. An include's `instance_bindings` can supply a
shared selector or a list of concrete selectors ordered by the inclusive range. Treat parameter
bindings as application-relative. Keep the hardware choice in `0400` and `0402` as a
profile prerequisite. Each profile only changes its channel mode.

## Remaining work

Start with wired buttons and binary inputs. They reuse the existing light-switch and raw-input
profiles and exercise both flat and repeated channel layouts. Continue with universal
actuators and climate devices. Check nested and allocator-dependent ModuleDefs in `0213`,
`0214` and the DALI gateways before promising complete fingerprints for those applications.
Separate transport-only entries can use identity and format-2 fingerprints.

The current downloads did not contain checklist numbers `0005`, `0006`, `000F`, `0010`,
`0017`–`0019`, `001F`, `0033`, `0034`, `0037`–`0039`, `004E`, `0060`, `0061`
and `00C8`. These entries are outside the current pilot. The checklist and the public
archive show no MDT application or product row available solely in a legacy `.vd*` format.
[Discontinued ETS data](https://www.mdt-group.com/static/produktarchiv/download-archiv.html)
