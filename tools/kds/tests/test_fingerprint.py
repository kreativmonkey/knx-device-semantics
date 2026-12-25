import gzip
import json
from dataclasses import replace
from pathlib import Path

import pytest

from kds.cli import main
from kds.fingerprint import (
  FingerprintConflict,
  fingerprint_path,
  load_fingerprint,
  make_fingerprint,
  write_fingerprint,
)
from kds.series import compact_series
from kds.source import read_application
from kds.validate import validate


def test_zero_repeat_omits_template_enum(tmp_path: Path, application_xml: Path) -> None:
  app_id = application_xml.stem
  xml = application_xml.read_text().replace('maxInclusive="255"', 'maxInclusive="0"')
  xml = xml.replace(
    f'<ModuleDef Id="{app_id}_MD-1" Name="Example module"/>',
    f"""<ModuleDef Id="{app_id}_MD-1"><Static>
      <ParameterTypes><ParameterType Id="{app_id}_MD-1_PT-1"><TypeRestriction>
        <Enumeration Value="2"/>
      </TypeRestriction></ParameterType></ParameterTypes>
      <Parameters>
        <Parameter Id="{app_id}_MD-1_P-1" ParameterType="{app_id}_MD-1_PT-1"/>
      </Parameters>
      <ParameterRefs>
        <ParameterRef Id="{app_id}_MD-1_P-1_R-1" RefId="{app_id}_MD-1_P-1"/>
      </ParameterRefs>
    </Static></ModuleDef>""",
  )
  xml = xml.replace(
    "<Dynamic>",
    f'<Dynamic><Repeat Id="{app_id}_X-1" ParameterRefId="{app_id}_P-2_R-2">'
    f'<Module Id="{app_id}_MD-1_M-1" RefId="{app_id}_MD-1"/></Repeat>',
    1,
  )
  path = tmp_path / "zero.xml"
  path.write_text(xml)
  app = read_application(path)
  fingerprint = load_fingerprint(write_fingerprint(app, tmp_path, "example"))
  assert not fingerprint.module_defs
  assert all(not row.id.startswith("MD-") for row in fingerprint.parameters)


@pytest.mark.parametrize("overlap", ["explicit", "series"])
def test_duplicate_expanded_fingerprint_ids_are_r01(
  tmp_path: Path, application_xml: Path, overlap: str
) -> None:
  args = ["scaffold", str(application_xml), "--variant", "example", "--root", str(tmp_path)]
  assert main(args) == 0
  path = write_fingerprint(read_application(application_xml), tmp_path, "example")
  raw = json.loads(gzip.decompress(path.read_bytes()))
  duplicate = dict(raw["com_objects"][0], dpt="DPST-5-1")
  if overlap == "explicit":
    raw["com_objects"].append(duplicate)
  else:
    raw["com_object_series"].append(
      {
        "first": 1,
        "count": 3,
        "record": duplicate,
        "stride": {"id": [700, 0]},
      }
    )
  path.write_bytes(gzip.compress(json.dumps(raw).encode()))
  assert any(f.rule == "R01" and "O-10_R-1" in f.message for f in validate(tmp_path))


def test_fingerprint_has_no_texts(application_xml: Path) -> None:
  app = read_application(application_xml)
  long_name = "A" * 61
  obj = replace(app.com_objects[0], name=long_name)
  data = make_fingerprint(replace(app, com_objects=(obj, *app.com_objects[1:])))
  assert data["format"] == 2
  assert data["application_id"] == app.app_id.full
  assert data["com_objects"][0]["name"] is None
  assert data["com_objects"][0]["object"] == "O-10"
  assert data["parameters"][0]["parameter"] == "P-1"
  assert all(
    "name" not in row for key in ("channels", "module_defs", "parameters") for row in data[key]
  )
  assert "size" not in data["com_objects"][0]
  serialized = json.dumps(data)
  assert '"text"' not in serialized
  assert '"function_text"' not in serialized
  assert "Switch output label" not in serialized
  assert "Output explanation" not in serialized
  assert "Mode label" not in serialized


def test_fingerprint_sorted_and_stable(tmp_path: Path, application_xml: Path) -> None:
  app = read_application(application_xml)
  variant = "example"
  path = write_fingerprint(app, tmp_path, variant)
  assert path == fingerprint_path(tmp_path, app.app_id, variant)
  assert path == tmp_path / "devices/M-FFFF/0001-example/fingerprints/10.json.gz"
  first = path.read_bytes()
  reversed_app = replace(app, com_objects=app.com_objects[::-1], parameters=app.parameters[::-1])
  assert write_fingerprint(reversed_app, tmp_path, variant).read_bytes() == first
  assert first[:8] == b"\x1f\x8b\x08\x00\x00\x00\x00\x00"
  content = gzip.decompress(first)
  assert content.startswith(b'{\n  "format": 2,\n')
  assert b'\n  "application_id": "M-FFFF_A-0001-10-ABCD",\n' in content
  assert content.endswith(b"}\n")
  loaded = load_fingerprint(path)
  assert list(loaded.ko_by_id) == sorted(ko.id for ko in app.com_objects)
  assert list(loaded.param_by_id) == sorted(param.id for param in app.parameters)
  assert loaded.channel_ids == {"CH-1", "CH-BTN"}
  assert loaded.ko_names["Switch"] == ["O-10_R-1", "O-10_R-2"]


def test_fingerprint_one_record_per_line(tmp_path: Path, application_xml: Path) -> None:
  app = read_application(application_xml)
  path = write_fingerprint(app, tmp_path, "example")
  lines = gzip.decompress(path.read_bytes()).decode().splitlines()
  data = make_fingerprint(app)
  for key in ("channels", "module_defs", "com_objects", "parameters"):
    start = lines.index(f'  "{key}": [') + 1
    expected = [
      "    " + json.dumps(item, separators=(",", ":"), sort_keys=True) for item in data[key]
    ]
    assert [line.removesuffix(",") for line in lines[start : start + len(expected)]] == expected


def test_fingerprint_refuses_other_hash(tmp_path: Path, application_xml: Path) -> None:
  app = read_application(application_xml)
  path = write_fingerprint(app, tmp_path, "example")
  first = path.read_bytes()
  other = replace(app, app_id=replace(app.app_id, hash="EEEE"))
  with pytest.raises(FingerprintConflict, match=r"ABCD.*EEEE"):
    write_fingerprint(other, tmp_path, "example")
  assert path.read_bytes() == first

  xml = tmp_path / "other.xml"
  xml.write_text(application_xml.read_text().replace("ABCD", "EEEE"), encoding="utf-8")
  assert (
    main(["fingerprint", str(xml), "--variant", "example", "--root", str(tmp_path), "--force"]) == 0
  )
  local = fingerprint_path(tmp_path / "local", app.app_id, "example")
  assert load_fingerprint(local).hash == "EEEE"
  assert path.read_bytes() == first


def test_fingerprint_all_requires_a_repository_mapping(tmp_path: Path, knxprod: Path) -> None:
  args = ["fingerprint", str(knxprod), "--all", "--root", str(tmp_path)]
  assert main(args) == 1
  directory = tmp_path / "devices/M-FFFF/0001-example"
  directory.mkdir(parents=True)
  (directory / "application.yaml").write_text(
    'manufacturer: M-FFFF\napplication_number: "0001"\n'
    'variant: example\nversions: ["10"]\nname: Example\n',
    encoding="utf-8",
  )
  assert main(args) == 0
  local = tmp_path / "local" / directory.relative_to(tmp_path)
  assert (local / "fingerprints/10.json.gz").is_file()
  assert not (directory / "fingerprints/10.json.gz").exists()


def test_fingerprint_check_is_read_only(tmp_path: Path, application_xml: Path) -> None:
  app = read_application(application_xml)
  args = ["fingerprint", str(application_xml), "--variant", "example", "--root", str(tmp_path)]
  path = fingerprint_path(tmp_path, app.app_id, "example")
  assert main([*args, "--check"]) == 1
  assert not path.parent.exists()
  assert main(["scaffold", *args[1:]]) == 0
  assert main([*args, "--check"]) == 0
  original = gzip.decompress(path.read_bytes())
  changed = gzip.compress(original, mtime=42)
  path.write_bytes(changed)
  assert main([*args, "--check"]) == 1
  assert path.read_bytes() == changed


def test_fingerprint_check_accepts_only_declared_equivalent_builds(
  tmp_path: Path, application_xml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  root = ["--root", str(tmp_path), "--variant", "example"]
  assert main(["scaffold", str(application_xml), *root]) == 0
  app = read_application(application_xml)
  path = fingerprint_path(tmp_path, app.app_id, "example")
  (path.parent.parent / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: output\n    function: light.switch\n    side: actuator\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  assert main(["fingerprint", str(application_xml), *root, "--subset"]) == 0
  original = path.read_bytes()
  alternative = tmp_path / "other.xml"
  xml = (
    application_xml.read_text()
    .replace("ABCD", "EEEE")
    .replace("<Dynamic>", '<Dynamic><ParameterSeparator Id="PS-1" Text="Presentation only"/>')
  )
  alternative.write_text(xml, encoding="utf-8")
  args = ["fingerprint", str(alternative), *root]
  assert main([*args, "--check"]) == 1
  capsys.readouterr()
  assert main([*args, "--compare", str(application_xml)]) == 0
  proof = capsys.readouterr().out
  with (path.parent.parent / "application.yaml").open("a", encoding="utf-8") as file:
    file.write(f"compatible_build_hashes: {proof}")
  assert main([*args, "--check"]) == 0
  path.write_bytes(gzip.compress(gzip.decompress(original), mtime=42))
  assert main([*args, "--check"]) == 1
  assert "changed since the compatibility review" in capsys.readouterr().err
  path.write_bytes(original)
  assert main(args) == 1
  assert main([*args, "--force"]) == 0
  assert not any(f.rule in {"R15", "R22"} for f in validate(tmp_path, full=True))
  alternative.write_text(xml.replace('Number="10"', 'Number="13"'), encoding="utf-8")
  assert main([*args, "--check"]) == 1
  assert path.read_bytes() == original


@pytest.mark.parametrize("change", ["test", "default", "untyped-size"])
def test_declared_hash_does_not_certify_changed_activation(
  tmp_path: Path, application_xml: Path, change: str, capsys: pytest.CaptureFixture[str]
) -> None:
  original = application_xml.read_text()
  full = "M-FFFF_A-0001-10-ABCD"
  ref = f'<ComObjectRefRef RefId="{full}_O-10_R-1"/>'
  original = (
    original.replace(
      ref, f'<choose ParamRefId="{full}_P-1_R-1"><when test="1">{ref}</when></choose>'
    )
    .replace(
      f'<Parameter Id="{full}_P-1" Name="Mode"', f'<Parameter Id="{full}_P-1" Name="Mode" Value="1"'
    )
    .replace('DatapointType="DPST-1-1" ReadFlag', 'DatapointType="" ReadFlag', 1)
  )
  canonical = tmp_path / "canonical.xml"
  canonical.write_text(original)
  root = ["--root", str(tmp_path), "--variant", "example"]
  assert main(["scaffold", str(canonical), *root]) == 0
  path = fingerprint_path(tmp_path, read_application(canonical).app_id, "example")
  metadata = path.parent.parent / "application.yaml"
  document = metadata.read_text()
  metadata.write_text(document + 'compatible_build_hashes: {"10": ["EEEE"]}\n')
  changed = {
    "test": ('test="1"', 'test="2"'),
    "default": ('Name="Mode" Value="1"', 'Name="Mode" Value="3"'),
    "untyped-size": ('ObjectSize="1 Bit"', 'ObjectSize="2 Bit"'),
  }[change]
  alternative = tmp_path / "other.xml"
  xml = original.replace("ABCD", "EEEE")
  alternative.write_text(xml.replace(*changed, 1))
  args = ["fingerprint", str(alternative), *root]
  assert main([*args, "--check"]) == 1
  assert main([*args, "--compare", str(canonical)]) == 1

  alternative.write_text(xml)
  metadata.write_text(document)
  capsys.readouterr()
  assert main([*args, "--compare", str(canonical)]) == 0
  metadata.write_text(document + f"compatible_build_hashes: {capsys.readouterr().out}")
  assert main([*args, "--check"]) == 0
  alternative.write_text(xml.replace(*changed, 1))
  assert main([*args, "--check"]) == 1
  assert "different activation facts" in capsys.readouterr().err


def test_fingerprint_warns_about_unprojected_modules(
  tmp_path: Path, module_xml: Path, capsys: pytest.CaptureFixture[str]
) -> None:
  assert (
    main(["fingerprint", str(module_xml), "--variant", "example", "--root", str(tmp_path)]) == 0
  )
  warnings = capsys.readouterr().err
  assert "MD-1_M-3" not in warnings
  assert "MD-1_M-4" not in warnings
  assert "MD-1_M-5" in warnings and "BaseNumber" in warnings


def test_fingerprint_templates_expand_losslessly(tmp_path: Path, module_xml: Path) -> None:
  app = read_application(module_xml)
  seed = app.com_objects[0]
  flat = tuple(
    replace(
      seed,
      id=f"O-{100 + i * 2}_R-{10 + i * 10}",
      object_id=f"O-{100 + i * 2}",
      number=100 + i * 2,
      name=f"Button_{i}",
      flags=seed.flags if i != 4 else "CRW",
      channel=None,
    )
    for i in range(1, 8)
  )
  params = tuple(
    replace(
      app.parameters[0],
      id=f"P-{i + 10}_R-1",
      parameter_id=f"P-{i + 10}",
      name=f"Button_{i}Mode",
      kind="enum",
      values=(0, 1),
      minimum=None,
      maximum=None,
    )
    for i in range(1, 8)
  )
  app = replace(app, com_objects=(*app.com_objects, *flat), parameters=(*app.parameters, *params))
  data = make_fingerprint(app)
  assert len(data["module_defs"]) == 1
  assert len(data["module_instances"]) == 8
  assert len(data["module_defs"][0]["com_objects"]) == 1
  assert len(data["com_object_series"]) == 1
  assert data["com_object_series"][0]["skip"] == [3]
  assert [record["id"] for record in data["com_objects"]] == ["O-108_R-50"]
  assert len(data["parameter_series"]) == 1
  assert data["enum_values"] == [[0, 1]]
  loaded = load_fingerprint(write_fingerprint(app, tmp_path, "example"))
  assert {
    row.id: (row.number, row.object, row.name, row.flags, row.dpt, row.channel)
    for row in loaded.com_objects
  } == {
    row.id: (row.number, row.object_id, row.name, row.flags, row.dpt, row.channel)
    for row in app.com_objects
  }
  assert {
    row.id: (row.parameter, row.kind, row.values, row.minimum, row.maximum)
    for row in loaded.parameters
  } == {
    row.id: (
      row.parameter_id,
      row.kind,
      list(row.values) if row.values is not None else None,
      row.minimum,
      row.maximum,
    )
    for row in app.parameters
  }
  assert loaded.channel_ids == {channel.id for channel in app.channels}
  assert {item.id for item in loaded.module_defs} == {item.id for item in app.module_defs}


def test_series_detection_discards_a_candidate_that_crosses_zero() -> None:
  rows = [("KO1", {"id": "O-3_R-1"}), ("KO2", {"id": "O-1_R-1"}), ("KO3", {"id": "O-2_R-1"})]
  explicit, patterns = compact_series(rows)
  assert len(explicit) == len(rows)
  assert patterns == []
