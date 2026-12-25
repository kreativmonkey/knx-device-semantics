import json
from collections.abc import Mapping
from pathlib import Path
from typing import cast

import pytest
from pydantic import BaseModel, ValidationError

from kds.cli import main
from kds.fingerprint import write_fingerprint
from kds.model import (
  ApplicationFile,
  Block,
  Condition,
  Datapoint,
  ExtensionBlock,
  ExtensionProperty,
  ExtensionRole,
  ExtensionsFile,
  LibraryProfilesFile,
  LibraryProfileType,
  ModuleFile,
  ModuleInclude,
  ParamMapping,
  Profile,
  ProfileSetting,
  ProfilesFile,
  RequiredBlock,
  Scope,
  SemanticsFile,
  Translation,
  When,
)
from kds.repo import load_repo
from kds.source import read_application

APPLICATION = {
  "manufacturer": "M-FFFF",
  "application_number": "0001",
  "name": "Example",
  "variant": "example",
  "versions": ["10"],
}
INCLUDE = {"module": "example/button", "instances": "1..8", "addressing": "name_template"}
DATAPOINT = {"com_object": "O-10_R-1", "role": "DR-1"}
BLOCK = {"id": "test-block", "block": "FB-Example", "datapoints": [DATAPOINT]}
SEMANTICS = {"verification": "inferred", "blocks": [BLOCK]}
CONDITION = {"param": "P-1_R-1", "in": [1, 3]}
SETTING = {"param": "P-1_R-1", "value": 1}
SCOPE = {"channel": "CH-1"}
PROFILE = {
  "id": "test-profile",
  "implements": "actuator.switch",
  "title": "Switch output",
  "scope": SCOPE,
  "set": [SETTING],
  "provides": ["test-block"],
  "verification": "documentation",
}
EXTENSION_DETAILS = {
  "name": "Example",
  "description": "A test entry.",
  "rationale": "The example has no standard term.",
}
ROLE = EXTENSION_DETAILS | {"id": "XDR-Example", "dpt": ["DPST-1-1"]}
EXTENSION_BLOCK = EXTENSION_DETAILS | {"id": "XFB-Example", "roles": ["XDR-Example"]}
PROPERTY = EXTENSION_DETAILS | {"id": "XPID-example"}
EXTENSIONS = {"roles": [ROLE], "blocks": [EXTENSION_BLOCK], "properties": [PROPERTY]}
REQUIRED_BLOCK = {"block": "XFB-Example", "roles": ["XDR-Example"]}
PROFILE_TYPE = {
  "id": "actuator.switch",
  "title": "Switch",
  "description": "Controls a binary output.",
  "requires": [REQUIRED_BLOCK],
}
MODULE = {"id": "example/button", "name": "Example button"}
MAPPING = {"property": "XPID-example", "param": "P-1_R-1", "map": {1: 1}}


CASES: list[tuple[type[BaseModel], Mapping[str, object], Mapping[str, object]]] = [
  (Translation, {"name": "Beispiel"}, {"label": "Unknown field"}),
  (ApplicationFile, APPLICATION, APPLICATION | {"versions": [10]}),
  (ModuleInclude, INCLUDE, INCLUDE | {"instances": "8..1"}),
  (Condition, CONDITION, CONDITION | {"not_in": [2]}),
  (When, {"all": [CONDITION]}, {"any": []}),
  (Datapoint, DATAPOINT, DATAPOINT | {"name": "x" * 61}),
  (ParamMapping, MAPPING, MAPPING | {"map": {1: "2"}}),
  (Block, BLOCK, BLOCK | {"verification": "unknown"}),
  (SemanticsFile, SEMANTICS, SEMANTICS | {"blocks": False}),
  (ProfileSetting, SETTING, SETTING | {"property": "XPID-example"}),
  (Scope, SCOPE, {"module": "example/button"}),
  (Profile, PROFILE, PROFILE | {"translations": {"DE": {"title": "Beispiel"}}}),
  (ProfilesFile, {"profiles": [PROFILE]}, {"profiles": False}),
  (ExtensionRole, ROLE, ROLE | {"dpt": "DPST-1-1"}),
  (ExtensionBlock, EXTENSION_BLOCK, EXTENSION_BLOCK | {"roles": "XDR-Example"}),
  (ExtensionProperty, PROPERTY, PROPERTY | {"rationale": ""}),
  (ExtensionsFile, EXTENSIONS, EXTENSIONS | {"fallback": []}),
  (RequiredBlock, REQUIRED_BLOCK, REQUIRED_BLOCK | {"roles": [1]}),
  (LibraryProfileType, PROFILE_TYPE, PROFILE_TYPE | {"title": " "}),
  (LibraryProfilesFile, {"profile_types": [PROFILE_TYPE]}, {"profile_types": [None]}),
  (ModuleFile, MODULE, MODULE | {"id": "no-module-namespace"}),
]


@pytest.mark.parametrize(("model", "valid", "invalid"), CASES)
def test_models(
  model: type[BaseModel], valid: Mapping[str, object], invalid: Mapping[str, object]
) -> None:
  assert isinstance(model.model_validate(valid), model)
  with pytest.raises(ValidationError):
    model.model_validate(invalid)
  with pytest.raises(ValidationError, match="extra_forbidden"):
    model.model_validate(dict(valid) | {"unexpected": True})


def test_module_templates_allowed() -> None:
  datapoint = Datapoint.model_validate(DATAPOINT | {"com_object": "name:BTN_{n}In1"})
  assert datapoint.com_object == "name:BTN_{n}In1"
  assert Condition.model_validate(CONDITION).in_ == [1, 3]
  assert Scope(module="example/button", instance=1).instance == 1
  assert Scope.model_validate({"application": True}).application is True
  for bad in ({"application": False}, {"application": True, "channel": "CH-1"}):
    with pytest.raises(ValidationError):
      Scope.model_validate(bad)
  assert ModuleFile.model_validate(MODULE).ko_template_vars == ["n"]


def test_load_repo(tmp_path: Path, application_xml: Path) -> None:
  fp = write_fingerprint(read_application(application_xml), tmp_path, "example")
  app_dir = fp.parent.parent
  (app_dir / "application.yaml").write_text(json.dumps(APPLICATION), encoding="utf-8")
  module_dir = tmp_path / "modules/example/button"
  module_dir.mkdir(parents=True)
  (module_dir / "module.yaml").write_text(json.dumps(MODULE), encoding="utf-8")
  (module_dir / "semantics.yaml").write_text(json.dumps(SEMANTICS), encoding="utf-8")
  library = tmp_path / "library/profiles.yaml"
  library.parent.mkdir()
  library.write_text(json.dumps({"profile_types": [PROFILE_TYPE]}), encoding="utf-8")

  repo = load_repo(tmp_path)
  assert repo.findings == []
  assert repo.applications[app_dir].fingerprints["10"].channel_ids == {"CH-1", "CH-BTN"}
  assert repo.applications[app_dir].semantics.blocks == []
  assert repo.applications[app_dir].profiles.profiles == []
  assert repo.modules["example/button"].semantics.blocks[0].id == "test-block"
  assert repo.library.profile_types[0].id == "actuator.switch"


def test_load_repo_reports_yaml_and_model_errors(tmp_path: Path) -> None:
  invalid = tmp_path / "devices/M-FFFF/0001-example/application.yaml"
  invalid.parent.mkdir(parents=True)
  invalid.write_text("versions: [", encoding="utf-8")
  library = tmp_path / "library/profiles.yaml"
  library.parent.mkdir()
  library.write_text("profile_types: [{title: Example}]", encoding="utf-8")

  repo = load_repo(tmp_path)
  assert repo.applications == {}
  assert {finding.file for finding in repo.findings} == {invalid, library}
  assert {finding.rule for finding in repo.findings} == {"R01"}
  assert any(finding.yaml_path == "profile_types[0].id" for finding in repo.findings)


def test_schema_export_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.chdir(tmp_path)
  assert main(["schema", "export", "--check"]) == 1
  assert main(["schema", "export"]) == 0
  assert main(["schema", "export", "--check"]) == 0
  paths = sorted((tmp_path / "schema").glob("*.schema.json"))
  assert [path.name for path in paths] == [
    "application.schema.json",
    "bundle.schema.json",
    "domains.schema.json",
    "dpt-equivalences.schema.json",
    "extensions.schema.json",
    "functions.schema.json",
    "library-families.schema.json",
    "library-profiles.schema.json",
    "module.schema.json",
    "profiles.schema.json",
    "semantics.schema.json",
  ]
  profiles_schema = tmp_path / "schema/profiles.schema.json"
  schema = cast(dict[str, object], json.loads(profiles_schema.read_text(encoding="utf-8")))
  assert schema["additionalProperties"] is False
  defs = cast(dict[str, dict[str, object]], schema["$defs"])
  assert len(cast(list[object], defs["ProfileSetting"]["oneOf"])) == 2
  profiles_schema.write_text("{}\n", encoding="utf-8")
  assert main(["schema", "export", "--check"]) == 1


def test_bundle_schema_types_standard_vocabulary(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.chdir(tmp_path)
  assert main(["schema", "export"]) == 0
  schema = json.loads((tmp_path / "schema/bundle.schema.json").read_text())
  defs = schema["$defs"]
  assert defs["BundleVocabulary"]["properties"]["standard"]["$ref"] == "#/$defs/StandardVocabulary"
  assert "name" in defs["StandardNamed"]["required"]
  assert defs["StandardFunctionPoint"]["properties"]["role"]["type"] == "string"
