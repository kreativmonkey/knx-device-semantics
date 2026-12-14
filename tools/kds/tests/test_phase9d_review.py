from doctest import DocTestParser, DocTestRunner
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from kds.expand import expand_entry
from kds.fingerprint import load_fingerprint
from kds.model import AbsenceEvidence, ApplicationFile, SelectorSeries
from kds.repo import load_contribution
from kds.validate.rules_profiles import activation_proven, block_activation, profile_settings

_ROOT = Path(__file__).parents[3]
_MDT = _ROOT / "devices/M-0083"


@pytest.mark.parametrize(
  ("module", "parent", "layout", "selector", "on_ref", "off_ref"),
  [
    ("MD-1_M-3_MI-1", "P-147_R-1097", 1, "P-12_R-14", "R-6", "R-7"),
    ("MD-1_M-7_MI-1", "P-148_R-1098", 1, "P-12_R-14", "R-6", "R-7"),
    ("MD-2_M-4_MI-1", "P-147_R-1097", 2, "P-18_R-26", "R-10", "R-11"),
    ("MD-2_M-8_MI-1", "P-148_R-1098", 2, "P-18_R-26", "R-10", "R-11"),
  ],
)
def test_rf_priority_modes_activate_one_block(
  module: str, parent: str, layout: int, selector: str, on_ref: str, off_ref: str
) -> None:
  directory = _MDT / "00F2-rf-tal55"
  fp = load_fingerprint(directory / "fingerprints/12.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  blocks = [
    block
    for block in expand_entry(entry, "12", modules).blocks
    if block.block == "XFB-PriorityOverride" and (block.channel or "").startswith(module + "_")
  ]
  for mode, ref in [(1, on_ref), (2, off_ref)]:
    writes = {"P-10_R-0": 0, "P-128_R-1078": 1, parent: layout, f"{module}_{selector}": mode}
    values = {fp.param_by_id[key].parameter: value for key, value in writes.items()}
    active = [
      block
      for block in blocks
      if (guard := block_activation(block, fp)) is not None
      and activation_proven(guard, fp, values=values)
    ]
    assert [[point.com_object for point in block.datapoints] for block in active] == [
      [f"{module}_O-2-5_{ref}"]
    ]
    assert active[0].when is None


@pytest.mark.parametrize(
  ("variant", "version", "ref", "direction", "flags"),
  [
    ("0070-visualization-object-server", "32", "MD-1_M-1_MI-1_O-2-0_R-115", "output", "CT"),
    ("0070-visualization-object-server", "32", "MD-1_M-1_MI-1_O-2-1_R-117", "status", "CWTU"),
    ("0070-visualization-object-server-legacy-layout", "20", "O-21_R-19693", "input", "CW"),
  ],
)
def test_visualization_maps_day_night_wire_directions(
  variant: str, version: str, ref: str, direction: str, flags: str
) -> None:
  directory = _MDT / variant
  fp = load_fingerprint(directory / "fingerprints" / f"{version}.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  assert entry.application.coverage[version]["day-night"] == "covered"
  points = [
    point
    for block in expand_entry(entry, version, modules).blocks
    for point in block.datapoints
    if point.com_object == ref and point.role == "XDR-DayNightState"
  ]
  assert len(points) == 1 and direction in (points[0].name or "").lower()
  assert fp.ko_by_id[ref].flags == flags


def test_visualization_groups_day_night_output_and_feedback_per_mode() -> None:
  directory = _MDT / "0070-visualization-object-server"
  fp = load_fingerprint(directory / "fingerprints/32.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  blocks = [
    block
    for block in expand_entry(entry, "32", modules).blocks
    if block.id.startswith("mdt/visualization-status#1/") and block.block == "XFB-DayNightSignal"
  ]
  prefix = "MD-1_M-1_MI-1_"
  assert {
    tuple(point.com_object.removeprefix(prefix) for point in b.datapoints) for b in blocks
  } == {
    ("O-2-0_R-115", "O-2-1_R-117"),
    ("O-2-0_R-137", "O-2-1_R-138"),
    ("O-2-0_R-123",),
  }


def test_legacy_dimmer_groups_the_absolute_command_and_feedback() -> None:
  directory = _MDT / "001B-dimmer-4f-legacy-layout"
  fp = load_fingerprint(directory / "fingerprints/13.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  blocks = {block.id: block for block in expand_entry(entry, "13", modules).blocks}
  assert "mdt/brightness-status#1/brightness-status" not in blocks
  assert [
    (point.com_object, point.role) for point in blocks["mdt/brightness#1/brightness"].datapoints
  ] == [("O-3_R-10003", "DR-14"), ("O-5_R-10005", "DR-4")]


@pytest.mark.parametrize(
  ("directory_name", "version", "comfort", "current"),
  [
    ("0048-glass-central-panel", "13", "O-6_R-21", "O-29_R-93"),
    ("0054-smart-central-panel", "14", "O-151_R-91", "O-171_R-98"),
  ],
)
def test_thermostats_distinguish_comfort_and_current_setpoints(
  directory_name: str, version: str, comfort: str, current: str
) -> None:
  directory = _MDT / directory_name
  fp = load_fingerprint(directory / "fingerprints" / f"{version}.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  blocks = expand_entry(entry, version, modules).blocks
  owners = {
    point.com_object: (block.id, point.name)
    for block in blocks
    for point in block.datapoints
    if point.com_object in {comfort, current}
  }
  assert owners[comfort][0] != owners[current][0]
  assert owners[comfort][1] == "Comfort temperature setpoint"
  assert owners[current][1] == "Effective temperature setpoint"


def test_rf_dimmer_groups_toggle_feedback_with_both_commands() -> None:
  directory = _MDT / "00C9-rf-gta8"
  fp = load_fingerprint(directory / "fingerprints/11.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  blocks = {block.id: block for block in expand_entry(entry, "11", modules).blocks}
  assert "mdt/rf-button-key#1/dim-key" not in blocks
  assert [
    point.role for point in blocks["mdt/rf-button-key#1/rf-button-key-dim-key"].datapoints
  ] == ["DR-1", "DR-3", "DR-2"]


@pytest.mark.parametrize(
  ("directory", "version", "withheld", "retained"),
  [
    ("M-0085/0063-smart-touch-3g", "11", "page-1-icon-2-switch", "page-1-icon-1-switch"),
    ("M-0085/007D-button-lcd-55", "11", "rocker-1-switch", "button-1-switch"),
    (
      "M-00FA/A012-sensor-wire-pm-logic-button-bi",
      "42",
      "occupancy",
      "openknx/virtual-button#1/short-switch-long-blind",
    ),
  ],
)
def test_presets_missing_factory_layout_requirements_are_not_offered(
  directory: str, version: str, withheld: str, retained: str
) -> None:
  device = _ROOT / "devices" / directory
  fp = load_fingerprint(device / "fingerprints" / f"{version}.json.gz")
  entry, modules = load_contribution(_ROOT, device, fp)
  expanded = expand_entry(entry, version, modules)
  assert not expanded.findings
  profiles = {profile.id for profile in expanded.profiles}
  assert withheld not in profiles
  assert retained in profiles
  assert any(block.id == withheld for block in expanded.blocks)


@pytest.mark.parametrize(
  ("variant", "version", "ref", "channel"),
  [
    ("0070-visualization-object-server", "32", "MD-1_M-1_MI-1_O-2-0_R-115", "CH-2"),
    ("0070-visualization-object-server", "32", "MD-1_M-200_MI-1_O-2-0_R-137", "CH-23"),
    ("0070-visualization-object-server", "32", "MD-3_M-209_MI-1_O-2-0_R-8", "CH-16"),
    ("0070-visualization-object-server-legacy-layout", "20", "O-21_R-19693", "CH-16"),
  ],
)
def test_visualization_exports_day_night_under_the_ets_channel(
  variant: str, version: str, ref: str, channel: str
) -> None:
  directory = _MDT / variant
  fp = load_fingerprint(directory / "fingerprints" / f"{version}.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  blocks = expand_entry(entry, version, modules).blocks
  assert any(
    block.channel == channel
    and block.block == "XFB-DayNightSignal"
    and any(point.com_object == ref for point in block.datapoints)
    for block in blocks
  )


def test_documented_first_use_write_order_exposes_blind_objects() -> None:
  directory = _MDT / "0222-button-55"
  fp = load_fingerprint(directory / "fingerprints/20.json.gz")
  table = fp.activation
  assert table is not None
  entry, modules = load_contribution(_ROOT, directory, fp)
  expanded = expand_entry(entry, "20", modules)
  profile = next(preset for preset in expanded.profiles if preset.id == "button-55-rocker-1-blind")
  assert not profile.prerequisites
  writes = {setting.param: setting.value for setting in profile.set if setting.param is not None}
  mode = table.for_ref("MD-1_M-1_MI-1_P-2_R-2")

  class SettledEditor:
    def __init__(self) -> None:
      self.values = {fp.param_by_id["P-8_R-16"].parameter: 0}
      self.instance_exists = False

    def apply_parameter_values(self, batch: dict[str, int]) -> None:
      self.values.update(
        (fp.param_by_id[ref].parameter, value)
        for ref, value in batch.items()
        if self.instance_exists or not ref.startswith("MD-")
      )

    def settle(self) -> None:
      self.instance_exists = activation_proven(mode, fp, values=self.values)

  guards = [
    guard
    for block in expanded.blocks
    if block.id in profile.provides and (guard := block_activation(block, fp)) is not None
  ]
  assert guards
  editor = SettledEditor()
  editor.apply_parameter_values(writes)
  editor.settle()
  assert editor.instance_exists
  assert not all(activation_proven(guard, fp, values=editor.values) for guard in guards)

  editor = SettledEditor()
  path = _ROOT / "docs/specs/2026-12-10-knx-device-semantics-design.md"
  section = (
    path.read_text().partition("#### Applying first-use module writes")[2].split("### ", 1)[0]
  )
  example = DocTestParser().get_doctest(
    section.replace("```", ""),
    {
      "editor": editor,
      "parent_writes": {ref: value for ref, value in writes.items() if not ref.startswith("MD-")},
      "instance_writes": {ref: value for ref, value in writes.items() if ref.startswith("MD-")},
    },
    "first-use module writes",
    str(path),
    0,
  )
  assert DocTestRunner().run(example).failed == 0
  assert all(activation_proven(guard, fp, values=editor.values) for guard in guards)


@pytest.mark.parametrize(
  ("variant", "version", "profile_id", "selector"),
  [
    ("0222-button-55", "20", "button-55-rocker-1-blind", "MD-1_M-1_MI-1_P-107_R-383"),
    (
      "018B-glass-button-ii-smart",
      "30",
      "glass-button-smart-layout-12-4-blind",
      "MD-2_M-16_MI-1_P-126_R-451",
    ),
  ],
)
def test_new_blind_profile_owns_the_initial_operation_selector(
  variant: str, version: str, profile_id: str, selector: str
) -> None:
  directory = _MDT / variant
  fp = load_fingerprint(directory / "fingerprints" / f"{version}.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  expanded = expand_entry(entry, version, modules)
  profile = next(profile for profile in expanded.profiles if profile.id == profile_id)
  # A factory rocker has no value for the inactive module's operation selector.
  factory_values: dict[str, int] = {}
  assert all(condition.param in factory_values for condition in profile.prerequisites)
  assert {setting.param: setting.value for setting in profile.set}[selector] == 0
  blocks = [block for block in expanded.blocks if block.id in profile.provides]
  assert not list(
    profile_settings(
      profile,
      blocks,
      expanded.blocks,
      fp,
      directory,
      profile.id,
      derived=True,
      application=directory,
    )
  )


@pytest.mark.parametrize(
  ("variant", "alias", "column", "first", "count", "repeat", "skip"),
  [
    ("0014-switch-12f", "mdt/staircase-timer", "channel", "CH-13", 7, 2, [2, 4]),
    ("00A4-switch-12f", "mdt/staircase-timer", "channel", "CH-13", 7, 2, [2, 4]),
    (
      "0058-heating-6f",
      "mdt/cooling-demand",
      "heating-demand-object-1",
      "O-162_R-707",
      6,
      1,
      [1, 4],
    ),
    ("0032-binary-input-4f", "mdt/dim-key-2-preset-1", "preset-set-1", "P-1007_R-1007", 2, 2, []),
  ],
)
def test_regular_ets_selector_runs_use_series(
  variant: str, alias: str, column: str, first: str, count: int, repeat: int, skip: list[int]
) -> None:
  raw: object = YAML(typ="safe").load(_MDT / variant / "application.yaml")  # pyright: ignore[reportUnknownMemberType]
  entry = ApplicationFile.model_validate(raw)
  include = next(include for include in entry.includes if include.scope_id == alias)
  binding = include.instance_bindings[column]
  parts = binding if isinstance(binding, list) else [binding]
  assert any(
    isinstance(part, SelectorSeries)
    and (part.first, part.count, part.repeat, part.skip) == (first, count, repeat, skip)
    for part in parts
  )


def test_blind_push_button_wind_alarm_is_a_received_value() -> None:
  raw: object = YAML(typ="safe").load(  # pyright: ignore[reportUnknownMemberType]
    _MDT / "00A2-button-blind-smart/application.yaml"
  )
  entry = ApplicationFile.model_validate(raw)
  fingerprint = load_fingerprint(_MDT / "00A2-button-blind-smart/fingerprints/10.json.gz")
  flags = fingerprint.ko_by_id["O-11_R-142"].flags
  assert "W" in flags and "T" not in flags
  for feature in ("display-alarm", "display-text"):
    evidence = entry.absence_evidence["10"][feature]
    if isinstance(evidence, AbsenceEvidence):
      assert evidence.ref == "O-11_R-142" and "receiv" in evidence.reason.lower()
    else:
      assert any("O-11_R-142" in row.references() and "receiv" in row.reason for row in evidence)


@pytest.mark.parametrize(
  ("variant", "version", "feature", "ref", "role"),
  [
    ("00F7-rf-fkw", "10", "contact-alarm", "O-3_R-10", "XDR-WindowOpenTimeout"),
    ("0042-temperature-controller-6f-din", "13", "protection", "O-3_R-4", "XDR-ThresholdUnderrun"),
    ("0043-temperature-controller-6f", "13", "protection", "O-3_R-4", "XDR-ThresholdUnderrun"),
    ("0049-temperature-controller-2f", "13", "protection", "O-37_R-106", "XDR-ThresholdExceeded"),
    ("004A-temperature-controller-4f", "13", "protection", "O-4_R-5", "XDR-ThresholdExceeded"),
    (
      "0056-bus-power-supply-diagnostics",
      "11",
      "supply-fault",
      "O-10_R-25",
      "XDR-ThresholdUnderrun",
    ),
    (
      "0056-bus-power-supply-diagnostics",
      "12",
      "supply-fault",
      "O-10_R-25",
      "XDR-ThresholdUnderrun",
    ),
    ("0041-room-controller-up", "14", "protection", "O-3_R-4", "XDR-ThresholdUnderrun"),
    ("00C9-rf-gta8", "11", "dimming", "O-1_R-10003", "DR-3"),
    (
      "0064-presence-ceiling-4s-legacy-layout",
      "24",
      "external-motion",
      "O-10_R-10011",
      "XDR-ExternalMotion",
    ),
  ],
)
def test_confirmed_ets_alarms_are_covered(
  variant: str, version: str, feature: str, ref: str, role: str
) -> None:
  directory = _MDT / variant
  fp = load_fingerprint(directory / "fingerprints" / f"{version}.json.gz")
  entry, modules = load_contribution(_ROOT, directory, fp)
  assert entry.application.coverage[version][feature] == "covered"
  expanded = expand_entry(entry, version, modules)
  assert any(
    (point.com_object, point.role) == (ref, role)
    for block in expanded.blocks
    for point in block.datapoints
  )
