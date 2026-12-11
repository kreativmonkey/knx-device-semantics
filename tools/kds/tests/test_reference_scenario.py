from pathlib import Path
from typing import Any

from kds.build import build_bundle

_ROOT = Path(__file__).parents[3]
_SWITCH = "FB-Light.20Switching.20Actuator.20Basic"
_BLIND = "FB-Sunblind.20Actuator.20Basic"
_MOVEMENT_ROLES = {"DR-5", "DR-6"}


def test_reference_chain() -> None:
  bundle = build_bundle(_ROOT, "2026.12.10")
  apps = {
    (app["manufacturer"], app["application_number"], app["version"]): app
    for app in bundle["applications"]
  }
  intesis = apps["M-0077", "000C", "15"]
  inputs = [p for p in intesis["profiles"] if p["implements"] == "input.push-button-raw"]
  assert len(inputs) == 4
  outputs = {
    dp["com_object"]
    for block in intesis["blocks"]
    if any(block["id"] in p["provides"] for p in inputs)
    for dp in block["datapoints"]
    if dp["role"] == "XDR-RawButton"
  }
  assert outputs == {"O-120_R-14", "O-122_R-25", "O-124_R-33", "O-126_R-36"}
  edges = [
    ("UP-40_R-15", "UP-41_R-43"),
    ("UP-84_R-101", "UP-91_R-102"),
    ("UP-119_R-142", "UP-120_R-145"),
    ("UP-142_R-194", "UP-145_R-197"),
  ]
  for index, (rising, falling) in enumerate(edges, 1):
    profile = next(p for p in inputs if p["id"] == f"input-{index}")
    settings = {setting["param"]: setting["value"] for setting in profile["set"]}
    # ETS action enums 0 and 1 send On (payload 1) and Off (payload 0), respectively.
    assert (settings[rising], settings[falling]) == (0, 1)

  room = apps["M-00FA", "A012", "55"]
  buttons = [p for p in room["profiles"] if p["implements"] == "button.short-switch-long-blind"]
  assert {p["scope"]["instance"] for p in buttons} == set(range(1, 11))
  button = next(p for p in buttons if p["scope"]["instance"] == 1)
  assert button["scope"]["module"] == "openknx/virtual-button"
  roles = {
    dp["role"]: dp["com_object"]
    for block in room["blocks"]
    if block["id"] in button["provides"]
    for dp in block["datapoints"]
  }
  assert roles == {
    "XDR-RawButton": "O-611_R-500101102",
    "DR-1": "O-616_R-500110101",
    "DR-2": "O-613_R-500102101",
    "DR-5": "O-617_R-500110201",
    "DR-6": "O-620_R-500110501",
  }

  switches = [("0011", "12", 6), ("00C0", "41", 24), ("0211", "31", 6), ("0317", "30", 12)]
  blinds = [("0029", "38", 4), ("0128", "43", 8)]
  for number, version, channels in switches:
    _assert_channels(apps["M-0083", number, version], _SWITCH, {"DR-1", "DR-2"}, channels)
  for number, version, channels in blinds:
    _assert_channels(apps["M-0083", number, version], _BLIND, _MOVEMENT_ROLES, channels)
  blind4 = apps["M-0083", "0029", "38"]
  assert len(blind4["profiles"]) == 4
  assert {tuple(profile["provides"]) for profile in blind4["profiles"]} == {
    (block["id"],) for block in blind4["blocks"]
  }
  assert all(profile["scope"]["application"] is True for profile in blind4["profiles"])

  dali = apps["M-0008", "C030", "21"]
  switches = [
    block for block in dali["blocks"] if "/" in block["id"] and block["id"].endswith("/dimming")
  ]
  assert len(switches) == 194
  assert len({block["channel"] for block in switches}) == 194
  assert {point["role"] for point in switches[0]["datapoints"]} == {"DR-1", "DR-3", "DR-14"}
  assert any(
    block["id"] == "gira/dali-2-devices#64/device-rgbw-command"
    and block["datapoints"][0]["com_object"] == "MD-2_M-3_MI-64_O-5-12_R-64"
    for block in dali["blocks"]
  )


def _assert_channels(
  app: dict[str, Any], functional_block: str, required_roles: set[str], count: int
) -> None:
  blocks = [block for block in app["blocks"] if block["block"] == functional_block]
  assert len(blocks) == count
  ko_ids = {dp["com_object"] for block in blocks for dp in block["datapoints"]}
  assert len(ko_ids) == count * len(required_roles)
  for block in blocks:
    assert {dp["role"] for dp in block["datapoints"]} == required_roles
    assert block["verification"] == "documentation"
