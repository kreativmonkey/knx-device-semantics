import json
import subprocess
import sys
from pathlib import Path
from typing import cast
from zipfile import ZipFile

import pytest

from kds.appdata import AppId, parse_app_id, relative_id
from kds.source import list_applications, read_application


def test_parse_app_id_variants() -> None:
  assert parse_app_id("M-FFFF_A-0001-10-ABCD") == AppId("M-FFFF", "0001", "10", "ABCD", None)
  with_suffix = "M-FFFF_A-0001-10-ABCD-O0072"
  assert parse_app_id(with_suffix) == AppId("M-FFFF", "0001", "10", "ABCD", "O0072")
  assert parse_app_id(with_suffix).full == with_suffix
  with pytest.raises(ValueError):
    parse_app_id("invalid")


def test_relative_id() -> None:
  app = parse_app_id("M-FFFF_A-0001-10-ABCD")
  assert relative_id(f"{app.full}_O-10_R-1", app) == "O-10_R-1"
  assert relative_id("O-10_R-1", app) == "O-10_R-1"


def test_reads_channels_and_kos(application_xml: Path) -> None:
  app = read_application(application_xml)
  assert app.app_id.full == application_xml.stem
  assert [channel.id for channel in app.channels] == ["CH-1", "CH-BTN"]
  assert [module.id for module in app.module_defs] == ["MD-1"]
  kos = {ko.id: ko for ko in app.com_objects}
  switch = kos["O-10_R-1"]
  assert (switch.channel, switch.flags, switch.dpt, switch.size) == (
    "CH-1",
    "CWT",
    "DPST-1-1",
    "1 Bit",
  )
  assert (switch.object_id, switch.number, switch.name) == ("O-10", 10, "Switch")
  assert kos["O-10_R-2"].channel is None
  assert kos["O-10_R-2"].dpt == "DPST-1-2"
  assert kos["O-11_R-1"].channel == "CH-BTN"
  assert kos["O-12_R-1"].name == "BTN_2In1"


def test_enum_values(application_xml: Path) -> None:
  params = {param.id: param for param in read_application(application_xml).parameters}
  assert params["P-1_R-1"].kind == "enum"
  assert params["P-1_R-1"].values == (0, 1, 3)
  assert params["P-2_R-2"].kind == "number"
  assert (params["P-2_R-2"].minimum, params["P-2_R-2"].maximum) == (0, 255)


def test_translation_preferred(application_xml: Path) -> None:
  app = read_application(application_xml)
  assert app.default_language == "de-DE"
  switch = next(ko for ko in app.com_objects if ko.id == "O-10_R-1")
  assert switch.text == "Switch output label"
  assert switch.function_text == "Output explanation"


def test_default_language_fallback(application_xml: Path) -> None:
  app = read_application(application_xml, language="fr-FR")
  switch = next(ko for ko in app.com_objects if ko.id == "O-10_R-1")
  assert switch.text == "Schalten"


def test_list_applications_in_knxprod(knxprod: Path, application_xml: Path) -> None:
  assert list_applications(knxprod) == list_applications(application_xml) == [application_xml.stem]
  assert read_application(knxprod) == read_application(application_xml)


def test_reads_unencrypted_knxproj(tmp_path: Path, application_xml: Path) -> None:
  project = tmp_path / "sample.knxproj"
  with ZipFile(project, "w") as archive:
    archive.writestr("P-0001/0.xml", "<KNX/>")
    archive.write(application_xml, f"M-FFFF/{application_xml.name}")
  assert list_applications(project) == [application_xml.stem]
  assert read_application(project, application_xml.stem) == read_application(application_xml)
  with pytest.raises(ValueError, match="not found"):
    read_application(project, "M-FFFF_A-0002-10-ABCD")


@pytest.mark.slow
def test_reader_streams_large_file(tmp_path: Path) -> None:
  full_id = "M-FFFF_A-0001-10-ABCD"
  large = tmp_path / f"{full_id}.xml"
  count = 50_000
  with large.open("w", encoding="utf-8") as file:
    file.write(f'<KNX><ApplicationProgram Id="{full_id}"><Static><ComObjectTable>')
    for number in range(count):
      file.write(f'<ComObject Id="{full_id}_O-{number}" Number="{number}" Name="KO"/>')
    file.write("</ComObjectTable><ComObjectRefs>")
    for number in range(count):
      object_id = f"{full_id}_O-{number}"
      file.write(f'<ComObjectRef Id="{object_id}_R-1" RefId="{object_id}"/>')
    file.write("</ComObjectRefs></Static></ApplicationProgram></KNX>")

  script = """
import json
import resource
import sys
from pathlib import Path
from kds.source import read_application

before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
app = read_application(Path(sys.argv[1]))
delta = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before
print(json.dumps([len(app.com_objects), delta if sys.platform == "darwin" else delta * 1024]))
"""
  result = subprocess.run(
    [sys.executable, "-c", script, str(large)], check=True, capture_output=True, timeout=30
  )
  objects, rss_bytes = cast(list[int], json.loads(result.stdout))
  assert objects == count
  assert rss_bytes < 300 * 1024**2


def test_reader_qualifies_modules_with_fixed_arguments(module_xml: Path) -> None:
  app = read_application(module_xml)
  assert [record.id for record in app.module_defs][:2] == ["MD-1_M-1_MI-1", "MD-1_M-2_MI-1"]
  fixed = {"MD-1_M-1_MI-1", "MD-1_M-2_MI-1"}
  assert {obj.id: (obj.number, obj.channel) for obj in app.com_objects} == {
    "MD-1_M-1_MI-1_O-2_R-1": (34, "MD-1_M-1_MI-1_CH-1"),
    "MD-1_M-2_MI-1_O-2_R-1": (66, "MD-1_M-2_MI-1_CH-1"),
  } | {
    obj.id: (obj.number, obj.channel)
    for obj in app.com_objects
    if obj.id.split("_O-")[0] not in fixed
  }
  assert {channel.id for channel in app.channels} >= {f"{prefix}_CH-1" for prefix in fixed}
  assert {param.id: param.parameter_id for param in app.parameters}.items() >= {
    f"{prefix}_P-1_R-1": f"{prefix}_P-1" for prefix in fixed
  }.items()


def test_reader_projects_repeat_ids_without_guessing_numbers(module_xml: Path) -> None:
  app = read_application(module_xml)
  ids = {module.id for module in app.module_defs}
  assert ids == {
    f"MD-1_M-{slot}_MI-{instance}"
    for slot, instance in [(1, 1), (2, 1), (3, 1), (3, 2), (4, 1), (6, 1), (6, 2), (6, 3)]
  }
  assert len(app.com_objects) == len(ids)
  kos = {obj.id: obj for obj in app.com_objects}
  assert kos["MD-1_M-3_MI-2_O-2_R-1"].number is None
  assert kos["MD-1_M-4_MI-1_O-2_R-1"].number is None
  assert kos["MD-1_M-6_MI-3_O-2_R-1"].channel == "MD-1_M-6_MI-3_CH-1"


def test_nested_object_inherits_its_enclosing_channel(tmp_path: Path) -> None:
  fixture = Path(__file__).parent / "fixtures/nested-modules.xml"
  parent = "M-FFFF_A-0001-10-ABCD_MD-1"
  ref = f'<ComObjectRefRef RefId="{parent}_SM-1_O-2_R-1"/>'
  marker = f'<ComObjectRefRef RefId="{parent}_O-1_R-1"/>'
  source = tmp_path / "nested.xml"
  source.write_text(fixture.read_text().replace(ref, "").replace(marker, marker + ref))
  app = read_application(source)
  from kds.fingerprint import load_fingerprint, write_fingerprint

  fingerprint = load_fingerprint(write_fingerprint(app, tmp_path, "example"))
  channel = "MD-1_M-1_MI-1_CH-1"
  assert channel in fingerprint.channel_ids
  projected = [point for point in app.com_objects if point.id.startswith("MD-1_M-1_MI-1_SM-")]
  assert projected
  assert all(
    point.channel == fingerprint.ko_by_id[point.id].channel == channel for point in projected
  )


def test_ignores_xml_comments_and_processing_instructions(tmp_path: Path) -> None:
  full_id = "M-FFFF_A-0001-10-ABCD"
  source = tmp_path / f"{full_id}.xml"
  source.write_text(
    f"""<KNX>
  <ApplicationProgram Id="{full_id}">
    <Static>
      <ParameterTypes>
        <ParameterType Id="{full_id}_PT-1" Name="Mode">
          <!-- comment inside ParameterType -->
          <?openknx meta?>
          <TypeRestriction Base="Value" SizeInBit="8">
            <!-- comment inside TypeRestriction -->
            <Enumeration Value="0" Text="Off"/>
            <Enumeration Value="1" Text="On"/>
          </TypeRestriction>
        </ParameterType>
      </ParameterTypes>
      <Parameters>
        <Parameter Id="{full_id}_P-1" ParameterType="{full_id}_PT-1" Name="Mode"/>
      </Parameters>
      <ParameterRefs>
        <ParameterRef Id="{full_id}_P-1_R-1" RefId="{full_id}_P-1"/>
      </ParameterRefs>
    </Static>
  </ApplicationProgram>
</KNX>""",
    encoding="utf-8",
  )
  params = {param.id: param for param in read_application(source).parameters}
  assert params["P-1_R-1"].kind == "enum"
  assert params["P-1_R-1"].values == (0, 1)
