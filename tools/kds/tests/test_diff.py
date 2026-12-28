from dataclasses import replace
from pathlib import Path

import pytest

from kds.appdata import ChannelInfo
from kds.cli import main
from kds.diff import diff_fingerprints
from kds.fingerprint import load_fingerprint, write_fingerprint
from kds.source import read_application


def test_diff_added_removed_changed(tmp_path: Path, application_xml: Path) -> None:
  original = read_application(application_xml)
  old = load_fingerprint(write_fingerprint(original, tmp_path, "example"))
  switch, unused, first_button, last_button = original.com_objects
  mode, delay = original.parameters
  modified = replace(
    original,
    app_id=replace(original.app_id, version="11"),
    channels=(original.channels[0], ChannelInfo("CH-NEW", "2", "New channel", None)),
    com_objects=(
      replace(switch, dpt="DPST-2-1"),
      unused,
      replace(first_button, name="Renamed"),
      replace(last_button, id="O-12_R-2"),
    ),
    parameters=(replace(mode, values=(0, 1, 2, 3)), replace(delay, maximum=127)),
  )
  new = load_fingerprint(write_fingerprint(modified, tmp_path, "example"))
  changes = diff_fingerprints(old, new)
  assert changes.added == {"channels": ["CH-NEW"], "com_objects": ["O-12_R-2"], "parameters": []}
  assert changes.removed == {"channels": ["CH-BTN"], "com_objects": ["O-12_R-1"], "parameters": []}
  assert changes.changed == {
    "channels": [],
    "com_objects": ["O-10_R-1"],
    "parameters": ["P-1_R-1", "P-2_R-2"],
  }


def test_diff_reports_affected_entries(
  tmp_path: Path, application_xml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  original = read_application(application_xml)
  old = write_fingerprint(original, tmp_path, "example")
  modified = replace(
    original,
    app_id=replace(original.app_id, version="11"),
    com_objects=original.com_objects[:-1],
    parameters=original.parameters[:1],
  )
  write_fingerprint(modified, tmp_path, "example")
  folder = old.parent.parent
  semantics = folder / "semantics.yaml"
  semantics.write_text(
    "# - com_object: O-12_R-1\nverification: inferred\nblocks:\n"
    "  - id: button\n    function: light.switch\n    side: actuator\n    datapoints:\n"
    "      - {com_object: O-12_R-1, point: switch}\n",
    encoding="utf-8",
  )
  profiles = folder / "profiles.yaml"
  profiles.write_text(
    "profiles:\n  - set: [{param: P-2_R-2, value: 1}]\n",
    encoding="utf-8",
  )
  assert main(["diff", str(folder), "10", "11"]) == 0
  output = capsys.readouterr().out
  assert "removed: O-12_R-1" in output
  assert f"{semantics}:blocks[0].datapoints[0].com_object: O-12_R-1" in output
  assert f"{profiles}:profiles[0].set[0].param: P-2_R-2" in output
  assert output.count(f"{semantics}:") == 1


def test_diff_reports_a_series_change_once(
  tmp_path: Path, application_xml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  app = read_application(application_xml)
  seed = app.com_objects[0]
  rows = tuple(
    replace(
      seed, id=f"O-{20 + i}_R-1", object_id=f"O-{20 + i}", name=f"Light_{i + 1}", number=20 + i
    )
    for i in range(4)
  )
  old = write_fingerprint(replace(app, com_objects=rows), tmp_path, "example")
  write_fingerprint(
    replace(
      app,
      app_id=replace(app.app_id, version="11"),
      com_objects=tuple(replace(row, dpt="DPST-1-8") for row in rows),
    ),
    tmp_path,
    "example",
  )
  assert main(["diff", str(old.parent.parent), "10", "11"]) == 0
  assert "changed: O-20_R-1 series (4 records)" in capsys.readouterr().out


def test_diff_reports_removed_reusable_module_selectors(
  tmp_path: Path, module_xml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  assert main(["scaffold", str(module_xml), "--variant", "example", "--root", str(tmp_path)]) == 0
  device = tmp_path / "devices/M-FFFF/0001-example"
  application = device / "application.yaml"
  with application.open("a") as stream:
    stream.write(
      'includes:\n  - {module: example/button, instances: "1..1", '
      "addressing: module_def, module_def: $slot, instance_count_param: P-4_R-4, "
      "instance_bindings: {slot: [MD-1], layout: [P-4_R-4]}, "
      "parameter_bindings: {gate-1: P-4_R-4}, "
      "activation_conditions: [{param: $layout, in: [1]}, {param: '$gate-{n}', in: [1]}]}\n"
    )
  module = tmp_path / "modules/example/button"
  module.mkdir(parents=True)
  (module / "module.yaml").write_text("id: example/button\nname: Fixture button\n")
  semantics = module / "semantics.yaml"
  semantics.write_text(
    "verification: inferred\nblocks:\n"
    "  - id: button\n    function: light.switch\n    side: actuator\n    datapoints:\n"
    "      - {com_object: 'name:Module output', point: switch}\n"
  )
  app = read_application(module_xml)
  target = next(item for item in app.com_objects if item.id == "MD-1_M-1_MI-1_O-2_R-1")
  semantics.write_text(semantics.read_text().replace("Module output", target.name))
  write_fingerprint(
    replace(
      app,
      app_id=replace(app.app_id, version="11"),
      module_defs=(),
      module_instances=(),
      module_templates={},
      com_objects=tuple(o for o in app.com_objects if not o.id.startswith("MD-")),
      parameters=(),
      channels=tuple(c for c in app.channels if not c.id.startswith("MD-")),
    ),
    tmp_path,
    "example",
  )
  assert main(["diff", str(device), "10", "11"]) == 0
  output = capsys.readouterr().out
  assert f"{semantics}:blocks[0].datapoints[0].com_object: {target.id}" in output
  assert f"{application}:includes[0].module_def: MD-1_M-1_MI-1" in output
  assert f"{application}:includes[0].instance_count_param: P-4_R-4" in output

  assert f"{application}:includes[0].activation_conditions[0].param: P-4_R-4" in output
  assert f"{application}:includes[0].activation_conditions[1].param: P-4_R-4" in output
  assert f"{application}:includes[0].instance_bindings.layout[0]: P-4_R-4" in output
  assert f"{application}:includes[0].instance_bindings.slot[0]: MD-1_M-1_MI-1" in output
  assert f"{semantics}:blocks[0].when" not in output
