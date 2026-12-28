import gzip
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from kds.build import build_bundle
from kds.bundle import load
from kds.cli import main
from kds.scaffold import scaffold
from kds.source import read_application

_ROOT = Path(__file__).parents[3]
_MASTER = Path(__file__).parent / "fixtures/knx_master_min.xml"


def test_bundle_matches_schema(
  tmp_path: Path,
  application_xml: Path,
  monkeypatch: pytest.MonkeyPatch,
  capsys: pytest.CaptureFixture[str],
) -> None:
  monkeypatch.chdir(tmp_path)
  app_dir = scaffold(read_application(application_xml), tmp_path, "example")
  assert main(["vocab", "update", str(_MASTER)]) == 0
  (tmp_path / "vocab/functions.yaml").write_text(
    (Path(__file__).parent / "fixtures/switch.yaml").read_text()
  )
  (tmp_path / "vocab/domains.yaml").write_text("[light]")
  alternate = tmp_path / "alternate.xml"
  alternate.write_text(application_xml.read_text().replace("ABCD", "EEEE"))
  with (app_dir / "application.yaml").open("a", encoding="utf-8") as file:
    file.write(
      'includes: [{module: example/button, instances: "1..2", addressing: name_template}]\n'
    )
  module = tmp_path / "modules/example/button"
  module.mkdir(parents=True)
  (module / "module.yaml").write_text(
    "id: example/button\nname: Template button\n", encoding="utf-8"
  )
  (module / "semantics.yaml").write_text(
    "verification: documentation\nsource: https://example.com/manual\nblocks:\n"
    "  - id: button-{n}\n    function: light.switch\n    side: actuator\n    channel: CH-BTN\n"
    '    datapoints: [{com_object: "name:BTN_{n}In1", point: switch, '
    "side: control, when: {all: [{param: P-1_R-1, in: [1]}]}}]\n"
    "    when: {all: [{param: P-1_R-1, in: [1]}]}\n",
    encoding="utf-8",
  )
  assert main(["fingerprint", str(application_xml), "--variant", "example", "--subset"]) == 0
  capsys.readouterr()
  assert (
    main(["fingerprint", str(alternate), "--variant", "example", "--compare", str(application_xml)])
    == 0
  )
  proof = capsys.readouterr().out
  with (app_dir / "application.yaml").open("a", encoding="utf-8") as file:
    file.write(f"compatible_build_hashes: {proof}")
  assert main(["build", "--data-version", "2026.12.10"]) == 0
  path = tmp_path / "dist/knx-device-semantics.json.gz"
  packed = json.loads(gzip.decompress(path.read_bytes()))
  document = load(path)
  schema = json.loads((_ROOT / "schema/bundle.schema.json").read_text(encoding="utf-8"))
  Draft202012Validator.check_schema(schema)
  Draft202012Validator(schema).validate(packed)  # pyright: ignore[reportUnknownMemberType]
  assert packed["bundle_version"] == "3.0.0"
  template = packed["block_templates"][0]["block"]
  assert {"output", "alternative_functions", "central"}.isdisjoint(template)
  template["central"] = True
  Draft202012Validator(schema).validate(packed)  # pyright: ignore[reportUnknownMemberType]
  template["output"] = "@0"
  assert not Draft202012Validator(schema).is_valid(packed)  # pyright: ignore[reportUnknownMemberType]
  del template["central"]
  del template["output"]
  assert len(packed["block_templates"]) == 1
  assert document == build_bundle(tmp_path, "2026.12.10")
  expanded = tmp_path / "expanded.json"
  expanded.write_text(json.dumps(document))
  assert load(expanded) == document
  assert "properties" not in document["vocabulary"]["standard"]["functional_blocks"][0]
  assert document["data_version"] == "2026.12.10"
  assert len(document["vocabulary"]["standard"]["datapoint_roles"]) == 3
  application = document["applications"][0]
  assert (
    application["manufacturer"],
    application["application_number"],
    application["version"],
  ) == (
    "M-FFFF",
    "0001",
    "10",
  )
  assert application["hash"] == "ABCD"
  assert application["compatible_build_hashes"] == ["EEEE"]
  first, second = application["blocks"]
  assert {"alternative_functions", "output", "central"}.isdisjoint(first)
  assert first["id"] == "example/button#1/button-1"
  assert first["source"] == "https://example.com/manual"
  assert first["datapoints"][0]["com_object"] == "O-11_R-1"
  assert second["datapoints"][0]["com_object"] == "O-12_R-1"
  assert first["when"]["all"][0]["in"] == [1]
  assert first["datapoints"][0]["when"]["all"][0]["param"] == "P-1_R-1"
  assert first["datapoints"][0]["side"] == "control"
  assert "parameters" not in first
  activation = application["activation"]
  assert activation["expressions"][activation["refs"][first["id"]]] is True


def test_bundle_roundtrip_preserves_the_activation_expression_order() -> None:
  from kds.activation import ActivationTable
  from kds.build import Bundle
  from kds.bundle import expand, pack

  document: dict[str, object] = {
    "bundle_version": "3.0.0",
    "data_version": "2026.12.12",
    "vocabulary": {
      "standard": {},
      "functions": [],
    },
    "library": {"profile_types": []},
    "families": {"families": {}},
    "applications": [
      {
        "manufacturer": "M-FFFF",
        "application_number": "0001",
        "version": "10",
        "hash": "ABCD",
        "name": "Relay",
        "blocks": [
          {
            "id": "relay",
            "function": "light.switch",
            "side": "actuator",
            "datapoints": [],
            "output": "load-7",
            "alternative_functions": ["energy.socket"],
          },
          {
            "id": "all",
            "function": "light.switch",
            "side": "actuator",
            "datapoints": [],
            "central": True,
          },
        ],
        "profiles": [],
        "activation": ActivationTable.from_refs(
          {"all": True, "relay": ("all", (("in", "P-2_R-2", (1,)), ("in", "P-1_R-1", (1,))))}
        ),
      }
    ],
  }
  original = Bundle.model_validate(document)
  packed = pack(original)
  assert packed.block_templates[0].block.output == "@1"
  assert packed.block_templates[1].block.central is True
  assert expand(pack(original)).model_dump() == original.model_dump()


@pytest.mark.parametrize(
  ("version", "build", "rule"),
  [
    ("11", "EEEE", "R03"),
    ("10", "ABCD", "R15"),
    ("10", "EEEE", "R15"),
  ],
)
def test_invalid_compatible_builds_prevent_bundle(
  tmp_path: Path, application_xml: Path, version: str, build: str, rule: str
) -> None:
  app_dir = scaffold(read_application(application_xml), tmp_path, "example")
  with (app_dir / "application.yaml").open("a", encoding="utf-8") as file:
    evidence = {"fingerprint_sha256": "0" * 64, "activation_sha256": "0" * 64}
    file.write(f"compatible_build_hashes: {json.dumps({version: {build: evidence}})}\n")
  with pytest.raises(ValueError, match=rf"compatible_build_hashes.*{rule}"):
    build_bundle(tmp_path, "2026.12.10")


def test_build_refuses_invalid_repo(
  tmp_path: Path, application_xml: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  monkeypatch.chdir(tmp_path)
  directory = scaffold(read_application(application_xml), tmp_path, "example")
  (directory / "fingerprints/10.json.gz").unlink()
  with pytest.raises(ValueError, match="R03"):
    build_bundle(tmp_path, "2026.12.10")
  assert main(["build"]) == 1
  assert not (tmp_path / "dist").exists()


def test_bundle_deterministic(tmp_path: Path, application_xml: Path) -> None:
  scaffold(read_application(application_xml), tmp_path, "example")
  args = ["build", "--root", str(tmp_path), "--data-version", "2026.12.10"]
  assert main(args) == 0
  path = tmp_path / "dist/knx-device-semantics.json.gz"
  first = path.read_bytes()
  assert main(args) == 0
  assert path.read_bytes() == first
  assert gzip.decompress(first).endswith(b"\n")


@pytest.mark.parametrize(
  ("index", "bindings", "slot", "message"),
  [
    (1, [0], "@0", "template index"),
    (0, [0], "x0", "slot"),
    (0, [0], "@1", "slot"),
    (0, [1], "@0", "binding index"),
    (0, [-1], "@0", "binding index"),
  ],
)
def test_reader_rejects_invalid_rows(
  index: int, bindings: list[int], slot: str, message: str
) -> None:
  from kds.bundle import CompactApplication, CompactBundle, expand

  application = CompactApplication.model_construct(
    manufacturer="M-FFFF",
    application_number="0001",
    version="10",
    bindings=["value"],
    blocks=[(index, bindings)],
    profiles=[],
    has_activation=False,
  )
  template: dict[str, object] = {
    "block": {"id": slot, "function": "light.switch", "side": "actuator", "datapoints": []}
  }
  from kds.bundle import BlockTemplate

  bundle = CompactBundle.model_construct(
    applications=[application], block_templates=[BlockTemplate.model_validate(template)]
  )
  with pytest.raises(ValueError, match=rf"M-FFFF/0001/10 blocks\[0\].*{message}"):
    expand(bundle)


def test_bundle_version_is_3(tmp_path: Path) -> None:
  assert build_bundle(tmp_path, "2026.12.25")["bundle_version"] == "3.0.0"


def test_block_carries_resolved_standard_ids(catalog_bundle: dict[str, Any]) -> None:
  block = next(
    b
    for app in catalog_bundle["applications"]
    for b in app["blocks"]
    if b["function"] == "light.switch"
    and b["side"] == "actuator"
    and any(dp["point"] == "switch" for dp in b["datapoints"])
  )
  assert block["standard_block"] == "FB-Light.20Switching.20Actuator.20Basic"
  assert next(p["standard_role"] for p in block["datapoints"] if p["point"] == "switch") == "DR-1"
  functions = {fn["id"]: fn for fn in catalog_bundle["vocabulary"]["functions"]}
  command = next(p for p in functions["presence.light-control"]["points"] if p["id"] == "switch")
  assert command["origin"] == "light.switch/switch"
  assert command["senders"] == "one" and command["standard"] == "DR-1"


def test_function_without_standard_exports_nulls(catalog_bundle: dict[str, Any]) -> None:
  block = next(
    b
    for app in catalog_bundle["applications"]
    for b in app["blocks"]
    if b["function"] == "input.button"
  )
  assert block["standard_block"] is None
  assert block["datapoints"][0]["standard_role"] is None
