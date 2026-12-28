import re
from collections.abc import Iterator
from functools import cached_property
from typing import Annotated, Literal, Self

from pydantic import (
  BaseModel,
  ConfigDict,
  Field,
  HttpUrl,
  RootModel,
  StringConstraints,
  field_validator,
  model_validator,
)
from pydantic.json_schema import JsonSchemaValue

from kds.series import advance_identifier

type Verification = Literal["device", "documentation", "inferred"]
type LanguageCode = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}-[A-Z]{2}$")]
type BuildHash = Annotated[str, StringConstraints(pattern=r"^[0-9A-F]{4}$")]

type _Text = Annotated[str, StringConstraints(pattern=r"\S")]
type _Name = Annotated[str, StringConstraints(max_length=60, pattern=r"\S")]
type _Manufacturer = Annotated[str, StringConstraints(pattern=r"^M-[0-9A-F]{4}$")]
type _ApplicationNumber = Annotated[str, StringConstraints(pattern=r"^[0-9A-F]{4}$")]
type _Version = Annotated[str, StringConstraints(pattern=r"^[0-9A-F]{2}$")]
type _Variant = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")]
type _ModuleId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+/[a-z0-9-]+$")]
type _InstanceRange = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]*\.\.[1-9][0-9]*$")]
type _Instance = Annotated[int, Field(ge=1)]


def _one_of(*choices: dict[str, str]) -> JsonSchemaValue:
  fields = sorted({name for choice in choices for name in choice})
  return {
    "oneOf": [
      {
        "required": list(choice),
        "properties": {name: {"type": choice.get(name, "null")} for name in fields},
      }
      for choice in choices
    ]
  }


class _SourceModel(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)


class Translation(_SourceModel):
  title: str | None = None
  name: str | None = None
  description: str | None = None


class Condition(_SourceModel):
  model_config = ConfigDict(
    json_schema_extra=_one_of({"in": "array"}, {"not_in": "array"}, {"at_least": "integer"})
  )

  param: str
  in_: list[int] | None = Field(default=None, alias="in")
  not_in: list[int] | None = None
  at_least: int | None = None

  @model_validator(mode="after")
  def check_operator(self) -> Self:
    if sum(value is not None for value in (self.in_, self.not_in, self.at_least)) != 1:
      raise ValueError("Specify exactly one of in, not_in, and at_least")
    return self


class SelectorSeries(_SourceModel):
  first: str
  count: Annotated[int, Field(ge=1, le=100_000)]
  stride: list[int]
  repeat: Annotated[int, Field(ge=1, le=100_000)] = 1
  skip: list[int] = Field(default_factory=list[int])

  @model_validator(mode="after")
  def check_series(self) -> Self:
    advance_identifier(self.first, self.stride, self.count - 1, check_nonnegative=True)
    if len(set(self.skip)) != len(self.skip) or any(not 0 <= i < self.count for i in self.skip):
      raise ValueError("Skip offsets must be unique and fall within the selector series")
    if len(self.skip) == self.count:
      raise ValueError("Selector series must retain at least one value")
    return self

  def values(self) -> list[str]:
    skipped = set(self.skip)
    return [
      advance_identifier(self.first, self.stride, i)
      for i in range(self.count)
      if i not in skipped
      for _ in range(self.repeat)
    ]

  @property
  def length(self) -> int:
    return (self.count - len(self.skip)) * self.repeat


class ModuleSlots(_SourceModel):
  slots: SelectorSeries | list[str | SelectorSeries]
  refs: Annotated[list[str], Field(min_length=1)]

  def values(self) -> list[str]:
    parts = self.slots if isinstance(self.slots, list) else [self.slots]
    return [
      f"{slot}_{ref}"
      for part in parts
      for slot in ([part] if isinstance(part, str) else part.values())
      for ref in self.refs
    ]

  @property
  def length(self) -> int:
    parts = self.slots if isinstance(self.slots, list) else [self.slots]
    return len(self.refs) * sum(1 if isinstance(part, str) else part.length for part in parts)


type SelectorPart = str | SelectorSeries | ModuleSlots
type SelectorBinding = SelectorPart | list[SelectorPart]


class BlockMerge(_SourceModel):
  command: SelectorBinding
  feedback: SelectorBinding
  versions: list[_Version] | None = Field(default=None, min_length=1)

  @model_validator(mode="after")
  def check_lengths(self) -> Self:
    def length(binding: SelectorBinding) -> int:
      selectors = binding if isinstance(binding, list) else [binding]
      return sum(1 if isinstance(selector, str) else selector.length for selector in selectors)

    commands = length(self.command)
    if not commands or commands != length(self.feedback):
      raise ValueError("Block merge needs matching command and feedback selectors")
    return self

  def pairs(self) -> Iterator[tuple[str, str]]:
    def expand(binding: SelectorBinding) -> Iterator[str]:
      for selector in binding if isinstance(binding, list) else [binding]:
        if isinstance(selector, str):
          yield selector
        else:
          yield from selector.values()

    return zip(expand(self.command), expand(self.feedback), strict=True)


type Side = Literal["actuator", "control"]


def _central_scope(*fields: str) -> JsonSchemaValue:
  return {
    "if": {"required": ["central"], "properties": {"central": {"const": True}}},
    "then": {"properties": {field: {"type": "null"} for field in fields}},
  }


class ModuleInclude(_SourceModel):
  model_config = ConfigDict(json_schema_extra=_central_scope("output"))

  output: _Text | list[_Text | None] | None = None
  central: bool = False
  module: _ModuleId
  alias: _ModuleId | None = None
  instances: _InstanceRange
  addressing: Literal["name_template", "offset", "module_def"]
  module_def: str | None = None
  ko_offset: int | None = None
  param_offset: int | None = None
  stride: int | None = None
  parameter_bindings: dict[str, str] = Field(default_factory=dict[str, str])
  instance_bindings: dict[str, SelectorBinding] = Field(default_factory=dict[str, SelectorBinding])
  datapoint_sides: dict[str, Side] = Field(
    default_factory=dict[str, Side],
    description="Override the datapoint side for named communication object bindings.",
  )
  irregular_bindings: _Text | None = None
  local_parameter_bindings: dict[str, str] = Field(default_factory=dict[str, str])
  activation_conditions: list[Condition] = Field(
    default_factory=list[Condition],
    description="Application parameter conditions for every block and profile in this include.",
  )
  profile_prerequisites: list[Condition] = Field(default_factory=list[Condition])
  instance_count_param: str | None = None
  verification: Verification | None = None
  source: HttpUrl | None = None
  versions: list[_Version] | None = Field(default=None, min_length=1)
  blocks: list[str] | None = Field(default=None, min_length=1)

  @property
  def scope_id(self) -> str:
    return self.alias or self.module

  @cached_property
  def binding_values(self) -> dict[str, str | list[str]]:
    result: dict[str, str | list[str]] = {}
    for key, binding in self.instance_bindings.items():
      if isinstance(binding, str):
        result[key] = binding
      else:
        parts = binding if isinstance(binding, list) else [binding]
        result[key] = [
          value for part in parts for value in ([part] if isinstance(part, str) else part.values())
        ]
    return result

  @field_validator("instances")
  @classmethod
  def check_instance_range(cls, instances: str) -> str:
    first, last = instances.split("..")
    if int(first) > int(last):
      raise ValueError("The instance range must be in ascending order")
    return instances

  @model_validator(mode="after")
  def check_bindings(self) -> Self:
    if self.central and self.output is not None:
      raise ValueError("A central include cannot have an output")
    first, last = map(int, self.instances.split(".."))
    count = last - first + 1
    if isinstance(self.output, list) and len(self.output) != count:
      raise ValueError(f"Output list requires {count} values")
    for key, binding in self.instance_bindings.items():
      if not isinstance(binding, str):
        parts = binding if isinstance(binding, list) else [binding]
        if sum(1 if isinstance(part, str) else part.length for part in parts) != count:
          raise ValueError(f"Instance binding {key!r} requires {count} values")
    if unknown := self.datapoint_sides.keys() - self.instance_bindings.keys():
      raise ValueError(f"Unknown datapoint side bindings: {sorted(unknown)}")
    if set(self.local_parameter_bindings) & (
      self.instance_bindings.keys() | self.parameter_bindings.keys()
    ):
      raise ValueError("Local parameter binding names must be unique within an include")
    if self.local_parameter_bindings and self.addressing != "module_def":
      raise ValueError("Local parameter bindings require module_def addressing")
    if self.verification == "documentation" and self.source is None:
      raise ValueError("Documentation requires a source URL")
    return self


type _Sha256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class BuildCompatibility(_SourceModel):
  fingerprint_sha256: _Sha256
  activation_sha256: _Sha256


class OpenFeature(_SourceModel):
  open: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


type FeatureStatus = Literal["covered", "not_present"] | OpenFeature


class AbsenceEvidence(_SourceModel):
  ref: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
  reason: _Text


class AbsenceReview(_SourceModel):
  refs: Annotated[list[SelectorPart], Field(min_length=1)]
  reason: _Text

  def references(self) -> Iterator[str]:
    for selector in self.refs:
      if isinstance(selector, str):
        yield selector
      else:
        yield from selector.values()


type AbsenceReviews = AbsenceEvidence | Annotated[list[AbsenceReview], Field(min_length=1)]


class Family(_SourceModel):
  name: _Name
  features: dict[str, _Name] = Field(min_length=1)


class FamiliesFile(_SourceModel):
  families: dict[str, Family] = Field(default_factory=dict[str, Family])


class ApplicationFile(_SourceModel):
  manufacturer: _Manufacturer
  application_number: _ApplicationNumber
  name: _Name
  variant: _Variant
  versions: list[_Version] = Field(min_length=1)
  compatible_build_hashes: dict[_Version, dict[BuildHash, BuildCompatibility]] = Field(
    default_factory=dict[_Version, dict[BuildHash, BuildCompatibility]]
  )
  includes: list[ModuleInclude] = Field(default_factory=list[ModuleInclude])
  block_merges: list[BlockMerge] = Field(default_factory=list[BlockMerge])
  derived_activation: bool = False
  family: str | None = None
  coverage: dict[_Version, dict[str, FeatureStatus]] = Field(
    default_factory=dict[_Version, dict[str, FeatureStatus]]
  )
  absence_evidence: dict[_Version, dict[str, AbsenceReviews]] = Field(
    default_factory=dict[_Version, dict[str, AbsenceReviews]]
  )

  @model_validator(mode="after")
  def check_merge_versions(self) -> Self:
    for merge in self.block_merges:
      if merge.versions is not None and not set(merge.versions).issubset(self.versions):
        raise ValueError("Block merge versions must be covered by the application")
    return self

  @model_validator(mode="after")
  def check_absence_evidence(self) -> Self:
    for version, features in self.absence_evidence.items():
      for feature in features:
        if self.coverage.get(version, {}).get(feature) != "not_present":
          raise ValueError(f"Absence evidence requires a not_present claim for {version}/{feature}")
    return self


class When(_SourceModel):
  model_config = ConfigDict(json_schema_extra=_one_of({"all": "array"}, {"any": "array"}))

  all: Annotated[list[Condition], Field(min_length=1)] | None = None
  any: Annotated[list[Condition], Field(min_length=1)] | None = None

  @model_validator(mode="after")
  def check_operator(self) -> Self:
    if (self.all is None) == (self.any is None):
      raise ValueError("Specify exactly one of all and any")
    return self


class Datapoint(_SourceModel):
  side: Side | None = None
  com_object: str
  point: str
  when: When | None = None
  name: _Name | None = None
  verification: Verification | None = None
  ref: str | None = None


class BlockFields(_SourceModel):
  model_config = ConfigDict(json_schema_extra=_central_scope("channel", "output"))

  id: str
  function: str
  alternative_functions: list[str] = Field(
    default_factory=list[str], exclude_if=lambda v: not v, json_schema_extra={"uniqueItems": True}
  )
  output: _Text | None = Field(default=None, exclude_if=lambda v: v is None)
  central: bool = Field(default=False, exclude_if=lambda v: not v)
  side: Side
  channel: str | None = None
  when: When | None = None
  verification: Verification | None = None
  source: HttpUrl | None = None

  @model_validator(mode="after")
  def check_central(self) -> Self:
    if self.central and (self.channel is not None or self.output is not None):
      raise ValueError("A central block cannot have a channel or output")
    return self


class Block(BlockFields):
  datapoints: list[Datapoint]


class SemanticsFile(_SourceModel):
  verification: Verification
  source: HttpUrl | None = None
  blocks: list[Block]


class ProfileSetting(_SourceModel):
  param: str
  value: int


class Scope(_SourceModel):
  model_config = ConfigDict(
    json_schema_extra=_one_of(
      {"channel": "string"}, {"module": "string", "instance": "integer"}, {"application": "boolean"}
    )
  )

  channel: str | None = None
  module: _ModuleId | None = None
  instance: _Instance | None = None
  application: Literal[True] | None = None

  @model_validator(mode="after")
  def check_scope(self) -> Self:
    if (self.module is None) != (self.instance is None):
      raise ValueError("Module scope requires both a module and an instance")
    if sum(value is not None for value in (self.channel, self.module, self.application)) != 1:
      raise ValueError("Specify one scope: a channel, a module instance, or the whole application")
    return self


class Profile(_SourceModel):
  id: str
  implements: str
  title: _Text
  translations: dict[LanguageCode, Translation] = Field(
    default_factory=dict[LanguageCode, Translation]
  )
  scope: Scope
  prerequisites: list[Condition] = Field(default_factory=list[Condition])
  set: list[ProfileSetting]
  provides: list[str]
  verification: Verification
  source: HttpUrl | None = None
  versions: list[_Version] | None = Field(default=None, min_length=1, exclude=True)


class PresetDefinition(_SourceModel):
  implements: str
  title: _Text
  verification: Verification
  module: _ModuleId | None = None
  block: str | None = None
  source: HttpUrl | None = None

  @model_validator(mode="after")
  def check_module(self) -> Self:
    if (self.module is None) != (self.block is None):
      raise ValueError("A module preset requires its local block ID")
    return self


class PresetInstance(_SourceModel):
  id: str
  preset: str
  scope: Scope | str | _Instance
  set: dict[str, int]
  provides: list[str] | None = None
  prerequisites: list[Condition] = Field(default_factory=list[Condition])
  versions: list[_Version] | None = Field(default=None, min_length=1)

  def expand(self, definition: PresetDefinition) -> Profile:
    scope = self.scope
    provides = self.provides
    if isinstance(scope, int):
      if definition.module is None or definition.block is None:
        raise ValueError(f"Preset {self.preset!r} has no module scope")
      if provides is None:
        provides = [f"{definition.module}#{scope}/{definition.block}"]
      scope = Scope(module=definition.module, instance=scope)
    elif isinstance(scope, str):
      scope = Scope(channel=scope)
    if provides is None:
      raise ValueError(f"Preset {self.preset!r} requires provides")
    return Profile(
      id=self.id,
      implements=definition.implements,
      title=definition.title,
      scope=scope,
      set=[ProfileSetting(param=ref, value=value) for ref, value in self.set.items()],
      provides=provides,
      verification=definition.verification,
      source=definition.source,
      prerequisites=self.prerequisites,
      versions=self.versions,
    )


class ProfileAdjustment(_SourceModel):
  profiles: Annotated[list[str], Field(min_length=1)]
  versions: list[_Version] | None = Field(default=None, min_length=1)
  prerequisites: list[Condition] = Field(default_factory=list[Condition])
  set: dict[str, int] = Field(default_factory=dict[str, int])
  omit: _Text | None = None

  @model_validator(mode="after")
  def check_action(self) -> Self:
    if bool(self.prerequisites or self.set) == (self.omit is not None):
      raise ValueError("An adjustment needs settings, prerequisites, or an omission reason")
    return self


class ProfilesFile(_SourceModel):
  source: HttpUrl | None = None
  presets: dict[str, PresetDefinition] = Field(default_factory=dict[str, PresetDefinition])
  adjustments: list[ProfileAdjustment] = Field(default_factory=list[ProfileAdjustment])
  entries: list[Profile | PresetInstance] = Field(alias="profiles")

  @cached_property
  def profiles(self) -> list[Profile]:
    result: list[Profile] = []
    for entry in self.entries:
      if isinstance(entry, Profile):
        result.append(entry)
      elif entry.preset in self.presets:
        result.append(entry.expand(self.presets[entry.preset]))
      else:
        raise ValueError(f"Unknown preset {entry.preset!r} in profile {entry.id!r}")
    return result

  @model_validator(mode="after")
  def check_presets(self) -> Self:
    if self.presets or any(isinstance(entry, PresetInstance) for entry in self.entries):
      _ = self.profiles
    return self


type _DptSubtype = Annotated[str, StringConstraints(pattern=r"^DPST-[0-9]+-[0-9]+$")]


type _ScopePath = Annotated[
  str,
  StringConstraints(
    pattern=r"^(?:devices|examples|modules)/[^/#]+/[^/#]+/semantics\.yaml(?:#[^#]+)?$"
  ),
]
type _ScopedRefs = Annotated[list[_Text], Field(min_length=1)]


class DptEquivalence(_SourceModel):
  function: _Text
  point: _Text
  dpts: list[_DptSubtype] = Field(min_length=1)
  contexts: dict[_ScopePath, _ScopedRefs] = Field(min_length=1)
  rationale: _Text
  source: HttpUrl

  @field_validator("contexts")
  @classmethod
  def check_ref_patterns(cls, contexts: dict[str, list[str]]) -> dict[str, list[str]]:
    for refs in contexts.values():
      for ref in refs:
        if ref.startswith("pattern:"):
          try:
            re.compile(ref.removeprefix("pattern:"))
          except re.error as error:
            raise ValueError(f"Invalid DPT equivalence ref pattern {ref!r}: {error}") from error
    return contexts


class DptEquivalencesFile(_SourceModel):
  equivalences: list[DptEquivalence] = Field(default_factory=list[DptEquivalence])


class RequiredBlock(_SourceModel):
  function: str
  side: Side
  points: list[str] = Field(min_length=1)


class LibraryProfileType(_SourceModel):
  id: str
  title: _Text
  description: _Text
  translations: dict[LanguageCode, Translation] = Field(
    default_factory=dict[LanguageCode, Translation]
  )
  requires: list[RequiredBlock]
  rationale: _Text | None = None


class LibraryProfilesFile(_SourceModel):
  profile_types: list[LibraryProfileType]


class ModuleFile(_SourceModel):
  id: _ModuleId
  name: _Name
  ko_template_vars: list[str] = Field(default_factory=lambda: ["n"])


type _Segment = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
type _Dpts = Annotated[
  list[Annotated[str, StringConstraints(pattern=r"^(DPT-[0-9]+|DPST-[0-9]+-[0-9]+)$")]],
  Field(min_length=1),
]
type _Senders = Literal["many", "one"]


class Point(_SourceModel):
  id: _Segment
  name: _Name
  description: _Text | None = None
  translations: dict[LanguageCode, Translation] = Field(default_factory=dict)
  dpt: _Dpts
  flow: Literal["control-to-actuator", "actuator-to-control", "both"]
  senders: _Senders = "many"
  standard: str | None = None


class PointRestriction(_SourceModel):
  id: _Segment
  dpt: _Dpts | None = None
  senders: _Senders | None = None


class FunctionStandard(_SourceModel):
  function_type: str | None = None
  actuator: str | None = None
  control: str | None = None


class FunctionFields(_SourceModel):
  id: str
  name: _Name
  description: _Text
  translations: dict[LanguageCode, Translation] = Field(default_factory=dict)
  standard: FunctionStandard = Field(default_factory=FunctionStandard)
  extends: list[str] = Field(default_factory=list[str])

  @field_validator("extends", mode="before", json_schema_input_type=str | list[str])
  @classmethod
  def parents(cls, value: object) -> object:
    return [value] if isinstance(value, str) else value

  distinct_from: dict[str, _Text] = Field(default_factory=dict)


class Function(FunctionFields):
  points: list[Point | PointRestriction]


class FunctionsFile(RootModel[list[Function]]):
  pass


class DomainsFile(RootModel[list[_Segment]]):
  pass
