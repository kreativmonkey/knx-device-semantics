from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from collections.abc import Generator, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import cache, partial
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import IO, Literal, cast
from zipfile import ZipFile

from lxml import etree

from kds.activation import (
  Activation,
  Assignment,
  activation_parameters,
  bind_activation,
  combine,
  negate,
)
from kds.appdata import (
  ActivationPlacement,
  AppId,
  ApplicationData,
  ChannelInfo,
  ComObjectInfo,
  ModuleDefInfo,
  ModuleInstanceInfo,
  ModuleTemplate,
  ParameterInfo,
  module_element_id,
  parse_app_id,
  qualified_module_ref,
  relative_id,
)

_ARCHIVES = {".knxprod", ".knxproj"}
_LABELS = {"Name", "Text", "FunctionText"}
_FLAGS = {
  "C": "CommunicationFlag",
  "R": "ReadFlag",
  "W": "WriteFlag",
  "T": "TransmitFlag",
  "U": "UpdateFlag",
  "I": "ReadOnInitFlag",
}
_RECORDS = {"Channel", "ModuleDef", "ComObject", "ComObjectRef", "Parameter", "ParameterRef"}

type Element = etree._Element  # pyright: ignore[reportPrivateUsage]
type Attributes = dict[str, str]
type Labels = dict[tuple[str, str], str]


def _tag(element: Element) -> str:
  return element.tag.rpartition("}")[2]


def _elements(stream: IO[bytes]) -> Iterator[tuple[str, str, Element]]:
  retained: Element | None = None
  for event, element in etree.iterparse(
    stream,
    events=("start", "end"),
    resolve_entities=False,
    no_network=True,
    remove_comments=True,
    remove_pis=True,
  ):
    tag = _tag(element)
    if event == "start" and tag in {"ParameterType", "Module"}:
      retained = element
    yield event, tag, element
    if event == "end" and (retained is None or retained is element):
      retained = None
      element.clear()
      parent = element.getparent()
      if parent is not None:
        while element.getprevious() is not None:
          del parent[0]


def _members(archive: ZipFile) -> dict[str, str]:
  members: dict[str, str] = {}
  for name in archive.namelist():
    member = PurePosixPath(name)
    if member.suffix.lower() != ".xml":
      continue
    try:
      app_id = parse_app_id(member.stem)
    except ValueError:
      continue
    if app_id.full in members:
      raise ValueError(f"Duplicate application {app_id.full} in {archive.filename}")
    members[app_id.full] = name
  return members


def list_applications(path: Path) -> list[str]:
  if path.suffix.lower() in _ARCHIVES:
    with ZipFile(path) as archive:
      return sorted(_members(archive))
  if path.suffix.lower() != ".xml":
    raise ValueError(f"Unsupported product data source: {path}")
  with path.open("rb") as stream:
    return sorted(
      app_id
      for event, tag, element in _elements(stream)
      if event == "start" and tag == "ApplicationProgram" and (app_id := element.get("Id"))
    )


@contextmanager
def _application_stream(path: Path, app_id: str | None) -> Generator[IO[bytes]]:
  if path.suffix.lower() == ".xml":
    with path.open("rb") as stream:
      yield stream
    return
  if path.suffix.lower() not in _ARCHIVES:
    raise ValueError(f"Unsupported product data source: {path}")
  with ZipFile(path) as archive:
    members = _members(archive)
    if app_id is None and len(members) == 1:
      app_id = next(iter(members))
    if app_id is None and members:
      raise ValueError(f"Multiple applications in {path}; specify an application ID")
    if app_id not in members:
      raise ValueError(f"Application {app_id or 'program'} not found in {path}")
    with archive.open(members[app_id]) as stream:
      yield stream


@dataclass(frozen=True)
class _ParameterType:
  kind: Literal["enum", "number", "text", "other"] = "other"
  values: tuple[int, ...] | None = None
  minimum: int | float | None = None
  maximum: int | float | None = None


def _number(value: str) -> int:
  return int(value, 16 if value.lower().lstrip("+-").startswith("0x") else 10)


def _integer_bound(value: str | None) -> int | float | None:
  if value is None:
    return None
  try:
    exact = _number(value)
  except ValueError:
    return float(value)
  # Retain exact wide integer limits while preserving existing compact rows.
  return float(exact) if abs(exact) <= 1 << 53 else exact


def _parameter_type(element: Element) -> _ParameterType:
  for child in element:
    match _tag(child):
      case "TypeRestriction":
        values = (
          _number(value)
          for item in child
          if _tag(item) == "Enumeration" and (value := item.get("Value")) is not None
        )
        return _ParameterType("enum", tuple(sorted(set(values))))
      case "TypeNumber":
        minimum = _integer_bound(child.get("minInclusive"))
        maximum = _integer_bound(child.get("maxInclusive"))
        encoding = child.get("Type")
        if (width := child.get("SizeInBit")) and encoding in {"signedInt", "unsignedInt"}:
          bits = _number(width)
          if bits > 0:
            low, high = (
              (-(1 << (bits - 1)), (1 << (bits - 1)) - 1)
              if encoding == "signedInt"
              else (0, (1 << bits) - 1)
            )
            minimum = low if minimum is None or minimum < low else minimum
            maximum = high if maximum is None or maximum > high else maximum
        return _ParameterType("number", minimum=minimum, maximum=maximum)
      case "TypeFloat":
        minimum, maximum = child.get("minInclusive"), child.get("maxInclusive")
        return _ParameterType(
          "number",
          minimum=float(minimum) if minimum is not None else None,
          maximum=float(maximum) if maximum is not None else None,
        )
      case "TypeText":
        return _ParameterType("text")
      case _:
        pass
  return _ParameterType()


def _ancestor(element: Element, tag: str) -> Element | None:
  return next((parent for parent in element.iterancestors() if _tag(parent) == tag), None)


@dataclass(frozen=True)
class _ModuleInstance:
  id: str
  definition: str | None
  channel: str | None
  arguments: dict[str, int | None]
  skipped: str | None
  repeat: Attributes | None = None
  owner: str | None = None
  bases: dict[str, str] = field(default_factory=dict[str, str])


def _module_instance(element: Element, instance_id: str) -> _ModuleInstance:
  definition = element.get("RefId")
  channel = _ancestor(element, "Channel")
  parent = channel.get("Id") if channel is not None else None
  owner = _ancestor(element, "ModuleDef")
  owner_id = owner.get("Id") if owner is not None else None
  if definition is None:
    return _ModuleInstance(
      instance_id, None, parent, {}, "missing ModuleDef reference", owner=owner_id
    )
  repeat = _ancestor(element, "Repeat")
  if repeat is not None and _ancestor(repeat, "Repeat") is not None:
    return _ModuleInstance(instance_id, definition, parent, {}, "nested Repeat", owner=owner_id)
  arguments: dict[str, int | None] = {}
  bases: dict[str, str] = {}
  for argument in element.findall("{*}NumericArg"):
    ref_id, value = argument.get("RefId"), argument.get("Value")
    if ref_id is None:
      continue
    if argument.get("AllocatorRefId") is not None:
      arguments[ref_id] = None  # The allocated number depends on active sibling modules.
    elif value is not None or argument.get("BaseValue") is not None:
      try:
        arguments[ref_id] = _number(value) if value is not None else 0
      except ValueError:
        return _ModuleInstance(
          instance_id, definition, parent, {}, "nonliteral numeric argument", owner=owner_id
        )
      if (base := argument.get("BaseValue")) is not None:
        bases[ref_id] = base
  bounds = cast(Attributes, dict(repeat.attrib)) if repeat is not None else None
  return _ModuleInstance(instance_id, definition, parent, arguments, None, bounds, owner_id, bases)


@dataclass
class _Records:
  application: Attributes = field(default_factory=dict[str, str])
  by_tag: dict[str, dict[str, Attributes]] = field(
    default_factory=lambda: {tag: {} for tag in _RECORDS}
  )
  parameter_types: dict[str, _ParameterType] = field(default_factory=dict[str, _ParameterType])
  memberships: dict[str, set[str | None]] = field(default_factory=dict[str, set[str | None]])
  instances: list[_ModuleInstance] = field(default_factory=list[_ModuleInstance])


def _collect(stream: IO[bytes], requested: str | None) -> _Records:
  records = _Records()
  active = False
  for event, tag, element in _elements(stream):
    if tag == "ApplicationProgram":
      if event == "start":
        full_id = element.get("Id")
        active = full_id is not None and (requested is None or full_id == requested)
        if active:
          if records.application:
            raise ValueError("Multiple applications in source; specify an application ID")
          records.application = cast(Attributes, dict(element.attrib))
      else:
        active = False
    if not active or event != "end":
      continue
    if tag == "ComObjectRefRef":
      channel = _ancestor(element, "Channel")
      ref_id = element.get("RefId")
      if ref_id is not None:
        channel_id = channel.get("Id") if channel is not None else None
        records.memberships.setdefault(ref_id, set()).add(channel_id)
    elif (record_id := element.get("Id")) is not None:
      if tag in _RECORDS:
        records.by_tag[tag][record_id] = cast(Attributes, dict(element.attrib))
      elif tag == "ParameterType":
        records.parameter_types[record_id] = _parameter_type(element)
      elif tag == "Module":
        records.instances.append(_module_instance(element, record_id))
  return records


def _translations(stream: IO[bytes], records: _Records, language: str, default: str) -> Labels:
  ids = {records.application["Id"]}
  for by_id in records.by_tag.values():
    ids.update(by_id)
  labels: dict[str, Labels] = {default: {}, language: {}}
  for event, tag, element in _elements(stream):
    if event != "end" or tag != "Translation":
      continue
    attribute, text = element.get("AttributeName"), element.get("Text")
    if attribute not in _LABELS or text is None:
      continue
    parent = element.getparent()
    if parent is None or (ref := parent.get("RefId")) not in ids:
      continue
    locale = _ancestor(element, "Language")
    if locale is not None and (identifier := locale.get("Identifier")) in labels:
      labels[identifier][ref, attribute] = text
  return labels[default] | labels[language]


def _label(labels: Labels, attrs: Attributes, key: str) -> str | None:
  return labels.get((attrs["Id"], key), attrs.get(key))


def _ref_label(
  labels: Labels, definition: Attributes, reference: Attributes, key: str
) -> str | None:
  value = _label(labels, reference, key)
  return value if value is not None else _label(labels, definition, key)


def _objects(records: _Records, app: AppId, labels: Labels) -> Iterator[ComObjectInfo]:
  definitions = records.by_tag["ComObject"]
  for ref_id, reference in records.by_tag["ComObjectRef"].items():
    object_id = reference["RefId"]
    definition = definitions.get(object_id, {"Id": object_id})
    attrs = definition | reference
    if "Number" not in attrs:
      raise ValueError(f"Communication object reference {ref_id} has no object number")
    placement = records.memberships.get(ref_id)
    channels = (
      tuple(sorted(relative_id(item, app) for item in placement if item is not None))
      if placement is not None
      else ()
    )
    yield ComObjectInfo(
      id=relative_id(ref_id, app),
      object_id=relative_id(object_id, app),
      number=_number(attrs["Number"]),
      name=_ref_label(labels, definition, reference, "Name") or "",
      text=_ref_label(labels, definition, reference, "Text"),
      function_text=_ref_label(labels, definition, reference, "FunctionText"),
      dpt=attrs.get("DatapointType") or None,
      size=attrs.get("ObjectSize"),
      flags="".join(letter for letter, attr in _FLAGS.items() if attrs.get(attr) == "Enabled"),
      channel=channels[0] if channels else None,
      placement_channels=(channels if None not in placement else ())
      if placement is not None
      else None,
      base_number=attrs.get("BaseNumber"),
    )


def _parameters(records: _Records, app: AppId, labels: Labels) -> Iterator[ParameterInfo]:
  definitions = records.by_tag["Parameter"]
  for ref_id, reference in records.by_tag["ParameterRef"].items():
    parameter_id = reference["RefId"]
    definition = definitions.get(parameter_id, {"Id": parameter_id})
    type_id = (definition | reference).get("ParameterType", "")
    param_type = records.parameter_types.get(type_id, _ParameterType())
    yield ParameterInfo(
      id=relative_id(ref_id, app),
      parameter_id=relative_id(parameter_id, app),
      name=_ref_label(labels, definition, reference, "Name") or "",
      text=_ref_label(labels, definition, reference, "Text"),
      kind=param_type.kind,
      values=param_type.values,
      minimum=param_type.minimum,
      maximum=param_type.maximum,
    )


def _repeat_limit(repeat: Attributes | None, parameters: dict[str, ParameterInfo]) -> int | None:
  if repeat is None:
    return 1
  if ref := repeat.get("ParameterRefId"):
    param = parameters.get(ref)
    if param is None:
      return None
    maximum = max(param.values) if param.values else param.maximum
  elif count := repeat.get("Count"):
    try:
      maximum = _number(count)
    except ValueError:
      return None
  else:
    return None
  if maximum is None or not 0 <= maximum <= 10_000 or int(maximum) != maximum:
    return None
  return int(maximum)


def _with_module_instances(
  app: ApplicationData, records: _Records, layouts: dict[str, list[_DynamicNode]]
) -> ApplicationData:
  active_paths: dict[str, list[Activation]] = defaultdict(list)

  def activation() -> dict[str, Activation]:
    return {
      ref: paths[0] if len(paths) == 1 else _ordered_group("any", paths)
      for ref, paths in active_paths.items()
    }

  raw_layouts = {owner: _layout_guards(tree) for owner, tree in layouts.items()}
  layout_guards = {owner: _resolve_layout(owner, raw_layouts) for owner in raw_layouts}
  root_refs, _, root_assignments = layout_guards.get("", ({}, {}, ()))
  assignments = list(root_assignments)
  for identifier, condition in root_refs.items():
    active_paths[identifier].append(condition)
  if not records.instances:
    return replace(app, activation=activation(), assignments=tuple(assignments))
  app_id = app.app_id
  instantiated = {
    relative_id(item.definition, app_id)
    for item in records.instances
    if item.definition is not None
  }
  module_names = {item.id: item.name for item in app.module_defs}

  def owner_of(identifier: str) -> str:
    while "_" in identifier:
      identifier = identifier.rsplit("_", 1)[0]
      if identifier in module_names:
        return identifier
    return ""

  channel_groups: dict[str, list[ChannelInfo]] = defaultdict(list)
  object_groups: dict[str, list[ComObjectInfo]] = defaultdict(list)
  parameter_groups: dict[str, list[ParameterInfo]] = defaultdict(list)
  for channel in app.channels:
    channel_groups[owner_of(channel.id)].append(channel)
  for obj in app.com_objects:
    object_groups[owner_of(obj.id)].append(obj)
  for param in app.parameters:
    parameter_groups[owner_of(param.id)].append(param)
  channels = [
    item for owner, items in channel_groups.items() if owner not in instantiated for item in items
  ]
  objects = [
    item for owner, items in object_groups.items() if owner not in instantiated for item in items
  ]
  parameters = [
    item for owner, items in parameter_groups.items() if owner not in instantiated for item in items
  ]
  modules = [item for item in app.module_defs if item.id not in instantiated]
  parameter_refs = {f"{app_id.full}_{item.id}": item for item in app.parameters}
  warnings: list[str] = []
  instances: list[ModuleInstanceInfo] = []
  templates: dict[str, ModuleTemplate] = {}
  activation_definitions: dict[str, dict[str, Activation]] = {}
  activation_placements: dict[str, ActivationPlacement] = {}
  external_refs: dict[str, dict[str, Activation]] = {}
  for module in instantiated:
    local_refs, _, _ = layout_guards.get(module, ({}, {}, ()))
    activation_definitions[module] = {
      qualified_module_ref(ref, "", module)[1:]: condition
      for ref, condition in local_refs.items()
      if owner_of(ref) == module
    }
    external_refs[module] = {
      ref: condition for ref, condition in local_refs.items() if owner_of(ref) != module
    }
  placements: dict[str | None, list[_ModuleInstance]] = defaultdict(list)
  for instance in records.instances:
    placements[instance.owner].append(instance)

  def project(
    instance: _ModuleInstance,
    enclosing: str | None = None,
    enclosing_prefixes: dict[str, str] | None = None,
    enclosing_channel: str | None = None,
    enclosing_arguments: dict[str, int | None] | None = None,
    repeat_path: tuple[int, ...] = (),
    inherited_guard: Activation = True,
  ) -> None:
    instance_id = module_element_id(relative_id(instance.id, app_id))
    if instance.skipped is not None or instance.definition is None:
      warnings.append(f"Module {instance_id} omitted: {instance.skipped}")
      return
    module = relative_id(instance.definition, app_id)
    if module not in module_names:
      warnings.append(f"Module {instance_id} omitted: missing ModuleDef {module}")
      return
    ancestors = enclosing_prefixes or {}
    owner = relative_id(instance.owner, app_id) if instance.owner is not None else ""
    _, parent_placements, _ = layout_guards.get(owner, ({}, {}, ()))
    placement = parent_placements.get(relative_id(instance.id, app_id), False)

    def qualify(ref: str, prefixes: dict[str, str]) -> str:
      ref_owner = owner_of(ref)
      if ref_owner in prefixes:
        return qualified_module_ref(ref, prefixes[ref_owner], ref_owner)
      return ref

    if ancestors:
      placement = bind_activation(placement, lambda ref: qualify(ref, ancestors))
    limit = _repeat_limit(instance.repeat, parameter_refs)
    if limit is None:
      warnings.append(f"Module {instance_id} omitted: Repeat has no supported count bound")
      return
    if limit == 0:
      return
    arguments = instance.arguments.copy()
    for key, base in instance.bases.items():
      if enclosing_arguments is None or base not in enclosing_arguments:
        warnings.append(f"Module {instance_id} omitted: unresolved BaseValue for {key}")
        return
      offset, value = enclosing_arguments[base], arguments[key]
      arguments[key] = offset + value if offset is not None and value is not None else None

    # ETS submodule element IDs retain their SM segments after the instance prefix.
    parent = relative_id(instance.channel, app_id) if instance.channel is not None else None
    if parent is not None and (owner := owner_of(parent)) in ancestors:
      parent = qualified_module_ref(parent, ancestors[owner], owner)
    parent = parent or enclosing_channel
    instance_objects: list[tuple[ComObjectInfo, int | None]] = []
    for obj in object_groups[module]:
      argument = obj.base_number
      if argument is not None and argument not in arguments:
        warnings.append(f"Module {instance_id} omitted: unresolved BaseNumber for {obj.id}")
        return
      offset = arguments[argument] if argument is not None else 0
      number = obj.number + offset if obj.number is not None and offset is not None else None
      instance_objects.append((obj, number))
    template = templates.setdefault(
      module,
      ModuleTemplate(
        tuple(channel_groups[module]), tuple(object_groups[module]), tuple(parameter_groups[module])
      ),
    )
    local_arguments = {
      module_element_id(relative_id(key, app_id).removeprefix(module + "_")): value
      for key, value in arguments.items()
    }
    for ordinal in range(1, limit + 1):
      path = (*repeat_path, *((ordinal,) if instance.repeat is not None else ()))
      if enclosing is None:
        prefix = f"{instance_id}_MI-{ordinal}"
      else:
        suffix = instance_id.rsplit("_SM-", 1)[-1]
        counters = "-".join(map(str, path or (1,)))
        prefix = f"{enclosing}_SM-{suffix}_MI-{counters}"
      instances.append(ModuleInstanceInfo(prefix, module, local_arguments, parent))
      modules.append(ModuleDefInfo(prefix, module_names[module]))
      channels.extend(
        replace(channel, id=qualified_module_ref(channel.id, prefix, module))
        for channel in template.channels
      )
      prefixes = ancestors | {module: prefix}
      repeat_guard: Activation = True
      if instance.repeat is not None and (count_ref := instance.repeat.get("ParameterRefId")):
        repeat_guard = ("at_least", qualify(relative_id(count_ref, app_id), ancestors), ordinal)
      guard = combine("all", (inherited_guard, placement, repeat_guard))
      active_paths[prefix].append(guard)
      activation_placements[prefix] = ActivationPlacement(module, ancestors)
      bound: dict[int, tuple[Activation, Activation]] = {}
      qualify_local = cache(partial(qualify, prefixes=prefixes))
      for assignment in layout_guards.get(module, ({}, {}, ()))[2]:
        assignments.append(
          Assignment(
            target=qualify(assignment.target, prefixes),
            guard=combine(
              "all", (guard, bind_activation(assignment.guard, qualify_local, memo=bound))
            ),
            value=assignment.value,
            source=qualify(assignment.source, prefixes) if assignment.source else None,
          )
        )
      for identifier, condition in external_refs[module].items():
        local_guard = bind_activation(condition, qualify_local, memo=bound)
        active_paths[qualify(identifier, prefixes)].append(combine("all", (guard, local_guard)))
      for obj, number in instance_objects:
        channel = obj.channel
        if channel is not None and (owner := owner_of(channel)) in prefixes:
          channel = qualified_module_ref(channel, prefixes[owner], owner)
        objects.append(
          replace(
            obj,
            id=qualified_module_ref(obj.id, prefix, module),
            object_id=qualified_module_ref(obj.object_id, prefix, module),
            number=number,
            channel=channel or parent,
            placement_channels=(
              tuple(qualify(item, prefixes) for item in obj.placement_channels)
              if obj.placement_channels
              else (parent,)
              if parent is not None
              else obj.placement_channels
            ),
          )
        )
      parameters.extend(
        replace(
          param,
          id=qualified_module_ref(param.id, prefix, module),
          parameter_id=qualified_module_ref(param.parameter_id, prefix, module),
        )
        for param in template.parameters
      )
      for child in placements[instance.definition]:
        project(child, prefix, prefixes, parent, arguments, (*path, 1), guard)

  for instance in placements[None]:
    project(instance)
  return replace(
    app,
    channels=tuple(channels),
    module_defs=tuple(modules),
    com_objects=tuple(objects),
    parameters=tuple(parameters),
    warnings=tuple(warnings),
    module_instances=tuple(instances),
    module_templates=templates,
    activation=activation(),
    assignments=tuple(assignments),
    activation_definitions=activation_definitions,
    activation_placements=activation_placements,
  )


def read_application(
  path: Path, app_id: str | None = None, language: str = "en-US"
) -> ApplicationData:
  with _application_stream(path, app_id) as stream:
    records = _collect(stream, app_id)
  if not records.application:
    raise ValueError(f"Application {app_id or 'program'} not found in {path}")
  app = parse_app_id(records.application["Id"])
  default = records.application.get("DefaultLanguage", "en-US")
  with _application_stream(path, app_id) as stream:
    labels = _translations(stream, records, language, default)
  application = ApplicationData(
    app_id=app,
    name=_label(labels, records.application, "Name") or "",
    default_language=default,
    channels=tuple(
      ChannelInfo(
        relative_id(channel_id, app),
        attrs.get("Number"),
        _label(labels, attrs, "Name") or "",
        _label(labels, attrs, "Text"),
      )
      for channel_id, attrs in records.by_tag["Channel"].items()
    ),
    module_defs=tuple(
      ModuleDefInfo(relative_id(module_id, app), _label(labels, attrs, "Name") or "")
      for module_id, attrs in records.by_tag["ModuleDef"].items()
    ),
    com_objects=tuple(_objects(records, app, labels)),
    parameters=tuple(_parameters(records, app, labels)),
  )
  layouts, digest = _activation_facts(path, application)
  return _with_module_instances(replace(application, activation_sha256=digest), records, layouts)


def read_object_labels(path: Path, app_id: str) -> dict[str, str]:
  """Read private ETS object labels for local review of a known application."""
  with _application_stream(path, app_id) as stream:
    records = _collect(stream, app_id)
  if records.application.get("Id") != app_id:
    raise ValueError(f"Application {app_id} not found in {path}")
  app = parse_app_id(app_id)
  default = records.application.get("DefaultLanguage", "en-US")
  with _application_stream(path, app_id) as stream:
    labels = _translations(stream, records, "en-US", default)
  return {
    obj.id: " ".join(text for text in (obj.name, obj.text, obj.function_text) if text)
    for obj in _objects(records, app, labels)
  }


def report_application_warnings(app: ApplicationData) -> None:
  for warning in app.warnings:
    print(f"{app.app_id.full}: warning: {warning}", file=sys.stderr)


# Keep guards, placements and reference operations together. Text, labels and
# layout decoration carry no activation information.
_DYNAMIC_ATTRIBUTES = {
  "Id",
  "RefId",
  "ParamRefId",
  "ParameterRefId",
  "TargetParamRefRef",
  "SourceParamRefRef",
  "TargetParamRefId",
  "SourceParamRefId",
  "Value",
  "Count",
  "BaseValue",
  "AllocatorRefId",
  "ModuleDefRefId",
  "Number",
  "IsDefault",
  "default",
}
_DYNAMIC_LAYOUT = {"dynamic", "channelindependentblock", "parameterseparator"}
type _DynamicNode = tuple[str, dict[str, str], list[_DynamicNode]]


def _activation_facts(
  path: Path, app: ApplicationData
) -> tuple[dict[str, list[_DynamicNode]], str]:
  with _application_stream(path, app.app_id.full) as stream:
    parser = etree.XMLParser(
      resolve_entities=False, no_network=True, remove_comments=True, remove_pis=True
    )
    tree = etree.parse(stream, parser)
  program = next(
    node for node in tree.iter("{*}ApplicationProgram") if node.get("Id") == app.app_id.full
  )

  # Numeric tests can appear as lists separated by spaces or commas. Preserve
  # unknown test syntax verbatim after whitespace normalization.
  def test(value: str) -> str:
    if re.fullmatch(r"[0-9a-fA-FxX+,;|\s-]+", value):
      try:
        return " ".join(
          map(str, sorted({_number(part) for part in re.split(r"[,;|\s]+", value.strip())}))
        )
      except ValueError:
        pass
    return " ".join(value.split())

  def dynamic(node: Element) -> list[_DynamicNode]:
    tag = _tag(node).lower()
    children = [record for child in node for record in dynamic(child)]
    if tag in _DYNAMIC_LAYOUT:
      return children
    if tag == "parameterblock":
      ref = node.get("ParamRefId")
      if ref is not None:
        children.insert(0, ("parameterrefref", {"RefId": relative_id(ref, app.app_id)}, []))
      return children
    attrs = {
      key: relative_id(value, app.app_id)
      for key, value in cast(Attributes, dict(node.attrib)).items()
      if key in _DYNAMIC_ATTRIBUTES
    }
    branch = node.get("test", node.get("Test"))
    if branch is not None:
      attrs["test"] = test(branch)
    return [(tag, attrs, children)]

  layouts = [
    (
      relative_id(parent.get("Id", app.app_id.full), app.app_id)
      if parent.get("Id") != app.app_id.full
      else "",
      dynamic(node),
    )
    for node in program.iter("{*}Dynamic")
    if (parent := node.getparent()) is not None
  ]
  layouts.sort(key=lambda item: item[0])
  # Include defaults even when the selector is reached through an assignment
  # or referenced by an authored profile rather than an ETS choose.
  defaults = sorted(
    (relative_id(identifier, app.app_id), value)
    for tag in ("Parameter", "ParameterRef")
    for node in program.iter(f"{{*}}{tag}")
    if (identifier := node.get("Id")) is not None and (value := node.get("Value")) is not None
  )
  sizes = sorted(
    (point.id, " ".join(point.size.lower().split()) if point.size is not None else None)
    for point in app.com_objects
    if point.dpt is None
  )
  serialized = json.dumps([2, layouts, defaults, sizes], sort_keys=True, separators=(",", ":"))
  return dict(layouts), sha256(serialized.encode()).hexdigest()


def _branch_test(ref: str, test: str) -> Activation:
  match = re.fullmatch(r"(<=|>=|!=|=|<|>)\s*([+-]?(?:0[xX][0-9a-fA-F]+|\d+))", test)
  if match is None:
    try:
      return "in", ref, tuple(sorted({_number(part) for part in test.split()}))
    except ValueError as error:
      raise ValueError(f"Unsupported ETS choose test for {ref}: {test!r}") from error
  operator, raw = match.groups()
  value = _number(raw)
  match operator:
    case "=":
      return "in", ref, (value,)
    case "!=":
      return "not_in", ref, (value,)
    case "<":
      return "below", ref, value
    case "<=":
      return "below", ref, value + 1
    case ">":
      return "at_least", ref, value + 1
    case _:
      return "at_least", ref, value


type _Layout = tuple[dict[str, Activation], dict[str, Activation], tuple[Assignment, ...]]


def _ordered_group(operator: Literal["all", "any"], terms: Iterable[Activation]) -> Activation:
  values: list[Activation] = []
  identity = operator == "all"
  for term in terms:
    if isinstance(term, bool):
      if term != identity:
        return term
    else:
      values.append(term)
  if not values:
    return identity
  return values[0] if len(values) == 1 else (operator, tuple(values))


def _selector_components(graph: dict[str, set[str]]) -> dict[str, int]:
  """Group mutually dependent ETS selector placements."""
  reverse: dict[str, set[str]] = {node: set() for node in graph}
  for node, neighbors in graph.items():
    for neighbor in neighbors:
      reverse[neighbor].add(node)
  order: list[str] = []
  visited: set[str] = set()
  for root in sorted(graph):
    pending = [(root, False)]
    while pending:
      node, finished = pending.pop()
      if finished:
        order.append(node)
      elif node not in visited:
        visited.add(node)
        pending.append((node, True))
        pending.extend((neighbor, False) for neighbor in sorted(graph[node]))
  components: dict[str, int] = {}
  for index, root in enumerate(reversed(order)):
    pending = [root]
    while pending:
      node = pending.pop()
      if node not in components:
        components[node] = index
        pending.extend(reverse[node])
  return components


def _resolve_layout(owner: str, layouts: dict[str, _Layout]) -> _Layout:
  refs, modules, assignments = layouts[owner]
  scope = [owner]
  while "_" in scope[-1]:
    scope.append(scope[-1].rsplit("_", 1)[0])
  if owner:
    scope.append("")
  placements = dict(
    (ref, condition)
    for ancestor in reversed(scope)
    for ref, condition in layouts.get(ancestor, ({}, {}, ()))[0].items()
  )

  def discard_self(condition: Activation, marker: str) -> Activation:
    if isinstance(condition, bool):
      return condition
    if len(condition) == 2:
      return _ordered_group(condition[0], (discard_self(term, marker) for term in condition[1]))
    return False if condition[1] == marker else condition

  @cache
  def independent_placement(ref: str) -> Activation:
    if ref not in placements:
      return True
    result = discard_self(placements[ref], f"@{ref}")
    # Choosing by an internal or self-configuring parameter is the mechanism
    # that exposes that parameter; it has no independent prerequisite.
    return result if result is not False else True

  selectors = {
    ref[1:]
    for condition in placements.values()
    for ref in activation_parameters(condition)
    if ref.startswith("@")
  }
  components = _selector_components(
    {
      ref: {
        parent[1:]
        for parent in activation_parameters(independent_placement(ref))
        if parent.startswith("@") and parent[1:] in selectors
      }
      for ref in selectors
    }
  )

  @cache
  def selector_guard(ref: str) -> Activation:
    # Inside a mutually dependent placement group, the value tests establish
    # the local path. Reopen placement only across a group boundary.
    def strip_internal(condition: Activation) -> Activation:
      if isinstance(condition, bool):
        return condition
      if len(condition) == 2:
        return _ordered_group(condition[0], map(strip_internal, condition[1]))
      if condition[1].startswith("@") and components.get(condition[1][1:]) == components.get(ref):
        return True
      return condition

    return strip_internal(independent_placement(ref))

  @cache
  def placed(ref: str) -> Activation:
    return expand(selector_guard(ref))

  def expand(condition: Activation) -> Activation:
    if isinstance(condition, bool):
      return condition
    if len(condition) == 2:
      result = _ordered_group(condition[0], map(expand, condition[1]))
      if (
        isinstance(result, tuple)
        and len(result) == 2
        and len(result[1]) < 8
        and all(isinstance(term, bool) or len(term) == 3 for term in result[1])
      ):
        return combine(result[0], result[1])
      return result
    ref = condition[1]
    return placed(ref[1:]) if ref.startswith("@") else condition

  return (
    {ref: expand(guard) for ref, guard in sorted(refs.items())},
    {ref: expand(guard) for ref, guard in modules.items()},
    tuple(replace(assignment, guard=expand(assignment.guard)) for assignment in assignments),
  )


def _layout_guards(tree: list[_DynamicNode]) -> _Layout:
  refs: dict[str, list[Activation]] = defaultdict(list)
  modules: dict[str, list[Activation]] = defaultdict(list)
  assignments: list[Assignment] = []

  def walk(nodes: list[_DynamicNode], guard: Activation, repeat: Activation = True) -> None:
    for tag, attrs, children in nodes:
      if tag == "choose":
        selector = attrs.get("ParamRefId") or attrs["ParameterRefId"]
        tested = [
          (_branch_test(selector, branch["test"]), body)
          for name, branch, body in children
          if name == "when" and "test" in branch
        ]
        # ETS emits default-only chooses as layout containers. Only a
        # choose with value tests needs a selector value to pick a branch.
        branch_guard = combine("all", (guard, ("in", f"@{selector}", (1,)))) if tested else guard
        for condition, body in tested:
          walk(body, combine("all", (branch_guard, condition)), repeat)
        default = combine("all", (negate(condition) for condition, _ in tested))
        for name, branch, body in children:
          if name == "when" and "test" not in branch:
            walk(body, combine("all", (branch_guard, default)), repeat)
      elif tag == "repeat":
        if ref := attrs.get("ParameterRefId"):
          count: Activation = ("at_least", ref, 1)
        else:
          count = _number(attrs.get("Count", "0")) >= 1
        walk(children, guard, combine("all", (repeat, count)))
      elif tag == "assign":
        target = attrs.get("TargetParamRefRef") or attrs.get("TargetParamRefId")
        if target:
          active = combine("all", (guard, repeat))
          source = attrs.get("SourceParamRefRef") or attrs.get("SourceParamRefId")
          try:
            value = _number(attrs["Value"]) if "Value" in attrs else None
          except ValueError:
            value = None
          assignments.append(Assignment(target, active, value, source))
          refs[target].append(active)
      elif tag == "module":
        if identifier := attrs.get("Id"):
          modules[identifier].append(guard)
      else:
        identifier = attrs.get("RefId") if tag in {"comobjectrefref", "parameterrefref"} else None
        if identifier is not None:
          refs[identifier].append(combine("all", (guard, repeat)))
        walk(children, guard, repeat)

  walk(tree, True)
  return (
    {ref: combine("any", paths) for ref, paths in refs.items()},
    {module: combine("any", paths) for module, paths in modules.items()},
    tuple(assignments),
  )
