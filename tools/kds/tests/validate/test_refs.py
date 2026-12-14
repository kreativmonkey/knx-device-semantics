import gzip
import json
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest

from kds.cli import main
from kds.fingerprint import write_fingerprint
from kds.source import read_application
from kds.validate import Finding
from kds.validate import validate as validate_catalog

validate = partial(validate_catalog, full=True)


@pytest.mark.parametrize(
  ("rule", "overrides"),
  [
    (
      "R02",
      {
        "semantics": "verification: device\nblocks: [{id: b, block: FB-Example, "
        "datapoints: [{com_object: O-99_R-1, role: DR-1}]}]\n"
      },
    ),
    (
      "R03",
      {
        "application": 'manufacturer: M-FFFF\napplication_number: "0001"\n'
        'name: Test Relay\nvariant: example\nversions: ["11"]\n'
      },
    ),
    (
      "R04",
      {
        "semantics": "verification: inferred\nblocks: [{id: b, block: FB-Unknown, "
        "datapoints: [{com_object: O-10_R-1, role: DR-1}]}]\n"
      },
    ),
    (
      "R05",
      {
        "semantics": "verification: inferred\nblocks: [{id: b, block: FB-Example, "
        "datapoints: [{com_object: O-10_R-1, role: DR-3}]}]\n"
      },
    ),
    (
      "R06",
      {
        "semantics": "verification: inferred\nblocks: [{id: b, block: FB-Example, "
        "datapoints: [], parameters: [{param: P-1_R-1, property: PID-999-1, "
        "map: {2: 99}}]}]\n"
      },
    ),
    (
      "R07",
      {
        "semantics": "verification: inferred\nblocks: "
        "[{id: b, block: FB-Example, datapoints: []}, "
        "{id: b, block: FB-Example, datapoints: []}]\n"
      },
    ),
    (
      "R16",
      {
        "application": 'manufacturer: M-FFFF\napplication_number: "0001"\n'
        'name: Test Relay\nvariant: example\nversions: ["10"]\n'
        'includes: [{module: example/missing, instances: "1..2", '
        "addressing: name_template}]\n"
      },
    ),
  ],
)
def test_reference_rules(
  tmp_path: Path, make_repo: Callable[..., Path], rule: str, overrides: dict[str, object]
) -> None:
  assert validate(make_repo(tmp_path / "pass")) == []
  findings = validate(make_repo(tmp_path / "fail", **overrides))
  assert any(item.rule == rule and item.severity == "error" for item in findings)


def test_dpt_warns_on_subtype_mismatch_and_exports_missing_dpt(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  from kds.build import build_bundle
  from kds.expand import expand_application
  from kds.repo import load_repo
  from kds.subset import catalog_subset

  root = make_repo(tmp_path)
  fp = root / "devices/M-FFFF/0001-example/fingerprints/10.json.gz"
  original = gzip.decompress(fp.read_bytes())
  fp.write_bytes(gzip.compress(original.replace(b'"DPST-1-1"', b'"DPST-1-42"')))
  assert [(f.rule, f.severity) for f in validate(root)] == [("R05", "warning")]
  fp.write_bytes(gzip.compress(original.replace(b'"DPST-1-1"', b'"DPT-1"')))
  assert validate(root) == []
  fp.write_bytes(gzip.compress(original.replace(b'"DPST-1-1"', b"null")))
  assert validate(root) == []
  repo = load_repo(root, full=True)
  entry = repo.applications[fp.parent.parent]
  subset = catalog_subset(entry.fingerprints["10"], expand_application(repo, entry, "10"))
  fp.write_bytes(gzip.compress(json.dumps(subset).encode()))
  block = build_bundle(root, "2026.12.12")["applications"][0]["blocks"][0]
  assert block["datapoints"][0]["role"] == "DR-1"
  assert block["datapoints"][0]["dpt"] is None


@pytest.mark.parametrize(
  ("dpt", "result"),
  [
    (b'"DPST-1-11"', []),
    (b'"DPT-1 DPST-1-11"', []),
    (b'"DPST-1-42"', [("R05", "warning")]),
    (b'"DPST-5-1"', [("R05", "error")]),
    (b"null", []),
  ],
)
def test_equivalence_only_accepts_a_listed_subtype(
  tmp_path: Path, make_repo: Callable[..., Path], dpt: bytes, result: list[tuple[str, str]]
) -> None:
  root = make_repo(tmp_path)
  rule = root / "vocab/dpt-equivalences.yaml"
  rule.write_text(
    "equivalences:\n"
    "  - role: DR-1\n"
    "    dpts: [DPST-1-11]\n"
    "    contexts: {devices/M-FFFF/0001-example/semantics.yaml: [O-10_R-1]}\n"
    "    rationale: The example uses a one-bit state as its switch command.\n"
    "    source: https://example.com/fixture\n"
  )
  fp = root / "devices/M-FFFF/0001-example/fingerprints/10.json.gz"
  original = gzip.decompress(fp.read_bytes())
  fp.write_bytes(gzip.compress(original.replace(b'"DPST-1-1"', dpt)))
  assert [(f.rule, f.severity) for f in validate(root)] == result


def test_equivalence_cannot_add_a_main_type(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  root = make_repo(tmp_path)
  rule = root / "vocab/dpt-equivalences.yaml"
  rule.write_text(
    "equivalences:\n"
    "  - role: DR-1\n"
    "    dpts: [DPST-5-1]\n"
    "    contexts: {devices/M-FFFF/0001-example/semantics.yaml: [O-10_R-1]}\n"
    "    rationale: Invalid example.\n"
    "    source: https://example.com/fixture\n"
  )
  (finding,) = validate(root)
  assert (finding.rule, finding.severity, finding.file, finding.yaml_path) == (
    "R05",
    "error",
    rule,
    "equivalences[0].dpts[0]",
  )


def test_application_identity_matches_path(tmp_path: Path, make_repo: Callable[..., Path]) -> None:
  root = make_repo(tmp_path)
  entry = root / "devices/M-FFFF/0001-example"
  entry.rename(entry.with_name("0002-wrong"))
  assert [(f.rule, f.severity) for f in validate(root)] == [("R03", "error")]


def test_extension_blocks_allow_only_declared_roles(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(
    tmp_path,
    extensions="roles: []\nproperties: []\n"
    "blocks: [{id: XFB-Generic, name: Generic, description: Test block, "
    "rationale: Fixture block, roles: [DR-3]}]\n",
    semantics="verification: inferred\n"
    "blocks: [{id: switch, block: XFB-Generic, channel: CH-1, "
    "datapoints: [{com_object: O-10_R-1, role: DR-1}]}]\n",
    profiles="profiles: []\n",
  )
  finding = next(f for f in validate(root) if f.rule == "R18")
  assert finding.yaml_path == "blocks[0].datapoints[0].role"


def test_hash_conflict_and_cli_output(
  tmp_path: Path, make_repo: Callable[..., Path], capsys: pytest.CaptureFixture[str]
) -> None:
  root = make_repo(tmp_path)
  assert validate(root) == []
  fp = root / "devices/M-FFFF/0001-example/fingerprints/10.json.gz"
  original = gzip.decompress(fp.read_bytes())
  fp.write_bytes(gzip.compress(original.replace(b'"hash": "ABCD"', b'"hash": "EEEE"')))
  findings = validate(root)
  assert any(
    isinstance(f, Finding) and f.rule == "R15" and "ABCD" in f.message and "EEEE" in f.message
    for f in findings
  )
  assert main(["validate", "--full", "--root", str(root)]) == 1
  assert any(
    line.startswith(f"{fp}:hash: R15 error: ") for line in capsys.readouterr().out.splitlines()
  )


def test_dpt_must_match_function_points_of_declared_types(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(
    tmp_path,
    semantics="verification: inferred\nblocks: [{id: b, block: FB-Example, channel: CH-1, "
    "function_types: [FT-1], datapoints: [{com_object: O-10_R-1, role: DR-3}]}]\n",
    profiles="profiles: []\n",
    library="profile_types: []\n",
  )
  standard = root / "vocab/standard.yaml"
  standard.write_text(
    standard.read_text().replace(
      "functional_blocks:",
      "- id: FT-2\n  number: 2\n  text: Fixture function\n  status: null\n"
      "  function_points:\n  - {id: FT-2_FP-1, text: Scene, role: DR-3, dpt: DPST-1-1, "
      "characteristics: null}\nfunctional_blocks:",
    )
  )
  assert [(f.rule, f.severity, f.yaml_path) for f in validate(root)] == [
    ("R05", "error", "blocks[0].datapoints[0].role")
  ]


@pytest.mark.parametrize("existing", [False, True])
def test_scoped_validation_rejects_paths_without_inputs(
  tmp_path: Path, make_repo: Callable[..., Path], capsys: pytest.CaptureFixture[str], existing: bool
) -> None:
  root = make_repo(tmp_path)
  path = root / "devices/M-FFFF/typo"
  if existing:
    path.mkdir()
    (path / "notes.yaml").touch()
  assert main(["validate", "--full", "--root", str(root), str(path.relative_to(root))]) == 1
  assert f"{path}:$: R01 error:" in capsys.readouterr().out
  assert main(["validate", "--full", "--root", str(root), "devices/M-FFFF/0001-example"]) == 0


def test_firmware_workflow_lists_version_before_validating(
  tmp_path: Path, make_repo: Callable[..., Path], application_xml: Path
) -> None:
  root = make_repo(tmp_path)
  app = read_application(application_xml)
  now = replace(app, app_id=replace(app.app_id, version="11"))
  fingerprint = write_fingerprint(now, root, "example")
  entry = fingerprint.parent.parent
  assert [(f.rule, f.file) for f in validate(root, [entry])] == [("R03", fingerprint)]
  application = entry / "application.yaml"
  with application.open("a") as stream:
    stream.write("- '11'\n")
  assert not validate(root, [entry])
  for document in ("AGENTS.md", "CONTRIBUTING.md"):
    text = (Path(__file__).parents[4] / document).read_text().lower()
    assert "provisionally add the new version" in text
    assert "validate both versions" in text


def test_equivalence_leaves_other_refs_in_the_same_block_visible(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(tmp_path)
  fp = root / "devices/M-FFFF/0001-example/fingerprints/10.json.gz"
  original = gzip.decompress(fp.read_bytes())
  fp.write_bytes(gzip.compress(original.replace(b'"DPST-1-1"', b'"DPST-1-11"')))
  (root / "vocab/dpt-equivalences.yaml").write_text(
    "equivalences:\n"
    "  - role: DR-1\n"
    "    dpts: [DPST-1-11]\n"
    "    contexts: {devices/M-FFFF/0001-example/semantics.yaml: [O-10_R-1]}\n"
    "    rationale: The example uses a one-bit state as its switch command.\n"
    "    source: https://example.com/fixture\n"
  )
  semantics = fp.parent.parent / "semantics.yaml"
  # O-11_R-1 is placed under CH-BTN; this test isolates DPT equivalence.
  semantics.write_text(
    semantics.read_text()
    .replace("com_object: O-10_R-1", "com_object: O-11_R-1")
    .replace("channel: CH-1", "channel: CH-BTN")
  )
  profiles = fp.parent.parent / "profiles.yaml"
  profiles.write_text(profiles.read_text().replace("channel: CH-1", "channel: CH-BTN"))
  assert [(f.rule, f.severity) for f in validate(root)] == [("R05", "warning")]


def test_invalid_equivalence_ref_pattern_is_reported_by_validation(
  tmp_path: Path, make_repo: Callable[..., Path]
) -> None:
  root = make_repo(tmp_path)
  (root / "vocab/dpt-equivalences.yaml").write_text(
    "equivalences:\n"
    "  - role: DR-1\n"
    "    dpts: [DPST-1-11]\n"
    "    contexts: {devices/M-FFFF/0001-example/semantics.yaml: ['pattern:[']}\n"
    "    rationale: The example uses a one-bit state as its switch command.\n"
    "    source: https://example.com/fixture\n"
  )
  (finding,) = validate(root)
  assert (finding.rule, finding.severity) == ("R01", "error")
  assert "Invalid DPT equivalence ref pattern" in finding.message
