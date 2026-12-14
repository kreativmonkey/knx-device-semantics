import re
from collections.abc import Iterator
from pathlib import Path

from kds.appdata import parse_app_id
from kds.expand import module_instance_id, module_instances
from kds.fingerprint import FINGERPRINT_SUFFIX, Fingerprint, ParameterFingerprint
from kds.model import Block, Profile
from kds.repo import AppEntry, Finding
from kds.vocab import Vocab


def dpt_numbers(dpts: set[str]) -> set[tuple[int, int | None]]:
  return {
    (int(match[1]), int(match[2]) if match[2] is not None else None)
    for dpt in dpts
    if (match := re.fullmatch(r"(?:DPS?T-)?(\d+)(?:[-.](\d+))?", dpt, re.IGNORECASE))
  }


def main_dpts(dpts: set[str]) -> set[int]:
  return {main for main, _ in dpt_numbers(dpts)}


def _subtype_mismatch(actual: set[str], expected: set[str], equivalents: set[str]) -> bool:
  recorded, supported = dpt_numbers(actual), dpt_numbers(expected)
  common = {main for main, _ in recorded} & {main for main, _ in supported}
  supported |= dpt_numbers(equivalents)
  for main in common:
    found = {subtype for number, subtype in recorded if number == main}
    allowed = {subtype for number, subtype in supported if number == main}
    # A generic type token often accompanies an explicit subtype in ETS.
    found.discard(None)
    allowed.discard(None)
    if not found or not allowed or found & allowed:
      return False
  return bool(common)


def dpt_equivalence_findings(vocab: Vocab, root: Path) -> Iterator[Finding]:
  file = root / "vocab/dpt-equivalences.yaml"
  seen: set[tuple[str, str, str, str]] = set()
  for index, entry in enumerate(vocab.equivalences):
    base = f"equivalences[{index}]"
    if vocab.role(entry.role) is None:
      yield Finding("R04", "error", file, f"{base}.role", f"Unknown role {entry.role}")
      continue
    expected = main_dpts(vocab.dpts_for_role(entry.role))
    for i, dpt in enumerate(entry.dpts):
      path = f"{base}.dpts[{i}]"
      for context, refs in entry.contexts.items():
        for ref in refs:
          key = context, entry.role, ref, dpt
          if key in seen:
            yield Finding(
              "R07", "error", file, path, f"Duplicate equivalence for {entry.role} on {ref}"
            )
          seen.add(key)
      if not main_dpts({dpt}) <= expected:
        yield Finding(
          "R05", "error", file, path, f"DPT {dpt} has the wrong main type for {entry.role}"
        )


def allowed_value(parameter: ParameterFingerprint, value: int) -> bool:
  if parameter.kind == "enum":
    return value in (parameter.values or [])
  return (
    parameter.kind == "number"
    and (parameter.minimum is None or value >= parameter.minimum)
    and (parameter.maximum is None or value <= parameter.maximum)
  )


def duplicate_ids(ids: list[str], file: Path, key: str) -> Iterator[Finding]:
  seen: set[str] = set()
  for i, identifier in enumerate(ids):
    if identifier in seen:
      yield Finding("R07", "error", file, f"{key}[{i}].id", f"Duplicate ID {identifier}")
    seen.add(identifier)


def _identity(entry: AppEntry, key: str, fp: Fingerprint, file: Path) -> Iterator[Finding]:
  try:
    given = parse_app_id(fp.application_id)
  except ValueError as error:
    yield Finding("R01", "error", file, "application_id", str(error))
    return
  if given.hash != fp.hash:
    yield Finding(
      "R15",
      "error",
      file,
      "hash",
      f"Version {fp.version} has conflicting hashes {given.hash} and {fp.hash}",
    )
  app = entry.application
  if (fp.manufacturer, fp.application_number, fp.version) != (
    app.manufacturer,
    app.application_number,
    key,
  ) or (given.manufacturer, given.number, given.version) != (
    fp.manufacturer,
    fp.application_number,
    fp.version,
  ):
    yield Finding(
      "R03",
      "error",
      file,
      "application_id",
      "Fingerprint identity disagrees with the application or filename",
    )


def version_findings(entry: AppEntry) -> Iterator[Finding]:
  file = entry.dir / "application.yaml"
  app = entry.application
  expected = f"{app.application_number}-{app.variant}"
  if entry.dir.parent.name != app.manufacturer or entry.dir.name != expected:
    yield Finding(
      "R03",
      "error",
      file,
      "$",
      f"Expected application directory {app.manufacturer}/{expected}",
    )
  versions = entry.application.versions
  if len(set(versions)) != len(versions):
    yield Finding("R03", "error", file, "versions", "Application versions must be unique")
  for i, version in enumerate(versions):
    if version not in entry.fingerprints:
      yield Finding("R03", "error", file, f"versions[{i}]", f"Missing fingerprint for {version}")
  for version, compatible in app.compatible_build_hashes.items():
    path = f"compatible_build_hashes.{version}"
    if version not in versions:
      yield Finding("R03", "error", file, path, f"Version {version} is not listed")
    fingerprint = entry.fingerprints.get(version)
    for build_hash, evidence in compatible.items():
      if (
        fingerprint is not None
        and version not in entry.local_versions
        and build_hash == fingerprint.hash
      ):
        yield Finding(
          "R15", "error", file, f"{path}.{build_hash}", f"Duplicate build hash {build_hash}"
        )
      if (
        fingerprint is not None
        and version not in entry.local_versions
        and evidence.fingerprint_sha256 != fingerprint.sha256
      ):
        yield Finding(
          "R15",
          "error",
          file,
          f"{path}.{build_hash}",
          "Compatibility evidence does not match the canonical fingerprint",
        )
  hashes: dict[str, str] = {}
  for key, fp in entry.fingerprints.items():
    fp_file = entry.dir / "fingerprints" / f"{key}{FINGERPRINT_SUFFIX}"
    if key not in versions:
      yield Finding("R03", "error", fp_file, "version", f"Fingerprint {key} has no listed version")
    previous = hashes.setdefault(fp.version, fp.hash)
    if previous != fp.hash:
      yield Finding(
        "R15",
        "error",
        fp_file,
        "hash",
        f"Version {fp.version} has conflicting hashes {previous} and {fp.hash}",
      )
    yield from _identity(entry, key, fp, fp_file)


def block_vocabulary(block: Block, vocab: Vocab, file: Path, path: str) -> Iterator[Finding]:
  kind = vocab.block(block.block)
  if kind is None:
    yield Finding("R04", "error", file, f"{path}.block", f"Unknown block {block.block}")
  for i, ft in enumerate(block.function_types):
    if vocab.function_type(ft) is None:
      yield Finding(
        "R04", "error", file, f"{path}.function_types[{i}]", f"Unknown function type {ft}"
      )
  for i, dp in enumerate(block.datapoints):
    key = f"{path}.datapoints[{i}].role"
    if vocab.role(dp.role) is None:
      yield Finding("R04", "error", file, key, f"Unknown role {dp.role}")
    elif kind is not None and block.block.startswith("XFB-") and dp.role not in kind["roles"]:
      yield Finding("R18", "error", file, key, f"{dp.role} is not listed by {block.block}")
  for i, mapping in enumerate(block.parameters):
    if vocab.property(mapping.property) is None:
      yield Finding(
        "R04",
        "error",
        file,
        f"{path}.parameters[{i}].property",
        f"Unknown property {mapping.property}",
      )


def _missing(file: Path, path: str, kind: str, identifier: str, version: str) -> Finding:
  return Finding("R02", "error", file, path, f"Unknown {kind} {identifier} in version {version}")


def block_fingerprint(
  block: Block,
  fp: Fingerprint,
  vocab: Vocab,
  file: Path,
  path: str,
  *,
  application_semantics: Path | None = None,
) -> Iterator[Finding]:
  version = fp.version
  source = "/".join(file.parts[-4:])
  application_source = (
    "/".join(application_semantics.parts[-4:]) if application_semantics else source
  )
  if block.channel is not None and block.channel not in fp.channel_ids:
    yield _missing(file, f"{path}.channel", "channel", block.channel, version)
  if (
    block.channel is None
    and (channel := fp.common_channel(point.com_object for point in block.datapoints)) is not None
  ):
    yield Finding(
      "R24",
      "error",
      file,
      f"{path}.channel",
      f"{block.id} requires channel {channel}, the common ETS placement in version {version}",
    )
  for i, datapoint in enumerate(block.datapoints):
    key = f"{path}.datapoints[{i}].com_object"
    function_types = None if datapoint.role.startswith("XDR-") else block.function_types or None
    if (
      function_types is not None
      and vocab.role(datapoint.role) is not None
      and any(vocab.function_type(ft) is not None for ft in function_types)
      and not vocab.function_points_for_role(datapoint.role, function_types)
    ):
      yield Finding(
        "R05",
        "error",
        file,
        f"{path}.datapoints[{i}].role",
        f"{datapoint.role} has no FunctionPoint in {', '.join(function_types)} "
        f"in version {version}",
      )
      continue
    ko = fp.ko_by_id.get(datapoint.com_object)
    if (
      ko is not None
      and (channels := fp.memberships.get(ko.id))
      and block.channel is not None
      and block.channel not in channels
    ):
      yield Finding(
        "R24",
        "error",
        file,
        key,
        f"{block.id} uses {ko.id} in {block.channel}, placed in {', '.join(channels)} "
        f"in version {version}",
      )
    if ko is None:
      yield _missing(file, key, "communication object", datapoint.com_object, version)
    elif ko.dpt is not None and vocab.role(datapoint.role) is not None:
      actual, expected = set(ko.dpt.split()), vocab.dpts_for_role(datapoint.role, function_types)
      if not main_dpts(actual) & main_dpts(expected):
        yield Finding(
          "R05",
          "error",
          file,
          key,
          f"DPT {ko.dpt} on {ko.id} is incompatible with {datapoint.role} in version {version}",
        )
      elif _subtype_mismatch(
        actual,
        expected,
        vocab.equivalent_dpts(source, block.id, datapoint.role, ko.id)
        | (
          vocab.equivalent_dpts(application_source, block.id, datapoint.role, ko.id)
          if application_source != source
          else set()
        ),
      ):
        yield Finding(
          "R05",
          "warning",
          file,
          key,
          f"DPT subtype {ko.dpt} on {ko.id} differs from {datapoint.role} in version {version}",
        )
  for i, mapping in enumerate(block.parameters):
    key = f"{path}.parameters[{i}]"
    parameter = fp.param_by_id.get(mapping.param)
    if parameter is None:
      yield _missing(file, f"{key}.param", "parameter", mapping.param, version)
    elif mapping.map is not None:
      for value in mapping.map:
        if not allowed_value(parameter, value):
          yield Finding(
            "R06",
            "error",
            file,
            f"{key}.map[{value}]",
            f"Value {value} is outside the domain of {parameter.id} in version {version}",
          )

  if block.when is not None:
    mode = "all" if block.when.all is not None else "any"
    for i, condition in enumerate(block.when.all or block.when.any or []):
      if condition.param not in fp.param_by_id:
        key = f"{path}.when.{mode}[{i}].param"
        yield _missing(file, key, "parameter", condition.param, version)
        yield Finding(
          "R07",
          "error",
          file,
          key,
          f"Condition references missing parameter {condition.param} in version {version}",
        )


def include_fingerprint(entry: AppEntry, fp: Fingerprint) -> Iterator[Finding]:
  ids = {module.id for module in fp.module_defs}
  file = entry.dir / "application.yaml"
  for i, include in enumerate(entry.application.includes):
    if include.versions is not None and fp.version not in include.versions:
      continue
    if include.addressing != "module_def" or include.module_def is None:
      continue
    for instance in module_instances(include):
      try:
        identity = module_instance_id(include, instance)
      except ValueError:
        continue  # Expansion reports the invalid template.
      if identity not in ids:
        yield _missing(file, f"includes[{i}].module_def", "module instance", identity, fp.version)


def profile_scope(
  profile: Profile, entry: AppEntry, fp: Fingerprint, file: Path, path: str
) -> Iterator[Finding]:
  scope = profile.scope
  if scope.channel is not None and scope.channel not in fp.channel_ids:
    yield _missing(file, f"{path}.scope.channel", "channel", scope.channel, fp.version)
  if scope.module is not None and not any(
    include.scope_id == scope.module
    and scope.instance in module_instances(include)
    and (include.versions is None or fp.version in include.versions)
    for include in entry.application.includes
  ):
    yield _missing(
      file, f"{path}.scope", "module instance", f"{scope.module}#{scope.instance}", fp.version
    )


def module_ref_on_device(block: Block, file: Path, path: str) -> Iterator[Finding]:
  for i, point in enumerate(block.datapoints):
    if point.ref is not None:
      yield Finding(
        "R16", "error", file, f"{path}.datapoints[{i}].ref", "Ref selectors belong in module files"
      )
