from collections import defaultdict
from collections.abc import Iterator
from itertools import product, repeat
from math import ceil, floor
from pathlib import Path

from kds.activation import Activation, Assignment, activation_parameters, combine, negate
from kds.fingerprint import Fingerprint, ParameterFingerprint
from kds.model import Block, Condition, LibraryProfileType, Profile, ProfileSetting, Scope, When
from kds.repo import Finding
from kds.validate.reachability import Reachability, exact_reachability, interval_cuts
from kds.validate.rules_refs import allowed_value
from kds.vocab import Vocab


def profile_properties(profile: Profile, vocab: Vocab, file: Path, path: str) -> Iterator[Finding]:
  for i, setting in enumerate(profile.set):
    if setting.property is not None and vocab.property(setting.property) is None:
      yield Finding(
        "R04", "error", file, f"{path}.set[{i}].property", f"Unknown property {setting.property}"
      )


def provided_blocks(
  profile: Profile, blocks: dict[str, Block], file: Path, path: str
) -> tuple[list[Block], list[Finding]]:
  provided: list[Block] = []
  findings: list[Finding] = []
  for i, block_id in enumerate(profile.provides):
    if block_id in blocks:
      provided.append(blocks[block_id])
    else:
      findings.append(
        Finding("R07", "error", file, f"{path}.provides[{i}]", f"Unknown block ID {block_id}")
      )
  return provided, findings


def provided_scope(
  profile: Profile, blocks: dict[str, Block], file: Path, path: str
) -> Iterator[Finding]:
  for i, block_id in enumerate(profile.provides):
    block = blocks.get(block_id)
    if block is not None and not _in_scope(block, profile.scope):
      yield Finding(
        "R17", "error", file, f"{path}.provides[{i}]", f"{block_id} is outside the profile scope"
      )


def profile_type(
  profile: Profile,
  provided: list[Block],
  types: dict[str, LibraryProfileType],
  file: Path,
  path: str,
) -> Iterator[Finding]:
  kind = types.get(profile.implements)
  key = f"{path}.implements"
  if kind is None:
    yield Finding("R09", "error", file, key, f"Unknown profile type {profile.implements}")
    return
  for requirement in kind.requires:
    roles = set(requirement.roles)
    if not any(
      block.block == requirement.block and roles <= {point.role for point in block.datapoints}
      for block in provided
    ):
      yield Finding(
        "R09",
        "error",
        file,
        key,
        f"Profile type {kind.id} requires {requirement.block} with roles "
        + ", ".join(sorted(roles)),
      )


def _in_scope(block: Block, scope: Scope) -> bool:
  if scope.application:
    return True
  if scope.channel is not None:
    return block.channel == scope.channel
  return block.id.startswith(f"{scope.module}#{scope.instance}/")


def _property_setting(
  setting: ProfileSetting, provided: list[Block], scoped: list[Block]
) -> tuple[str, int]:
  mappings = [
    mapping
    for block in provided
    for mapping in block.parameters
    if mapping.property == setting.property
  ]
  if not mappings:
    mappings = [
      mapping
      for block in scoped
      for mapping in block.parameters
      if mapping.property == setting.property
    ]
  matches = {
    (mapping.param, value)
    for mapping in mappings
    for value, target in (
      mapping.map if mapping.map is not None else {setting.value: setting.value}
    ).items()
    if target == setting.value
  }
  if len(matches) != 1:
    reason = "Ambiguous" if matches else "Missing"
    raise ValueError(f"{reason} parameter mapping for {setting.property} value {setting.value}")
  return matches.pop()


def _possible(
  domains: list[ParameterFingerprint],
  conditions: list[Condition],
  upper_bound: int | None = None,
) -> bool:
  if any(record.kind not in {"enum", "number"} for record in domains):
    return False
  candidates: set[int] | None = None
  excluded: set[int] = set()
  lower = max(
    (ceil(record.minimum) for record in domains if record.minimum is not None), default=None
  )
  upper = min(
    (floor(record.maximum) for record in domains if record.maximum is not None), default=None
  )
  if upper_bound is not None:
    upper = upper_bound if upper is None else min(upper, upper_bound)
  allowed = [record.values for record in domains if record.values is not None]
  for condition in conditions:
    if condition.in_ is not None:
      allowed.append(condition.in_)
    elif condition.at_least is not None:
      lower = condition.at_least if lower is None else max(lower, condition.at_least)
    else:
      excluded.update(condition.not_in or [])
  for values in allowed:
    candidates = set(values) if candidates is None else candidates.intersection(values)
  if candidates is not None:
    return any(
      (lower is None or value >= lower) and (upper is None or value <= upper)
      for value in candidates - excluded
    )
  if lower is None or upper is None:
    return True
  return upper - lower + 1 > sum(lower <= value <= upper for value in excluded)


def _condition(condition: Condition, value: int) -> bool:
  if condition.in_ is not None:
    return value in condition.in_
  if condition.at_least is not None:
    return value >= condition.at_least
  return value not in (condition.not_in or [])


def _satisfied(
  when: When,
  settings: dict[str, int],
  prerequisites: dict[str, list[Condition]],
  fp: Fingerprint,
) -> bool:
  def guaranteed(condition: Condition) -> bool:
    record = fp.param_by_id.get(condition.param)
    if record is None:
      return False
    native = record.parameter
    if native in settings:
      return _condition(condition, settings[native])
    if not (clauses := prerequisites.get(native)):
      return False
    domains = [record, *(fp.param_by_id[clause.param] for clause in clauses)]
    if condition.at_least is not None:
      return not _possible(domains, clauses, upper_bound=condition.at_least - 1)
    opposite = condition.model_copy(update={"in_": condition.not_in, "not_in": condition.in_})
    return not _possible(domains, [*clauses, opposite])

  if when.all is not None:
    return all(guaranteed(condition) for condition in when.all)
  return any(guaranteed(condition) for condition in when.any or [])


def _predicate(condition: Condition) -> Activation:
  if condition.at_least is not None:
    return "at_least", condition.param, condition.at_least
  if condition.in_ is not None:
    return "in", condition.param, tuple(condition.in_)
  return "not_in", condition.param, tuple(condition.not_in or [])


def authored_activation(when: When) -> Activation:
  return (
    combine("all", map(_predicate, when.all))
    if when.all is not None
    else combine("any", map(_predicate, when.any or []))
  )


def block_activation(block: Block, fp: Fingerprint) -> Activation | None:
  if fp.activation is None:
    return None
  return combine("all", (fp.activation.for_ref(point.com_object) for point in block.datapoints))


type _Constraints = tuple[list[ParameterFingerprint], list[Condition], int | None]
type _Test = tuple[Activation, bool]


def _evaluate_known(
  guard: Activation, fp: Fingerprint, settings: dict[str, int]
) -> dict[int, bool | None]:
  evaluated: dict[int, bool | None] = {}
  pending: list[tuple[Activation, Iterator[Activation] | None, Activation | None, bool]] = [
    (guard, None, None, False)
  ]
  while pending:
    term, children, child, unknown = pending.pop()
    identity = id(term)
    if identity in evaluated:
      continue
    if isinstance(term, bool):
      result = term
    elif len(term) == 2:
      neutral = term[0] == "all"
      if child is not None:
        answer = evaluated[id(child)]
        if answer is not None and answer is not neutral:
          evaluated[identity] = answer
          continue
        unknown |= answer is None
      if children is None:
        children = iter(term[1])
      following = next(children, None)
      if following is not None:
        pending.append((term, children, following, unknown))
        pending.append((following, None, None, False))
        continue
      result = None if unknown else neutral
    else:
      record = fp.param_by_id.get(term[1])
      value = settings.get(record.parameter) if record is not None else None
      if (
        record is None
        or value is None
        or not record.has_numeric_domain
        or not allowed_value(record, value)
      ):
        result = None
      else:
        match term:
          case ("in", _, operands):
            result = value in operands
          case ("not_in", _, operands):
            result = value not in operands
          case ("at_least", _, lower):
            result = value >= lower
          case ("below", _, upper):
            result = value < upper
    evaluated[identity] = result
  return evaluated


def activation_proven(
  condition: Activation,
  fp: Fingerprint,
  *,
  values: dict[str, int] | None = None,
  prerequisites: dict[str, list[Condition]] | None = None,
  when: Activation = True,
) -> bool:
  settings = values or {}
  required = prerequisites or {}

  quick_check = when if condition is False else condition
  evaluated = _evaluate_known(quick_check, fp, settings) if settings else {}
  definite = evaluated.get(id(quick_check))
  if definite is not None:
    if condition is False:
      return not definite
    if definite or when is True:
      return definite

  if when is True and required:
    # A finite selector left open by a prerequisite can gate many repeated
    # branches. Check its allowed values once instead of branching at every use.
    selectors = {
      ref
      for ref in activation_parameters(condition)
      if ref in fp.param_by_id and fp.param_by_id[ref].parameter not in settings
    }
    if len(selectors) == 1:
      record = fp.param_by_id[next(iter(selectors))]
      if record.values is not None and 0 < len(record.values) <= 16:
        return all(
          activation_proven(condition, fp, values=settings | {record.parameter: value})
          for value in record.values
          if all(_condition(clause, value) for clause in required.get(record.parameter, []))
        )

  return (
    _search_activation(((condition, False), (when, True)), fp, settings, required, evaluated)
    is Reachability.UNSATISFIABLE
  )


def _search_activation(
  tests: tuple[_Test, ...],
  fp: Fingerprint,
  settings: dict[str, int],
  required: dict[str, list[Condition]],
  evaluated: dict[int, bool | None],
) -> Reachability:
  pending: list[tuple[Iterator[_Test], tuple[_Test, ...], dict[str, _Constraints], bool]] = [
    (iter(tests[:1]), tests[1:], {}, False)
  ]
  incomplete_branch = False
  remaining: tuple[_Test, ...]
  constraints: dict[str, _Constraints]
  remaining_steps = 2_000
  while pending:
    alternatives, suffix, constraints, unknown = pending[-1]
    choice = next(alternatives, None)
    if choice is None:
      pending.pop()
      continue
    remaining = (choice, *suffix)
    while remaining:
      remaining_steps -= 1
      if not remaining_steps:
        return Reachability.INCONCLUSIVE
      (current, desired), remaining = remaining[0], remaining[1:]
      known = evaluated.get(id(current))
      if known is not None:
        if known is not desired:
          break
        continue
      if isinstance(current, bool):
        if current is not desired:
          break
        continue
      if len(current) == 2:
        if (current[0] == "all") is desired:
          remaining = tuple((term, desired) for term in current[1]) + remaining
          continue
        # Apply the remaining conjunctive constraints before branching on
        # visibility alternatives. Preset writes and authored guards can
        # eliminate whole paths without visiting each alternative.
        direct: list[_Test] = []
        branches: list[_Test] = []
        for term, expected in remaining:
          if isinstance(term, tuple) and len(term) == 2 and (term[0] == "all") is not expected:
            branches.append((term, expected))
          else:
            direct.append((term, expected))
        if direct:
          remaining = (*direct, (current, desired), *branches)
          continue
        alternatives = zip(current[1], repeat(desired))
        pending.append((alternatives, remaining, constraints, unknown))
        break
      if not desired:
        current = negate(current)
      assert isinstance(current, tuple) and len(current) == 3
      ref = current[1]
      record = fp.param_by_id.get(ref)
      if record is None or not record.has_numeric_domain:
        unknown = True
        continue
      native = record.parameter
      if native in settings:
        value = settings[native]
        if not allowed_value(record, value):
          unknown = True
          continue
        match current:
          case ("in", _, choices):
            valid = value in choices
          case ("not_in", _, choices):
            valid = value not in choices
          case ("at_least", _, lower):
            valid = value >= lower
          case ("below", _, upper):
            valid = value < upper
        if not valid:
          break
        continue
      clauses = required.get(native, [])
      seed: _Constraints = ([fp.param_by_id[clause.param] for clause in clauses], clauses, None)
      domains, clauses, ceiling = constraints.get(native, seed)
      domains = [*domains, record]
      match current:
        case ("below", _, bound):
          ceiling = bound - 1 if ceiling is None else min(ceiling, bound - 1)
        case ("at_least", _, bound):
          clauses = [*clauses, Condition(param=ref, at_least=bound)]
        case ("in", _, choices):
          clauses = [*clauses, Condition.model_validate({"param": ref, "in": list(choices)})]
        case ("not_in", _, choices):
          clauses = [*clauses, Condition(param=ref, not_in=list(choices))]
      if not _possible(domains, clauses, ceiling):
        break
      constraints = constraints | {native: (domains, clauses, ceiling)}
    else:
      if not unknown:
        return Reachability.SATISFIABLE
      incomplete_branch = True
  return Reachability.INCONCLUSIVE if incomplete_branch else Reachability.UNSATISFIABLE


def _native(fp: Fingerprint, ref: str) -> str:
  record = fp.param_by_id.get(ref)
  return ref if record is None else record.parameter


def _relevant_assignments(fp: Fingerprint, selectors: set[str]) -> dict[str, list[Assignment]]:
  by_target = fp.assignments_by_parameter
  pending = list(selectors)
  relevant: dict[str, list[Assignment]] = {}
  while pending:
    target = pending.pop()
    if target in relevant or target not in by_target:
      continue
    assignments = [
      item
      for item in by_target[target]
      if item.source is None or _native(fp, item.source) != target
    ]
    relevant[target] = assignments
    for assignment in assignments:
      pending.extend(_native(fp, ref) for ref in activation_parameters(assignment.guard))
      if assignment.source is not None:
        pending.append(_native(fp, assignment.source))
  return relevant


def activation_reachability(guard: Activation, fp: Fingerprint) -> Reachability:
  refs = set(activation_parameters(guard))
  relevant = _relevant_assignments(fp, {_native(fp, ref) for ref in refs})
  if not any(relevant.values()):
    result = _search_activation(((guard, True),), fp, {}, {}, {})
    return exact_reachability(guard, fp) if result is Reachability.INCONCLUSIVE else result

  # Fix the selectors first. Copy inputs on mutually exclusive ETS paths
  # only need values when their assignment can actually run.
  assignments = [item for group in relevant.values() for item in group]
  selectors = {ref for item in assignments for ref in activation_parameters(item.guard)}
  boundaries: dict[str, set[int]] = defaultdict(set)
  for ref, cuts in interval_cuts((guard, *(item.guard for item in assignments))).items():
    boundaries[_native(fp, ref)].update(cuts)
  copy_keys: set[str] = set()
  for item in assignments:
    target = _native(fp, item.target)
    if item.source is not None:
      copy_keys.update((target, _native(fp, item.source)))
    elif item.value is not None:
      boundaries[target].update((item.value, item.value + 1))
  input_domains, incomplete = _assignment_domains(fp, selectors, boundaries, copy_keys)
  fixed = {key: domain for key, domain in input_domains.items() if not relevant.get(key)}
  changing = {key: domain for key, domain in input_domains.items() if key not in fixed}
  attempts = 0
  states = _reachable_selector_states(guard, fp, list(fixed.items()))
  for index, unchanged in enumerate(states):
    if unchanged is None or index == 2_000:
      return Reachability.INCONCLUSIVE
    active = {
      key: [
        item
        for item in assignments
        if _evaluate_known(item.guard, fp, unchanged)[id(item.guard)] is not False
      ]
      for key, assignments in relevant.items()
    }
    sources = {
      item.source
      for assignments in active.values()
      for item in assignments
      if item.source is not None and _native(fp, item.source) not in input_domains
    }
    copy_domains, truncated = _assignment_domains(fp, sources, boundaries, copy_keys)
    incomplete |= truncated
    additional = changing | copy_domains
    for selected in product(*additional.values()):
      attempts += 1
      if attempts > 2_000:
        return Reachability.INCONCLUSIVE
      initial_values = unchanged | dict(zip(additional, selected, strict=True))
      effective, _, unsettled, _ = _settled_settings(
        fp, initial_values, {}, set(relevant), possible_assignments=active
      )
      evaluated = _evaluate_known(guard, fp, effective)
      possible = _search_activation(((guard, True),), fp, effective, {}, evaluated)
      if possible is Reachability.INCONCLUSIVE:
        possible = exact_reachability(guard, fp, effective)
      if possible is Reachability.SATISFIABLE:
        if not unsettled.intersection(_native(fp, ref) for ref in refs) or activation_proven(
          guard, fp, values=effective
        ):
          return Reachability.SATISFIABLE
        incomplete = True
      elif possible is Reachability.INCONCLUSIVE:
        incomplete = True

  return Reachability.INCONCLUSIVE if incomplete else Reachability.UNSATISFIABLE


def _reachable_selector_states(
  guard: Activation, fp: Fingerprint, domains: list[tuple[str, list[int]]]
) -> Iterator[dict[str, int] | None]:
  pending: list[tuple[int, dict[str, int]]] = [(0, {})]
  for _ in range(100_000):
    if not pending:
      return
    depth, values = pending.pop()
    if _evaluate_known(guard, fp, values)[id(guard)] is False:
      continue
    if depth == len(domains):
      yield values
    else:
      key, domain = domains[depth]
      pending.extend((depth + 1, values | {key: value}) for value in reversed(domain))
  if pending:
    yield None


def _assignment_domains(
  fp: Fingerprint, refs: set[str], boundaries: dict[str, set[int]], copy_keys: set[str]
) -> tuple[dict[str, list[int]], bool]:
  inputs: dict[str, list[ParameterFingerprint]] = defaultdict(list)
  for ref in sorted(refs):
    if (record := fp.param_by_id.get(ref)) is not None and record.has_numeric_domain:
      inputs[record.parameter].append(record)
  domains: dict[str, list[int]] = {}
  incomplete = False
  for key, records in inputs.items():
    seed = records[0]
    if seed.values is not None:
      candidates = seed.values
    else:
      assert seed.minimum is not None and seed.maximum is not None
      lower, upper = ceil(seed.minimum), floor(seed.maximum)
      if key in copy_keys:
        incomplete |= upper - lower >= 256
        candidates = sorted(
          set(range(lower, min(upper + 1, lower + 256))) | {upper} | boundaries.get(key, set())
        )
      else:
        candidates = sorted({lower} | boundaries.get(key, set()))
    domains[key] = [value for value in candidates if all(allowed_value(p, value) for p in records)]
  return domains, incomplete


def _settled_settings(
  fp: Fingerprint,
  values: dict[str, int],
  prerequisites: dict[str, list[Condition]],
  selectors: set[str],
  *,
  possible_assignments: dict[str, list[Assignment]] | None = None,
) -> tuple[dict[str, int], dict[str, list[Condition]], set[str], set[str]]:
  relevant = (
    _relevant_assignments(fp, selectors)
    if possible_assignments is None
    else possible_assignments.copy()
  )
  if not relevant:
    return values, prerequisites, set(), set()

  def native(ref: str) -> str:
    return _native(fp, ref)

  # Begin with the prescribed settings. A guard may become reachable after a
  # write on its path, so widen the changed target and recheck excluded guards.
  effective = values.copy()
  required = prerequisites.copy()
  applicable: dict[str, list[Assignment]] = defaultdict(list)
  while True:
    for key, assignments in relevant.items():
      excluded: list[Assignment] = []
      for item in assignments:
        if activation_proven(False, fp, values=effective, prerequisites=required, when=item.guard):
          excluded.append(item)
        else:
          applicable[key].append(item)
      relevant[key] = excluded
    changes = {
      key
      for key, assignments in applicable.items()
      if (key in effective or key in required)
      and any(
        key not in effective
        or (effective.get(native(item.source)) if item.source is not None else item.value)
        != effective[key]
        for item in assignments
      )
    }
    if not changes:
      break
    for key in changes:
      effective.pop(key, None)
      required.pop(key, None)
    relevant = {key: items for key, items in relevant.items() if items}
  unsettled = set(applicable) - effective.keys()
  while unsettled:
    proven: dict[str, int] = {}
    for key in unsettled:
      governing = applicable[key]
      candidates = {
        effective.get(native(item.source)) if item.source is not None else item.value
        for item in governing
      }
      if len(candidates) != 1 or None in candidates:
        continue
      value = next(iter(candidates))
      assert value is not None
      if any(
        (record := fp.param_by_id.get(item.target)) is None
        or not record.has_numeric_domain
        or not allowed_value(record, value)
        for item in governing
      ):
        continue
      # A conditional copy can fire before its source settles and leave its
      # transient value behind. An identical initial target value is only
      # sufficient when every possible write is invariant during settlement.
      invariant = all(
        item.source is None or native(item.source) not in applicable for item in governing
      )
      if (invariant and values.get(key) == value) or any(
        activation_proven(item.guard, fp, values=effective, prerequisites=required)
        for item in governing
      ):
        proven[key] = value
    if not proven:
      break
    effective.update(proven)
    unsettled.difference_update(proven)
  return effective, required, unsettled, set(applicable)


def profile_settings(
  profile: Profile,
  provided: list[Block],
  blocks: list[Block],
  fp: Fingerprint,
  file: Path,
  path: str,
  *,
  derived: bool = False,
  application: Path | None = None,
) -> Iterator[Finding]:
  values: dict[str, int] = {}
  scoped = (
    [block for block in blocks if _in_scope(block, profile.scope)]
    if any(setting.property is not None for setting in profile.set)
    else []
  )
  for i, setting in enumerate(profile.set):
    key = f"{path}.set[{i}]"
    try:
      param, value = (
        (setting.param, setting.value)
        if setting.param is not None
        else _property_setting(setting, provided, scoped)
      )
    except ValueError as error:
      yield Finding("R06", "error", file, key, str(error))
      continue
    record = fp.param_by_id.get(param)
    if record is None:
      yield Finding("R02", "error", file, key, f"Unknown parameter {param} in version {fp.version}")
    elif not allowed_value(record, value):
      yield Finding(
        "R06",
        "error",
        file,
        f"{key}.value",
        f"Value {value} is outside the domain of {param} in version {fp.version}",
      )
    elif record.parameter in values and values[record.parameter] != value:
      yield Finding("R06", "error", file, key, f"Conflicting settings for {param}")
    else:
      values[record.parameter] = value

  prerequisite_groups: dict[str, list[Condition]] = defaultdict(list)
  for i, condition in enumerate(profile.prerequisites):
    key = f"{path}.prerequisites[{i}]"
    record = fp.param_by_id.get(condition.param)
    if record is None:
      yield Finding(
        "R02",
        "error",
        file,
        f"{key}.param",
        f"Unknown prerequisite parameter {condition.param} in version {fp.version}",
      )
    else:
      prerequisite_groups[record.parameter].append(condition)
      if record.parameter in values and not _condition(condition, values[record.parameter]):
        yield Finding(
          "R08", "error", file, key, f"Profile setting contradicts prerequisite {condition.param}"
        )

  for native, clauses in prerequisite_groups.items():
    if not _possible([fp.param_by_id[clause.param] for clause in clauses], clauses):
      yield Finding(
        "R08",
        "error",
        file,
        f"{path}.prerequisites",
        f"Prerequisites have no possible value for {native} in version {fp.version}",
      )
      return

  for native, clauses in prerequisite_groups.items():
    exact = [clause.in_[0] for clause in clauses if clause.in_ is not None and len(clause.in_) == 1]
    if exact:
      values.setdefault(native, exact[0])

  checks: list[tuple[Block, Activation | None, Activation, set[str]]] = []
  for block in provided:
    visibility = block_activation(block, fp)
    authored = authored_activation(block.when) if block.when is not None else True
    refs = set(activation_parameters(authored))
    for point in block.datapoints:
      refs.update(fp.visibility_parameters(point.com_object))
    selectors = {
      record.parameter for ref in refs if (record := fp.param_by_id.get(ref)) is not None
    }
    checks.append((block, visibility, authored, selectors))
  values, prerequisite_groups, unsettled, affected = _settled_settings(
    fp,
    values,
    prerequisite_groups,
    {selector for _, _, _, selectors in checks for selector in selectors},
  )
  for block, visibility, authored, selectors in checks:
    assigned = bool(selectors & affected)
    visible = visibility if derived or assigned else None
    visible_now = visible is None or activation_proven(
      visible, fp, values=values, prerequisites=prerequisite_groups
    )
    meaning_holds = block.when is None or (
      activation_proven(authored, fp, values=values, prerequisites=prerequisite_groups)
      if derived
      else _satisfied(block.when, values, prerequisite_groups, fp)
    )
    if not (visible_now and meaning_holds):
      unproved_visibility = derived and not visible_now and meaning_holds
      withheld = (
        (application, fp.version, profile.id)
        if application is not None and (assigned or unproved_visibility)
        else None
      )
      uncertain = selectors & unsettled
      detail = (
        f"; ETS assignments leave {', '.join(sorted(uncertain))} unsettled" if uncertain else ""
      )
      if withheld:
        reason = "assignment" if assigned else "visibility"
        detail += f". ETS {reason} withheld preset {profile.id} in {application}"
      yield Finding(
        "R08",
        "warning" if withheld else "error",
        file,
        f"{path}.provides",
        f"Settings and prerequisites do not activate {block.id} in version {fp.version}{detail}",
        withheld,
      )
