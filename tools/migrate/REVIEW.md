# Function mapping review

Run `uv run python tools/migrate/inventory.py --check` from the repository root.
The 2,802 authored datapoints yield 218 distinct pairs across 57 blocks. The check
requires exactly one target per occurrence, one function per source block,
unchanged allowed DPT sets, valid definitions and no unused overrides or functions.

| Domain | Functions |
| --- | ---: |
| climate | 14 |
| diagnostics | 8 |
| energy | 4 |
| input | 5 |
| light | 5 |
| presence | 2 |
| safety | 3 |
| shading | 1 |
| system | 11 |
| time | 3 |
| weather | 3 |
| ventilation | 1 |
| Total | 60 |

## Decisions to review

- Separate time, weather, diagnostics and safety. Put cross-cutting features, diagnostics,
  leak detection and analog outputs in `system`. Use `energy.socket` for FT-10.
  It inherits switching along with dimming and presence lighting. Only the
  detector's switch command limits senders to one.
- Map standard switching, dimming and blind counterparts to opposite sides.
  Map the brightness sensor to the measurement owner. Wind and rain alarms
  belong to a separate function so weather sensors can feed both blinds and
  displays. DR-15 and DR-16 describe feedback. Write-only targets use the
  position commands from BlindPosition, without a standard role.
- Treat the 67 legacy `standard_candidate` references as comparison evidence.
  Copy exact matches through shared functions. Promoting all candidates would
  reuse FB/side keys and falsely identify signals such as wind speed as DR-7
  (wind alarm), or scene recall as DR-1 (on/off). Retain distinctions between
  points in their descriptions and between functions in `distinct_from`.
- Pair scene trigger with recall, forced switching with its sender, and colour
  commands with their receivers. Combine colour components with colour control.
  Group clock distribution and synchronization, with separate correction points
  for clocks accepting and publishing time in one block. Clock-only receivers
  consume the published points. Separate solar events and day/night state.
- Split climate blocks into temperature, humidity, air quality, setpoint and
  operating mode, window state, valve control (FT-8 binary, FT-9 proportional),
  equipment mode, changeover, fan and protection functions. A thermostat owns
  its setpoint, consumes measured temperature and sends valve demand.
  HVAC power and setpoint share a function extending room setpoint.
- Compose indoor temperature and humidity, thermostat measurement and setpoint,
  and weather alarms and illuminance. Each point pairs through its original
  function. Thermostats own setpoints and consume temperature.
- Share electricity metering across pulse and direct meters. Extract current,
  voltage, thresholds, humidity, CO₂, illuminance and weather measurements
  from generic analog channels. Split diagnostics into fault, operation,
  supervision, protection, runtime, log and web access. Reuse bus states for
  indicators, notifications and displays. Keep display text, alarms and
  brightness together. A display consumes occupancy and ambient light.
- Some templates combine writes and reports. Use `both` for hue, saturation,
  display brightness, thermal changeover, setpoint and operating mode.
  Treat ambiguous air quality and HVAC temperature channels as owners.
  Some continuous-demand templates mix transmitting and receiving instances.
  Use the predominant direction and review the exceptions with R26. A
  file/block override cannot distinguish instances of the same template.

## Overrides

The initial review covered 52 role-level overrides. Each row below names the directory
containing `semantics.yaml`. Module names are relative to `modules/mdt/`.
Ranges include both endpoints.

| Directory | Local blocks | Target or reason |
| --- | --- | --- |
| presence-detector | switch, switch-2 through switch-6, switch-8, switch-status, switch-status-2 | presence.light-control, control |
| rf-devices | relay-4, rf-socket-relay, rf-socket-relay-2 | energy.socket, actuator |
| universal-room-actuator | central-movement, position-command, position-command-2 | Blind and slat targets |
| universal-room-actuator | continuous-demand-1 through continuous-demand-5 | climate.valve, control |
| universal-room-actuator | switching-demand-1 through switching-demand-10, valve-command-4, valve-command-9 | climate.valve-switch, control |
| display-visualization | day-night-output, day-night-output-alternate | Day/night producer |
| weather-sensor | day-night-state, day-night-state-2 | Day/night producer |
| display-visualization | thermostat-control-7 | climate.thermostat, mixed sides |
| display-visualization | weather-status-display | shading.weather-display, control |
| panel-ventilation | ventilation | Fan stage consumer |
| room-climate | setpoint-4 | Standalone room setpoint |
| devices/M-015B/0200-comfoconnect | external-temperature-target | Standalone room setpoint |
| devices/M-0085/0063-smart-touch-3g and devices/M-0085/007D-button-lcd-55 | indoor-climate | climate.indoor, actuator |

## Corrections from expanded KO flags

After the 52 reviewed overrides, R26 identified five more unambiguous side
overrides. The OpenKNX virtual-button input consumes the physical button state
(write only). The short/long button profile requires that consumer side.
The dew-point alarm outputs on M-0083 applications 005C, 005D, 005E and 005F
publish the alarm (transmit only). Within the two day/night output blocks,
only the feedback datapoint overrides the producer side.
