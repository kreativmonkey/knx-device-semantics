from collections.abc import Iterator
from pathlib import Path
from typing import Literal

from kds.expand import expand_application, module_instances, render_instance
from kds.fingerprint import FINGERPRINT_SUFFIX
from kds.model import LibraryProfileType
from kds.repo import AppEntry, Finding, ModuleEntry, Repo, load_repo
from kds.validate.rules_library import library_findings
from kds.validate.rules_profiles import (
  profile_properties,
  profile_settings,
  profile_type,
  provided_blocks,
  provided_scope,
)
from kds.validate.rules_refs import (
  block_fingerprint,
  block_vocabulary,
  duplicate_ids,
  include_fingerprint,
  module_ref_on_device,
  profile_scope,
  version_findings,
)
from kds.validate.rules_text import documentation_sources, fingerprint_names, schema_text_findings

__all__ = ["Finding", "validate"]


def _source_findings(entry: AppEntry | ModuleEntry, repo: Repo) -> Iterator[Finding]:
  semantics, profiles = entry.dir / "semantics.yaml", entry.dir / "profiles.yaml"
  yield from documentation_sources(entry)
  yield from duplicate_ids([b.id for b in entry.semantics.blocks], semantics, "blocks")
  yield from duplicate_ids([p.id for p in entry.profiles.profiles], profiles, "profiles")
  for i, block in enumerate(entry.semantics.blocks):
    yield from block_vocabulary(block, repo.vocab, semantics, f"blocks[{i}]")
    if isinstance(entry, AppEntry):
      yield from module_ref_on_device(block, semantics, f"blocks[{i}]")
  for i, profile in enumerate(entry.profiles.profiles):
    yield from profile_properties(profile, repo.vocab, profiles, f"profiles[{i}]")


def _location(
  repo: Repo, entry: AppEntry, identifier: str, index: int, section: Literal["blocks", "profiles"]
) -> tuple[Path, str]:
  file = "semantics.yaml" if section == "blocks" else "profiles.yaml"
  direct_count = len(entry.semantics.blocks if section == "blocks" else entry.profiles.profiles)
  if index < direct_count:
    return entry.dir / file, f"{section}[{index}]"
  module_id, _, relative = identifier.partition("#")
  instance, _, local_id = relative.partition("/")
  ordinal = int(instance)
  include = next(
    include
    for include in entry.application.includes
    if include.scope_id == module_id and ordinal in module_instances(include)
  )
  module = repo.modules[include.module]
  items = module.semantics.blocks if section == "blocks" else module.profiles.profiles
  source = next(i for i, item in enumerate(items) if render_instance(item.id, ordinal) == local_id)
  return module.dir / file, f"{section}[{source}]"


def _device_findings(
  repo: Repo, entry: AppEntry, types: dict[str, LibraryProfileType]
) -> Iterator[Finding]:
  yield from version_findings(entry)
  for key, fingerprint in entry.fingerprints.items():
    yield from fingerprint_names(
      fingerprint, entry.dir / "fingerprints" / f"{key}{FINGERPRINT_SUFFIX}"
    )
  for version in dict.fromkeys(entry.application.versions):
    fp = entry.fingerprints.get(version)
    if fp is None:
      continue
    yield from include_fingerprint(entry, fp)
    expanded = expand_application(repo, entry, version)
    yield from expanded.findings
    blocks = {block.id: block for block in expanded.blocks}
    for i, block in enumerate(expanded.blocks):
      file, path = _location(repo, entry, block.id, i, "blocks")
      yield from block_fingerprint(block, fp, repo.vocab, file, path)
    for i, profile in enumerate(expanded.profiles):
      file, path = _location(repo, entry, profile.id, i, "profiles")
      yield from profile_scope(profile, entry, fp, file, path)
      yield from provided_scope(profile, blocks, file, path)
      provided, findings = provided_blocks(profile, blocks, file, path)
      yield from findings
      yield from profile_type(profile, provided, types, file, path)
      yield from profile_settings(profile, provided, expanded.blocks, fp, file, path)


def _module_profiles(
  module: ModuleEntry, types: dict[str, LibraryProfileType]
) -> Iterator[Finding]:
  file = module.dir / "profiles.yaml"
  blocks = {block.id: block for block in module.semantics.blocks}
  for i, profile in enumerate(module.profiles.profiles):
    path = f"profiles[{i}]"
    provided, findings = provided_blocks(profile, blocks, file, path)
    yield from findings
    yield from profile_type(profile, provided, types, file, path)


def _release_keys(repo: Repo) -> Iterator[Finding]:
  seen: dict[tuple[str, str, str], tuple[str, Path]] = {}
  for entry in repo.applications.values():
    for version, fp in entry.fingerprints.items():
      identity = (entry.application.manufacturer, entry.application.application_number, version)
      path = entry.dir / "fingerprints" / f"{version}{FINGERPRINT_SUFFIX}"
      old, previous = seen.setdefault(identity, (fp.hash, path))
      if previous != path:
        if old != fp.hash:
          yield Finding(
            "R15",
            "error",
            path,
            "hash",
            f"Version {version} has conflicting hashes {old} and {fp.hash} in {previous}",
          )
        else:
          yield Finding(
            "R03", "error", path, "version", f"Version {version} is already covered by {previous}"
          )


def validate_repo(repo: Repo, root: Path) -> list[Finding]:
  types = {kind.id: kind for kind in repo.library.profile_types}
  findings = [*repo.findings, *schema_text_findings(repo.schema_failures)]
  for entry in repo.applications.values():
    findings.extend(_source_findings(entry, repo))
    findings.extend(_device_findings(repo, entry, types))
  for module in repo.modules.values():
    findings.extend(_source_findings(module, repo))
    findings.extend(_module_profiles(module, types))
  findings.extend(_release_keys(repo))
  findings.extend(library_findings(repo, root))
  return sorted(set(findings), key=lambda f: (f.file, f.yaml_path, f.rule, f.severity, f.message))


def validate(root: Path, paths: list[Path] | None = None) -> list[Finding]:
  if root.name == "examples" and any(root.glob("*/*/application.yaml")):
    paths = [(root / path).resolve() for path in paths or [Path(".")]]
    root = root.parent
  findings = validate_repo(load_repo(root), root)
  if paths is not None:
    scope = [(root / path).resolve() for path in paths]
    findings = [
      item for item in findings if any(item.file.resolve().is_relative_to(p) for p in scope)
    ]
  return findings
