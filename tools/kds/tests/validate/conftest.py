from collections.abc import Callable
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from kds.fingerprint import write_fingerprint
from kds.source import read_application
from kds.vocab import build_standard_vocab

_FIXTURES = Path(__file__).parents[1] / "fixtures"
_DEVICE = "devices/M-FFFF/0001-example"
_APP = {
  "manufacturer": "M-FFFF",
  "application_number": "0001",
  "name": "Test Relay",
  "variant": "example",
  "versions": ["10"],
}
_BLOCK = {
  "id": "switch",
  "block": "FB-Example",
  "channel": "CH-1",
  "datapoints": [{"com_object": "O-10_R-1", "role": "DR-1"}],
  "parameters": [{"property": "PID-999-1", "param": "P-1_R-1", "map": {1: 20}}],
  "when": {"all": [{"param": "P-1_R-1", "in": [1]}]},
}
_PROFILE = {
  "id": "switch",
  "implements": "actuator.switch",
  "title": "Switch output",
  "scope": {"channel": "CH-1"},
  "verification": "inferred",
  "provides": ["switch"],
  "set": [{"property": "PID-999-1", "value": 20}],
}


def make_repo(tmp_path: Path, **files: object) -> Path:
  fixture = _FIXTURES / "M-FFFF_A-0001-10-ABCD.xml"
  write_fingerprint(read_application(fixture), tmp_path, "example")
  paths = {
    "application": f"{_DEVICE}/application.yaml",
    "semantics": f"{_DEVICE}/semantics.yaml",
    "profiles": f"{_DEVICE}/profiles.yaml",
    "extensions": "vocab/extensions.yaml",
    "library": "library/profiles.yaml",
  }
  documents: dict[str, object] = {
    "application": _APP,
    "semantics": {"verification": "inferred", "blocks": [_BLOCK]},
    "profiles": {"profiles": [_PROFILE]},
    "library": {
      "profile_types": [
        {
          "id": "actuator.switch",
          "title": "Switch output",
          "description": "Controls a relay.",
          "requires": [{"block": "FB-Example", "roles": ["DR-1"]}],
        }
      ]
    },
    "vocab/standard.yaml": build_standard_vocab(_FIXTURES / "knx_master_min.xml"),
  }
  yaml = YAML()
  for name, content in (documents | files).items():
    path = tmp_path / paths.get(name, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
      path.write_text(content, encoding="utf-8")
    else:
      yaml.dump(content, path)  # pyright: ignore[reportUnknownMemberType]
  return tmp_path


@pytest.fixture(name="make_repo")
def make_repo_fixture() -> Callable[..., Path]:
  return make_repo
