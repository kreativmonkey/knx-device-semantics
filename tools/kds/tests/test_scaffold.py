from dataclasses import replace
from pathlib import Path

import pytest

from kds.cli import main
from kds.repo import load_repo
from kds.scaffold import scaffold
from kds.source import read_application
from kds.validate import validate


def test_scaffold_reports_omitted_module(
  tmp_path: Path, module_xml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  assert main(["scaffold", str(module_xml), "--variant", "example", "--root", str(tmp_path)]) == 0
  assert "warning: Module MD-1_M-5 omitted: unresolved BaseNumber" in capsys.readouterr().err


def test_scaffold_creates_files(tmp_path: Path, application_xml: Path) -> None:
  assert (
    main(
      [
        "scaffold",
        str(application_xml),
        "--app",
        application_xml.stem,
        "--variant",
        "example",
        "--root",
        str(tmp_path),
      ]
    )
    == 0
  )
  directory = tmp_path / "devices/M-FFFF/0001-example"
  assert {file.name for file in directory.iterdir()} == {
    "application.yaml",
    "semantics.yaml",
    "profiles.yaml",
    "fingerprints",
  }
  assert (directory / "fingerprints/10.json.gz").exists()
  semantics = (directory / "semantics.yaml").read_text(encoding="utf-8")
  assert "blocks: []" in semantics
  assert "#     - com_object: O-10_R-1  # 10 Switch | DPST-1-1" in semantics
  labels = ("Switch output label", "Output explanation", "Schalten", "Mode label")
  for path in directory.glob("*.yaml"):
    output = path.read_text(encoding="utf-8")
    assert all(label not in output for label in labels)
  help_file = tmp_path / "local/scaffold" / f"{application_xml.stem}.txt"
  help_text = help_file.read_text(encoding="utf-8")
  assert "O-10_R-1" in help_text
  for label in ("Switch output label", "Output explanation", "Mode label"):
    assert label in help_text
  assert validate(tmp_path) == []


def test_scaffold_keeps_filled_entries(tmp_path: Path, application_xml: Path) -> None:
  app = read_application(application_xml)
  base = tmp_path / "devices/M-FFFF/0001-example"
  base.mkdir(parents=True)
  original = (
    "verification: documentation # retained\nblocks:\n"
    "  - id: existing-switch\n    function: light.switch\n    side: actuator\n    datapoints:\n"
    "      - com_object: O-10_R-1 # device label\n        point: switch # keep rationale\n"
  )
  (base / "semantics.yaml").write_text(original, encoding="utf-8")
  (base / "profiles.yaml").write_text("profiles: [] # retained\n", encoding="utf-8")
  (base / "application.yaml").write_text(
    'manufacturer: M-FFFF\napplication_number: "0001"\nname: "My relay" # keep name\n'
    'variant: example\nversions:\n  - "10" # earlier build\n',
    encoding="utf-8",
  )
  app = replace(app, app_id=replace(app.app_id, version="11"))
  assert scaffold(app, tmp_path, "example") == base
  text = (base / "semantics.yaml").read_text(encoding="utf-8")
  assert text.startswith(original)
  assert text.count("com_object: O-10_R-1") == 1
  assert "com_object: O-11_R-1" in text
  assert (base / "profiles.yaml").read_text(encoding="utf-8") == "profiles: [] # retained\n"
  saved = (base / "application.yaml").read_text(encoding="utf-8")
  assert '"My relay" # keep name' in saved
  assert '"10" # earlier build' in saved
  assert load_repo(tmp_path).applications[base].application.versions == ["10", "11"]
  assert scaffold(app, tmp_path, "example") == base
  assert (base / "semantics.yaml").read_text(encoding="utf-8") == text
  assert (base / "application.yaml").read_text(encoding="utf-8") == saved


def test_scaffold_falls_back_to_default_language(tmp_path: Path, application_xml: Path) -> None:
  xml = tmp_path / "application.xml"
  xml.write_text(
    application_xml.read_text(encoding="utf-8").replace('Identifier="en-US"', 'Identifier="fr-FR"'),
    encoding="utf-8",
  )
  base = scaffold(read_application(xml), tmp_path, "example")
  output = (base / "semantics.yaml").read_text(encoding="utf-8")
  assert "Schalten" not in output
  help_file = tmp_path / "local/scaffold" / f"{application_xml.stem}.txt"
  help_text = help_file.read_text(encoding="utf-8")
  assert "Schalten" in help_text
  assert "Switch output label" not in help_text


def test_scaffold_channel_filter(tmp_path: Path, application_xml: Path) -> None:
  directory = scaffold(read_application(application_xml), tmp_path, "example", ["CH-BTN"])
  text = (directory / "semantics.yaml").read_text(encoding="utf-8")
  assert "channel: CH-BTN" in text
  assert "BTN_1In1" in text
  assert "channel: CH-1" not in text
  assert "O-10_R-1" not in text
  assert validate(tmp_path) == []


@pytest.mark.parametrize(
  ("dpt", "flags", "expected"),
  [
    ("DPST-1-1", "CT", "light.switch/switch (control)"),
    ("DPST-1-1", "CW", "light.switch/switch (actuator)"),
    ("DPST-999-999", "CT", None),
  ],
)
def test_suggest_from_wire_type_and_direction(
  tmp_path: Path, application_xml: Path, dpt: str, flags: str, expected: str | None
) -> None:
  from shutil import copyfile

  (tmp_path / "vocab").mkdir()
  copyfile(Path(__file__).parents[3] / "vocab/functions.yaml", tmp_path / "vocab/functions.yaml")
  app = read_application(application_xml)
  ko = replace(app.com_objects[0], name="Switch", dpt=dpt, flags=flags)
  directory = scaffold(replace(app, com_objects=(ko,)), tmp_path, "example")
  text = (directory / "semantics.yaml").read_text()
  if expected:
    assert f"# suggest: {expected}" in text
  else:
    assert "# suggest:" not in text
