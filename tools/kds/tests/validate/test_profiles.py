from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from kds.fingerprint import write_fingerprint
from kds.source import read_application
from kds.validate import validate as validate_catalog

validate = partial(validate_catalog, full=True)


@pytest.mark.parametrize(
  ("rule", "field"),
  [
    ("R06", "set: [{param: P-1_R-1, value: 99}]"),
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
    "set": "set: [{param: P-1_R-1, value: 1}]",
    "scope": "scope: {channel: CH-1}",
  }
  defaults[field.partition(":")[0]] = field
  profile = (
    "profiles:\n  - id: profile\n    title: Manual mode\n    verification: inferred\n"
    "    " + "\n    ".join(defaults.values())
  )
  assert any(f.rule == rule for f in validate(make_repo(tmp_path / "fail", profiles=profile)))


def test_application_scope_accepts_blocks_without_a_shared_channel(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(
    tmp_path,
    semantics="verification: inferred\n"
    "blocks: [{id: switch, function: light.switch, side: actuator, "
    "datapoints: [{com_object: O-10_R-1, point: switch}, "
    "{com_object: O-11_R-1, point: switch}]}]\n",
    profiles="profiles: [{id: profile, title: Switch, verification: inferred, "
    "implements: actuator.switch, scope: {application: true}, set: [], provides: [switch]}]\n",
  )
  assert [(f.rule, f.severity) for f in validate(root)] == [("R26", "warning")]


@pytest.mark.parametrize(("precondition", "valid"), [("[1]", True), ("[0, 1]", False)])
def test_profile_can_preserve_a_setting_that_activates_its_block(
  tmp_path: Path, make_repo: Callable[..., Path], precondition: str, valid: bool
) -> None:
  root = make_repo(
    tmp_path,
    profiles="profiles:\n"
    "  - id: profile\n"
    "    title: Preserve switching mode\n"
    "    verification: inferred\n"
    "    implements: actuator.switch\n"
    "    scope: {channel: CH-1}\n"
    f"    prerequisites: [{{param: P-1_R-1, in: {precondition}}}]\n"
    "    set: []\n"
    "    provides: [switch]\n",
  )
  assert {finding.rule for finding in validate(root)} == (set() if valid else {"R08"})


@pytest.mark.parametrize(
  "prerequisites",
  [
    "[{param: P-1_R-1, in: [1]}, {param: P-1_R-2, in: [0]}]",
    "[{param: P-1_R-1, in: [1]}, {param: P-2_R-2, at_least: 100000}]",
  ],
)
def test_profile_prerequisite_conjunction_requires_a_native_value(
  tmp_path: Path, make_repo: Callable[..., Path], prerequisites: str
) -> None:
  root = make_repo(
    tmp_path,
    profiles="profiles:\n"
    "  - id: profile\n"
    "    title: Preserve switching mode\n"
    "    verification: inferred\n"
    "    implements: actuator.switch\n"
    "    scope: {channel: CH-1}\n"
    f"    prerequisites: {prerequisites}\n"
    "    set: []\n"
    "    provides: [switch]\n",
  )
  app_id = "M-FFFF_A-0001-10-ABCD"
  fixture = Path(__file__).parents[1] / "fixtures" / f"{app_id}.xml"
  source = tmp_path / "alias.xml"
  source.write_text(
    fixture.read_text().replace(
      "<ParameterRefs>",
      f'<ParameterRefs><ParameterRef Id="{app_id}_P-1_R-2" RefId="{app_id}_P-1"/>',
    )
  )
  write_fingerprint(read_application(source), root, "example")
  library = root / "library/profiles.yaml"
  library.write_text(library.read_text().replace("side: actuator", "side: control"))
  findings = validate(root)
  assert any("no possible value" in finding.message for finding in findings)
  assert not any(f.rule == "R09" for f in findings)
