from pathlib import Path
from shutil import copytree

from kds.repo import load_repo
from kds.validate.rules_library import library_findings
from kds.vocab import load_vocab

ROOT = Path(__file__).parent / "fixtures/functions"


def rules(root: Path, *changes: tuple[str, str]) -> list[str]:
  copytree(ROOT, root, dirs_exist_ok=True)
  path = root / "vocab/functions.yaml"
  text = path.read_text()
  for old, new in changes:
    assert old in text
    text = text.replace(old, new, 1)
  path.write_text(text)
  repo = load_repo(root)
  assert not repo.findings
  return [f.rule for f in library_findings(repo, root) if f.rule != "R10"]


def test_inherited_points_resolve() -> None:
  vocab = load_vocab(ROOT)
  dim = vocab.function("light.dim")
  assert dim and dim.points["switch"].standard == "DR-1"
  assert vocab.function_chain("light.dim") == ["light.dim", "light.switch"]
  assert vocab.function("unknown") is None


def test_pairs_across_extends() -> None:
  vocab = load_vocab(ROOT)
  assert vocab.pairs("light.switch", "light.dim", "switch")
  assert vocab.pairs("presence.light-control", "light.dim", "switch")
  assert not vocab.pairs("light.switch", "light.dim", "level")


def test_r27_cycle(tmp_path: Path) -> None:
  assert "R27" in rules(
    tmp_path, ("light.dim", "light.switcher"), ("extends: light.switch", "extends: light.switcher")
  )


def test_r27_widening_senders_is_error(tmp_path: Path) -> None:
  assert "R27" in rules(
    tmp_path, ("senders: one", "senders: many"), ("name: Switch,", "name: Switch, senders: one,")
  )


def test_r27_extra_dpt_is_error(tmp_path: Path) -> None:
  assert "R27" in rules(tmp_path, ("[DPST-1-1]", "[DPST-1-1, DPST-1-2]"))


def test_r27_narrowing_is_ok(tmp_path: Path) -> None:
  assert not rules(tmp_path)
  fn = load_vocab(tmp_path).function("presence.light-control")
  assert fn and fn.points["switch"].senders == "one"
  assert fn.points["switch"].dpt == ["DPST-1-1"]


def test_r11_unknown_domain(tmp_path: Path) -> None:
  assert "R11" in rules(tmp_path, ("light.dim", "custom.dim"))


def test_r12_duplicate_standard_fb_side(tmp_path: Path) -> None:
  assert "R12" in rules(
    tmp_path, ("name: Dim light", "name: Dim light\n  standard: {actuator: FB-Switch}")
  )


def test_r12_distinct_from_suppresses_warning(tmp_path: Path) -> None:
  rename = ("Dim light", "Switch lights")
  assert "R12" in rules(tmp_path / "a", rename)
  assert not rules(
    tmp_path / "b",
    rename,
    (
      "description: Changes",
      "distinct_from: {light.switch: Supports dimming}\n  description: Changes",
    ),
  )


def test_r04_unknown_standard_ref(tmp_path: Path) -> None:
  assert "R04" in rules(tmp_path, ("DR-1", "DR-99"))
  assert "R04" in rules(tmp_path / "bad", ("[DPST-1-1]", "[DPST-1-11]"))


def test_composition_and_diamond(tmp_path: Path) -> None:
  assert not rules(
    tmp_path, ("extends: light.switch", "extends: [light.switch, presence.light-control]")
  )
  vocab = load_vocab(tmp_path)
  dim = vocab.function("light.dim")
  assert dim and dim.points["switch"].senders == "one"
  assert vocab.pairs("presence.light-control", "light.dim", "switch")


def test_colliding_parents(tmp_path: Path) -> None:
  assert "R27" in rules(
    tmp_path,
    ("extends: light.switch", "extends: [light.switch, presence.light-control]"),
    (
      "extends: light.switch\n  points:\n    - {id: switch, senders: one",
      "points:\n    - {id: switch, name: Independent, flow: both",
    ),
  )


def test_catalog_composition() -> None:
  vocab = load_vocab(Path(__file__).parents[3])
  for child, parent, point in (
    ("weather.display", "light.illuminance", "illuminance"),
    ("weather.display", "weather.alarm", "wind"),
    ("climate.indoor", "climate.humidity", "relative"),
    ("climate.thermostat", "climate.room-setpoint", "setpoint"),
    ("climate.thermostat", "climate.room-temperature", "temperature"),
    ("climate.hvac-unit", "climate.room-setpoint", "setpoint"),
  ):
    assert vocab.pairs(child, parent, point)


def test_pairing_uses_datapoint_side() -> None:
  from kds.model import Block, Datapoint

  vocab = load_vocab(Path(__file__).parents[3])
  reading = Datapoint(com_object="O-1_R-1", point="temperature")
  sensor = Block(
    id="sensor", function="climate.room-temperature", side="actuator", datapoints=[reading]
  )
  thermostat = Block(
    id="regulator",
    function="climate.thermostat",
    side="actuator",
    datapoints=[reading.model_copy(update={"side": "control"})],
  )
  assert vocab.pairs_datapoints(sensor, reading, thermostat, thermostat.datapoints[0])
  assert not vocab.pairs_datapoints(sensor, reading, thermostat, reading)


def test_motion_gateway_uses_single_sender() -> None:
  from ruamel.yaml import YAML

  from kds.model import SemanticsFile

  path = Path(__file__).parents[3] / "modules/mdt/dali-gateway/semantics.yaml"
  source: object = YAML(typ="safe").load(path)  # pyright: ignore[reportUnknownMemberType]
  block = next(b for b in SemanticsFile.model_validate(source).blocks if b.id == "motion-switch")
  assert (block.function, block.side) == ("presence.light-control", "control")
