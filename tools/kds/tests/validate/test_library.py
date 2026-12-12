from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from kds.validate import validate as validate_catalog

validate = partial(validate_catalog, full=True)


@pytest.mark.parametrize(
  ("rule", "id_", "name", "severity"),
  [
    ("R10", "XDR-Input", "Neutral input", "error"),
    ("R11", "XDR-input", "Neutral input", "error"),
    ("R11", "XDR-TestRelay", "Test relay contact", "error"),
    ("R12", "XDR-Switch", "Switch", "error"),
    ("R12", "XDR-Switching", "Switching", "warning"),
  ],
)
def test_library_rules(
  tmp_path: Path, make_repo: Callable[..., Path], rule: str, id_: str, name: str, severity: str
) -> None:
  assert validate(make_repo(tmp_path / "pass")) == []
  extensions = {
    "roles": [
      {
        "id": id_,
        "name": name,
        "dpt": ["DPST-1-1"],
        "description": "Signals a contact.",
        "rationale": "Generic input.",
      }
    ],
    "blocks": [],
    "properties": [],
  }
  findings = validate(make_repo(tmp_path / "fail", extensions=extensions))
  assert any(f.rule == rule and f.severity == severity for f in findings)


def test_example_does_not_count_as_library_usage(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(tmp_path)
  (root / "devices").rename(root / "examples")
  assert [(f.rule, f.severity) for f in validate(root)] == [("R10", "error")]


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


def test_standard_duplicate_and_manufacturer_extension_id(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(
    tmp_path,
    extensions="roles: [{id: XDR-MdtToggle, name: Switch, dpt: ['1.001'], "
    "description: Signals a contact., rationale: Example.}]\nblocks: []\nproperties: []\n",
  )
  standard = root / "vocab/standard.yaml"
  with standard.open("a") as stream:
    stream.write("manufacturers: [{id: M-FFFE, name: MDT technologies GmbH}]\n")
  assert {(f.rule, f.severity) for f in validate(root)} >= {("R11", "error"), ("R12", "error")}


def test_role_distinction_suppresses_only_the_documented_similarity(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(
    tmp_path,
    extensions={
      "roles": [
        {
          "id": "XDR-Switching",
          "name": "Switching",
          "dpt": ["DPST-1-1"],
          "description": "Reports a switching event.",
          "rationale": "Separate event semantics.",
          "distinct_from": {"DR-1": "Reports an event rather than commanding the output."},
        }
      ],
      "blocks": [],
      "properties": [],
    },
  )
  assert not any(f.rule in {"R01", "R12"} for f in validate(root))
