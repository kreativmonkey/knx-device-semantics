from collections.abc import Callable
from pathlib import Path

import pytest

from kds.validate import validate


@pytest.mark.parametrize(
  ("rule", "field"),
  [
    ("R06", "set: [{property: PID-999-1, value: 99}]"),
    ("R07", "provides: [missing]"),
    ("R08", "set: [{param: P-1_R-1, value: 0}]"),
    ("R09", "implements: actuator.unknown"),
    ("R17", "scope: {channel: CH-BTN}"),
  ],
)
def test_profile_rules(
  tmp_path: Path, make_repo: Callable[..., Path], rule: str, field: str
) -> None:
  assert validate(make_repo(tmp_path / "pass")) == []
  defaults = {
    "provides": "provides: [switch]",
    "implements": "implements: actuator.switch",
    "set": "set: [{property: PID-999-1, value: 20}]",
    "scope": "scope: {channel: CH-1}",
  }
  defaults[field.partition(":")[0]] = field
  profile = (
    "profiles:\n  - id: profile\n    title: Manual mode\n    verification: inferred\n"
    "    " + "\n    ".join(defaults.values())
  )
  assert any(f.rule == rule for f in validate(make_repo(tmp_path / "fail", profiles=profile)))


def test_application_scope_accepts_blocks_without_channels(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(
    tmp_path,
    semantics="verification: inferred\n"
    "blocks: [{id: switch, block: FB-Example, "
    "datapoints: [{com_object: O-10_R-1, role: DR-1}]}]\n",
    profiles="profiles: [{id: profile, title: Switch, verification: inferred, "
    "implements: actuator.switch, scope: {application: true}, set: [], provides: [switch]}]\n",
  )
  assert validate(root) == []
