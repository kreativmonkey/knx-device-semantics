from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest

from kds.build import build_bundle

FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLE_APP_ID = "M-FFFF_A-0001-10-ABCD"


@pytest.fixture(scope="session")
def catalog_bundle() -> dict[str, Any]:
  return build_bundle(Path(__file__).parents[3], "2026.12.10")


@pytest.fixture
def application_xml() -> Path:
  return FIXTURES / f"{EXAMPLE_APP_ID}.xml"


@pytest.fixture
def knxprod(tmp_path: Path, application_xml: Path) -> Path:
  archive = tmp_path / "sample.knxprod"
  with ZipFile(archive, "w") as package:
    package.write(application_xml, f"M-FFFF/{application_xml.name}")
  return archive


@pytest.fixture
def module_xml(tmp_path: Path) -> Path:
  app_id = "M-FFFF_A-0001-10-ABCD"
  xml = tmp_path / "modules.xml"
  xml.write_text(
    f"""<KNX><ApplicationProgram Id="{app_id}">
      <Static>
        <ParameterTypes><ParameterType Id="{app_id}_PT-1">
          <TypeNumber Type="unsignedInt" SizeInBit="8" minInclusive="0" maxInclusive="3"/>
        </ParameterType></ParameterTypes>
        <Parameters><Parameter Id="{app_id}_P-4" ParameterType="{app_id}_PT-1"/></Parameters>
        <ParameterRefs><ParameterRef Id="{app_id}_P-4_R-4" RefId="{app_id}_P-4"/></ParameterRefs>
      </Static>
      <ModuleDefs>
        <ModuleDef Id="{app_id}_MD-01" Name="Relay module">
          <Arguments><Argument Id="{app_id}_MD-01_A-1" Allocates="32"/></Arguments>
          <Static>
            <ComObjectTable>
              <ComObject Id="{app_id}_MD-01_O-02" Name="Relay" Number="2"
                         BaseNumber="{app_id}_MD-01_A-1" DatapointType="DPST-1-1"/>
            </ComObjectTable>
            <ComObjectRefs>
              <ComObjectRef Id="{app_id}_MD-01_O-02_R-01" RefId="{app_id}_MD-01_O-02"/>
            </ComObjectRefs>
            <Parameters><Parameter Id="{app_id}_MD-01_P-01" Name="Configuration"/></Parameters>
            <ParameterRefs>
              <ParameterRef Id="{app_id}_MD-01_P-01_R-01" RefId="{app_id}_MD-01_P-01"/>
            </ParameterRefs>
          </Static>
          <Dynamic><Channel Id="{app_id}_MD-01_CH-01">
            <ComObjectRefRef RefId="{app_id}_MD-01_O-02_R-01"/>
          </Channel></Dynamic>
        </ModuleDef>
      </ModuleDefs>
      <Dynamic>
        <Module Id="{app_id}_MD-01_M-01" RefId="{app_id}_MD-01">
          <NumericArg RefId="{app_id}_MD-01_A-1" Value="32"/>
        </Module>
        <Module Id="{app_id}_MD-01_M-02" RefId="{app_id}_MD-01">
          <NumericArg RefId="{app_id}_MD-01_A-1" Value="64"/>
        </Module>
        <Repeat Id="{app_id}_X-1" Count="2">
          <Module Id="{app_id}_MD-01_M-3" RefId="{app_id}_MD-01">
            <NumericArg RefId="{app_id}_MD-01_A-1" AllocatorRefId="{app_id}_L-1"/>
          </Module>
        </Repeat>
        <Module Id="{app_id}_MD-01_M-4" RefId="{app_id}_MD-01">
          <NumericArg RefId="{app_id}_MD-01_A-1" AllocatorRefId="{app_id}_L-1"/>
        </Module>
        <Module Id="{app_id}_MD-01_M-5" RefId="{app_id}_MD-01"/>
        <Repeat Id="{app_id}_X-2" ParameterRefId="{app_id}_P-4_R-4">
          <Module Id="{app_id}_MD-01_M-6" RefId="{app_id}_MD-01">
            <NumericArg RefId="{app_id}_MD-01_A-1" AllocatorRefId="{app_id}_L-1"/>
          </Module>
        </Repeat>
      </Dynamic>
    </ApplicationProgram></KNX>""",
    encoding="utf-8",
  )

  return xml
