from pathlib import Path
from typing import Any

from kds.expand import expand_application
from kds.fingerprint import load_fingerprint, write_fingerprint
from kds.repo import load_repo
from kds.source import read_application
from kds.subset import catalog_fingerprint
from kds.validate import validate

_ROOT = Path(__file__).parents[3]
_EXAMPLE = _ROOT / "examples/M-FFFF/0001-example"


def test_examples_validate_clean(catalog_bundle: dict[str, Any]) -> None:
  assert _EXAMPLE in load_repo(_ROOT).applications
  assert [f for f in validate(_ROOT / "examples") if f.severity == "error"] == []
  assert all(app["manufacturer"] != "M-FFFF" for app in catalog_bundle["applications"])


def test_example_fingerprint_matches_fixture(tmp_path: Path) -> None:
  app = read_application(Path(__file__).parent / "fixtures/worked-example.xml")
  committed = _EXAMPLE / "fingerprints/10.json.gz"
  generated = write_fingerprint(
    app, tmp_path, "example", data=catalog_fingerprint(app, _ROOT, _EXAMPLE)
  )
  assert generated.read_bytes() == committed.read_bytes()
  example = load_fingerprint(committed)
  assert example.scope == "subset"
  assert "O-10_R-2" not in example.ko_by_id
  assert example.activation is not None


def test_example_includes_a_module_and_selects_the_active_ref() -> None:
  repo = load_repo(_ROOT)
  entry = repo.applications[_EXAMPLE]
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  block = next(b for b in expanded.blocks if b.id == "openknx/virtual-button#1/input")
  assert block.datapoints[0].com_object == "O-11_R-500101102"
  assert entry.fingerprints["10"].ko_names["BTN_1In1"] == ["O-11_R-500101102"]
