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
    "  - id: button\n    block: FB-Example\n    datapoints:\n"
    "      - {com_object: O-12_R-1, role: DR-1}\n",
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
