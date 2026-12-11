from pathlib import Path

from kds.build import build_bundle
from kds.expand import expand_application
from kds.fingerprint import load_fingerprint, write_fingerprint
from kds.repo import load_repo
from kds.source import read_application
from kds.validate import validate

_ROOT = Path(__file__).parents[3]
_EXAMPLE = _ROOT / "examples/M-FFFF/0001-example"


def test_examples_validate_clean() -> None:
  assert _EXAMPLE in load_repo(_ROOT).applications
  assert [f for f in validate(_ROOT) if f.severity == "error"] == []
  assert [f for f in validate(_ROOT / "examples") if f.severity == "error"] == []
  bundle = build_bundle(_ROOT, "2026.12.10")
  assert all(app["manufacturer"] != "M-FFFF" for app in bundle["applications"])


def test_example_fingerprint_matches_fixture(tmp_path: Path, application_xml: Path) -> None:
  example = load_fingerprint(_EXAMPLE / "fingerprints/10.json.gz")
  fixture = load_fingerprint(
    write_fingerprint(read_application(application_xml), tmp_path, "example")
  )
  assert fixture.application_id == example.application_id
  assert example.scope == "subset"
  assert example.channel_ids <= fixture.channel_ids
  assert "O-10_R-2" not in example.ko_by_id
  assert example.ko_by_id["O-10_R-1"].dpt == fixture.ko_by_id["O-10_R-1"].dpt
  assert example.param_by_id["P-1_R-1"] == fixture.param_by_id["P-1_R-1"]


def test_example_includes_a_module_and_selects_the_active_ref() -> None:
  repo = load_repo(_ROOT)
  entry = repo.applications[_EXAMPLE]
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  block = next(b for b in expanded.blocks if b.id == "openknx/virtual-button#1/input")
  assert block.datapoints[0].com_object == "O-11_R-500101102"
  assert entry.fingerprints["10"].ko_names["BTN_1In1"] == ["O-11_R-500101102"]
