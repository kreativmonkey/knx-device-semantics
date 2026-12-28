import gzip
import json
import sys
from hashlib import sha256
from itertools import product
from pathlib import Path
from zipfile import ZipFile

import pytest

from kds.fingerprint import application_fingerprint, load_fingerprint, write_fingerprint
from kds.model import Block, Profile
from kds.scaffold import scaffold
from kds.source import read_application
from kds.subset import catalog_fingerprint
from kds.validate import validate
from kds.validate.reachability import Reachability, exact_reachability
from kds.validate.rules_profiles import activation_proven, activation_reachability, profile_settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(("ref", "value"), [("O-10_R-1", 1), ("O-10_R-2", 0)])
def test_hidden_selector_guards_both_branches(ref: str, value: int) -> None:
  fp = application_fingerprint(read_application(FIXTURES / "hidden-selector.xml"))
  assert fp.activation is not None
  condition = fp.activation.for_ref(ref)
  assert not activation_proven(condition, fp, values={"P-1": 0, "P-2": value})
  assert activation_proven(condition, fp, values={"P-1": 1, "P-2": value})


def test_hidden_choose_does_not_gate_a_following_sibling(tmp_path: Path) -> None:
  source = (FIXTURES / "hidden-selector.xml").read_text()
  app = "M-FFFF_A-0001-10-ABCD"
  source = source.replace(
    ">\n  </ParameterBlock>",
    f'>\n    <ComObjectRefRef RefId="{app}_O-11_R-1"/>\n  </ParameterBlock>',
  )
  fixture = tmp_path / "sibling.xml"
  fixture.write_text(source)
  fp = application_fingerprint(read_application(fixture))
  assert fp.activation is not None
  assert fp.activation.for_ref("O-11_R-1") is True


@pytest.mark.parametrize(("ref", "valid"), [("O-10_R-1", False), ("O-10_R-2", True)])
def test_profile_uses_settled_assignment_value(ref: str, valid: bool) -> None:
  fp = application_fingerprint(read_application(FIXTURES / "assignment.xml"))
  block = Block.model_validate(
    {
      "id": "relay",
      "function": "light.switch",
      "side": "actuator",
      "datapoints": [{"com_object": ref, "point": "switch"}],
    }
  )
  profile = Profile.model_validate(
    {
      "id": "some-mode",
      "implements": "example.mode",
      "title": "Select mode",
      "scope": {"application": True},
      "set": [{"param": "P-1_R-1", "value": 1}, {"param": "P-2_R-2", "value": 1}],
      "provides": ["relay"],
      "verification": "inferred",
    }
  )
  findings = profile_settings(
    profile, [block], fp, Path("profiles.yaml"), "profiles[0]", derived=True
  )
  assert (not any(f.rule == "R08" for f in findings)) is valid


def test_assignment_can_copy_before_its_source_settles() -> None:
  from kds.activation import Assignment
  from kds.fingerprint import FingerprintActivation
  from kds.validate.rules_profiles import _settled_settings  # pyright: ignore[reportPrivateUsage]

  fp = application_fingerprint(read_application(FIXTURES / "assignment.xml"))
  assert fp.activation is not None
  assignments = (
    Assignment("P-2_R-2", ("in", "P-1_R-1", (0,)), source="P-1_R-1"),
    Assignment("P-1_R-1", True, value=1),
  )
  activation = FingerprintActivation.from_facts(
    {ref: fp.activation.for_ref(ref) for ref in fp.activation.refs}, assignments
  )
  fp = fp.model_copy(update={"activation": activation})
  effective, _, unsettled, _ = _settled_settings(fp, {"P-1": 0, "P-2": 1}, {}, {"P-2"})
  assert effective == {"P-1": 1}
  assert unsettled == {"P-2"}


def test_channel_membership_rejects_swapped_refs(tmp_path: Path) -> None:
  app = read_application(FIXTURES / "binding.xml")
  directory = scaffold(app, tmp_path, "example")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\n"
    "blocks:\n"
    "  - id: left\n"
    "    function: light.switch\n    side: actuator\n"
    "    channel: CH-1\n"
    "    datapoints: [{com_object: O-12_R-1, point: switch}]\n"
  )
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  assert any("CH-2" in f.message and f.rule == "R24" for f in validate(tmp_path))


def test_validator_rejects_a_block_with_mutually_exclusive_ets_refs(tmp_path: Path) -> None:
  app = read_application(FIXTURES / "assignment.xml")
  directory = scaffold(app, tmp_path, "example")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\n"
    "blocks:\n"
    "  - id: relay\n"
    "    function: light.switch\n    side: actuator\n"
    "    datapoints:\n"
    "      - {com_object: O-10_R-1, point: switch}\n"
    "      - {com_object: O-10_R-2, point: switch}\n"
  )
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  findings = validate(tmp_path)
  assert not any(finding.rule == "R24" for finding in findings)
  assert any(
    finding.rule == "R25" and finding.severity == "error" and "relay" in finding.message
    for finding in findings
  )


def test_build_rejects_an_impossible_block_after_independent_alternatives(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  from kds.build import BundleValidationError, build_bundle
  from kds.cli import main

  app_id = "M-FFFF_A-0001-10-ABCD"
  clauses = [
    *[((index, 1), (index + 1, 1)) for index in range(1, 21, 2)],
    *[((21, left), (22, right)) for left, right in product((0, 1), repeat=2)],
  ]
  params = range(1, 23)
  objects = range(1, 15)
  xml = tmp_path / "alternatives.xml"
  xml.write_text(
    "\n".join(
      [
        f'<KNX><ApplicationProgram Id="{app_id}"><Static><ParameterTypes>',
        f'<ParameterType Id="{app_id}_PT-1"><TypeNumber Type="unsignedInt" SizeInBit="1" '
        'minInclusive="0" maxInclusive="1"/></ParameterType></ParameterTypes><Parameters>',
        *(
          f'<Parameter Id="{app_id}_P-{p}" Value="0" ParameterType="{app_id}_PT-1"/>'
          for p in params
        ),
        "</Parameters><ParameterRefs>",
        *(f'<ParameterRef Id="{app_id}_P-{p}_R-1" RefId="{app_id}_P-{p}"/>' for p in params),
        "</ParameterRefs><ComObjectTable>",
        *(
          f'<ComObject Id="{app_id}_O-{n}" Number="{n}" Name="Output {n}" '
          'DatapointType="DPST-1-1" ObjectSize="1 Bit"/>'
          for n in objects
        ),
        "</ComObjectTable><ComObjectRefs>",
        *(f'<ComObjectRef Id="{app_id}_O-{n}_R-1" RefId="{app_id}_O-{n}"/>' for n in objects),
        f'</ComObjectRefs></Static><Dynamic><Channel Id="{app_id}_CH-1" Number="1">',
        f'<ParameterBlock Id="{app_id}_PB-1">',
        *(f'<ParameterRefRef RefId="{app_id}_P-{p}_R-1"/>' for p in params),
        *(
          f'<choose ParamRefId="{app_id}_P-{p}_R-1"><when test="{value}">'
          f'<ComObjectRefRef RefId="{app_id}_O-{index}_R-1"/></when></choose>'
          for index, clause in enumerate(clauses, 1)
          for p, value in clause
        ),
        "</ParameterBlock></Channel></Dynamic></ApplicationProgram></KNX>",
      ]
    )
  )
  app = read_application(xml)
  directory = scaffold(app, tmp_path, "example")
  monkeypatch.chdir(tmp_path)
  assert main(["vocab", "update", str(FIXTURES / "knx_master_min.xml")]) == 0
  (tmp_path / "vocab/functions.yaml").write_text(
    (Path(__file__).parent / "fixtures/switch.yaml").read_text()
  )
  (tmp_path / "vocab/domains.yaml").write_text("[light]")
  path = directory / "semantics.yaml"
  source = (
    "verification: inferred\nblocks:\n"
    "  - id: relay\n    function: light.switch\n    side: actuator\n    channel: CH-1\n"
    "    datapoints:\n"
  )
  points = [f"      - {{com_object: O-{n}_R-1, point: switch}}\n" for n in objects]
  path.write_text(source + "".join(points))
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  with pytest.raises(BundleValidationError, match=r"R25 error: Block relay is unreachable"):
    build_bundle(tmp_path, "2026.12.14")
  path.write_text(source + "".join(points[:-1]))
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  assert build_bundle(tmp_path, "2026.12.14")["applications"][0]["blocks"][0]["id"] == "relay"


def test_validator_rejects_inconclusive_reachability(tmp_path: Path) -> None:
  xml = tmp_path / "unknown-domain.xml"
  source = (FIXTURES / "hidden-selector.xml").read_text()
  xml.write_text(
    source.replace(
      '<TypeNumber Type="unsignedInt" SizeInBit="8" minInclusive="0" maxInclusive="255"/>',
      '<TypeText SizeInBit="8"/>',
    )
  )
  app = read_application(xml)
  directory = scaffold(app, tmp_path, "example")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: relay\n    function: light.switch\n    side: actuator\n    channel: CH-1\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  assert any(
    finding.rule == "R25" and finding.severity == "error" and "inconclusive" in finding.message
    for finding in validate(tmp_path)
  )


def test_build_checks_reachability_after_ets_assignments(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  from kds.build import BundleValidationError, build_bundle
  from kds.cli import main

  app = read_application(FIXTURES / "assignment.xml")
  directory = scaffold(app, tmp_path, "example")
  monkeypatch.chdir(tmp_path)
  assert main(["vocab", "update", str(FIXTURES / "knx_master_min.xml")]) == 0
  (tmp_path / "vocab/functions.yaml").write_text(
    (Path(__file__).parent / "fixtures/switch.yaml").read_text()
  )
  (tmp_path / "vocab/domains.yaml").write_text("[light]")
  for mode in (0, 1):
    (directory / "semantics.yaml").write_text(
      "verification: inferred\nblocks:\n"
      "  - id: relay\n    function: light.switch\n    side: actuator\n    channel: CH-1\n"
      f"    when: {{all: [{{param: P-1_R-1, in: [{mode}]}}]}}\n"
      "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
    )
    write_fingerprint(
      app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
    )
    if mode == 0:
      assert build_bundle(tmp_path, "2026.12.14")["applications"][0]["blocks"][0]["id"] == "relay"
    else:
      with pytest.raises(BundleValidationError, match=r"R25 error: Block relay is unreachable"):
        build_bundle(tmp_path, "2026.12.14")


def test_build_rejects_out_of_range_ets_selector(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  from kds.build import BundleValidationError, build_bundle
  from kds.cli import main

  source = (FIXTURES / "hidden-selector.xml").read_text()
  xml = tmp_path / "one-bit.xml"
  xml.write_text(
    source.replace('SizeInBit="8" minInclusive="0" maxInclusive="255"', 'SizeInBit="1"').replace(
      'test="1"><ComObjectRefRef RefId="M-FFFF_A-0001-10-ABCD_O-10_R-1"',
      'test="2"><ComObjectRefRef RefId="M-FFFF_A-0001-10-ABCD_O-10_R-1"',
    )
  )
  app = read_application(xml)
  directory = scaffold(app, tmp_path, "example")
  monkeypatch.chdir(tmp_path)
  assert main(["vocab", "update", str(FIXTURES / "knx_master_min.xml")]) == 0
  (tmp_path / "vocab/functions.yaml").write_text(
    (Path(__file__).parent / "fixtures/switch.yaml").read_text()
  )
  (tmp_path / "vocab/domains.yaml").write_text("[light]")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: relay\n    function: light.switch\n    side: actuator\n    channel: CH-1\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  fp = load_fingerprint(
    write_fingerprint(
      app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
    )
  )
  assert fp.activation is not None
  assert exact_reachability(fp.activation.for_ref("O-10_R-1"), fp) is Reachability.UNSATISFIABLE
  with pytest.raises(BundleValidationError, match=r"R25 error: Block relay is unreachable"):
    build_bundle(tmp_path, "2026.12.14")


def test_missing_numeric_bounds_cannot_supply_a_witness() -> None:
  app = read_application(FIXTURES / "assignment.xml")
  fp = application_fingerprint(app)
  record = next(p for p in fp.parameters if p.id == "P-2_R-2")
  fp = fp.model_copy(
    update={"parameters": [record.model_copy(update={"maximum": None})], "activation": None}
  )
  guard = ("in", "P-2_R-2", (300,))
  assert exact_reachability(guard, fp) is Reachability.INCONCLUSIVE
  assert activation_reachability(guard, fp) is Reachability.INCONCLUSIVE


def test_validator_does_not_infer_a_channel_across_exclusive_placements(tmp_path: Path) -> None:
  app = read_application(FIXTURES / "channels-opposite-modes.xml")
  directory = scaffold(app, tmp_path, "example")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: split\n    function: light.switch\n    side: actuator\n    datapoints:\n"
    "      - {com_object: O-11_R-1, point: switch}\n"
    "      - {com_object: O-12_R-1, point: switch}\n"
  )
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  assert not any(finding.rule in {"R24", "R25"} for finding in validate(tmp_path))


def test_validator_requires_a_channel_when_all_refs_share_one_placement(tmp_path: Path) -> None:
  app = read_application(FIXTURES / "binding.xml")
  directory = scaffold(app, tmp_path, "example")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: input\n    function: light.switch\n    side: actuator\n"
    "    datapoints: [{com_object: O-11_R-1, point: switch}]\n"
  )
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  assert any(
    finding.rule == "R24" and finding.severity == "error" and "CH-1" in finding.message
    for finding in validate(tmp_path)
  )


def test_scaffold_enables_derived_activation(tmp_path: Path) -> None:
  directory = scaffold(read_application(FIXTURES / "assignment.xml"), tmp_path, "example")
  assert "derived_activation: true" in (directory / "application.yaml").read_text()


def test_subset_manifest_detects_lost_activation_and_dependency(tmp_path: Path) -> None:
  app = read_application(FIXTURES / "assignment.xml")
  directory = scaffold(app, tmp_path, "example")
  (directory / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: relay\n    function: light.switch\n    side: actuator\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  data = catalog_fingerprint(app, tmp_path, directory)
  path = write_fingerprint(app, tmp_path, "example", force=True, data=data)
  del data["activation"]["refs"]["O-10_R-1"]
  del data["activation"]["refs"]["P-2_R-2"]
  data["parameters"] = [p for p in data["parameters"] if p["id"] != "P-2_R-2"]
  path.write_bytes(gzip.compress(json.dumps(data).encode()))
  assert any(f.rule == "R22" and "Missing activation" in f.message for f in validate(tmp_path))


def test_diff_reports_visibility_only() -> None:
  from kds.diff import diff_fingerprints

  hidden = application_fingerprint(read_application(FIXTURES / "hidden-selector.xml"))
  visible = application_fingerprint(read_application(FIXTURES / "assignment.xml"))
  assert diff_fingerprints(hidden, visible).visibility == {
    "com_objects": ["O-10_R-1", "O-10_R-2"],
    "parameters": ["P-2_R-2"],
  }


def test_reviewed_absence_claims_are_corrected() -> None:
  from ruamel.yaml import YAML

  root = Path(__file__).parents[3] / "devices/M-0083"
  claims = {
    "001B-dimmer-4f-legacy-layout": ("13", "scenes"),
    "001C-dimmer-2f-legacy-layout": ("13", "scenes"),
    "001D-dimmer-2f-600w": ("13", "scenes"),
    "001E-dimmer-1f-600w": ("13", "scenes"),
    "0042-temperature-controller-6f-din": ("13", "changeover"),
    "0043-temperature-controller-6f": ("13", "changeover"),
    "0049-temperature-controller-2f": ("13", "changeover"),
    "004A-temperature-controller-4f": ("13", "changeover"),
    "004C-brightness-sensor": ("11", "scenes"),
  }
  yaml = YAML(typ="safe")
  for device, (version, feature) in claims.items():
    raw = yaml.load(root / device / "application.yaml")  # pyright: ignore[reportUnknownMemberType]
    assert raw["coverage"][version][feature] != "not_present"


def test_absence_audit_requires_current_evidence(
  tmp_path: Path, application_xml: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  from kds.coverage_audit import main

  directory = scaffold(read_application(application_xml), tmp_path, "example")
  (tmp_path / "library").mkdir()
  (tmp_path / "library/families.yaml").write_text(
    "families: {test: {name: Test, features: {scenes: Scene recall}}}\n"
  )
  path = directory / "application.yaml"
  source = path.read_text() + 'family: test\ncoverage: {"10": {scenes: not_present}}\n'
  path.write_text(source)
  monkeypatch.setattr(sys, "argv", ["coverage_audit", "--root", str(tmp_path)])
  full_path = tmp_path / "local" / directory.relative_to(tmp_path) / "fingerprints/10.json.gz"
  full = json.loads(gzip.decompress(full_path.read_bytes()))
  matching = next(ko for ko in full["com_objects"] if ko["id"] == "O-10_R-1")
  matching["name"] = "Scene trigger"
  full_path.write_bytes(gzip.compress(json.dumps(full).encode()))
  with pytest.raises(SystemExit) as missing:
    main()
  assert missing.value.code == 1
  evidence = 'absence_evidence: {"10": {scenes: {ref: %s, reason: Sends a scene trigger only}}}\n'
  path.write_text(source + evidence % "O-10_R-2")
  with pytest.raises(SystemExit) as stale:
    main()
  assert stale.value.code == 1
  path.write_text(source + evidence % "O-10_R-1")
  main()


def test_source_informed_audit_requires_the_exact_build_xml(
  tmp_path: Path,
  application_xml: Path,
  knxprod: Path,
  monkeypatch: pytest.MonkeyPatch,
  capsys: pytest.CaptureFixture[str],
) -> None:
  from kds.coverage_audit import main

  app = read_application(application_xml)
  directory = scaffold(app, tmp_path, "example")
  (tmp_path / "library").mkdir()
  (tmp_path / "library/families.yaml").write_text(
    "families: {test: {name: Test, features: {scenes: Scene recall}}}\n"
  )
  path = directory / "application.yaml"
  path.write_text(
    path.read_text() + 'family: test\ncoverage: {"10": {scenes: not_present}}\n'
    'absence_evidence: {"10": {scenes: {ref: O-10_R-1, reason: Switches a relay}}}\n'
  )
  other = app.app_id.full.replace("ABCD", "DEAD")
  archive = tmp_path / "other.knxprod"
  with ZipFile(archive, "w") as package:
    package.writestr(
      f"M-FFFF/{other}.xml", application_xml.read_text().replace(app.app_id.full, other)
    )
  command = ["coverage_audit", "--root", str(tmp_path)]
  monkeypatch.setattr(sys, "argv", command)
  main()
  monkeypatch.setattr(sys, "argv", [*command, "--source", str(knxprod)])
  main()
  capsys.readouterr()
  monkeypatch.setattr(sys, "argv", [*command, "--source", str(archive)])
  with pytest.raises(SystemExit) as incomplete:
    main()
  assert incomplete.value.code == 1
  assert f"Missing ETS XML for {app.app_id.full} (1 claims)" in capsys.readouterr().out


@pytest.mark.parametrize("extra_candidate", [True, False], ids=["second-candidate", "wrong-build"])
def test_absence_audit_rejects_unreviewed_refs_or_builds(
  tmp_path: Path,
  application_xml: Path,
  monkeypatch: pytest.MonkeyPatch,
  capsys: pytest.CaptureFixture[str],
  extra_candidate: bool,
) -> None:
  from kds.coverage_audit import main

  directory = scaffold(read_application(application_xml), tmp_path, "example")
  (tmp_path / "library").mkdir()
  (tmp_path / "library/families.yaml").write_text(
    "families: {test: {name: Test, features: {scenes: Scene recall}}}\n"
  )
  path = directory / "application.yaml"
  path.write_text(
    path.read_text() + 'family: test\ncoverage: {"10": {scenes: not_present}}\n'
    'absence_evidence: {"10": {scenes: {ref: O-10_R-1, reason: Sends a scene trigger}}}\n'
  )
  full_path = tmp_path / "local" / directory.relative_to(tmp_path) / "fingerprints/10.json.gz"
  full = json.loads(gzip.decompress(full_path.read_bytes()))
  refs = {ko["id"]: ko for ko in full["com_objects"]}
  refs["O-10_R-1"]["name"] = "Scene trigger"
  if extra_candidate:
    refs["O-10_R-2"]["name"] = "Scene recall"
    full["activation"]["refs"]["O-10_R-2"] = len(full["activation"]["expressions"])
    full["activation"]["expressions"].append(True)
  else:
    full["application_id"] = "M-FFFF_A-0001-10-DEAD"
    full["hash"] = "DEAD"
  full_path.write_bytes(gzip.compress(json.dumps(full).encode()))
  monkeypatch.setattr(sys, "argv", ["coverage_audit", "--root", str(tmp_path)])
  with pytest.raises(SystemExit) as failure:
    main()
  assert failure.value.code == 1
  message = "candidate O-10_R-2" if extra_candidate else "unapproved full fingerprint"
  assert message in capsys.readouterr().out
  if extra_candidate:
    path.write_text(
      path.read_text().split("absence_evidence:")[0] + 'absence_evidence: {"10": {scenes: ['
      "{refs: [O-10_R-1, O-10_R-2], reason: Carries a local scene selection}]}}\n"
    )
  else:
    checksum = sha256((directory / "fingerprints/10.json.gz").read_bytes()).hexdigest()
    approved = (
      path.read_text() + 'compatible_build_hashes: {"10": {DEAD: '
      f'{{fingerprint_sha256: "{checksum}", activation_sha256: "{"a" * 64}"}}}}}}\n'
    )
    path.write_text(approved.replace(checksum, "b" * 64))
    with pytest.raises(SystemExit) as stale_approval:
      main()
    assert stale_approval.value.code == 1
    path.write_text(approved)
  main()


def test_module_assignments_resolve_local_aliases(tmp_path: Path, module_xml: Path) -> None:
  original = module_xml.read_text()
  selector = "_MD-01_P-01_R-01"
  full = "M-FFFF_A-0001-10-ABCD"
  original = original.replace(
    f'<ParameterRef Id="{full}{selector}" RefId="{full}_MD-01_P-01"/>',
    f'<ParameterRef Id="{full}{selector}" RefId="{full}_MD-01_P-01"/>'
    f'<ParameterRef Id="{full}_MD-01_P-01_R-02" RefId="{full}_MD-01_P-01"/>',
  )
  original = original.replace(
    f'<ComObjectRefRef RefId="{full}_MD-01_O-02_R-01"/>',
    f'<Assign TargetParamRefRef="{full}_MD-01_P-01_R-02" Value="1"/>'
    f'<choose ParamRefId="{full}{selector}"><when test="1">'
    f'<ComObjectRefRef RefId="{full}_MD-01_O-02_R-01"/></when></choose>',
  )
  fixture = tmp_path / "module-assignment.xml"
  fixture.write_text(original)
  fp = application_fingerprint(read_application(fixture))
  assert fp.activation is not None
  assert any(write.target == "MD-1_M-1_MI-1_P-1_R-2" for write in fp.activation.assignments)
  assert fp.param_by_id["MD-1_M-1_MI-1_P-1_R-1"].parameter == (
    fp.param_by_id["MD-1_M-1_MI-1_P-1_R-2"].parameter
  )


def test_release_withholds_assignment_invalidated_preset(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
  from kds.build import build_bundle
  from kds.cli import main

  monkeypatch.chdir(tmp_path)
  app = read_application(FIXTURES / "assignment.xml")
  directory = scaffold(app, tmp_path, "example")
  assert main(["vocab", "update", str(FIXTURES / "knx_master_min.xml")]) == 0
  (tmp_path / "vocab/functions.yaml").write_text(
    (Path(__file__).parent / "fixtures/switch.yaml").read_text()
  )
  (tmp_path / "vocab/domains.yaml").write_text("[light]")
  library = tmp_path / "library"
  library.mkdir(exist_ok=True)
  (library / "profiles.yaml").write_text(
    "profile_types:\n"
    "  - id: relay.test\n    title: Relay test\n    description: Configure the fictional relay\n"
    "    requires: [{function: light.switch, side: actuator, points: [switch]}]\n"
  )
  (directory / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: relay\n    function: light.switch\n    side: actuator\n    channel: CH-1\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  (directory / "profiles.yaml").write_text(
    "profiles:\n  - id: assigned-away\n    title: Assignment test\n    implements: relay.test\n"
    "    scope: {application: true}\n    verification: inferred\n"
    "    set: [{param: P-1_R-1, value: 1}, {param: P-2_R-2, value: 1}]\n    provides: [relay]\n"
  )
  write_fingerprint(
    app, tmp_path, "example", force=True, data=catalog_fingerprint(app, tmp_path, directory)
  )
  assert any(f.withheld_profile == (directory, "10", "assigned-away") for f in validate(tmp_path))
  assert build_bundle(tmp_path, "2026.12.12")["applications"][0]["profiles"] == []


def test_absence_audit_includes_inherited_points() -> None:
  from kds.coverage_audit import mapped_points
  from kds.model import Block, Datapoint
  from kds.vocab import load_vocab

  vocab = load_vocab(Path(__file__).parents[3])
  block = Block(
    id="sensor",
    function="climate.indoor",
    side="actuator",
    datapoints=[Datapoint(com_object="O-1_R-1", point="temperature")],
  )
  assert mapped_points([block], vocab) == {
    "climate.indoor/temperature": {"O-1_R-1"},
    "climate.room-temperature/temperature": {"O-1_R-1"},
  }
