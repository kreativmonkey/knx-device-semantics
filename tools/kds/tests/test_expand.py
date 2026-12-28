from pathlib import Path
from typing import cast

import pytest
from pydantic import ValidationError
from ruamel.yaml import YAML

from kds.expand import expand_application, module_instance_id, module_instances
from kds.fingerprint import FingerprintActivation, load_fingerprint, write_fingerprint
from kds.model import (
  ApplicationFile,
  Block,
  BlockMerge,
  Condition,
  Datapoint,
  LibraryProfilesFile,
  ModuleFile,
  ModuleInclude,
  Profile,
  ProfileAdjustment,
  ProfileSetting,
  ProfilesFile,
  Scope,
  SemanticsFile,
  When,
)
from kds.repo import AppEntry, ModuleEntry, Repo
from kds.source import read_application
from kds.validate import validate_repo
from kds.vocab import Vocab

MODULE_ID = "example/button"


def _entries(
  root: Path,
  application_xml: Path,
  selector: str,
  **include: object,
) -> tuple[Repo, AppEntry]:
  fp = load_fingerprint(write_fingerprint(read_application(application_xml), root, "example"))
  app = ApplicationFile.model_validate(
    {
      "manufacturer": fp.manufacturer,
      "application_number": fp.application_number,
      "name": "Example",
      "variant": "example",
      "versions": [fp.version],
      "includes": [
        {"module": MODULE_ID, "instances": "1..2", "addressing": "name_template", **include}
      ],
    }
  )
  app_dir = root / "devices/M-FFFF/0001-example"
  empty = SemanticsFile(verification="inferred", blocks=[])
  entry = AppEntry(app_dir, app, empty, ProfilesFile(profiles=[]), {fp.version: fp})
  module_entry = ModuleEntry(
    root / "modules" / MODULE_ID,
    ModuleFile(id=MODULE_ID, name="Example button"),
    SemanticsFile.model_validate(
      {
        "verification": "inferred",
        "blocks": [
          {
            "id": "button-{n}",
            "function": "light.switch",
            "side": "actuator",
            "channel": "CH-BTN",
            "datapoints": [{"com_object": selector, "point": "switch"}],
          }
        ],
      }
    ),
    ProfilesFile.model_validate(
      {
        "profiles": [
          {
            "id": "press-{n}",
            "title": "Press",
            "implements": "button.press",
            "scope": {"channel": "CH-BTN"},
            "set": [],
            "provides": ["button-{n}"],
            "verification": "inferred",
          }
        ]
      }
    ),
  )
  return Repo(
    {app_dir: entry},
    {MODULE_ID: module_entry},
    Vocab({}),
    LibraryProfilesFile(profile_types=[]),
  ), entry


def test_name_template_expands_all_instances(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1")
  expanded = expand_application(repo, entry, "10")
  assert expanded.findings == []
  assert [b.id for b in expanded.blocks] == [f"{MODULE_ID}#1/button-1", f"{MODULE_ID}#2/button-2"]
  assert [b.datapoints[0].com_object for b in expanded.blocks] == ["O-11_R-1", "O-12_R-1"]
  assert expanded.profiles[1].provides == [f"{MODULE_ID}#2/button-2"]


def test_profile_adjustments_target_expanded_firmware_presets(
  tmp_path: Path, application_xml: Path
) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1")
  entry.application.versions.append("11")
  entry.fingerprints["11"] = entry.fingerprints["10"].model_copy(update={"version": "11"})
  prerequisite = Condition.model_validate({"param": "P-1_R-1", "in": [0]})
  entry.profiles.adjustments = [
    ProfileAdjustment(
      profiles=[f"{MODULE_ID}#1/press-1"],
      versions=["11"],
      omit="The first button is unavailable in this hardware configuration.",
    ),
    ProfileAdjustment(
      profiles=[f"{MODULE_ID}#2/press-2"], versions=["11"], prerequisites=[prerequisite]
    ),
  ]
  first = expand_application(repo, entry, "10")
  second = expand_application(repo, entry, "11")
  assert not first.findings and not second.findings
  assert [profile.id for profile in first.profiles] == [
    f"{MODULE_ID}#1/press-1",
    f"{MODULE_ID}#2/press-2",
  ]
  assert not any(profile.prerequisites for profile in first.profiles)
  assert [profile.id for profile in second.profiles] == [f"{MODULE_ID}#2/press-2"]
  assert second.profiles[0].prerequisites == [prerequisite]
  assert second.profile_origins == first.profile_origins[1:]


def test_module_scope_rejects_provides_from_another_instance(
  tmp_path: Path, application_xml: Path
) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1")
  profile = repo.modules[MODULE_ID].profiles.profiles[0].model_copy(deep=True)
  profile.provides = [f"{MODULE_ID}#2/button-2"]
  profile.scope.channel = None
  profile.scope.module = MODULE_ID
  profile.scope.instance = 1
  entry.profiles.profiles.append(profile)
  assert [f.yaml_path for f in validate_repo(repo, tmp_path, full=True) if f.rule == "R17"] == [
    "profiles[0].provides[0]"
  ]


def test_template_missing_instance_is_error(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1", instances="1..3")
  expanded = expand_application(repo, entry, "10")
  assert len(expanded.blocks) == 2
  finding = expanded.findings[0]
  assert (finding.rule, finding.severity) == ("R16", "error")
  assert "instance 3" in finding.message


def test_offset_addressing(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path,
    application_xml,
    "O-1_R-1",
    addressing="offset",
    ko_offset=10,
    param_offset=0,
    stride=1,
  )
  block = repo.modules[MODULE_ID].semantics.blocks[0]
  block.datapoints[0].when = When(all=[Condition.model_validate({"param": "P-1", "in": [1]})])
  expanded = expand_application(repo, entry, "10")
  assert expanded.findings == []
  assert [b.datapoints[0].com_object for b in expanded.blocks] == ["O-11_R-1", "O-12_R-1"]
  assert [c.param for b in expanded.blocks if (w := b.datapoints[0].when) for c in w.all or []] == [
    "P-1_R-1",
    "P-2_R-2",
  ]


def test_name_template_ref_suffix(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:Switch", instances="1..1")
  source = repo.modules[MODULE_ID].semantics.blocks[0].datapoints[0]
  expanded = expand_application(repo, entry, "10")
  assert (expanded.findings[0].rule, expanded.findings[0].severity) == ("R16", "warning")
  assert expanded.blocks[0].datapoints[0].com_object == "O-10_R-1"
  data = cast(dict[str, object], source.model_dump())
  repo.modules[MODULE_ID].semantics.blocks[0].datapoints[0] = type(source).model_validate(
    data | {"ref": "R-2"}
  )
  expanded = expand_application(repo, entry, "10")
  assert expanded.findings == []
  assert expanded.blocks[0].datapoints[0].com_object == "O-10_R-2"


def test_ref_template_renders_padded_instance(tmp_path: Path, application_xml: Path) -> None:
  padded = tmp_path / "padded-refs.xml"
  padded.write_text(application_xml.read_text().replace("_O-11_R-1", "_O-11_R-01"))
  repo, entry = _entries(tmp_path, padded, "name:BTN_{n}In1", instances="1..1")
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].datapoints[0].ref = "R-{n:02d}"
  module.semantics.blocks[0].id = "button-{n:02d}"
  module.profiles.profiles[0].provides = ["button-{n:02d}"]
  expanded = expand_application(repo, entry, "10")
  assert expanded.findings == []
  assert expanded.blocks[0].datapoints[0].com_object == "O-11_R-01"
  assert expanded.blocks[0].id == f"{MODULE_ID}#1/button-01"
  assert {finding.rule for finding in validate_repo(repo, tmp_path, full=True)} == {"R04", "R09"}


def test_module_def_resolves_distinct_concrete_instances(tmp_path: Path, module_xml: Path) -> None:
  repo, entry = _entries(tmp_path, module_xml, "O-2", addressing="module_def", module_def="MD-1")
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "CH-1"
  module.profiles.profiles[0].scope.channel = "CH-1"
  expanded = expand_application(repo, entry, "10")
  assert expanded.findings == []
  assert [b.datapoints[0].com_object for b in expanded.blocks] == [
    "MD-1_M-1_MI-1_O-2_R-1",
    "MD-1_M-2_MI-1_O-2_R-1",
  ]


def test_nested_module_fingerprint_and_expansion(tmp_path: Path) -> None:
  xml = Path(__file__).parent / "fixtures/nested-modules.xml"
  parent = "MD-1_M-1_MI-1"
  fixed = f"{parent}_SM-1_M-1_MI-1"
  dynamic = "MD-1_M-2_MI-2_SM-1_M-1_MI-2-1"
  app = read_application(xml)
  assert not app.warnings
  assert len(app.com_objects) == 6
  repo, entry = _entries(
    tmp_path,
    xml,
    "SM-1_O-2_R-1",
    addressing="module_def",
    module_def="$slot",
    instance_bindings={"slot": [fixed, dynamic]},
  )
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "SM-1_CH-1"
  module.profiles.profiles[0].scope.channel = "SM-1_CH-1"
  fingerprint = entry.fingerprints["10"]
  assert fingerprint.ko_by_id[f"{parent}_O-1_R-1"].number == 17
  assert fingerprint.ko_by_id[f"{fixed}_SM-1_O-2_R-1"].number == 19
  assert fingerprint.ko_by_id[f"{dynamic}_SM-1_O-2_R-1"].number is None
  assert len(fingerprint.com_objects) == 6
  assert f"{fixed}_SM-1_P-1_R-1" in fingerprint.param_by_id
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.datapoints[0].com_object for b in expanded.blocks] == [
    f"{fixed}_SM-1_O-2_R-1",
    f"{dynamic}_SM-1_O-2_R-1",
  ]


def test_module_include_binds_nonconsecutive_slots(tmp_path: Path, module_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path,
    module_xml,
    "$button",
    instances="2..3",
    addressing="module_def",
    module_def="$slot",
    instance_bindings={"slot": ["MD-1_M-2_MI-1", "MD-1_M-1_MI-1"], "button": "O-2"},
    verification="documentation",
    source="https://example.com/manual",
  )
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "CH-1"
  profile = module.profiles.profiles[0]
  profile.scope.channel = "CH-1"
  profile.title = "Output {n:letter}"
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.datapoints[0].com_object for b in expanded.blocks] == [
    "MD-1_M-2_MI-1_O-2_R-1",
    "MD-1_M-1_MI-1_O-2_R-1",
  ]
  assert [p.title for p in expanded.profiles] == ["Output B", "Output C"]
  assert all(b.verification == "documentation" for b in expanded.blocks)
  assert all(str(p.source) == "https://example.com/manual" for p in expanded.profiles)
  assert {f.rule for f in validate_repo(repo, tmp_path, full=True)} == {"R04", "R09", "R23"}


def test_instance_binding_requires_a_value_per_instance() -> None:
  with pytest.raises(ValidationError, match="requires 2 values"):
    ModuleInclude.model_validate(
      {
        "module": MODULE_ID,
        "instances": "2..3",
        "addressing": "name_template",
        "instance_bindings": {"button": ["O-2"]},
      }
    )


def test_module_aliases_allow_two_instances_with_the_same_ordinal(
  tmp_path: Path, module_xml: Path
) -> None:
  repo, entry = _entries(
    tmp_path,
    module_xml,
    "O-2",
    addressing="module_def",
    instances="1..1",
    module_def="MD-1_M-1_MI-{n}",
    alias="example/first",
  )
  include = entry.application.includes[0]
  entry.application.includes.append(
    include.model_copy(update={"module_def": "MD-1_M-2_MI-{n}", "alias": "example/second"})
  )
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "CH-1"
  module.profiles.profiles[0].scope = Scope(module=MODULE_ID, instance=1)
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.id for b in expanded.blocks] == [
    "example/first#1/button-1",
    "example/second#1/button-1",
  ]
  assert [p.scope.module for p in expanded.profiles] == ["example/first", "example/second"]
  assert {f.rule for f in validate_repo(repo, tmp_path, full=True)} == {"R04", "R09"}


def test_include_activation_expands_per_instance_and_preserves_scope(
  tmp_path: Path, application_xml: Path
) -> None:
  repo, entry = _entries(
    tmp_path,
    application_xml,
    "name:BTN_{n}In1",
    alias="example/installed-button",
    instance_bindings={"mount": ["P-1_R-1", "P-2_R-2"]},
    activation_conditions=[{"param": "$mount", "in": [1, 2]}],
  )
  module = repo.modules[MODULE_ID]
  local = Condition(param="P-1_R-1", at_least=1)
  module.semantics.blocks[0].when = When(all=[local])
  profile = module.profiles.profiles[0]
  profile.scope = Scope(module=MODULE_ID, instance=1)
  profile.set = [ProfileSetting(param=local.param, value=1)]

  expanded = expand_application(repo, entry, "10")

  assert not expanded.findings
  for index, parameter in enumerate(["P-1_R-1", "P-2_R-2"]):
    activation = Condition.model_validate({"param": parameter, "in": [1, 2]})
    assert expanded.blocks[index].when == When(all=[activation, local])
    assert expanded.profiles[index].prerequisites == [activation]
    assert expanded.profiles[index].scope == Scope(
      module="example/installed-button", instance=index + 1
    )
    assert expanded.profiles[index].set == profile.set
  assert {finding.rule for finding in validate_repo(repo, tmp_path, full=True)} == {
    "R04",
    "R09",
    "R23",
  }


def test_include_activation_guards_an_unconditional_native_block(
  tmp_path: Path, module_xml: Path
) -> None:
  repo, entry = _entries(
    tmp_path,
    module_xml,
    "O-2",
    addressing="module_def",
    module_def="MD-1",
    activation_conditions=[{"param": "P-4_R-4", "at_least": 1}],
  )
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "CH-1"
  module.profiles.profiles[0].scope = Scope(module=MODULE_ID, instance=1)

  expanded = expand_application(repo, entry, "10")

  assert not expanded.findings
  activation = Condition(param="P-4_R-4", at_least=1)
  assert all(block.when == When(all=[activation]) for block in expanded.blocks)
  assert all(profile.prerequisites == [activation] for profile in expanded.profiles)
  assert {finding.rule for finding in validate_repo(repo, tmp_path, full=True)} == {"R04", "R09"}


def test_include_activation_reports_unrepresentable_disjunction(
  tmp_path: Path, application_xml: Path
) -> None:
  repo, entry = _entries(
    tmp_path,
    application_xml,
    "name:BTN_{n}In1",
    instances="1..1",
    activation_conditions=[{"param": "P-1_R-1", "in": [1]}],
  )
  repo.modules[MODULE_ID].semantics.blocks[0].when = When(
    any=[
      Condition(param="P-1_R-1", at_least=1),
      Condition(param="P-2_R-2", at_least=1),
    ]
  )

  (finding,) = expand_application(repo, entry, "10").findings

  assert (finding.rule, finding.severity, finding.yaml_path) == ("R16", "error", "includes[0]")
  assert "when.any" in finding.message


def _make_collision[T: (Block, Profile)](local: list[T], direct: list[T], origin: str) -> str:
  identifier = local[0].id.replace("{n}", "1")
  if origin == "direct":
    direct.append(local[0].model_copy(update={"id": f"{MODULE_ID}#1/{identifier}"}))
  else:
    local.append(local[0].model_copy(update={"id": identifier}))
  return f"{MODULE_ID}#1/{identifier}"


@pytest.mark.parametrize("section", ["blocks", "profiles"])
@pytest.mark.parametrize("origin", ["direct", "template"])
def test_expanded_id_collision_reports_both_sources(
  tmp_path: Path, application_xml: Path, section: str, origin: str
) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1", instances="1..1")
  module = repo.modules[MODULE_ID]
  if section == "blocks":
    identifier = _make_collision(module.semantics.blocks, entry.semantics.blocks, origin)
    filename = "semantics.yaml"
  else:
    identifier = _make_collision(module.profiles.profiles, entry.profiles.profiles, origin)
    filename = "profiles.yaml"
  findings = validate_repo(repo, tmp_path, full=True)
  finding = next(f for f in findings if f.rule == "R07" and "expanded" in f.message)
  assert finding.file == module.dir / filename
  second_index = int(origin == "template")
  assert finding.yaml_path == f"{section}[{second_index}].id"
  first_file = (entry.dir if origin == "direct" else module.dir) / filename
  assert f"{first_file}:{section}[0].id" in finding.message
  assert identifier in finding.message
  if origin == "direct":
    assert any(f.file == first_file and "reserved" in f.message for f in findings)


def test_instance_count_controls_block_visibility_and_preserves_profile_count(
  tmp_path: Path, application_xml: Path
) -> None:
  repo, entry = _entries(
    tmp_path, application_xml, "name:BTN_{n}In1", instance_count_param="P-1_R-1"
  )
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  for index, (block, profile) in enumerate(zip(expanded.blocks, expanded.profiles, strict=True), 1):
    count = Condition(param="P-1_R-1", at_least=index)
    assert block.when == When(all=[count])
    assert count in profile.prerequisites
    assert all(setting.param != count.param for setting in profile.set)


def test_contributor_example_separates_visibility_from_profile_prerequisites() -> None:
  docs = Path(__file__).parents[3] / "AGENTS.md"
  examples = docs.read_text().split("```yaml\n")[1:]
  example = next(body.split("```")[0] for body in examples if "module_def: $slot" in body)
  data: object = YAML(typ="safe").load(example)  # pyright: ignore[reportUnknownMemberType]
  fixture = ApplicationFile.model_validate(data)
  (include,) = fixture.includes
  assert [module_instance_id(include, i) for i in module_instances(include)] == [
    "MD-1_M-2_MI-1",
    "MD-1_M-7_MI-1",
  ]
  assert include.instance_bindings["channel"] == "CH-1"
  assert include.instance_bindings["command"] == "O-2_R-1"
  assert include.activation_conditions == [
    Condition.model_validate({"param": "$layout", "in": [1]})
  ]
  assert include.profile_prerequisites == [
    Condition.model_validate({"param": "P-8_R-1", "in": [1]})
  ]
  assert include.instance_count_param == "P-9_R-1"


def test_flat_series_resolves_communication_refs(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path,
    application_xml,
    "$button",
    instance_bindings={"button": {"first": "O-11_R-1", "count": 2, "stride": [1, 0]}},
  )
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.datapoints[0].com_object for b in expanded.blocks] == ["O-11_R-1", "O-12_R-1"]


def test_native_slot_series_uses_local_refs(tmp_path: Path, module_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path,
    module_xml,
    "O-2_R-1",
    addressing="module_def",
    module_def="$slot",
    instance_bindings={"slot": {"first": "MD-1_M-1_MI-1", "count": 2, "stride": [0, 1, 0]}},
    local_parameter_bindings={"mode": "P-1_R-1"},
  )
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "CH-1"
  profile = module.profiles.profiles[0]
  profile.scope.channel = "CH-1"
  profile.set = [ProfileSetting(param="$mode", value=1)]
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.datapoints[0].com_object for b in expanded.blocks] == [
    "MD-1_M-1_MI-1_O-2_R-1",
    "MD-1_M-2_MI-1_O-2_R-1",
  ]
  assert [p.set[0].param for p in expanded.profiles] == [
    "MD-1_M-1_MI-1_P-1_R-1",
    "MD-1_M-2_MI-1_P-1_R-1",
  ]


def test_native_slot_series_can_list_an_irregular_ref(tmp_path: Path, module_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path,
    module_xml,
    "$button",
    instance_bindings={
      "button": [
        {
          "slots": {"first": "MD-1_M-2_MI-1", "count": 1, "stride": [0, 0, 0]},
          "refs": ["O-2_R-1"],
        },
        "MD-1_M-1_MI-1_O-2_R-1",
      ],
      "channel": "MD-1_M-1_MI-1_CH-1",
    },
  )
  module = repo.modules[MODULE_ID]
  module.semantics.blocks[0].channel = "$channel"
  module.profiles.profiles[0].scope.channel = "$channel"
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.datapoints[0].com_object for b in expanded.blocks] == [
    "MD-1_M-2_MI-1_O-2_R-1",
    "MD-1_M-1_MI-1_O-2_R-1",
  ]
  warnings = [f for f in validate_repo(repo, tmp_path, full=True) if f.rule == "R23"]
  assert len(warnings) == 1
  assert warnings[0].yaml_path == "includes[0].instance_bindings"
  assert "irregular_bindings" in warnings[0].message
  entry.application.includes[0].irregular_bindings = "The native slot order varies by instance."
  assert not any(f.rule == "R23" for f in validate_repo(repo, tmp_path, full=True))


def test_invalid_series_ref_fails_validation(tmp_path: Path, application_xml: Path) -> None:
  repo, _entry = _entries(
    tmp_path,
    application_xml,
    "$button",
    instance_bindings={"button": {"first": "O-11_R-1", "count": 2, "stride": [2, 0]}},
  )
  findings = validate_repo(repo, tmp_path, full=True)
  assert any(
    f.severity == "error" and f.rule == "R16" and "O-13_R-1" in f.message for f in findings
  )


def test_merge_ignores_guarded_point_visibility(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1")
  entry.fingerprints["10"].activation = FingerprintActivation(
    expressions=[True, False], refs={"O-11_R-1": 0, "O-12_R-1": 0, "O-10_R-1": 1}
  )
  entry.application.includes[0].instances = "1..1"
  command = f"{MODULE_ID}#1/button-1"
  guard = When(all=[Condition(param="P-1_R-1", at_least=1)])
  entry.semantics.blocks.append(
    Block(
      id="feedback",
      function="light.switch",
      side="actuator",
      channel="CH-BTN",
      datapoints=[
        Datapoint(com_object="O-12_R-1", point="status"),
        Datapoint(com_object="O-10_R-1", point="optional", when=guard),
      ],
    )
  )
  entry.application.block_merges.append(BlockMerge(command=command, feedback="feedback"))
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.id for b in expanded.blocks] == [command]
  assert expanded.blocks[0].datapoints[-1].when == guard


def test_side_override_follows_rendered_binding(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path,
    application_xml,
    "$contact-{n}",
    instance_bindings={"contact-1": "O-11_R-1", "contact-2": "O-12_R-1"},
    datapoint_sides={"contact-2": "control"},
  )
  expanded = expand_application(repo, entry, "10")
  assert not expanded.findings
  assert [b.datapoints[0].side for b in expanded.blocks] == [None, "control"]


def test_output_binding_is_application_local(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(
    tmp_path, application_xml, "name:BTN_{n}In1", instance_bindings={"load": ["motor-2", "motor-1"]}
  )
  block = repo.modules[MODULE_ID].semantics.blocks[0]
  block.channel = None
  block.output = "$load"
  assert [b.output for b in expand_application(repo, entry, "10").blocks] == ["motor-2", "motor-1"]
  block.output = "motor-{n}"
  assert [b.output for b in expand_application(repo, entry, "10").blocks] == ["motor-1", "motor-2"]


@pytest.mark.parametrize("scope", [{"central": True}, {"output": "load-{n}"}])
def test_include_scope(tmp_path: Path, application_xml: Path, scope: dict[str, object]) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1", **scope)
  block = repo.modules[MODULE_ID].semantics.blocks[0]
  if "central" in scope:
    first, second = expand_application(repo, entry, "10").blocks
    assert first.central and second.central
    assert first.channel == second.channel == "CH-BTN"
    block.output = "motor-{n}"
    assert expand_application(repo, entry, "10").findings
    return
  block.channel = None
  first, second = expand_application(repo, entry, "10").blocks
  assert (first.output, second.output) == ("load-1", "load-2")


def test_sparse_output_list(tmp_path: Path, application_xml: Path) -> None:
  repo, entry = _entries(tmp_path, application_xml, "name:BTN_{n}In1", output=[None, "load-1"])
  repo.modules[MODULE_ID].semantics.blocks[0].channel = None
  assert [b.output for b in expand_application(repo, entry, "10").blocks] == [None, "load-1"]
  with pytest.raises(ValidationError, match="requires 2 values"):
    _entries(tmp_path, application_xml, "name:BTN_{n}In1", output=[None])
