from collections import defaultdict
from collections.abc import Iterable
from enum import StrEnum
from math import ceil, floor

from kds.activation import Activation, activation_parameters, combine
from kds.fingerprint import Fingerprint


class Reachability(StrEnum):
  SATISFIABLE = "satisfiable"
  UNSATISFIABLE = "unsatisfiable"
  INCONCLUSIVE = "inconclusive"


def interval_cuts(guards: Iterable[Activation]) -> dict[str, set[int]]:
  cuts: dict[str, set[int]] = defaultdict(set)
  seen: set[int] = set()
  pending = list(guards)
  while pending:
    atom = pending.pop()
    if isinstance(atom, bool) or id(atom) in seen:
      continue
    seen.add(id(atom))
    match atom:
      case ("all" | "any", terms):
        pending.extend(terms)
      case ("in" | "not_in", ref, values):
        cuts[ref].update(edge for value in values for edge in (value, value + 1))
      case ("at_least" | "below", ref, boundary):
        cuts[ref].add(boundary)
  return cuts


def _representatives(
  records: set[str],
  atoms: set[Activation],
  fp: Fingerprint,
  fixed: int | None,
) -> list[dict[Activation, bool]]:
  domains = [fp.param_by_id[ref] for ref in records]
  lower = max((ceil(row.minimum) for row in domains if row.minimum is not None), default=None)
  upper = min((floor(row.maximum) for row in domains if row.maximum is not None), default=None)
  enumerations = [set(row.values) for row in domains if row.values is not None]
  if fixed is not None:
    representatives = {fixed}
    for domain in enumerations:
      representatives.intersection_update(domain)
  elif enumerations:
    representatives = enumerations[0].intersection(*enumerations[1:])
  else:
    # Each integer interval between these cuts has the same predicate truth
    # values. One representative per interval also covers very wide ranges.
    cuts = {value for boundaries in interval_cuts(atoms).values() for value in boundaries}
    representatives = cuts | {min(cuts, default=1) - 1}
    representatives.update(bound for bound in (lower, upper) if bound is not None)
  signatures: set[frozenset[Activation]] = set()
  choices: list[dict[Activation, bool]] = []
  for value in sorted(representatives):
    if (lower is not None and value < lower) or (upper is not None and value > upper):
      continue
    true: set[Activation] = set()
    for atom in atoms:
      assert isinstance(atom, tuple) and len(atom) == 3
      match atom:
        case ("in", _, values):
          holds = value in values
        case ("not_in", _, values):
          holds = value not in values
        case ("at_least", _, boundary):
          holds = value >= boundary
        case ("below", _, boundary):
          holds = value < boundary
      if holds:
        true.add(atom)
    signature = frozenset(true)
    if signature not in signatures:
      choices.append({atom: atom in signature for atom in atoms})
      signatures.add(signature)
  return choices


def _reduce(guard: Activation, values: dict[Activation, bool]) -> Activation:
  reduced: dict[int, Activation] = {}
  pending = [(guard, False)]
  while pending:
    node, children_ready = pending.pop()
    key = id(node)
    if key in reduced:
      continue
    if isinstance(node, tuple) and len(node) == 2:
      if not children_ready:
        pending.append((node, True))
        pending.extend((child, False) for child in node[1] if id(child) not in reduced)
        continue
      reduced[key] = combine(node[0], (reduced[id(child)] for child in node[1]))
    else:
      reduced[key] = values.get(node, node)
  return reduced[id(guard)]


def exact_reachability(
  guard: Activation, fp: Fingerprint, values: dict[str, int] | None = None
) -> Reachability:
  """Decide visibility using finite classes of equivalent native parameter values."""
  native_keys: dict[str, str] = {}
  aliases: dict[str, set[str]] = defaultdict(set)
  atoms: dict[str, set[Activation]] = defaultdict(set)
  visited: set[int] = set()
  remaining = [guard]
  while remaining:
    node = remaining.pop()
    if isinstance(node, bool) or id(node) in visited:
      continue
    visited.add(id(node))
    if len(node) == 2:
      remaining.extend(node[1])
      continue
    ref = node[1]
    if (record := fp.param_by_id.get(ref)) is not None and record.has_numeric_domain:
      native_keys[ref] = record.parameter
      aliases[record.parameter].add(ref)
      atoms[record.parameter].add(node)
  choices = {
    native: _representatives(aliases[native], tests, fp, (values or {}).get(native))
    for native, tests in atoms.items()
  }
  pending = [guard]
  explored: set[Activation] = set()
  unresolved = False
  for _ in range(100_000):
    if not pending:
      return Reachability.INCONCLUSIVE if unresolved else Reachability.UNSATISFIABLE
    residual = pending.pop()
    if residual is True:
      return Reachability.SATISFIABLE
    if residual is False or residual in explored:
      continue
    explored.add(residual)
    candidates = {native_keys[ref] for ref in activation_parameters(residual) if ref in native_keys}
    if not candidates:
      unresolved = True
      continue
    # Frequent selectors simplify more of the remaining expression per step.
    native = min(candidates, key=lambda key: (-len(atoms[key]), len(choices[key]), key))
    pending.extend(_reduce(residual, values) for values in choices[native])
  return Reachability.INCONCLUSIVE
