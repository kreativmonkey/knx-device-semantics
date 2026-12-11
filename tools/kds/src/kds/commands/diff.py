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
from kds.expand import expand_application, module_instance_id, module_instances, render_instance
from kds.fingerprint import FINGERPRINT_SUFFIX, Fingerprint, load_fingerprint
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
  expanded = expand_application(repo, entry, old.version)
  source_prerequisites = {
    (module.dir / "profiles.yaml", f"profiles[{i}]"): len(profile.prerequisites)
    for module in repo.modules.values()
    for i, profile in enumerate(module.profiles.profiles)
  }
  for records, origins in (
    (expanded.blocks, expanded.block_origins),
    (expanded.profiles, expanded.profile_origins),
  ):
    for record, (file, base) in zip(records, origins, strict=True):
      if file.parent != absolute:
        document = record.model_dump(by_alias=True, exclude_none=True)
        if (count := source_prerequisites.get((file, base))) is not None:
          document["prerequisites"] = document["prerequisites"][:count]
        yield from ((file, path, value) for path, value in _affected(document, removed, base))
  removed_instances = {module.id for module in old.module_defs} - {
    module.id for module in new.module_defs
  }
  file = directory / "application.yaml"
  for index, include in enumerate(entry.application.includes):
    base = f"includes[{index}]"
    parameters = {
      f"profile_prerequisites[{i}].param": condition.param
      for i, condition in enumerate(include.profile_prerequisites)
    }
    parameters.update(
      {f"parameter_bindings.{key}": value for key, value in include.parameter_bindings.items()}
    )
    if include.instance_count_param is not None:
      parameters["instance_count_param"] = include.instance_count_param
    for instance in module_instances(include):
      if include.addressing == "module_def" and include.module_def is not None:
        identifier = module_instance_id(include.module_def, instance)
        if identifier in removed_instances:
          yield file, f"{base}.module_def", identifier
      for path, selector in parameters.items():
        param = render_instance(selector, instance)
        if param in removed["parameters"]:
          yield file, f"{base}.{path}", param


def _run(args: Namespace) -> int:
  directory = cast(Path, args.app_dir)
  fingerprints = directory / "fingerprints"
  affected: list[tuple[Path, str, str]] = []
  try:
    old = load_fingerprint(fingerprints / f"{args.old}{FINGERPRINT_SUFFIX}")
    new = load_fingerprint(fingerprints / f"{args.new}{FINGERPRINT_SUFFIX}")
    changes = diff_fingerprints(old, new)
    removed = {key: set(items) for key, items in changes.removed.items()}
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
