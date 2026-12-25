from pathlib import Path

from kds.cli import main
from kds.fingerprint import load_fingerprint
from kds.validate import validate


def test_local_and_catalog_fingerprints_select_different_records(
  tmp_path: Path, application_xml: Path
) -> None:
  args = [str(application_xml), "--root", str(tmp_path), "--variant", "example"]
  assert main(["scaffold", *args]) == 0
  app = Path("devices/M-FFFF/0001-example")
  local = tmp_path / "local" / app / "fingerprints/10.json.gz"
  published = tmp_path / app / "fingerprints/10.json.gz"
  assert "O-12_R-1" in load_fingerprint(local).ko_by_id
  assert not load_fingerprint(published).com_objects
  identity_subset = published.read_bytes()
  published.write_bytes(local.read_bytes())
  assert any(f.rule == "R22" and f.yaml_path == "scope" for f in validate(tmp_path))
  published.write_bytes(identity_subset)

  semantics = tmp_path / app / "semantics.yaml"
  semantics.write_text(
    "verification: inferred\nblocks:\n"
    "  - id: output\n    function: light.switch\n    side: actuator\n    channel: CH-1\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  assert any(f.rule == "R22" and "O-10_R-1" in f.message for f in validate(tmp_path))
  assert not any("O-10_R-1" in f.message for f in validate(tmp_path, full=True))
  assert main(["fingerprint", *args, "--subset"]) == 0
  subset = load_fingerprint(published)
  assert set(subset.ko_by_id) == {"O-10_R-1"}
  assert subset.channel_ids == {"CH-1"}
  assert main(["fingerprint", *args, "--check"]) == 0

  changed = tmp_path / "unreferenced.xml"
  changed.write_text(application_xml.read_text().replace('Number="12"', 'Number="13"'))
  assert main(["fingerprint", str(changed), *args[1:], "--check"]) == 0


def test_subset_keeps_parameters_referenced_by_its_visibility(
  tmp_path: Path, application_xml: Path
) -> None:
  app_id = application_xml.stem
  original = application_xml.read_text()
  reference = f'<ComObjectRefRef RefId="{app_id}_O-10_R-1"/>'
  source = tmp_path / "conditional.xml"
  source.write_text(
    original.replace(
      reference,
      f'<choose ParamRefId="{app_id}_P-1_R-1"><when test="1">{reference}</when></choose>',
    )
  )
  args = [str(source), "--root", str(tmp_path), "--variant", "example"]
  assert main(["scaffold", *args]) == 0
  app = tmp_path / "devices/M-FFFF/0001-example"
  (app / "semantics.yaml").write_text(
    "verification: inferred\nblocks:\n"
    "  - id: output\n    function: light.switch\n    side: actuator\n"
    "    datapoints: [{com_object: O-10_R-1, point: switch}]\n"
  )
  assert main(["fingerprint", *args, "--subset"]) == 0
  scoped = load_fingerprint(app / "fingerprints/10.json.gz")
  assert set(scoped.param_by_id) == {"P-1_R-1"}
  assert scoped.param_by_id["P-1_R-1"].values == [0, 1, 3]
  assert scoped.activation is not None
  assert scoped.activation.for_ref("O-10_R-1") == ("in", "P-1_R-1", (1,))


def test_openknx_catalogue_keeps_the_complete_fingerprint(
  tmp_path: Path, application_xml: Path
) -> None:
  source = tmp_path / "openknx.xml"
  source.write_text(application_xml.read_text().replace("M-FFFF", "M-00FA"))
  args = [str(source), "--root", str(tmp_path), "--variant", "example"]
  assert main(["scaffold", *args]) == 0
  relative = Path("devices/M-00FA/0001-example/fingerprints/10.json.gz")
  assert (tmp_path / relative).read_bytes() == (tmp_path / "local" / relative).read_bytes()
  assert main(["fingerprint", *args, "--check"]) == 0
