from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from kds.build import build_bundle

_ROOT = Path(__file__).parents[3]
_SWITCH = "FB-Light.20Switching.20Actuator.20Basic"
_BLIND = "FB-Sunblind.20Actuator.20Basic"
_MOVEMENT_ROLES = {"DR-5", "DR-6"}


@pytest.fixture(scope="module")
def apps() -> dict[tuple[str, str, str], dict[str, Any]]:
  bundle = build_bundle(_ROOT, "2026.12.10")
  return {
    (app["manufacturer"], app["application_number"], app["version"]): app
    for app in bundle["applications"]
  }


def test_reference_chain(apps: dict[tuple[str, str, str], dict[str, Any]]) -> None:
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

  # Both firmware variants default to three instances. The RaumController also enables
  # the whole module separately. Existing counts greater than four must remain valid.
  for version, input_ko, has_enable in (
    ("55", "O-647_R-500401102", True),
    ("42", "O-1257_R-500401102", False),
  ):
    app = apps["M-00FA", "A012", version]
    hidden = next(p for p in app["profiles"] if p["scope"].get("instance") == 4)
    count, enable = "UP-5000014_R-500001401", "UP-0099850_R-009985001"
    defaults = {count: 3, enable: 1}
    expected = {count}
    if has_enable:
      expected.add(enable)
    assert {condition["param"] for condition in hidden["prerequisites"]} == expected
    assert not all(_matches(c, defaults) for c in hidden["prerequisites"])
    if has_enable:
      assert not all(_matches(c, {count: 4, enable: 0}) for c in hidden["prerequisites"])
    local = {setting["param"]: setting["value"] for setting in hidden["set"]}
    assert expected.isdisjoint(local)
    provided = set(hidden["provides"])
    assert provided.isdisjoint(b["id"] for b in _active(app, defaults | local))
    if has_enable:
      disabled = {count: 4, enable: 0} | local
      assert provided.isdisjoint(b["id"] for b in _active(app, disabled))
    for current in (4, 10):
      state = {count: current, enable: 1}
      assert all(_matches(c, state) for c in hidden["prerequisites"])
      blocks = [b for b in _active(app, state | local) if b["id"] in provided]
      assert {b["id"] for b in blocks} == provided
      assert {
        point["com_object"]
        for b in blocks
        for point in b["datapoints"]
        if point["role"] == "XDR-RawButton"
      } == {input_ko}

  switches = [("0011", "12", 6), ("00C0", "41", 24), ("0211", "31", 6), ("0317", "30", 12)]
  blinds = [("0029", "38", 4), ("0128", "43", 8)]
  for number, version, channels in switches:
    _assert_channels(apps["M-0083", number, version], _SWITCH, {"DR-1", "DR-2"}, channels)
  for number, version, channels in blinds:
    _assert_channels(apps["M-0083", number, version], _BLIND, _MOVEMENT_ROLES, channels)
  blind4 = apps["M-0083", "0029", "38"]
  assert len(blind4["profiles"]) == 4
  motion_blocks = {
    block["id"]
    for block in blind4["blocks"]
    if {point["role"] for point in block["datapoints"]} == _MOVEMENT_ROLES
  }
  assert {tuple(profile["provides"]) for profile in blind4["profiles"]} == {
    (block,) for block in motion_blocks
  }
  assert all(profile["scope"]["application"] is True for profile in blind4["profiles"])

  dali = apps["M-0008", "C030", "21"]
  dimming = [block for block in dali["blocks"] if block["id"].endswith("-dimming")]
  assert len({block["channel"] for block in dimming}) == 194
  assert {point["role"] for point in dimming[0]["datapoints"]} == {"DR-1", "DR-3", "DR-14"}
  assert any(
    block["id"] == "gira/dali-2-devices#64/device-rgbw-command"
    and block["datapoints"][0]["com_object"] == "MD-2_M-3_MI-64_O-5-12_R-64"
    for block in dali["blocks"]
  )


@pytest.mark.parametrize("version", ["30", "31"])
def test_smart_panel_coverage(
  apps: dict[tuple[str, str, str], dict[str, Any]], version: str
) -> None:
  app = apps["M-0083", "018A", version]
  assert app["family"] == "glass-control"
  assert app["coverage"]["proximity"] == "not_present"
  assert set(app["coverage"].values()) == {"covered", "not_present"}
  roles = {
    point["com_object"]: point["role"] for block in app["blocks"] for point in block["datapoints"]
  }
  assert roles["O-147_R-17"] == "XDR-DisplayText"
  assert roles["O-142_R-116"] == "XDR-DisplayAlarm"
  assert roles["O-134_R-13"] == "XDR-DisplayPresence"
  assert roles["O-156_R-14"] == "XDR-DisplayBrightness"
  assert roles["O-103_R-259"] == "XDR-IndicatorValue"
  assert roles["O-131_R-256"] == "XDR-FunctionLock"


@pytest.mark.parametrize("number", ["0400", "0402"])
def test_secure_relay_profiles_preserve_the_device_selection(
  apps: dict[tuple[str, str, str], dict[str, Any]], number: str
) -> None:
  profiles = {profile["title"]: profile for profile in apps["M-0083", number, "10"]["profiles"]}
  assert len(profiles) == 24
  for title, minimum in (("Switch output A", 1), ("Switch output B", 2), ("Switch output X", 9)):
    profile = profiles[title]
    (prerequisite,) = profile["prerequisites"]
    assert prerequisite["param"] == "P-90_R-70"
    assert prerequisite["at_least"] == minimum
    assert {item["param"] for item in profile["set"]}.isdisjoint({"P-90_R-70"})


def _matches(condition: dict[str, Any], values: dict[str, int]) -> bool:
  if (value := values.get(condition["param"])) is None:
    return False
  if condition.get("in") is not None:
    return value in condition["in"]
  if condition.get("at_least") is not None:
    return value >= condition["at_least"]
  return value not in condition["not_in"]


def _active(app: dict[str, Any], values: dict[str, int]) -> Iterator[dict[str, Any]]:
  for block in app["blocks"]:
    when = block.get("when")
    if when is None or (
      all(_matches(c, values) for c in when["all"])
      if when.get("all") is not None
      else any(_matches(c, values) for c in when["any"])
    ):
      yield block


@pytest.mark.parametrize(
  ("instance", "individual", "kind", "dimmable"),
  [
    ("MD-1_M-6_MI-1", 1, 5, False),
    ("MD-1_M-6_MI-1", 1, 4, True),
    ("MD-1_M-4_MI-1", 0, 5, True),
  ],
)
def test_gira_dali_switch_only_and_dimming_modes(
  apps: dict[tuple[str, str, str], dict[str, Any]],
  instance: str,
  individual: int,
  kind: int,
  dimmable: bool,
) -> None:
  dali = apps["M-0008", "C030", "21"]
  values = {
    f"{instance}_{param}": value
    for param, value in {
      "P-11_R-13": individual,
      "P-274_R-426": kind,
      "P-107_R-198": 1,
      "P-119_R-215": 1,
      "P-126_R-227": 1,
    }.items()
  }
  blocks = [block for block in _active(dali, values) if block["channel"] == f"{instance}_CH-1"]
  roles = {point["role"] for block in blocks for point in block["datapoints"]}
  assert roles == ({"DR-1", "DR-2", "DR-3", "DR-4", "DR-14"} if dimmable else {"DR-1", "DR-2"})
  assert {block["block"] for block in blocks} == {
    "FB-Dimming.20Actuator.20Basic" if dimmable else _SWITCH
  }


@pytest.mark.parametrize(
  ("instance", "gate", "other_gate", "individual"),
  [
    ("MD-1_M-4_MI-1", "P-25_R-114", "P-965_R-1937", 0),
    ("MD-1_M-6_MI-1", "P-25_R-114", "P-965_R-1937", 1),
    ("MD-2_M-7_MI-1", "P-965_R-1937", "P-25_R-114", 0),
    ("MD-2_M-3_MI-1", "P-965_R-1937", "P-25_R-114", 1),
  ],
)
@pytest.mark.parametrize("rgbw", [False, True])
def test_gira_dali_colour_requires_its_line_dt8_enable(
  apps: dict[tuple[str, str, str], dict[str, Any]],
  instance: str,
  gate: str,
  other_gate: str,
  individual: int,
  rgbw: bool,
) -> None:
  dali = apps["M-0008", "C030", "21"]
  values = {
    f"{instance}_{param}": value
    for param, value in {
      "P-11_R-13": individual,
      "P-274_R-426": 8 if rgbw else 7,
      "P-277_R-429": 3 if rgbw else 2,
      "P-107_R-198": 1,
      "P-244_R-389": 1,
      "UP-278_R-431": 1,
      "UP-232_R-376": 3,
    }.items()
  }
  for enabled in (0, 1):
    active = [
      block
      for block in _active(dali, values | {gate: enabled, other_gate: 1 - enabled})
      if block["channel"] == f"{instance}_CH-1" and block["block"] == "XFB-ColourActuator"
    ]
    assert {point["role"] for block in active for point in block["datapoints"]} == (
      {"XDR-LightColourCommand", "XDR-LightColourStatus"} if enabled else set()
    )


def _assert_channels(
  app: dict[str, Any], functional_block: str, required_roles: set[str], count: int
) -> None:
  # The reference chain uses the documented configurations. The applications can
  # also expose inferred modes with different objects and activation conditions.
  blocks = [
    block
    for block in app["blocks"]
    if block["block"] == functional_block and block["verification"] == "documentation"
  ]
  assert len(blocks) == count
  ko_ids = {dp["com_object"] for block in blocks for dp in block["datapoints"]}
  assert len(ko_ids) == count * len(required_roles)
  for block in blocks:
    assert {dp["role"] for dp in block["datapoints"]} == required_roles
