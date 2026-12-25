from pathlib import Path

from kds.activation import Activation
from kds.fingerprint import load_fingerprint, write_fingerprint
from kds.model import Condition
from kds.scaffold import scaffold
from kds.source import read_application
from kds.validate import validate
from kds.validate.rules_profiles import activation_proven


def test_nested_default_and_alternate_paths(tmp_path: Path, application_xml: Path) -> None:
  app_id = application_xml.stem
  xml = application_xml.read_text()
  start, _, tail = xml.partition("<Dynamic>")
  _, _, end = tail.partition("</Dynamic>")
  path = tmp_path / "activation.xml"
  path.write_text(
    start
    + f"""<Dynamic>
      <choose ParamRefId="{app_id}_P-1_R-1">
        <when test="1, 3">
          <Channel Id="{app_id}_CH-1">
            <choose ParamRefId="{app_id}_P-2_R-2">
              <when test="5">
                <ParameterRefRef RefId="{app_id}_P-1_R-1"/>
                <ComObjectRefRef RefId="{app_id}_O-10_R-1"/>
              </when>
            </choose>
          </Channel>
        </when>
        <when default="true">
          <ComObjectRefRef RefId="{app_id}_O-10_R-1"/>
        </when>
      </choose>
    </Dynamic>"""
    + end
  )
  app = read_application(path)
  fp = load_fingerprint(write_fingerprint(app, tmp_path, "example"))
  assert fp.activation is not None
  assert fp.activation.for_ref("O-10_R-1") == (
    "any",
    (
      ("all", (("in", "P-1_R-1", (1, 3)), ("in", "P-2_R-2", (5,)))),
      ("not_in", "P-1_R-1", (1, 3)),
    ),
  )
  assert fp.activation.for_ref("P-1_R-1") == (
    "all",
    (("in", "P-1_R-1", (1, 3)), ("in", "P-2_R-2", (5,))),
  )
  assert fp.activation.for_ref("O-10_R-2") is False


def test_repeat_and_nested_instance_visibility(tmp_path: Path) -> None:
  fixture = Path(__file__).parent / "fixtures/nested-modules.xml"
  app_id = "M-FFFF_A-0001-10-ABCD"
  xml = fixture.read_text().replace(
    '<Repeat Count="2">',
    f'<Repeat ParameterRefId="{app_id}_P-1_R-1">',
  )
  xml = xml.replace(
    "    <ModuleDefs>",
    f"""    <Static>
      <ParameterTypes><ParameterType Id="{app_id}_PT-1">
        <TypeNumber minInclusive="0" maxInclusive="2"/>
      </ParameterType></ParameterTypes>
      <Parameters><Parameter Id="{app_id}_P-1" ParameterType="{app_id}_PT-1"/></Parameters>
      <ParameterRefs><ParameterRef Id="{app_id}_P-1_R-1" RefId="{app_id}_P-1"/></ParameterRefs>
    </Static>
    <ModuleDefs>""",
    1,
  )
  source = tmp_path / "repeat.xml"
  source.write_text(xml)
  fp = load_fingerprint(write_fingerprint(read_application(source), tmp_path, "example"))
  assert fp.activation is not None
  assert fp.activation.for_ref("MD-1_M-1_MI-1_O-1_R-1") is True
  assert fp.activation.for_ref("MD-1_M-2_MI-2_O-1_R-1") == ("at_least", "P-1_R-1", 2)
  assert fp.activation.for_ref("MD-1_M-2_MI-2_SM-1_M-1_MI-2-1_SM-1_O-2_R-1") == (
    "at_least",
    "P-1_R-1",
    2,
  )


def test_profile_proves_alternatives_together(tmp_path: Path, application_xml: Path) -> None:
  app = read_application(application_xml)
  fp = load_fingerprint(write_fingerprint(app, tmp_path, "example"))
  branches: Activation = ("any", (("in", "P-1_R-1", (1,)), ("in", "P-1_R-1", (3,))))
  prerequisites = {"P-1": [Condition(param="P-1_R-1", not_in=[0])]}
  assert not activation_proven(branches, fp)
  assert activation_proven(branches, fp, prerequisites=prerequisites)
  assert activation_proven(branches, fp, values={"P-1": 3})
  assert not activation_proven(branches, fp, values={"P-1": 0})


def test_family_review_requires_all_features(tmp_path: Path, application_xml: Path) -> None:
  device = scaffold(read_application(application_xml), tmp_path, "example")
  library = tmp_path / "library"
  library.mkdir()
  (library / "families.yaml").write_text(
    "families:\n  relay:\n    name: Relay\n    features:\n      switch: Switch commands\n"
  )
  app = device / "application.yaml"
  original = app.read_text()
  app.write_text(original + 'family: relay\ncoverage: {"10": {}}\n')
  assert any(f.rule == "R21" and f.yaml_path == "coverage.10.switch" for f in validate(tmp_path))
  app.write_text(original + 'family: relay\ncoverage: {"10": {switch: {open: " "}}}\n')
  assert any(
    f.rule == "R01" and f.yaml_path.startswith("coverage.10.switch") for f in validate(tmp_path)
  )
  app.write_text(original + 'family: relay\ncoverage: {"10": {switch: covered}}\n')
  assert not [f for f in validate(tmp_path) if f.severity == "error"]


def test_validator_flags_repeated_visibility(tmp_path: Path, application_xml: Path) -> None:
  app = application_xml.stem
  reference = f'<ComObjectRefRef RefId="{app}_O-10_R-1"/>'
  source = tmp_path / "conditional.xml"
  source.write_text(
    application_xml.read_text().replace(
      reference,
      f'<choose ParamRefId="{app}_P-1_R-1"><when test="1">{reference}</when></choose>',
    )
  )
  device = scaffold(read_application(source), tmp_path, "example")
  semantics = device / "semantics.yaml"
  block = (
    "verification: inferred\n"
    "blocks:\n"
    "  - id: output\n"
    "    function: light.switch\n    side: actuator\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  semantics.write_text(block + "    when: {all: [{param: P-1_R-1, in: [1]}]}\n")
  assert any(
    f.rule == "R20" and f.yaml_path == "blocks[0].when" for f in validate(tmp_path, full=True)
  )
  semantics.write_text(
    block + "    when: {all: [{param: P-1_R-1, in: [1]}, {param: P-2_R-2, in: [1]}]}\n"
  )
  assert any(
    f.rule == "R20" and f.yaml_path == "blocks[0].when.all[0]"
    for f in validate(tmp_path, full=True)
  )
  semantics.write_text(block + "    when: {all: [{param: P-2_R-2, in: [1]}]}\n")
  assert not any(f.rule == "R20" for f in validate(tmp_path, full=True))
