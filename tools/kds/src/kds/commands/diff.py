from __future__ import annotations

import re
import sys
from argparse import ArgumentTypeError, Namespace
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, cast

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.diff import describe_changes, diff_fingerprints
from kds.expand import (
  expand_application,
  instance_selector,
  module_instance_id,
  module_instances,
  render_instance,
)
from kds.fingerprint import (
  FINGERPRINT_SUFFIX,
  Fingerprint,
  load_fingerprint,
  local_fingerprint_directory,
)
from kds.model import ModuleInclude
from kds.repo import load_repo

if TYPE_CHECKING:
  from kds.cli import Subparsers

_REFERENCES = {"channel": "channels", "com_object": "com_objects", "param": "parameters"}


def _version(text: str) -> str:
  if not re.fullmatch(r"[0-9A-F]{2}", text):
    raise ArgumentTypeError("version must be two uppercase hexadecimal digits")
  return text


def _affected(
  document: object,
  removed: dict[str, set[str]],
  path: str = "",
  ancestors: frozenset[int] = frozenset(),
) -> Iterator[tuple[str, str]]:
  if id(document) in ancestors:
    return
  branch = ancestors | {id(document)}
  if isinstance(document, dict):
    for key, value in cast(dict[object, object], document).items():
      where = f"{path}.{key}" if path else str(key)
      if isinstance(key, str) and isinstance(value, str):
        field = _REFERENCES.get(key)
        if field is not None and value in removed[field]:
          yield where, value
      yield from _affected(value, removed, where, branch)
  elif isinstance(document, list):
    for i, value in enumerate(cast(list[object], document)):
      yield from _affected(value, removed, f"{path}[{i}]", branch)


def _binding_path(include: ModuleInclude, selector: str, instance: int) -> str | None:
  selector = render_instance(selector, instance)
  if not selector.startswith("$"):
    return None
  key = selector[1:]
  if key in include.instance_bindings:
    index = instance - module_instances(include).start
    binding = include.instance_bindings[key]
    suffix = (
      f"[{index}]"
      if isinstance(binding, list) and all(isinstance(part, str) for part in binding)
      else ""
    )
    return f"instance_bindings.{key}{suffix}"
  if key in include.local_parameter_bindings:
    return f"local_parameter_bindings.{key}"
  if key in include.parameter_bindings:
    return f"parameter_bindings.{key}"
  return None


def _selector(document: object, path: str) -> object:
  for field in re.findall(r"[^.\[\]]+", path):
    if isinstance(document, dict):
      document = cast(dict[str, object], document).get(field)
    elif isinstance(document, list):
      document = cast(list[object], document)[int(field)]
    else:
      return None
  return document


def _affected_modules(
  directory: Path, old: Fingerprint, new: Fingerprint, removed: dict[str, set[str]]
) -> Iterator[tuple[Path, str, str]]:
  absolute = directory.resolve()
  if not (absolute / "application.yaml").is_file() or absolute.parent.parent.name not in {
    "devices",
    "examples",
  }:
    return
  repo = load_repo(absolute.parents[2])
  entry = repo.applications.get(absolute)
  if entry is None:
    return
  entry.fingerprints[old.version] = old
  expanded = expand_application(repo, entry, old.version)
  sources = {
    (module.dir / filename, f"{section}[{i}]"): source
    for module in repo.modules.values()
    for filename, section, records in (
      ("semantics.yaml", "blocks", module.semantics.blocks),
      ("profiles.yaml", "profiles", module.profiles.profiles),
    )
    for i, source in enumerate(records)
  }
  includes = {
    f"{include.scope_id}#{instance}": (index, include, instance)
    for index, include in enumerate(entry.application.includes)
    if include.versions is None or old.version in include.versions
    for instance in module_instances(include)
  }
  app_file = directory / "application.yaml"
  for records, origins in (
    (expanded.blocks, expanded.block_origins),
    (expanded.profiles, expanded.profile_origins),
  ):
    for record, (file, base) in zip(records, origins, strict=True):
      if file.parent == absolute:
        continue
      source = sources[file, base].model_dump(by_alias=True, exclude_none=True)
      document = record.model_dump(by_alias=True, exclude_none=True)
      if "prerequisites" in document:
        document["prerequisites"] = document["prerequisites"][: len(source["prerequisites"])]
      if "when" not in source:
        document.pop("when", None)
      elif "all" in source["when"]:
        document["when"]["all"] = document["when"]["all"][-len(source["when"]["all"]) :]
      scope, _, ordinal = record.id.partition("#")
      index, include, instance = includes[f"{scope}#{ordinal.partition('/')[0]}"]
      for path, value in _affected(document, removed):
        selector = _selector(source, path)
        binding = _binding_path(include, selector, instance) if isinstance(selector, str) else None
        if binding is not None:
          yield app_file, f"includes[{index}].{binding}", value
        else:
          yield file, f"{base}.{path}", value
  removed_instances = {module.id for module in old.module_defs} - {
    module.id for module in new.module_defs
  }
  for index, include, instance in includes.values():
    base = f"includes[{index}]"
    parameters = {
      f"profile_prerequisites[{i}].param": condition.param
      for i, condition in enumerate(include.profile_prerequisites)
    }
    parameters.update(
      {f"parameter_bindings.{key}": value for key, value in include.parameter_bindings.items()}
    )
    parameters.update(
      {
        f"activation_conditions[{i}].param": condition.param
        for i, condition in enumerate(include.activation_conditions)
      }
    )
    if include.instance_count_param is not None:
      parameters["instance_count_param"] = include.instance_count_param
    if include.addressing == "module_def" and include.module_def is not None:
      identity = module_instance_id(include, instance)
      if identity in removed_instances:
        yield app_file, f"{base}.module_def", identity
        if (binding := _binding_path(include, include.module_def, instance)) is not None:
          yield app_file, f"{base}.{binding}", identity
    for path, template in parameters.items():
      selector = render_instance(template, instance)
      binding = _binding_path(include, selector, instance)
      if selector.startswith("$") and binding is None:
        continue
      if selector.startswith("$") and selector[1:] in include.parameter_bindings:
        param = render_instance(include.parameter_bindings[selector[1:]], instance)
      else:
        param = instance_selector(selector, include, instance)
      if param in removed["parameters"]:
        yield app_file, f"{base}.{path}", param
        if binding is not None:
          yield app_file, f"{base}.{binding}", param


def _full_version(directory: Path, version: str) -> Fingerprint:
  name = f"{version}{FINGERPRINT_SUFFIX}"
  local = local_fingerprint_directory(directory) / "fingerprints" / name
  path = local if local.is_file() else directory / "fingerprints" / name
  fingerprint = load_fingerprint(path)
  if fingerprint.scope != "full":
    raise ValueError(
      f"{directory}: generate the full fingerprint for {version} with kds fingerprint"
    )
  return fingerprint


def _run(args: Namespace) -> int:
  directory = cast(Path, args.app_dir)
  affected: list[tuple[Path, str, str]] = []
  try:
    old = _full_version(directory, cast(str, args.old))
    new = _full_version(directory, cast(str, args.new))
    changes = diff_fingerprints(old, new)
    visibility = changes.visibility or {}
    removed = {
      key: set(items) | set(visibility.get(key, ())) for key, items in changes.removed.items()
    }
    if any(removed.values()):
      yaml = YAML(typ="safe")
      for file in (directory / "semantics.yaml", directory / "profiles.yaml"):
        if file.is_file():
          document: object = yaml.load(file)  # pyright: ignore[reportUnknownMemberType]
          affected.extend((file, path, value) for path, value in _affected(document, removed))
    if any(removed.values()) or old.module_defs != new.module_defs:
      affected.extend(_affected_modules(directory, old, new, removed))
    changes = describe_changes(old, new, changes)
  except (OSError, ValueError, YAMLError) as error:
    print(error, file=sys.stderr)
    return 1
  for section, added in changes.added.items():
    print(f"{section}:")
    print(f"  added: {', '.join(added) or '-'}")
    print(f"  removed: {', '.join(changes.removed[section]) or '-'}")
    print(f"  changed: {', '.join(changes.changed[section]) or '-'}")
  if changes.visibility is None:
    print("Visibility comparison unavailable without activation in both fingerprints.")
  elif any(changes.visibility.values()):
    print("Visibility changed:")
    for section, refs in changes.visibility.items():
      if refs:
        print(f"  {section}: {', '.join(refs)}")
  if affected:
    print("Affected entries:")
    for file, path, value in sorted(set(affected)):
      print(f"{file}:{path}: {value}")
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("diff", help="compare two application fingerprints")
  parser.add_argument("app_dir", type=Path)
  parser.add_argument("old", type=_version)
  parser.add_argument("new", type=_version)
  parser.set_defaults(handler=_run)
