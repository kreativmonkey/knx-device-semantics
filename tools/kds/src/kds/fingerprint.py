import gzip
import json
import os
import re
import zlib
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import replace
from functools import cached_property
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO, Any, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from kds.activation import (
  Activation,
  ActivationTable,
  Assignment,
  activation_parameters,
  bind_activation,
  combine,
)
from kds.appdata import (
  ActivationPlacement,
  AppId,
  ApplicationData,
  ComObjectInfo,
  ParameterInfo,
  module_element_id,
  parse_app_id,
  qualified_module_ref,
)
from kds.model import BuildCompatibility
from kds.series import Row, compact_series, expand_series

_VARIANT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
FINGERPRINT_SUFFIX = ".json.gz"


class FingerprintConflict(ValueError):
  """The target version already has a fingerprint for a different build."""


class _Record(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

  id: str


class ComObjectFingerprint(_Record):
  object: str
  number: int | None
  name: str | None
  dpt: str | None
  flags: str
  channel: str | None


class ParameterFingerprint(_Record):
  parameter: str
  kind: Literal["enum", "number", "text", "other"]
  values: list[int] | None
  minimum: int | float | None
  maximum: int | float | None

  @property
  def has_numeric_domain(self) -> bool:
    if self.kind == "enum":
      return self.values is not None
    return self.kind == "number" and self.minimum is not None and self.maximum is not None


class IndexedAssignment(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)

  target: str
  guard: int
  value: int | None
  source: str | None


class FingerprintActivation(ActivationTable):
  writes: list[IndexedAssignment] = Field(default_factory=list[IndexedAssignment])
  definitions: dict[str, ActivationTable] = Field(default_factory=dict)
  placements: dict[str, ActivationPlacement] = Field(default_factory=dict)

  @cached_property
  def assignments(self) -> list[Assignment]:
    return [
      Assignment(write.target, self._decoded[write.guard], write.value, write.source)
      for write in self.writes
    ]

  @classmethod
  def from_facts(
    cls, refs: dict[str, Activation], assignments: tuple[Assignment, ...] | list[Assignment]
  ) -> Self:
    guards = {f"@assign/{index}": assignment.guard for index, assignment in enumerate(assignments)}
    table = cls.from_refs(refs | guards, include_false=True)
    table.writes = [
      IndexedAssignment(
        target=assignment.target,
        guard=table.refs.pop(f"@assign/{index}"),
        value=assignment.value,
        source=assignment.source,
      )
      for index, assignment in enumerate(assignments)
    ]
    return table

  @model_validator(mode="after")
  def check_placements(self) -> Self:
    if any(item.definition not in self.definitions for item in self.placements.values()):
      raise ValueError("Unknown module activation definition")
    if any(not 0 <= write.guard < len(self.expressions) for write in self.writes):
      raise ValueError("Invalid assignment guard index")
    return self

  def for_ref(self, ref: str) -> Activation:
    flat = super().for_ref(ref)
    if flat is True or "_MI-" not in ref:
      return flat
    prefix = ref
    while "_" in prefix:
      prefix = prefix.rsplit("_", 1)[0]
      placement = self.placements.get(prefix)
      if placement is None:
        continue
      definition = placement.definition
      identifier = ref[len(prefix) + 1 :]
      local = self.definitions[definition].for_ref(identifier)
      if local is False:
        return flat
      bindings = placement.bindings | {definition: prefix}

      def qualify(selector: str, bindings: dict[str, str] = bindings) -> str:
        stem = selector
        while "_" in stem:
          stem = stem.rsplit("_", 1)[0]
          if stem in bindings:
            return qualified_module_ref(selector, bindings[stem], stem)
        return selector

      visibility = combine("all", (super().for_ref(prefix), bind_activation(local, qualify)))
      return combine("any", (flat, visibility))
    return flat


class Fingerprint(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)

  format: Literal[2]
  scope: Literal["full", "subset"] = "full"
  application_id: str
  manufacturer: str
  application_number: str
  version: str
  hash: str
  channels: list[_Record]
  module_defs: list[_Record]
  com_objects: list[ComObjectFingerprint]
  parameters: list[ParameterFingerprint]
  activation: FingerprintActivation | None = None
  activation_manifest: str | None = None
  memberships: dict[str, list[str]] = Field(default_factory=dict[str, list[str]])
  _sha256: str | None = PrivateAttr(default=None)
  _templates: dict[str, dict[str, tuple[str, ...]]] = PrivateAttr(default_factory=dict)

  @property
  def sha256(self) -> str | None:
    return self._sha256

  @property
  def templates(self) -> dict[str, dict[str, tuple[str, ...]]]:
    return self._templates

  @cached_property
  def ko_by_id(self) -> dict[str, ComObjectFingerprint]:
    return {ko.id: ko for ko in self.com_objects}

  def common_channel(self, refs: Iterable[str]) -> str | None:
    """Prove common placement from identical singleton memberships."""
    common: str | None = None
    for ref in refs:
      if ref not in self.ko_by_id:
        return None
      channels = self.memberships.get(ref, [])
      if len(channels) != 1 or (common is not None and channels[0] != common):
        return None
      common = channels[0]
    return common

  @cached_property
  def param_by_id(self) -> dict[str, ParameterFingerprint]:
    return {param.id: param for param in self.parameters}

  @cached_property
  def assignments_by_parameter(self) -> dict[str, list[Assignment]]:
    indexed: dict[str, list[Assignment]] = defaultdict(list)
    if self.activation is not None:
      for assignment in self.activation.assignments:
        record = self.param_by_id.get(assignment.target)
        indexed[record.parameter if record is not None else assignment.target].append(assignment)
    return indexed

  def visibility_parameters(self, ref: str) -> set[str]:
    if self.activation is None:
      return set()
    if ref not in self._visibility_parameters:
      self._visibility_parameters[ref] = set(activation_parameters(self.activation.for_ref(ref)))
    return self._visibility_parameters[ref]

  @cached_property
  def _visibility_parameters(self) -> dict[str, set[str]]:
    return {}

  @cached_property
  def channel_ids(self) -> set[str]:
    return {channel.id for channel in self.channels}

  @cached_property
  def ko_names(self) -> dict[str, list[str]]:
    names: dict[str, list[str]] = defaultdict(list)
    for ko in self.com_objects:
      if ko.name is not None:
        names[ko.name].append(ko.id)
    return {name: sorted(ids) for name, ids in names.items()}


def _short_name(name: str) -> str | None:
  return name if len(name) <= 60 else None


def _ko(ko: ComObjectInfo) -> Row:
  return {
    "id": ko.id,
    "object": ko.object_id,
    "number": ko.number,
    "name": _short_name(ko.name),
    "dpt": ko.dpt,
    "flags": ko.flags,
    "channel": ko.channel,
  }


def _instance_prefix(identifier: str, instances: set[str]) -> str | None:
  for match in re.finditer(r"_MI-[^_]+", identifier):
    if (prefix := identifier[: match.end()]) in instances:
      return prefix
  return None


def make_fingerprint(app: ApplicationData) -> dict[str, Any]:
  instance_ids = {item.id for item in app.module_instances}
  unused = {item.id for item in app.module_defs if item.id not in instance_ids}
  enum_values = sorted({item.values for item in app.parameters if item.values is not None})
  enum_keys = {values: i for i, values in enumerate(enum_values)}

  def parameter(item: ParameterInfo) -> Row:
    return {
      "id": item.id,
      "parameter": item.parameter_id,
      "kind": item.kind,
      "values": enum_keys[item.values] if item.values is not None else None,
      "minimum": item.minimum,
      "maximum": item.maximum,
    }

  def plain(identifier: str) -> bool:
    return _instance_prefix(identifier, instance_ids) is None and not any(
      identifier.startswith(f"{definition}_") for definition in unused
    )

  by_id = {item.id: item for item in app.com_objects}
  by_definition: dict[str, list[str]] = defaultdict(list)
  for item in app.module_instances:
    by_definition[item.definition].append(item.id)
  inherited: dict[str, dict[str, str]] = defaultdict(dict[str, str])
  modules: list[Row] = []
  for definition in sorted(unused | app.module_templates.keys()):
    prefix = f"{definition}_"
    template = app.module_templates.get(definition)
    nested = tuple(f"{child}_" for child in unused if child.startswith(prefix))

    def belongs(identifier: str, prefix: str = prefix, nested: tuple[str, ...] = nested) -> bool:
      return identifier.startswith(prefix) and not identifier.startswith(nested)

    channels, objects, parameters = (
      (template.channels, template.com_objects, template.parameters)
      if template is not None
      else (app.channels, app.com_objects, app.parameters)
    )
    ko_rows: list[Row] = []

    element_prefix = f"{definition.partition('_')[0]}_" if template is not None else prefix

    def local(
      value: str, prefix: str = element_prefix, normalize: bool = template is not None
    ) -> str:
      relative = value.removeprefix(prefix)
      return module_element_id(relative) if normalize else relative

    for obj in objects:
      if not belongs(obj.id):
        continue
      row = _ko(obj)
      row.update(id=local(obj.id), object=local(obj.object_id))
      if obj.channel is not None:
        if obj.channel.startswith(prefix):
          row["channel"] = local(obj.channel)
        else:
          row["channel"] = None
          row["external_channel"] = obj.channel
          for instance_id in by_definition[definition]:
            concrete = by_id[f"{instance_id}_{row['id']}"].channel
            if concrete is not None and concrete != obj.channel:
              inherited[instance_id][row["id"]] = concrete
      if template is not None and obj.base_number is not None:
        row["base"] = local(obj.base_number.removeprefix(f"{app.app_id.full}_"), prefix=prefix)
      ko_rows.append(row)
    modules.append(
      {
        "id": definition,
        "channels": sorted(local(item.id) for item in channels if belongs(item.id)),
        "com_objects": sorted(ko_rows, key=lambda row: row["id"]),
        "parameters": sorted(
          (
            parameter(item) | {"id": local(item.id), "parameter": local(item.parameter_id)}
            for item in parameters
            if belongs(item.id)
          ),
          key=lambda row: row["id"],
        ),
      }
    )
  objects, object_series = compact_series(
    [
      (item.name if len(item.name) <= 60 else "", _ko(item))
      for item in app.com_objects
      if plain(item.id)
    ]
  )
  parameters, parameter_series = compact_series(
    [(item.name, parameter(item)) for item in app.parameters if plain(item.id)]
  )
  return {
    "format": 2,
    "memberships": {
      ko.id: list(ko.placement_channels)
      for ko in sorted(app.com_objects, key=lambda item: item.id)
      if ko.placement_channels is not None
    },
    "application_id": app.app_id.full,
    "manufacturer": app.app_id.manufacturer,
    "application_number": app.app_id.number,
    "version": app.app_id.version,
    "hash": app.app_id.hash,
    "channels": [
      {"id": item.id} for item in sorted(app.channels, key=lambda item: item.id) if plain(item.id)
    ],
    "module_defs": modules,
    "module_instances": [
      {
        "id": item.id,
        "definition": item.definition,
        "args": item.arguments,
        "channel": item.channel,
      }
      | ({"external_channels": inherited[item.id]} if item.id in inherited else {})
      for item in sorted(app.module_instances, key=lambda item: item.id)
    ],
    "enum_values": [list(values) for values in enum_values],
    "com_objects": objects,
    "com_object_series": object_series,
    "parameters": parameters,
    "parameter_series": parameter_series,
    **(
      {
        "activation": FingerprintActivation.from_facts(app.activation, app.assignments)
        .model_copy(
          update={
            "definitions": {
              name: ActivationTable.from_refs(refs)
              for name, refs in sorted(app.activation_definitions.items())
            },
            "placements": app.activation_placements,
          }
        )
        .model_dump(mode="json")
      }
      if app.activation is not None
      else {}
    ),
  }


def fingerprint_path(root: Path, app: AppId, variant: str) -> Path:
  if not _VARIANT.fullmatch(variant):
    raise ValueError(f"Invalid application variant: {variant!r}")
  return (
    root
    / "devices"
    / app.manufacturer
    / f"{app.number}-{variant}"
    / "fingerprints"
    / f"{app.version}{FINGERPRINT_SUFFIX}"
  )


def local_fingerprint_directory(directory: Path) -> Path:
  if directory.parent.parent.name not in {"devices", "examples"}:
    return directory
  root = directory.parents[2]
  return root / "local" / directory.relative_to(root)


def _write_compact(stream: IO[str], data: dict[str, Any]) -> None:
  encoder = json.JSONEncoder(
    separators=(",", ":"), sort_keys=True, ensure_ascii=False, allow_nan=False
  )
  stream.write("{\n")
  for index, (key, value) in enumerate(data.items(), 1):
    comma = "," if index < len(data) else ""
    prefix = f"  {encoder.encode(key)}: "
    if isinstance(value, list) and value:
      records = cast(list[object], value)
      stream.write(f"{prefix}[\n")
      for record_index, record in enumerate(records, 1):
        record_comma = "," if record_index < len(records) else ""
        stream.write(f"    {encoder.encode(record)}{record_comma}\n")
      stream.write(f"  ]{comma}\n")
    else:
      stream.write(f"{prefix}{encoder.encode(value)}{comma}\n")
  stream.write("}\n")


def write_fingerprint(
  app: ApplicationData, root: Path, variant: str, *, force: bool = False, data: Row | None = None
) -> Path:
  path = fingerprint_path(root, app.app_id, variant)
  path.parent.mkdir(parents=True, exist_ok=True)
  temp: Path | None = None
  try:
    with NamedTemporaryFile(mode="wb", dir=path.parent, delete=False) as stream:
      temp = Path(stream.name)
      _write_gzip(stream, make_fingerprint(app) if data is None else data)
    if force:
      temp.replace(path)
    else:
      try:
        # Publish new files without replacing a concurrently created fingerprint.
        os.link(temp, path)
      except FileExistsError:
        previous = load_fingerprint(path)
        if previous.hash != app.app_id.hash:
          raise FingerprintConflict(
            f"R15: {path} already has hash {previous.hash}; new hash is {app.app_id.hash}"
          ) from None
        temp.replace(path)
  finally:
    if temp is not None:
      temp.unlink(missing_ok=True)
  return path


def _write_gzip(stream: IO[bytes], data: dict[str, Any]) -> None:
  with (
    gzip.GzipFile(filename="", mode="wb", fileobj=stream, compresslevel=6, mtime=0) as compressed,
    TextIOWrapper(compressed, encoding="utf-8", newline="\n") as text,
  ):
    _write_compact(text, data)


def _matching_build_records(alternate: Fingerprint, canonical: Fingerprint) -> bool:
  canonical_id = parse_app_id(canonical.application_id)
  alternate_id = parse_app_id(alternate.application_id)
  if canonical.hash == alternate.hash or canonical_id != replace(
    alternate_id, hash=canonical.hash, suffix=canonical_id.suffix
  ):
    return False
  ignore = {"application_id", "hash"}
  return canonical.model_dump(exclude=ignore) == alternate.model_dump(exclude=ignore)


def _fingerprint_bytes(data: Row) -> bytes:
  buffer = BytesIO()
  _write_gzip(buffer, data)
  return buffer.getvalue()


def check_fingerprint(
  app: ApplicationData,
  root: Path,
  variant: str,
  *,
  compatible_builds: Mapping[str, BuildCompatibility] | None = None,
  activation_sha256: str | None = None,
  data: Row | None = None,
) -> Path:
  path = fingerprint_path(root, app.app_id, variant)
  stored = path.read_bytes()
  generated = make_fingerprint(app) if data is None else data
  if stored == _fingerprint_bytes(generated):
    return path
  proof = compatible_builds.get(app.app_id.hash) if compatible_builds else None
  if proof is not None:
    if proof.fingerprint_sha256 != sha256(stored).hexdigest():
      raise ValueError(f"{path} has changed since the compatibility review")
    if proof.activation_sha256 != activation_sha256:
      raise ValueError(f"{path} alternate build has different activation facts")
    if _matching_build_records(_expand_fingerprint(generated), _read_fingerprint(path, stored)):
      return path
  raise ValueError(f"{path} differs from the generated fingerprint")


def compare_builds(
  canonical: ApplicationData,
  canonical_activation: str | None,
  alternate: ApplicationData,
  alternate_activation: str | None,
  root: Path,
  variant: str,
  *,
  data: Row | None = None,
) -> BuildCompatibility:
  path = fingerprint_path(root, canonical.app_id, variant)
  stored = path.read_bytes()
  original = make_fingerprint(canonical)
  if stored != _fingerprint_bytes(original if data is None else data):
    raise ValueError(f"{path} differs from the canonical ETS source")
  if canonical_activation is None or canonical_activation != alternate_activation:
    raise ValueError("The normalized activation facts differ between builds")
  if not _matching_build_records(application_fingerprint(alternate), _expand_fingerprint(original)):
    raise ValueError("The expanded fingerprint records differ between builds")
  return BuildCompatibility(
    fingerprint_sha256=sha256(stored).hexdigest(), activation_sha256=canonical_activation
  )


def application_fingerprint(app: ApplicationData) -> Fingerprint:
  return _expand_fingerprint(make_fingerprint(app))


def _expand_fingerprint(data: Row) -> Fingerprint:
  metadata = data.copy()
  if (activation := metadata.get("activation")) is not None:
    metadata["activation"] = FingerprintActivation.model_validate_json(json.dumps(activation))
  modules = metadata.pop("module_defs")
  instances = metadata.pop("module_instances")
  enums = metadata.pop("enum_values")
  groups: dict[str, dict[str, tuple[str, ...]]] = {
    name: {} for name in ("channels", "com_objects", "parameters")
  }
  for field, series_key in (
    ("com_objects", "com_object_series"),
    ("parameters", "parameter_series"),
  ):
    rows = list(metadata[field])
    for template in metadata.pop(series_key):
      members = list(expand_series(template))
      rows.extend(members)
      groups[field][f"{template['record']['id']} series"] = tuple(row["id"] for row in members)
    metadata[field] = rows
  metadata["channels"] = list(metadata["channels"])

  by_definition: dict[str, list[Row]] = defaultdict(list)
  for instance in instances:
    by_definition[instance["definition"]].append(instance)
  resolved_defs: list[Row] = []
  for module in modules:
    definition = module["id"]
    members = by_definition.pop(definition, [{"id": definition, "channel": None, "args": {}}])
    resolved_defs.extend({"id": member["id"]} for member in members)
    for channel in module["channels"]:
      ids = tuple(f"{member['id']}_{channel}" for member in members)
      metadata["channels"].extend({"id": identifier} for identifier in ids)
      groups["channels"][f"{definition}/{channel}"] = ids
    for section, parent in (("com_objects", "object"), ("parameters", "parameter")):
      for record in module[section]:
        identifiers: list[str] = []
        for member in members:
          prefix = member["id"]
          row = record | {"id": f"{prefix}_{record['id']}", parent: f"{prefix}_{record[parent]}"}
          if section == "com_objects":
            channel = row["channel"]
            external = row.pop("external_channel", member["channel"])
            row["channel"] = (
              f"{prefix}_{channel}"
              if channel is not None
              else member.get("external_channels", {}).get(record["id"], external)
            )
            if (base := row.pop("base", None)) is not None:
              number = member["args"][base]
              row["number"] = None if number is None else row["number"] + number
          identifiers.append(row["id"])
          metadata[section].append(row)
        groups[section][f"{definition}/{record['id']}"] = tuple(identifiers)
  if by_definition:
    raise ValueError(f"Unknown module definitions: {', '.join(sorted(by_definition))}")
  metadata["module_defs"] = resolved_defs
  for row in metadata["parameters"]:
    key = row["values"]
    if key is not None:
      if type(key) is not int or not 0 <= key < len(enums):
        raise ValueError(f"Invalid enum value list index {key!r}")
      row["values"] = enums[key]
  for section in ("channels", "module_defs", "com_objects", "parameters"):
    rows = cast(list[Row], metadata[section])
    rows.sort(key=lambda row: row["id"])
    for previous, current in pairwise(rows):
      if previous["id"] == current["id"]:
        raise ValueError(f"{section}: Duplicate ID {current['id']}")
  fingerprint = Fingerprint.model_validate(metadata)
  fingerprint._templates = groups  # pyright: ignore[reportPrivateUsage]
  return fingerprint


def load_fingerprint(path: Path) -> Fingerprint:
  if not path.name.endswith(FINGERPRINT_SUFFIX):
    raise ValueError(f"Expected a compressed fingerprint: {path}")
  return _read_fingerprint(path, path.read_bytes())


def _read_fingerprint(path: Path, raw: bytes) -> Fingerprint:
  try:
    data = json.loads(gzip.decompress(raw))
    if not isinstance(data, dict):
      raise TypeError("expected an object")
    fingerprint = _expand_fingerprint(cast(Row, data))
    fingerprint._sha256 = sha256(raw).hexdigest()  # pyright: ignore[reportPrivateUsage]
    return fingerprint
  except (EOFError, zlib.error, KeyError, TypeError, IndexError, json.JSONDecodeError) as error:
    raise OSError(f"Invalid fingerprint {path}: {error}") from error
