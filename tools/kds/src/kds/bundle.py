"""The compact release format and its reference reader."""

import gzip
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError

from kds.activation import Activation, ActivationTable, bind_activation
from kds.build import (
  Bundle,
  BundleApplication,
  BundleBlock,
  BundleIdentity,
  BundleMetadata,
  BundleModel,
)
from kds.model import Condition, Profile, When

type _Bind = Callable[[str], str]
type _Index = Annotated[int, Field(ge=0)]
type _Instance = tuple[_Index, list[_Index]]


class BlockTemplate(BundleModel):
  block: BundleBlock
  activation: ActivationTable | None = None


class CompactApplication(BundleIdentity):
  has_activation: bool
  bindings: list[str]
  blocks: list[_Instance]
  profiles: list[_Instance]


class CompactBundle(BundleMetadata):
  bundle_version: Literal["3.0.0"]
  block_templates: list[BlockTemplate]
  profile_templates: list[Profile]
  applications: list[CompactApplication]


def _condition(condition: Condition, bind: _Bind) -> Condition:
  return condition.model_copy(update={"param": bind(condition.param)})


def _when(when: When | None, bind: _Bind) -> When | None:
  if when is not None:
    clauses = when.all if when.all is not None else when.any
    assert clauses is not None
    operator = "all" if when.all is not None else "any"
    when = when.model_copy(update={operator: [_condition(item, bind) for item in clauses]})
  return when


def _activation(table: ActivationTable | None, bind: _Bind) -> ActivationTable | None:
  if table is None:
    return None
  return ActivationTable.from_refs({"": bind_activation(table.for_ref(""), bind, normalize=False)})


def _block(block: BundleBlock, bind: _Bind) -> BundleBlock:
  return block.model_copy(
    update={
      "id": bind(block.id),
      "channel": bind(block.channel) if block.channel is not None else None,
      "output": bind(block.output) if block.output is not None else None,
      "when": _when(block.when, bind),
      "datapoints": [
        point.model_copy(
          update={
            "com_object": bind(point.com_object),
            "when": _when(point.when, bind),
            "activation": _activation(point.activation, bind),
          }
        )
        for point in block.datapoints
      ],
    }
  )


def _profile(profile: Profile, bind: _Bind, instance: int | None) -> Profile:
  channel = profile.scope.channel
  return profile.model_copy(
    update={
      "id": bind(profile.id),
      "title": bind(profile.title),
      "scope": profile.scope.model_copy(
        update={"channel": bind(channel) if channel is not None else None, "instance": instance}
      ),
      "prerequisites": [_condition(item, bind) for item in profile.prerequisites],
      "set": [item.model_copy(update={"param": bind(item.param)}) for item in profile.set],
      "provides": list(map(bind, profile.provides)),
    }
  )


class _Bindings:
  def __init__(self) -> None:
    self.values: list[str] = []
    self.indexes: dict[str, int] = {}

  def add(self, value: str) -> int:
    index = self.indexes.setdefault(value, len(self.values))
    if index == len(self.values):
      self.values.append(value)
    return index

  def slot(self, value: str) -> str:
    return f"@{self.add(value)}"


def _intern[T: BundleModel | Profile](item: T, table: list[T], indexes: dict[str, int]) -> int:
  key = item.model_dump_json(by_alias=True)
  index = indexes.setdefault(key, len(table))
  if index == len(table):
    table.append(item)
  return index


def pack(bundle: Bundle) -> CompactBundle:
  """Store one copy of each block or profile template plus its instance bindings."""
  block_templates: list[BlockTemplate] = []
  profile_templates: list[Profile] = []
  block_indexes: dict[str, int] = {}
  profile_indexes: dict[str, int] = {}
  applications: list[CompactApplication] = []
  for app in bundle.applications:
    bindings = _Bindings()
    blocks: list[_Instance] = []
    profiles: list[_Instance] = []
    for block in app.blocks:
      slots = _Bindings()
      relative = _block(block, slots.slot)
      activation = None
      if app.activation is not None:
        condition = bind_activation(app.activation.for_ref(block.id), slots.slot, normalize=False)
        activation = ActivationTable.from_refs({"": condition})
      template = _intern(
        BlockTemplate(block=relative, activation=activation), block_templates, block_indexes
      )
      blocks.append((template, [bindings.add(value) for value in slots.values]))
    for profile in app.profiles:
      slots = _Bindings()
      instance = profile.scope.instance
      relative = _profile(
        profile, slots.slot, slots.add(str(instance)) + 1 if instance is not None else None
      )
      template = _intern(relative, profile_templates, profile_indexes)
      profiles.append((template, [bindings.add(value) for value in slots.values]))
    applications.append(
      CompactApplication(
        manufacturer=app.manufacturer,
        application_number=app.application_number,
        version=app.version,
        hash=app.hash,
        compatible_build_hashes=app.compatible_build_hashes,
        name=app.name,
        family=app.family,
        coverage=app.coverage,
        bindings=bindings.values,
        blocks=blocks,
        profiles=profiles,
        has_activation=app.activation is not None,
      )
    )
  return CompactBundle(
    bundle_version="3.0.0",
    data_version=bundle.data_version,
    vocabulary=bundle.vocabulary,
    library=bundle.library,
    families=bundle.families,
    applications=applications,
    block_templates=block_templates,
    profile_templates=profile_templates,
  )


def _instance_row[T](
  app: CompactApplication,
  section: str,
  row: int,
  templates: list[T],
  index: int,
  slots: list[int],
) -> tuple[T, _Bind, str]:
  context = f"{app.manufacturer}/{app.application_number}/{app.version} {section}[{row}]"
  if not 0 <= index < len(templates):
    raise ValueError(f"{context}: template index {index} is out of range")
  for binding in slots:
    if not 0 <= binding < len(app.bindings):
      raise ValueError(f"{context}: binding index {binding} is out of range")

  def bind(slot: str) -> str:
    if re.fullmatch(r"@(?:0|[1-9][0-9]*)", slot) is None:
      raise ValueError(f"{context}: invalid slot {slot!r}")
    index = int(slot[1:])
    if index >= len(slots):
      raise ValueError(f"{context}: slot {slot} is out of range")
    return app.bindings[slots[index]]

  return templates[index], bind, context


def expand(bundle: CompactBundle) -> Bundle:
  """Reconstruct the expanded application view, including its canonical activation tables."""
  applications: list[BundleApplication] = []
  for app in bundle.applications:
    blocks: list[BundleBlock] = []
    profiles: list[Profile] = []
    conditions: dict[str, Activation] = {}
    for row, (index, slots) in enumerate(app.blocks):
      template, bind, _ = _instance_row(app, "blocks", row, bundle.block_templates, index, slots)
      block = _block(template.block, bind)
      blocks.append(block)
      if template.activation is not None:
        conditions[block.id] = bind_activation(
          template.activation.for_ref(""), bind, normalize=False
        )
    for row, (index, slots) in enumerate(app.profiles):
      profile, bind, context = _instance_row(
        app, "profiles", row, bundle.profile_templates, index, slots
      )
      instance = profile.scope.instance
      if instance is not None:
        value = bind(f"@{instance - 1}")
        if re.fullmatch(r"[1-9][0-9]*", value) is None:
          raise ValueError(f"{context}: invalid module instance {value!r}")
        instance = int(value)
      profiles.append(_profile(profile, bind, instance))
    applications.append(
      BundleApplication(
        manufacturer=app.manufacturer,
        application_number=app.application_number,
        version=app.version,
        hash=app.hash,
        compatible_build_hashes=app.compatible_build_hashes,
        name=app.name,
        family=app.family,
        coverage=app.coverage,
        blocks=blocks,
        profiles=profiles,
        activation=ActivationTable.from_refs(conditions) if app.has_activation else None,
      )
    )
  return Bundle(
    bundle_version="3.0.0",
    data_version=bundle.data_version,
    vocabulary=bundle.vocabulary,
    library=bundle.library,
    families=bundle.families,
    applications=applications,
  )


def load(path: Path | str) -> dict[str, Any]:
  """Load a compact or expanded 3.0 release as expanded JSON data."""
  with Path(path).open("rb") as stream:
    compressed = stream.read(2) == b"\x1f\x8b"
    stream.seek(0)
    if compressed:
      with gzip.GzipFile(fileobj=stream) as archive:
        content = archive.read()
    else:
      content = stream.read()
  document: dict[str, Any] = json.loads(content)
  if document.get("bundle_version") == "3.0.0":
    if "block_templates" not in document:
      return Bundle.model_validate_json(content).model_dump(mode="json", by_alias=True)
    try:
      compact = CompactBundle.model_validate_json(content)
    except ValidationError as error:
      first = error.errors(include_url=False)[0]
      match first["loc"]:
        case ("applications", int() as app, ("blocks" | "profiles") as section, int() as row, *_):
          identity = document["applications"][app]
          key = "/".join(
            identity[field] for field in ("manufacturer", "application_number", "version")
          )
          raise ValueError(f"{key} {section}[{row}]: invalid template or binding index") from error
        case _:
          pass
      raise
    return expand(compact).model_dump(mode="json", by_alias=True)
  raise ValueError(f"Unsupported bundle version {document.get('bundle_version')!r}")
