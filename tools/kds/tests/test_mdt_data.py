from pathlib import Path

import pytest

from kds.expand import expand_application
from kds.model import Block
from kds.repo import Repo, load_repo
from kds.validate.rules_refs import block_fingerprint

_ROOT = Path(__file__).parents[3]


@pytest.fixture(scope="module")
def mdt_repo() -> Repo:
  return load_repo(_ROOT)


def test_fan_feedback_supports_fan_stage_encoding(mdt_repo: Repo) -> None:
  fn = mdt_repo.vocab.function("ventilation.fan")
  assert fn and "DPST-5-100" in fn.points["stage-status"].dpt


def test_central_panels_share_ventilation_and_keep_aliases(mdt_repo: Repo) -> None:
  expected = [
    ("0048-glass-central-panel", "mdt/glass-central-panel-layout-6"),
    ("0054-smart-central-panel", "mdt/smart-central-panel-layout-7"),
  ]
  for variant, alias in expected:
    entry = mdt_repo.applications[_ROOT / "devices/M-0083" / variant]
    assert any(
      include.module == "mdt/panel-ventilation" and include.scope_id == alias
      for include in entry.application.includes
    )


def test_dedicated_schedules_implement_timed_switch(mdt_repo: Repo) -> None:
  devices = _ROOT / "devices/M-0083"
  for directory in ("0055-time-switch", "0255-time-switch-display"):
    entry = mdt_repo.applications[devices / directory]
    for version in entry.application.versions:
      expanded = expand_application(mdt_repo, entry, version)
      assert not expanded.findings
      assert sum(profile.implements == "logic.timed-switch" for profile in expanded.profiles) == 20


def test_legacy_temperature_humidity_version_reuses_current_variant(mdt_repo: Repo) -> None:
  devices = _ROOT / "devices/M-0083"
  variant = mdt_repo.applications[devices / "005E-temperature-humidity-sensor"]
  assert variant.application.versions == ["13", "14"]
  older = expand_application(mdt_repo, variant, "13")
  current = expand_application(mdt_repo, variant, "14")
  for expanded in (older, current):
    assert not expanded.findings
    assert {
      point.com_object: point.point for block in expanded.blocks for point in block.datapoints
    } == {
      "O-53_R-133": "temperature",
      "O-54_R-134": "temperature",
      "O-55_R-131": "high",
      "O-60_R-135": "fault",
      "O-61_R-141": "relative",
      "O-68_R-143": "fault",
      "O-69_R-144": "absolute",
      "O-72_R-147": "alarm",
    }
  assert len(older.profiles) == len(current.profiles) == 2
  coupler = mdt_repo.applications[devices / "0035-line-coupler"]
  assert coupler.application.versions == ["30", "31"]
  assert not list(devices.glob("*-archive"))


def test_rf_rocker_equivalence_checks_the_actual_stop_reference(mdt_repo: Repo) -> None:
  entry = mdt_repo.applications[_ROOT / "devices/M-0083/00C9-rf-gta8"]
  expanded = expand_application(mdt_repo, entry, "11")
  fingerprint = entry.fingerprints["11"]
  blocks = {block.id: block for block in expanded.blocks}
  blind = blocks["mdt/rf-button-rocker#1/blind"]
  switch = blocks["mdt/rf-button-rocker#1/switch"]
  move, stop = blind.datapoints
  (switch_point,) = switch.datapoints
  assert (stop.com_object, switch_point.com_object) == ("O-1_R-10001", "O-0_R-38")
  assert fingerprint.ko_by_id[stop.com_object].dpt == "DPST-1-1"
  assert fingerprint.ko_by_id[switch_point.com_object].dpt == "DPST-1-1"

  file, path = expanded.block_origins[expanded.blocks.index(blind)]
  assert list(block_fingerprint(blind, fingerprint, mdt_repo.vocab, file, path)) == []
  wrong_stop = stop.model_copy(update={"com_object": switch_point.com_object})
  wrong_blind = blind.model_copy(update={"datapoints": [move, wrong_stop]})
  (finding,) = block_fingerprint(wrong_blind, fingerprint, mdt_repo.vocab, file, path)
  assert (finding.rule, finding.severity, finding.yaml_path) == (
    "R05",
    "warning",
    f"{path}.datapoints[1].com_object",
  )


def test_virtual_button_binary_blind_refs_are_scoped_to_the_module(mdt_repo: Repo) -> None:
  entry = mdt_repo.applications[_ROOT / "devices/M-00FA/A012-raumcontroller"]
  expanded = expand_application(mdt_repo, entry, "55")
  blind = next(block for block in expanded.blocks if block.id == "openknx/virtual-button#1/blind")
  fingerprint = entry.fingerprints["55"]
  assert [point.point for point in blind.datapoints] == ["move", "step-stop"]
  assert {fingerprint.ko_by_id[point.com_object].dpt for point in blind.datapoints} == {"DPST-1-1"}
  file, path = expanded.block_origins[expanded.blocks.index(blind)]
  assert list(block_fingerprint(blind, fingerprint, mdt_repo.vocab, file, path)) == []
  findings = list(
    block_fingerprint(blind, fingerprint, mdt_repo.vocab, entry.dir / file.name, path)
  )
  assert [(f.rule, f.severity) for f in findings] == [("R05", "warning"), ("R05", "warning")]


def test_native_equivalence_applies_across_slots_in_the_evidenced_block(mdt_repo: Repo) -> None:
  entry = mdt_repo.applications[_ROOT / "devices/M-0083/0070-visualization-object-server"]
  expanded = expand_application(mdt_repo, entry, "32")
  fingerprint = entry.fingerprints["32"]
  for instance in (1, 200):
    blind = next(
      block
      for block in expanded.blocks
      if block.id == f"mdt/visualization-layout-2#{instance}/blind-1"
    )
    file, path = expanded.block_origins[expanded.blocks.index(blind)]
    assert not list(block_fingerprint(blind, fingerprint, mdt_repo.vocab, file, path))
    outside_scope = blind.model_copy(update={"id": f"mdt/visualization-layout-2#{instance}/other"})
    (warning,) = block_fingerprint(outside_scope, fingerprint, mdt_repo.vocab, file, path)
    assert (warning.rule, warning.severity) == ("R05", "warning")


def test_valve_position_direction_follows_bound_objects(mdt_repo: Repo) -> None:
  flags_seen: set[str] = set()
  for variant in ("0213-room-6out-8in", "0214-room-8out-10in", "00F3-rf-hva1"):
    entry = mdt_repo.applications[_ROOT / "devices/M-0083" / variant]
    for version, fp in entry.fingerprints.items():
      for block in expand_application(mdt_repo, entry, version).blocks:
        if block.function != "climate.valve":
          continue
        for dp in block.datapoints:
          if dp.point == "position":
            flags = fp.ko_by_id[dp.com_object].flags
            flags_seen.add(flags)
            assert ("T" if (dp.side or block.side) == "control" else "W") in flags
  assert {"CW", "CRT", "CT"} <= flags_seen


def test_output_facts(mdt_repo: Repo) -> None:
  def blocks(variant: str, version: str) -> dict[str, Block]:
    entry = mdt_repo.applications[_ROOT / "devices/M-0083" / variant]
    return {b.id: b for b in expand_application(mdt_repo, entry, version).blocks}

  relay = blocks("0007-switch-24f", "23")
  assert relay["mdt/relay#1/relay"].alternative_functions == ["energy.socket"]
  assert relay["mdt/relay-2#1/relay-2"].central
  blind = blocks("0029-blind-4f", "38")
  assert blind["mdt/blind-2#1/blind-2"].central
  assert blind["mdt/blind-position#2/blind-position"].central
  for block in blind.values():
    for point in block.datapoints:
      number = int(point.com_object.split("_")[0][2:])
      if number >= 23:
        assert block.output == f"motor-{1 + (number - 23) // 29}"
      else:
        assert block.central
  dimmer = blocks("001B-dimmer-4f", "23")
  assert dimmer["mdt/dimmer-central#1/absolute-4"].central
  assert dimmer["mdt/dimmer-output#2/absolute"].output == "load-2"
  assert dimmer["mdt/dimmer-output#2/switch-2"].output == "load-2"
  assert dimmer["mdt/dimmer-paired#1/absolute-2"].output == "pair-1"
  assert dimmer["mdt/staircase#8/staircase-2"].output == "pair-1"


def test_legacy_relay_outputs_stay_within_the_physical_bank(mdt_repo: Repo) -> None:
  for path, entry in mdt_repo.applications.items():
    if "-switch-" not in path.name or not path.name.endswith("-legacy-layout"):
      continue
    if "21" not in entry.application.versions:
      continue
    count = int(path.name.split("-")[2].removesuffix("f"))
    blocks = expand_application(mdt_repo, entry, "21").blocks
    assert {b.output for b in blocks if b.output} == {f"load-{i + 1}" for i in range(count)}


@pytest.mark.parametrize(
  ("directory", "alias", "central_count"),
  [
    ("M-0083/0011-switch-6f-power", "mdt/relay-3", 1),
    ("M-0083/0012-switch-3f-power", "mdt/function-lock", 1),
    ("M-0083/001B-dimmer-4f-legacy-layout", "mdt/switch", 1),
    ("M-0083/00E6-rf-akk2up", "mdt/rf-relay-central-ungated", 1),
    ("M-0083/00C9-rf-gta8", "mdt/rf-button-central-four-relays", 2),
    ("M-0008/C030-dali-gateway-colour-2f", "gira/dali-1-central", 16),
  ],
)
def test_central_ets_placement(
  mdt_repo: Repo, directory: str, alias: str, central_count: int
) -> None:
  entry = mdt_repo.applications[_ROOT / "devices" / directory]
  for version in entry.application.versions:
    blocks = expand_application(mdt_repo, entry, version).blocks
    shared = [b for b in blocks if b.id.startswith(f"{alias}#") and b.central]
    assert len(shared) == central_count
    assert all(b.channel and b.output is None for b in shared)
    assert any(b.channel and not b.central for b in blocks)
