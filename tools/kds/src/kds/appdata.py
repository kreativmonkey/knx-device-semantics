import re
from dataclasses import dataclass, field
from typing import Literal

from kds.activation import Activation, Assignment

_APP_ID = re.compile(
  r"(M-[0-9A-F]{4})_A-([0-9A-F]{4})-([0-9A-F]{2})-([0-9A-F]{4})(?:-([A-Z0-9]+))?"
)


@dataclass(frozen=True)
class AppId:
  manufacturer: str
  number: str
  version: str
  hash: str
  suffix: str | None

  @property
  def full(self) -> str:
    base = f"{self.manufacturer}_A-{self.number}-{self.version}-{self.hash}"
    return f"{base}-{self.suffix}" if self.suffix is not None else base


def parse_app_id(full: str) -> AppId:
  match = _APP_ID.fullmatch(full)
  if match is None:
    raise ValueError(f"Invalid application ID: {full!r}")
  return AppId(match[1], match[2], match[3], match[4], match[5])


def relative_id(full_id: str, app: AppId) -> str:
  return full_id.removeprefix(f"{app.full}_")


def module_element_id(identifier: str) -> str:
  return re.sub(r"(^|_)([A-Z]+-)0+(?=[0-9A-F]+(?:_|$))", r"\1\2", identifier)


def qualified_module_ref(identifier: str, prefix: str, definition: str) -> str:
  head = definition.partition("_")[0] + "_"
  return f"{prefix}_{module_element_id(identifier.removeprefix(head))}"


@dataclass(frozen=True)
class ChannelInfo:
  id: str
  number: str | None
  name: str
  text: str | None


@dataclass(frozen=True)
class ModuleDefInfo:
  id: str
  name: str


@dataclass(frozen=True)
class ComObjectInfo:
  id: str
  object_id: str
  number: int | None
  name: str
  text: str | None
  function_text: str | None
  dpt: str | None
  size: str | None
  flags: str
  channel: str | None
  base_number: str | None = None
  placement_channels: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ParameterInfo:
  id: str
  parameter_id: str
  name: str
  text: str | None
  kind: Literal["enum", "number", "text", "other"]
  values: tuple[int, ...] | None
  minimum: int | float | None
  maximum: int | float | None


@dataclass(frozen=True)
class ModuleInstanceInfo:
  id: str
  definition: str
  arguments: dict[str, int | None]
  channel: str | None


@dataclass(frozen=True)
class ModuleTemplate:
  channels: tuple[ChannelInfo, ...]
  com_objects: tuple[ComObjectInfo, ...]
  parameters: tuple[ParameterInfo, ...]


@dataclass(frozen=True)
class ActivationPlacement:
  definition: str
  bindings: dict[str, str]


@dataclass(frozen=True)
class ApplicationData:
  app_id: AppId
  name: str
  default_language: str
  channels: tuple[ChannelInfo, ...]
  module_defs: tuple[ModuleDefInfo, ...]
  com_objects: tuple[ComObjectInfo, ...]
  parameters: tuple[ParameterInfo, ...]
  warnings: tuple[str, ...] = ()
  module_instances: tuple[ModuleInstanceInfo, ...] = ()
  module_templates: dict[str, ModuleTemplate] = field(default_factory=dict[str, ModuleTemplate])
  activation: dict[str, Activation] | None = None
  activation_sha256: str | None = None
  assignments: tuple[Assignment, ...] = ()
  activation_definitions: dict[str, dict[str, Activation]] = field(
    default_factory=dict[str, dict[str, Activation]]
  )
  activation_placements: dict[str, ActivationPlacement] = field(
    default_factory=dict[str, ActivationPlacement]
  )
