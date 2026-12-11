import re
from typing import Annotated, Literal, Self

from pydantic import (
  BaseModel,
  ConfigDict,
  Field,
  HttpUrl,
  StringConstraints,
  field_validator,
  model_validator,
)
from pydantic.json_schema import JsonSchemaValue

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


class ModuleInclude(_SourceModel):
  module: _ModuleId
  alias: _ModuleId | None = None
  instances: _InstanceRange
  addressing: Literal["name_template", "offset", "module_def"]
  module_def: str | None = None
  ko_offset: int | None = None
  param_offset: int | None = None
  stride: int | None = None
  parameter_bindings: dict[str, str] = Field(default_factory=dict[str, str])
  instance_bindings: dict[str, str | list[str]] = Field(default_factory=dict[str, str | list[str]])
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

  @field_validator("instances")
  @classmethod
  def check_instance_range(cls, instances: str) -> str:
    first, last = instances.split("..")
    if int(first) > int(last):
      raise ValueError("The instance range must be in ascending order")
    return instances

  @model_validator(mode="after")
  def check_bindings(self) -> Self:
    first, last = map(int, self.instances.split(".."))
    count = last - first + 1
    for key, values in self.instance_bindings.items():
      if isinstance(values, list) and len(values) != count:
        raise ValueError(f"Instance binding {key!r} requires {count} values")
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
  derived_activation: bool = False
  family: str | None = None
  coverage: dict[_Version, dict[str, FeatureStatus]] = Field(
    default_factory=dict[_Version, dict[str, FeatureStatus]]
  )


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
  com_object: str
  role: str
  name: _Name | None = None
  verification: Verification | None = None
  ref: str | None = None


class ParamMapping(_SourceModel):
  property: str
  param: str
  map: dict[int, int] | None = None


class Block(_SourceModel):
  id: str
  block: str
  function_types: list[str] = Field(default_factory=list[str])
  channel: str | None = None
  when: When | None = None
  datapoints: list[Datapoint]
  parameters: list[ParamMapping] = Field(default_factory=list[ParamMapping])
  verification: Verification | None = None
  source: HttpUrl | None = None


class SemanticsFile(_SourceModel):
  verification: Verification
  source: HttpUrl | None = None
  blocks: list[Block]


class ProfileSetting(_SourceModel):
  model_config = ConfigDict(json_schema_extra=_one_of({"property": "string"}, {"param": "string"}))

  property: str | None = None
  param: str | None = None
  value: int

  @model_validator(mode="after")
  def check_target(self) -> Self:
    if (self.property is None) == (self.param is None):
      raise ValueError("Specify exactly one of property and param")
    return self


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


class ProfilesFile(_SourceModel):
  source: HttpUrl | None = None
  profiles: list[Profile]


class _Extension(_SourceModel):
  id: str
  name: _Name
  description: _Text
  rationale: _Text
  standard_candidate: str | None = None
  translations: dict[LanguageCode, Translation] = Field(
    default_factory=dict[LanguageCode, Translation]
  )


class ExtensionRole(_Extension):
  dpt: list[str]


class ExtensionBlock(_Extension):
  roles: list[str]


class ExtensionProperty(_Extension):
  pass


class ExtensionsFile(_SourceModel):
  roles: list[ExtensionRole]
  blocks: list[ExtensionBlock]
  properties: list[ExtensionProperty]


type _DptSubtype = Annotated[str, StringConstraints(pattern=r"^DPST-[0-9]+-[0-9]+$")]


type _ScopePath = Annotated[
  str,
  StringConstraints(
    pattern=r"^(?:devices|examples|modules)/[^/#]+/[^/#]+/semantics\.yaml(?:#[^#]+)?$"
  ),
]
type _ScopedRefs = Annotated[list[_Text], Field(min_length=1)]


class DptEquivalence(_SourceModel):
  role: _Text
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
  block: str
  roles: list[str]


class LibraryProfileType(_SourceModel):
  id: str
  title: _Text
  description: _Text
  translations: dict[LanguageCode, Translation] = Field(
    default_factory=dict[LanguageCode, Translation]
  )
  requires: list[RequiredBlock]
  rationale: _Text | None = None
  standard_candidate: str | None = None


class LibraryProfilesFile(_SourceModel):
  profile_types: list[LibraryProfileType]


class ModuleFile(_SourceModel):
  id: _ModuleId
  name: _Name
  ko_template_vars: list[str] = Field(default_factory=lambda: ["n"])
