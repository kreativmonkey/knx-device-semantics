import re
from collections.abc import Iterator
from difflib import SequenceMatcher
from pathlib import Path

from kds.model import Point
from kds.repo import Finding, Repo
from kds.validate.rules_refs import duplicate_ids
from kds.vocab import Vocab

_KEBAB = r"[a-z0-9]+(?:-[a-z0-9]+)*"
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
      for function in [block.function, *block.alternative_functions]:
        vocab.update(repo.vocab.function_chain(function))
    for profile in entry.profiles.profiles:
      library.add(profile.implements)
  return vocab, library


def library_findings(repo: Repo, root: Path) -> Iterator[Finding]:
  functions_file = root / "vocab/functions.yaml"
  library_file = root / "library/profiles.yaml"
  function_uses, profile_uses = _used_entries(repo, root)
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
  for i, fn in enumerate(repo.vocab.functions):
    if check_usage and fn.id not in function_uses:
      yield Finding("R10", "error", functions_file, f"[{i}]", f"Unused function {fn.id}")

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
      fn = repo.vocab.function(entry.function)
      if fn is None:
        yield Finding("R04", "error", library_file, where, f"Unknown function {entry.function}")
      else:
        for k, point in enumerate(entry.points):
          if point not in fn.points:
            yield Finding(
              "R04", "error", library_file, f"{where}.points[{k}]", f"Unknown point {point}"
            )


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
    for j, point in enumerate(fn.points):
      if not isinstance(point, Point):
        continue
      fields = {"id": point.id, "name": point.name}
      fields.update(
        {
          f"translations.{lang}.name": text.name
          for lang, text in point.translations.items()
          if text.name
        }
      )
      for field, value in fields.items():
        if _branded(value, names, acronyms):
          yield Finding(
            "R11", "error", file, f"{key}.points[{j}].{field}", "Point is product-specific"
          )
    if error := vocab.resolution_error(fn.id):
      yield Finding("R04" if error.startswith("Unknown") else "R27", "error", file, key, error)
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
