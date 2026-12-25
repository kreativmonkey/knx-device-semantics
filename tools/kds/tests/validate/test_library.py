from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from kds.validate import validate as validate_catalog

validate = partial(validate_catalog, full=True)


@pytest.mark.parametrize(
  ("rule", "id_", "name", "severity"),
  [
    ("R10", "light.input", "Neutral input", "error"),
    ("R11", "light.Invalid", "Neutral input", "error"),
    ("R11", "light.test-relay", "Test relay contact", "error"),
    ("R12", "light.another", "Switch", "error"),
    ("R12", "light.switching", "Switches", "warning"),
  ],
)
def test_library_rules(
  tmp_path: Path, make_repo: Callable[..., Path], rule: str, id_: str, name: str, severity: str
) -> None:
  assert validate(make_repo(tmp_path / "pass")) == []
  root = make_repo(tmp_path / "fail")
  with (root / "vocab/functions.yaml").open("a") as out:
    out.write(
      f"- id: {id_}\n  name: {name}\n  description: Test.\n  points:\n"
      "    - {id: test, name: Test, dpt: [DPST-1-1], flow: both}\n"
    )
  findings = validate(root)
  assert any(f.rule == rule and f.severity == severity for f in findings)


def test_example_does_not_count_as_library_usage(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(tmp_path)
  (root / "devices").rename(root / "examples")
  assert [(f.rule, f.severity) for f in validate(root)] == [("R10", "error")] * 2


@pytest.mark.parametrize(
  ("section", "old", "new", "field"),
  [
    ("datapoint_roles", "name: Switch", "wrong: Switch", "datapoint_roles[0].name"),
    ("function_types", "role: DR-1", "role: 1", "function_types[0].function_points[0].role"),
  ],
)
def test_malformed_standard_vocabulary_reports_field(
  tmp_path: Path, make_repo: Callable[..., Path], section: str, old: str, new: str, field: str
) -> None:
  root = make_repo(tmp_path)
  standard = root / "vocab/standard.yaml"
  text = standard.read_text()
  assert section in text
  standard.write_text(text.replace(old, new, 1))
  assert any(
    f.file == standard and f.rule == "R01" and f.yaml_path == field for f in validate(root)
  )


@pytest.mark.parametrize(
  "fields",
  [
    "id: test-relay, name: Output",
    "id: output, name: Test Relay",
    "id: output, name: Output, translations: {de-DE: {name: Test Relay}}",
  ],
)
def test_branded_point(tmp_path: Path, make_repo: Callable[..., Path], fields: str) -> None:
  root = make_repo(tmp_path)
  with (root / "vocab/functions.yaml").open("a") as out:
    out.write(
      "- id: light.output\n  name: Output\n  description: Test.\n  points:\n"
      f"    - {{{fields}, dpt: [DPST-1-1], flow: both}}\n"
    )
  assert any(f.rule == "R11" and "points[0]" in f.yaml_path for f in validate(root))
