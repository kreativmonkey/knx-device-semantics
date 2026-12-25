import re
from collections.abc import Iterator
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

from kds.model import Function, Point
from kds.repo import Finding, Repo
from kds.validate.rules_refs import dpt_numbers, duplicate_ids
from kds.vocab import Vocab, VocabEntry

_KEBAB = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_EXTENSION_IDS = {
  "roles": (r"XDR-[A-Z][A-Za-z0-9]*", "DR-"),
  "blocks": (r"XFB-[A-Z][A-Za-z0-9]*", "FB-"),
  "properties": (rf"XPID-{_KEBAB}", "PID-"),
}
_PROFILE_ID = re.compile(rf"{_KEBAB}(?:\.{_KEBAB})+")


def _normalized(text: str) -> str:
  return "".join(char for char in text.casefold() if char.isalnum())


def _branded(text: str, names: set[str], acronyms: set[str]) -> bool:
  words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
  return (
    bool(re.search(r"M-[0-9A-F]{4}", text, re.IGNORECASE))
    or any(name in _normalized(text) for name in names)
    or bool(acronyms.intersection(re.findall(r"[a-z0-9]+", words.casefold())))
  )


def _used_entries(repo: Repo, root: Path) -> tuple[set[str], set[str]]:
  vocab: set[str] = set()
  library: set[str] = set()
  devices = [
    entry for entry in repo.applications.values() if entry.dir.is_relative_to(root / "devices")
  ]
  for entry in [*devices, *repo.modules.values()]:
    for block in entry.semantics.blocks:
      vocab.add(block.block)
      vocab.update(point.role for point in block.datapoints)
      vocab.update(mapping.property for mapping in block.parameters)
    for profile in entry.profiles.profiles:
      library.add(profile.implements)
      vocab.update(setting.property for setting in profile.set if setting.property is not None)
  return vocab, library


def _duplicates(repo: Repo, file: Path) -> Iterator[Finding]:
  roles = repo.vocab.extensions.get("roles", [])
  standards = repo.vocab.standard.get("datapoint_roles", [])
  for i, role in enumerate(roles):
    dpts = dpt_numbers(repo.vocab.dpts_for_role(role["id"]))
    for other in [*standards, *roles[:i]]:
      other_dpts = dpt_numbers(repo.vocab.dpts_for_role(other["id"]))
      name, other_name = _normalized(role["name"]), _normalized(other["name"])
      key = f"roles[{i}].name"
      if other["id"].startswith("DR-") and name == other_name and dpts and dpts == other_dpts:
        yield Finding(
          "R12", "error", file, key, f"Role {role['id']} duplicates standard role {other['id']}"
        )
      elif (
        {main for main, _ in dpts} & {main for main, _ in other_dpts}
        and SequenceMatcher(None, name, other_name).ratio() >= 0.8
        and other["id"] not in role.get("distinct_from", {})
        and role["id"] not in other.get("distinct_from", {})
      ):
        yield Finding(
          "R12", "warning", file, key, f"Role {role['id']} resembles {other['id']} and shares a DPT"
        )

  blocks = repo.vocab.extensions.get("blocks", [])
  for (i, first), (_, second) in combinations(enumerate(blocks), 2):
    if (
      set(first["roles"]) == set(second["roles"])
      and second["id"] not in first.get("distinct_from", {})
      and first["id"] not in second.get("distinct_from", {})
    ):
      yield Finding(
        "R12",
        "warning",
        file,
        f"blocks[{i}].roles",
        f"Blocks {first['id']} and {second['id']} declare the same roles",
      )


def _extension_fields(
  repo: Repo,
  section: str,
  entry: VocabEntry,
  names: set[str],
  acronyms: set[str],
  file: Path,
  key: str,
) -> Iterator[Finding]:
  id_pattern, prefix = _EXTENSION_IDS[section]
  identifier: str = entry["id"]
  if not re.fullmatch(id_pattern, identifier) or _branded(identifier, names, acronyms):
    yield Finding("R11", "error", file, f"{key}.id", f"Invalid generic extension ID {identifier}")
  if _branded(entry["name"], names, acronyms):
    yield Finding(
      "R11", "error", file, f"{key}.name", "Extension name contains a manufacturer or product name"
    )
  if section == "blocks":
    for i, role in enumerate(entry["roles"]):
      if repo.vocab.role(role) is None:
        yield Finding("R04", "error", file, f"{key}.roles[{i}]", f"Unknown role {role}")
  candidate: str | None = entry.get("standard_candidate")
  lookup = {
    "roles": repo.vocab.role,
    "blocks": repo.vocab.block,
    "properties": repo.vocab.property,
  }[section]
  if candidate is not None and (not candidate.startswith(prefix) or lookup(candidate) is None):
    yield Finding(
      "R04", "error", file, f"{key}.standard_candidate", f"Unknown standard candidate {candidate}"
    )


def library_findings(repo: Repo, root: Path) -> Iterator[Finding]:
  extensions_file = root / "vocab/extensions.yaml"
  library_file = root / "library/profiles.yaml"
  extension_uses, profile_uses = _used_entries(repo, root)
  check_usage = not any(item.rule == "R01" for item in repo.findings)
  names = {_normalized(entry.application.name) for entry in repo.applications.values()} - {""}
  brands: list[str] = [entry["name"] for entry in repo.vocab.standard.get("manufacturers", [])]
  names.update(_normalized(brand) for brand in brands if _normalized(brand))
  acronyms = {
    first.casefold()
    for brand in brands
    if (first := brand.partition(" ")[0]).isupper() and len(first) >= 3
  }
  yield from _function_findings(repo.vocab, root / "vocab/functions.yaml", names, acronyms)
  for section, entries in repo.vocab.extensions.items():
    yield from duplicate_ids([entry["id"] for entry in entries], extensions_file, section)
    for i, entry in enumerate(entries):
      key = f"{section}[{i}]"
      yield from _extension_fields(repo, section, entry, names, acronyms, extensions_file, key)
      if check_usage and entry["id"] not in extension_uses:
        yield Finding("R10", "error", extensions_file, key, f"Unused extension {entry['id']}")

  types = repo.library.profile_types
  yield from duplicate_ids([kind.id for kind in types], library_file, "profile_types")
  for i, kind in enumerate(types):
    key = f"profile_types[{i}]"
    if check_usage and kind.id not in profile_uses:
      yield Finding("R10", "error", library_file, key, f"Unused profile type {kind.id}")
    if not _PROFILE_ID.fullmatch(kind.id) or _branded(kind.id, names, acronyms):
      yield Finding("R11", "error", library_file, f"{key}.id", f"Invalid profile type ID {kind.id}")
    if _branded(kind.title, names, acronyms):
      yield Finding(
        "R11", "error", library_file, f"{key}.title", "Profile type title is product-specific"
      )
    for j, entry in enumerate(kind.requires):
      where = f"{key}.requires[{j}]"
      if repo.vocab.block(entry.block) is None:
        yield Finding(
          "R04", "error", library_file, f"{where}.block", f"Unknown block {entry.block}"
        )
      for k, role in enumerate(entry.roles):
        if repo.vocab.role(role) is None:
          yield Finding("R04", "error", library_file, f"{where}.roles[{k}]", f"Unknown role {role}")
  yield from _duplicates(repo, extensions_file)


def _inheritance(vocab: Vocab, fn: Function, file: Path, key: str) -> Iterator[Finding]:
  chain = vocab.function_chain(fn.id)
  if chain and vocab.function(chain[-1]) is None:
    if fn.extends and fn.extends not in chain:
      yield Finding("R04", "error", file, key + ".extends", f"Unknown function {fn.extends}")
    elif fn.extends and fn.id in vocab.function_chain(fn.extends):
      yield Finding("R27", "error", file, key + ".extends", "Function inheritance cycle")
    return
  parent = vocab.function(fn.extends) if fn.extends else None
  seen: set[str] = set()
  for i, point in enumerate(fn.points):
    inherited = parent.points.get(point.id) if parent else None
    path = f"{key}.points[{i}]"
    if point.id in seen:
      yield Finding("R27", "error", file, path, f"Duplicate point {point.id}")
    seen.add(point.id)
    if isinstance(point, Point):
      if inherited:
        yield Finding("R27", "error", file, path, f"Redefines inherited point {point.id}")
    elif not inherited or not (point.dpt or point.senders):
      yield Finding("R27", "error", file, path, f"Invalid restriction on {point.id}")
    elif (point.dpt and not set(point.dpt) <= set(inherited.dpt)) or (
      point.senders == "many" and inherited.senders == "one"
    ):
      yield Finding("R27", "error", file, path, f"Restriction widens {point.id}")


def _function_findings(
  vocab: Vocab, file: Path, names: set[str], acronyms: set[str]
) -> Iterator[Finding]:
  yield from duplicate_ids([fn.id for fn in vocab.functions], file, "$")
  blocks: dict[tuple[str, str], str] = {}
  dpts: dict[str, set[str]] = {}
  for i, fn in enumerate(vocab.functions):
    key = f"[{i}]"
    if (
      not re.fullmatch(rf"{_KEBAB}\.{_KEBAB}", fn.id)
      or fn.id.partition(".")[0] not in vocab.domains
      or _branded(fn.id, names, acronyms)
      or _branded(fn.name, names, acronyms)
    ):
      yield Finding("R11", "error", file, key, f"Invalid generic function {fn.id} or name")
    yield from _inheritance(vocab, fn, file, key)
    ft = fn.standard.function_type
    if ft is not None and vocab.function_type(ft) is None:
      yield Finding(
        "R04", "error", file, key + ".standard.function_type", f"Unknown function type {ft}"
      )
    for side, fb in (("actuator", fn.standard.actuator), ("control", fn.standard.control)):
      if fb is None:
        continue
      path = f"{key}.standard.{side}"
      if not fb.startswith("FB-") or vocab.block(fb) is None:
        yield Finding("R04", "error", file, path, f"Unknown standard block {fb}")
      if (side, fb) in blocks:
        yield Finding("R12", "error", file, path, f"{fb} already mapped by {blocks[side, fb]}")
      blocks[side, fb] = fn.id
    resolved = vocab.function(fn.id)
    if not resolved:
      continue
    roles: set[str] = set()
    dpts[fn.id] = {d for p in resolved.points.values() for d in p.dpt}
    for point in resolved.points.values():
      role = point.standard
      if role is None:
        continue
      path = key + ".points"
      if not role.startswith("DR-") or vocab.role(role) is None:
        yield Finding("R04", "error", file, path, f"Unknown standard role {role}")
      if role in roles:
        yield Finding("R12", "error", file, path, f"Duplicate standard role {role}")
      roles.add(role)
      required = vocab.dpts_for_role(role, [ft] if ft else None)
      if not required.issubset(point.dpt):
        yield Finding("R04", "error", file, path, f"{point.id} omits standard DPT for {role}")
    for other in vocab.functions[:i]:
      a, b = _normalized(fn.name), _normalized(other.name)
      if a == b:
        yield Finding("R12", "error", file, key + ".name", f"Duplicate name of {other.id}")
      elif (
        fn.id not in other.distinct_from
        and other.id not in fn.distinct_from
        and dpts[fn.id].intersection(dpts.get(other.id, ()))
        and SequenceMatcher(None, a, b).ratio() >= 0.8
      ):
        yield Finding("R12", "warning", file, key + ".name", f"{fn.id} resembles {other.id}")
