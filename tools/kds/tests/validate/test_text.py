from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from kds.validate import validate as validate_catalog

validate = partial(validate_catalog, full=True)


def test_documentation_requires_an_http_source(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  block = (
    "blocks: [{id: switch, function: light.switch, side: actuator, channel: CH-1, datapoints: [], "
    "verification: documentation%s}]\n"
  )
  for case, source in [("missing", ""), ("malformed", ", source: local/manual.pdf")]:
    root = make_repo(
      tmp_path / case,
      semantics="verification: inferred\n" + block % source,
      profiles="profiles: []\n",
    )
    assert any(f.rule == "R19" for f in validate(root))
  for name, file_source, block_source in [
    ("file", "source: https://example.com/manual\n", ""),
    ("block", "", ", source: https://example.com/manual"),
  ]:
    root = make_repo(
      tmp_path / name,
      semantics="verification: inferred\n" + file_source + block % block_source,
      profiles="profiles: []\n",
    )
    assert [f for f in validate(root) if f.rule == "R19"] == []


def test_documented_profile_can_inherit_file_source(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  profiles = (
    "profiles: [{id: switch, implements: actuator.switch, title: Switch output, "
    "scope: {channel: CH-1}, set: [{param: P-1_R-1, value: 1}], "
    "provides: [switch], verification: documentation}]\n"
  )
  root = make_repo(tmp_path, profiles=profiles)
  assert [f.yaml_path for f in validate(root) if f.rule == "R19"] == ["profiles[0].source"]
  make_repo(tmp_path, profiles="source: https://example.com/manual\n" + profiles)
  assert validate(root) == []


@pytest.mark.parametrize(
  ("rule", "file", "content"),
  [
    ("R01", "semantics", "blocks: ["),
    (
      "R13",
      "profiles",
      "profiles: [{id: p, implements: actuator.switch, title: ' ', "
      "scope: {channel: CH-1}, set: [], provides: [], verification: inferred}]",
    ),
    (
      "R14",
      "semantics",
      "verification: inferred\nblocks: [{id: b, function: light.switch, side: actuator, "
      "datapoints: [{com_object: O-10_R-1, point: switch, text: Help}]}]\n",
    ),
    (
      "R14",
      "semantics",
      "verification: inferred\nblocks: [{id: b, function: light.switch, side: actuator, "
      "datapoints: [{com_object: O-10_R-1, point: switch, name: " + "A" * 61 + "}]}]\n",
    ),
  ],
)
def test_text_rules(
  tmp_path: Path, make_repo: Callable[..., Path], rule: str, file: str, content: str
) -> None:
  assert validate(make_repo(tmp_path / "pass")) == []
  assert any(f.rule == rule for f in validate(make_repo(tmp_path / "fail", **{file: content})))


def test_path_filter(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  root = make_repo(tmp_path, profiles="profiles: [")
  assert validate(root, [Path("library")]) == []
  assert validate(root, [Path("devices/M-FFFF/0001-example")])[0].rule == "R01"
