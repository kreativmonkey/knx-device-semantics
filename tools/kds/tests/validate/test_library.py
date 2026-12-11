from collections.abc import Callable
from pathlib import Path

import pytest

from kds.validate import validate


@pytest.mark.parametrize(
  ("rule", "id_", "name", "severity"),
  [
    ("R10", "XDR-Input", "Neutral input", "error"),
    ("R11", "XDR-input", "Neutral input", "error"),
    ("R11", "XDR-TestRelay", "Test relay contact", "error"),
    ("R12", "XDR-Switch", "Switch", "warning"),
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
