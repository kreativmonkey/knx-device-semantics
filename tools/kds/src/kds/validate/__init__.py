from collections.abc import Iterator
from pathlib import Path

from kds.activation import Activation, combine
from kds.expand import ExpandedApplication, block_activation, expand_application
from kds.fingerprint import FINGERPRINT_SUFFIX, Fingerprint
from kds.model import Block, LibraryProfileType, ModuleSlots, Profile, When
from kds.repo import AppEntry, Finding, ModuleEntry, Repo, catalog_inputs, load_repo
from kds.subset import OPENKNX, activation_manifest, record_ids, referenced_records
from kds.validate.reachability import Reachability
from kds.validate.rules_library import library_findings
from kds.validate.rules_profiles import (
  activation_proven,
  activation_reachability,
  authored_activation,
  profile_settings,
  profile_type,
  provided_blocks,
  provided_scope,
)
from kds.validate.rules_refs import (
  block_fingerprint,
  block_vocabulary,
  dpt_equivalence_findings,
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
  for file, section, items in (
    (semantics, "blocks", entry.semantics.blocks),
    (profiles, "profiles", entry.profiles.profiles),
  ):
    for i, item in enumerate(items):
      if "#" in item.id:
        yield Finding("R07", "error", file, f"{section}[{i}].id", "'#' is reserved for expansion")
  for i, block in enumerate(entry.semantics.blocks):
    yield from block_vocabulary(block, repo.vocab, semantics, f"blocks[{i}]")
    if isinstance(entry, AppEntry):
      yield from module_ref_on_device(block, semantics, f"blocks[{i}]")


def _expanded_duplicates(
  items: list[Block] | list[Profile], origins: list[tuple[Path, str]], version: str
) -> Iterator[Finding]:
  seen: dict[str, tuple[Path, str]] = {}
  for item, (file, path) in zip(items, origins, strict=True):
    if (previous := seen.get(item.id)) is not None:
      yield Finding(
        "R07",
        "error",
        file,
        f"{path}.id",
        f"Duplicate expanded ID {item.id} in version {version}; "
        f"first defined at {previous[0]}:{previous[1]}.id",
      )
    else:
      seen[item.id] = (file, path)


def _check_authored_guard(
  block: Block,
  source: When,
  fp: Fingerprint,
  origin: tuple[Path, str],
  checks: dict[tuple[Path, str], bool],
  *,
  derived: bool,
) -> None:
  if block.when is None:
    return
  file, path = origin
  visible = block_activation(block, fp) if derived else None
  inherited = 0
  if source.all is not None and block.when.all is not None:
    inherited = len(block.when.all) - len(source.all)
    if visible is not None:
      prefix = block.when.model_copy(update={"all": block.when.all[:inherited]})
      visible = combine("all", (visible, authored_activation(prefix)))
  own = (
    block.when.model_copy(update={"all": block.when.all[inherited:]})
    if inherited and block.when.all is not None
    else block.when
  )
  whole = (file, f"{path}.when")
  if checks.get(whole, True):
    checks[whole] = visible is not None and activation_proven(
      authored_activation(own), fp, when=visible
    )
  if own.all is not None:
    for index, term in enumerate(own.all):
      key = (file, f"{path}.when.all[{index}]")
      if checks.get(key, True):
        rest = authored_activation(
          own.model_copy(update={"all": own.all[:index] + own.all[index + 1 :]})
        )
        predicate = authored_activation(own.model_copy(update={"all": [term]}))
        checks[key] = visible is not None and activation_proven(
          predicate, fp, when=combine("all", (visible, rest))
        )


def _device_findings(
  repo: Repo,
  entry: AppEntry,
  types: dict[str, LibraryProfileType],
  *,
  full: bool,
  source_guards: dict[tuple[Path, str], When] | None = None,
  guard_checks: dict[tuple[Path, str], bool] | None = None,
) -> Iterator[Finding]:
  yield from version_findings(entry)
  yield from _family_findings(repo, entry)
  for index, include in enumerate(entry.application.includes):
    exceptions = 0
    for binding in include.instance_bindings.values():
      parts = binding if isinstance(binding, list) else []
      exceptions += sum(isinstance(part, str) for part in parts)
      for part in parts if parts else [binding]:
        if isinstance(part, ModuleSlots) and isinstance(part.slots, list):
          exceptions += sum(isinstance(slot, str) for slot in part.slots)
    if exceptions and include.irregular_bindings is None:
      yield Finding(
        "R23",
        "warning",
        entry.dir / "application.yaml",
        f"includes[{index}].instance_bindings",
        f"{exceptions} explicit instance selectors need an irregular_bindings reason",
      )
  for key, fingerprint in entry.fingerprints.items():
    yield from fingerprint_names(
      fingerprint, entry.dir / "fingerprints" / f"{key}{FINGERPRINT_SUFFIX}"
    )
  for version in dict.fromkeys(entry.application.versions):
    fp = entry.fingerprints.get(version)
    if fp is None:
      continue
    derived = entry.application.derived_activation
    if derived and fp.activation is None:
      yield Finding(
        "R20",
        "error",
        entry.dir / "application.yaml",
        "derived_activation",
        f"Version {version} requires an activation table in its fingerprint",
      )
    yield from include_fingerprint(entry, fp)
    expanded = expand_application(repo, entry, version)
    yield from expanded.findings
    yield from _fingerprint_scope(entry, fp, expanded, full=full)
    duplicates = [
      *_expanded_duplicates(expanded.blocks, expanded.block_origins, version),
      *_expanded_duplicates(expanded.profiles, expanded.profile_origins, version),
    ]
    if duplicates:
      yield from duplicates
      continue
    blocks = {block.id: block for block in expanded.blocks}
    reachability: dict[Activation, Reachability] = {}
    for block, (file, path) in zip(expanded.blocks, expanded.block_origins, strict=True):
      yield from block_fingerprint(
        block, fp, repo.vocab, file, path, application_semantics=entry.dir / "semantics.yaml"
      )
      if all(point.com_object in fp.ko_by_id for point in block.datapoints):
        visible = block_activation(block, fp)
        if block.when is not None:
          visible = combine(
            "all", (True if visible is None else visible, authored_activation(block.when))
          )
        if fp.activation is None and block.datapoints:
          status = Reachability.INCONCLUSIVE
        elif visible is None or visible is True:
          status = Reachability.SATISFIABLE
        else:
          if visible not in reachability:
            reachability[visible] = activation_reachability(visible, fp)
          status = reachability[visible]
        for i, dp in enumerate(block.datapoints):
          if dp.when is None or fp.activation is None:
            continue
          joint = combine(
            "all",
            (
              True if visible is None else visible,
              authored_activation(dp.when),
              fp.activation.for_ref(dp.com_object),
            ),
          )
          if joint not in reachability:
            reachability[joint] = activation_reachability(joint, fp)
          if reachability[joint] is not Reachability.SATISFIABLE:
            yield Finding(
              "R25",
              "error",
              file,
              f"{path}.datapoints[{i}]",
              f"Cannot prove {dp.point} reachable in {version}",
            )
        if status is Reachability.UNSATISFIABLE:
          yield Finding(
            "R25", "error", file, path, f"Block {block.id} is unreachable in version {version}"
          )
        elif status is Reachability.INCONCLUSIVE:
          yield Finding(
            "R25", "error", file, path, f"Reachability of {block.id} is inconclusive in {version}"
          )
        elif (
          block.channel is None
          and (channel := fp.common_channel(point.com_object for point in block.datapoints))
          is not None
        ):
          yield Finding(
            "R24",
            "error",
            file,
            f"{path}.channel",
            f"{block.id} requires channel {channel}, the common ETS placement in version {version}",
          )
      if source_guards is not None and guard_checks is not None:
        origin = (file, path)
        if (source := source_guards.get(origin)) is not None:
          _check_authored_guard(block, source, fp, origin, guard_checks, derived=derived)
    for profile, (file, path) in zip(expanded.profiles, expanded.profile_origins, strict=True):
      yield from profile_scope(profile, entry, fp, file, path)
      yield from provided_scope(profile, blocks, file, path)
      provided, findings = provided_blocks(profile, blocks, file, path)
      yield from findings
      active: list[Block] = []
      evaluated = yield from profile_settings(
        profile,
        provided,
        fp,
        file,
        path,
        derived=derived,
        application=entry.dir,
        active=active,
      )
      if evaluated:
        yield from profile_type(profile, active, types, repo.vocab, file, path)


def _fingerprint_scope(
  entry: AppEntry, fp: Fingerprint, expanded: ExpandedApplication, *, full: bool
) -> Iterator[Finding]:
  file = entry.dir / "fingerprints" / f"{fp.version}{FINGERPRINT_SUFFIX}"
  if fp.scope == "full":
    if fp.manufacturer != OPENKNX and not full:
      yield Finding(
        "R22", "error", file, "scope", "Commit a catalogue subset for this manufacturer"
      )
    return
  if fp.manufacturer == OPENKNX:
    yield Finding("R22", "error", file, "scope", "OpenKNX requires a full fingerprint")
  present = record_ids(fp)
  if entry.application.derived_activation and fp.activation is not None:
    refs = present["com_objects"] | present["parameters"]
    table = fp.activation
    if missing := refs - table.refs.keys():
      yield Finding("R22", "error", file, "activation", f"Missing activation for {min(missing)}")
      return
    if table.refs.keys() - refs or fp.activation_manifest != activation_manifest(table):
      yield Finding("R22", "error", file, "activation_manifest", "Activation manifest differs")
  required = referenced_records(expanded, fp)
  for field, selectors in required.records():
    for ref in sorted(selectors - present[field]):
      yield Finding("R22", "error", file, field, f"{ref} is absent from the committed subset")
    if not any(finding.severity == "error" for finding in expanded.findings):
      for ref in sorted(present[field] - selectors):
        yield Finding("R22", "error", file, field, f"{ref} is unused in the committed subset")


def _family_findings(repo: Repo, entry: AppEntry) -> Iterator[Finding]:
  app = entry.application
  file = entry.dir / "application.yaml"
  versions = set(app.versions)
  for index, include in enumerate(app.includes):
    for version in sorted(set(include.versions or []) - versions):
      yield Finding(
        "R03", "error", file, f"includes[{index}].versions", f"Unknown version {version}"
      )
  for index, profile in enumerate(entry.profiles.profiles):
    for version in sorted(set(profile.versions or []) - versions):
      yield Finding(
        "R03",
        "error",
        entry.dir / "profiles.yaml",
        f"profiles[{index}].versions",
        f"Unknown version {version}",
      )
  for index, adjustment in enumerate(entry.profiles.adjustments):
    for version in sorted(set(adjustment.versions or []) - versions):
      yield Finding(
        "R03",
        "error",
        entry.dir / "profiles.yaml",
        f"adjustments[{index}].versions",
        f"Unknown version {version}",
      )
  if app.family is None and not app.coverage:
    return
  family = repo.families.families.get(app.family or "")
  if family is None:
    yield Finding("R21", "error", file, "family", f"Unknown family {app.family!r}")
    return
  for version in sorted(app.coverage.keys() - versions):
    yield Finding("R21", "error", file, f"coverage.{version}", f"Unknown version {version}")
  for version in sorted(versions):
    review = app.coverage.get(version, {})
    for feature in sorted(family.features.keys() - review.keys()):
      yield Finding(
        "R21", "error", file, f"coverage.{version}.{feature}", "Feature needs a coverage status"
      )
    for feature in sorted(review.keys() - family.features.keys()):
      yield Finding("R21", "error", file, f"coverage.{version}.{feature}", "Unknown family feature")


def _module_profiles(
  repo: Repo, module: ModuleEntry, types: dict[str, LibraryProfileType]
) -> Iterator[Finding]:
  file = module.dir / "profiles.yaml"
  if module.profiles.adjustments:
    yield Finding(
      "R07", "error", file, "adjustments", "Profile adjustments belong to an application"
    )
  blocks = {block.id: block for block in module.semantics.blocks}
  for i, profile in enumerate(module.profiles.profiles):
    path = f"profiles[{i}]"
    provided, findings = provided_blocks(profile, blocks, file, path)
    yield from findings
    yield from profile_type(profile, provided, types, repo.vocab, file, path)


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


def validate_repo(repo: Repo, root: Path, *, full: bool = False) -> list[Finding]:
  types = {kind.id: kind for kind in repo.library.profile_types}
  source_guards = {
    (entry.dir / "semantics.yaml", f"blocks[{index}]"): block.when
    for entry in [*repo.applications.values(), *repo.modules.values()]
    for index, block in enumerate(entry.semantics.blocks)
    if block.when is not None
  }
  guard_checks: dict[tuple[Path, str], bool] = {}
  findings = [*repo.findings, *schema_text_findings(repo.schema_failures)]
  for entry in repo.applications.values():
    findings.extend(_source_findings(entry, repo))
    findings.extend(
      _device_findings(
        repo, entry, types, full=full, source_guards=source_guards, guard_checks=guard_checks
      )
    )
  for (file, path), redundant in guard_checks.items():
    entire_guard = path.split(".all[", 1)[0]
    if redundant and (entire_guard == path or not guard_checks.get((file, entire_guard), False)):
      findings.append(Finding("R20", "warning", file, path, "Redundant in every expansion"))
  for module in repo.modules.values():
    findings.extend(_source_findings(module, repo))
    findings.extend(_module_profiles(repo, module, types))
  findings.extend(_release_keys(repo))
  findings.extend(dpt_equivalence_findings(repo.vocab, root))
  findings.extend(library_findings(repo, root))
  return sorted(set(findings), key=lambda f: (f.file, f.yaml_path, f.rule, f.severity, f.message))


def validate(root: Path, paths: list[Path] | None = None, *, full: bool = False) -> list[Finding]:
  if root.name == "examples" and any(root.glob("*/*/application.yaml")):
    paths = [(root / path).resolve() for path in paths or [Path(".")]]
    root = root.parent
  findings = validate_repo(load_repo(root, full=full), root, full=full)
  if paths is not None:
    scope = [(root / path).resolve() for path in paths]
    inputs = catalog_inputs(root)
    findings = [
      item for item in findings if any(item.file.resolve().is_relative_to(p) for p in scope)
    ]
    for path in scope:
      if not path.exists():
        findings.append(Finding("R01", "error", path, "$", "Validation path does not exist"))
      elif not any(file.is_relative_to(path) for file in inputs):
        findings.append(Finding("R01", "error", path, "$", "Validation path has no catalog inputs"))
  return findings
