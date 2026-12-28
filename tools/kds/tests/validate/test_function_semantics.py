from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from kds.model import Block, ProfileSetting
from kds.validate import validate


def test_side_required() -> None:
  with pytest.raises(ValidationError, match="side"):
    Block.model_validate(dict(id="b", function="light.switch", datapoints=[]))


def test_profile_property_setting_rejected() -> None:
  with pytest.raises(ValidationError):
    ProfileSetting.model_validate(dict(property="PID-1", value=1))


def check(
  root: Path, make_repo: Callable[..., Path], point: str = "switch", **changes: object
) -> set[str]:
  dp = {"point": point, "com_object": "O-10_R-1"} | changes
  block = {
    "id": "switch",
    "function": "light.dim",
    "side": "actuator",
    "channel": "CH-1",
    "when": {"all": [{"param": "P-1_R-1", "in": [1]}]},
    "datapoints": [dp],
  }
  make_repo(root, semantics={"verification": "inferred", "blocks": [block]})
  with (root / "vocab/functions.yaml").open("a") as out:
    out.write(
      "- {id: light.dim, name: Dim, description: Dims a lamp, extends: light.switch, points: []}\n"
    )
  return {f.rule for f in validate(root, full=True)}


def test_point_must_belong_to_function(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  assert "R18" in check(tmp_path, make_repo, "missing")


def test_r05_uses_point_dpts(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  assert "R05" in check(tmp_path, make_repo, "level")


def test_r05_equivalence_by_function_point(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  assert "R05" in check(tmp_path, make_repo, com_object="O-10_R-2")
  (tmp_path / "vocab/dpt-equivalences.yaml").write_text("""equivalences:
  - function: light.switch
    point: switch
    dpts: [DPST-1-2]
    contexts:
      devices/M-FFFF/0001-example/semantics.yaml#switch: [O-10_R-2]
    rationale: Boolean switch.
    source: https://example.com/manual
""")
  assert not any(f.rule == "R05" for f in validate(tmp_path, full=True))


def test_r09_requirement_satisfied_by_extending_function(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  assert not check(tmp_path, make_repo)
  assert "R09" in check(tmp_path / "override", make_repo, side="control")


def test_r26_receiver_without_write_flag_warns(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  assert "R26" in check(tmp_path, make_repo, com_object="O-11_R-1")


def test_datapoint_when_and_block_when(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  def guard(value: int) -> dict[str, object]:
    return {"all": [{"param": "P-1_R-1", "in": [value]}]}

  assert not check(tmp_path, make_repo, when=guard(1))
  assert {"R09", "R25"} <= check(tmp_path / "off", make_repo, when=guard(0))


def test_central_keeps_ets_channel_but_excludes_output() -> None:
  block = Block(
    id="b", function="light.switch", side="actuator", central=True, channel="CH-1", datapoints=[]
  )
  assert block.channel == "CH-1"
  with pytest.raises(ValidationError, match="central block"):
    Block.model_validate(block.model_dump() | {"output": "load-1"})


@pytest.mark.parametrize(
  ("choices", "rule"),
  [
    (["light.unknown"], "R04"),
    (["light.switch"], "R04"),
    (["light.other", "light.other"], "R04"),
    (["light.empty"], "R18"),
    (["light.other"], None),
  ],
)
def test_alternative_functions(
  tmp_path: Path, make_repo: Callable[..., Path], choices: list[str], rule: str | None
) -> None:
  make_repo(tmp_path)
  path = tmp_path / "devices/M-FFFF/0001-example/semantics.yaml"
  path.write_text(
    path.read_text().replace(
      "function: light.switch", f"function: light.switch\n  alternative_functions: {choices}"
    )
  )
  with (tmp_path / "vocab/functions.yaml").open("a") as out:
    out.write(
      "- {id: light.other, name: Other, description: Other, extends: light.switch, points: []}\n"
      "- {id: light.empty, name: Empty, description: Empty, points: []}\n"
    )
  rules = {f.rule for f in validate(tmp_path, full=True) if f.rule in {"R01", "R04", "R18"}}
  assert rules == ({rule} if rule else set())
