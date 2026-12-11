from pathlib import Path

from kds.fingerprint import load_fingerprint, write_fingerprint
from kds.source import read_application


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
