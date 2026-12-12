import json
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from kds.activation import Activation, Assignment, activation_parameters
from kds.appdata import ApplicationData
from kds.expand import ExpandedApplication, expand_entry
from kds.fingerprint import (
  Fingerprint,
  FingerprintActivation,
  application_fingerprint,
  make_fingerprint,
)
from kds.repo import load_contribution
from kds.series import Row, compact_series

OPENKNX = "M-00FA"


@dataclass(frozen=True)
class ReferencedRecords:
  channels: set[str]
  module_defs: set[str]
  com_objects: set[str]
  parameters: set[str]
  activation: dict[str, Activation]
  assignments: list[Assignment]

  def records(self) -> Iterator[tuple[str, set[str]]]:
    yield "channels", self.channels
    yield "module_defs", self.module_defs
    yield "com_objects", self.com_objects
    yield "parameters", self.parameters


def referenced_records(expanded: ExpandedApplication, full: Fingerprint) -> ReferencedRecords:
  channels = {block.channel for block in expanded.blocks if block.channel is not None}
  channels.update(p.scope.channel for p in expanded.profiles if p.scope.channel is not None)
  objects = {point.com_object for block in expanded.blocks for point in block.datapoints}
  channels.update(channel for ref in objects for channel in full.memberships.get(ref, []))
  parameters = set(expanded.include_parameters)
  for block in expanded.blocks:
    parameters.update(mapping.param for mapping in block.parameters)
    if block.when is not None:
      parameters.update(condition.param for condition in (block.when.all or block.when.any or []))
  for profile in expanded.profiles:
    parameters.update(setting.param for setting in profile.set if setting.param is not None)
    parameters.update(condition.param for condition in profile.prerequisites)

  conditions: dict[str, Activation] = {}
  assignments: set[int] = set()
  if full.activation is not None:
    by_target: dict[str, list[Assignment]] = {}
    for assignment in full.activation.assignments:
      record = full.param_by_id.get(assignment.target)
      if record is not None:
        by_target.setdefault(record.parameter, []).append(assignment)
    visited_native: set[str] = set()
    pending = list(objects | parameters)
    while pending:
      ref = pending.pop()
      condition = full.activation.for_ref(ref)
      conditions[ref] = condition
      dependencies = set(activation_parameters(condition))
      if (
        record := full.param_by_id.get(ref)
      ) is not None and record.parameter not in visited_native:
        visited_native.add(record.parameter)
        for assignment in by_target.get(record.parameter, []):
          assignments.add(id(assignment))
          dependencies.add(assignment.target)
          if assignment.source is not None:
            dependencies.add(assignment.source)
          dependencies.update(activation_parameters(assignment.guard))
      dependencies -= parameters | objects
      parameters.update(dependencies)
      pending.extend(dependencies)

  # Concrete refs carry their module instance prefix. Keep the corresponding
  # instance IDs when a module selector or a concrete record uses them.
  known_instances = {module.id for module in full.module_defs}
  instances = set(expanded.module_instances)
  for element in channels | objects | parameters:
    while "_" in element:
      element = element.rsplit("_", 1)[0]
      if element in known_instances:
        instances.add(element)
  kept = (
    [item for item in full.activation.assignments if id(item) in assignments]
    if full.activation
    else []
  )
  return ReferencedRecords(channels, instances, objects, parameters, conditions, kept)


def record_ids(fingerprint: Fingerprint) -> dict[str, set[str]]:
  return {
    "channels": fingerprint.channel_ids,
    "module_defs": {module.id for module in fingerprint.module_defs},
    "com_objects": set(fingerprint.ko_by_id),
    "parameters": set(fingerprint.param_by_id),
  }


def activation_manifest(conditions: dict[str, Activation], assignments: list[Assignment]) -> str:
  payload = FingerprintActivation.from_facts(conditions, assignments).model_dump(mode="json")
  return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def catalog_subset(full: Fingerprint, expanded: ExpandedApplication) -> Row:
  references = referenced_records(expanded, full)
  present = record_ids(full)
  for kind, requested in references.records():
    if missing := requested - present[kind]:
      raise ValueError(f"R22: {full.application_id} lacks {kind}: {', '.join(sorted(missing))}")
  all_values = {
    tuple(p.values)
    for p in full.parameters
    if p.id in references.parameters and p.values is not None
  }
  enums = sorted(all_values)
  enum_ids = {value: index for index, value in enumerate(enums)}
  objects, object_series = compact_series(
    [
      (
        row.id,
        row.model_dump()
        | {
          "name": row.name if row.id in expanded.named_objects else None,
          "channel": row.channel if row.channel in references.channels else None,
        },
      )
      for row in full.com_objects
      if row.id in references.com_objects
    ]
  )
  parameters, parameter_series = compact_series(
    [
      (
        row.id,
        row.model_dump()
        | {"values": enum_ids[tuple(row.values)] if row.values is not None else None},
      )
      for row in full.parameters
      if row.id in references.parameters
    ]
  )
  return {
    "format": 2,
    "scope": "subset",
    "application_id": full.application_id,
    "manufacturer": full.manufacturer,
    "application_number": full.application_number,
    "version": full.version,
    "hash": full.hash,
    "channels": [{"id": ref} for ref in sorted(references.channels)],
    "memberships": {
      ref: full.memberships[ref] for ref in sorted(references.com_objects & full.memberships.keys())
    },
    "module_defs": [
      {"id": ref, "channels": [], "com_objects": [], "parameters": []}
      for ref in sorted(references.module_defs)
    ],
    "module_instances": [],
    "enum_values": [list(values) for values in enums],
    "com_objects": objects,
    "com_object_series": object_series,
    "parameters": parameters,
    "parameter_series": parameter_series,
    **(
      {
        "activation": FingerprintActivation.from_facts(
          references.activation, references.assignments
        ).model_dump(mode="json"),
        "activation_manifest": activation_manifest(references.activation, references.assignments),
      }
      if full.activation is not None
      else {}
    ),
  }


def catalog_fingerprint(app: ApplicationData, root: Path, directory: Path) -> Row:
  if app.app_id.manufacturer == OPENKNX:
    return make_fingerprint(app)
  full = application_fingerprint(app)
  entry, modules = load_contribution(root, directory, full)
  expanded = expand_entry(entry, full.version, modules)
  if errors := [str(finding) for finding in expanded.findings if finding.severity == "error"]:
    raise ValueError("\n".join(errors))
  return catalog_subset(full, expanded)
