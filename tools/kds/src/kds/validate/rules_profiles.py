from collections import defaultdict
from collections.abc import Iterator
from math import ceil, floor
from pathlib import Path

from kds.activation import Activation, combine, negate
from kds.fingerprint import Fingerprint, ParameterFingerprint
from kds.model import Block, Condition, LibraryProfileType, Profile, ProfileSetting, Scope, When
from kds.repo import Finding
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


def activation_proven(
  condition: Activation,
  fp: Fingerprint,
  *,
  values: dict[str, int] | None = None,
  prerequisites: dict[str, list[Condition]] | None = None,
) -> bool:
  settings = values or {}
  required = prerequisites or {}

  def possible(remaining: tuple[Activation, ...], constraints: dict[str, _Constraints]) -> bool:
    while remaining:
      current, remaining = remaining[0], remaining[1:]
      match current:
        case True:
          continue
        case False:
          return False
        case ("all", terms):
          remaining = terms + remaining
          continue
        case ("any", terms):
          return any(possible((term, *remaining), constraints) for term in terms)
        case (_, ref, _):
          pass
      record = fp.param_by_id.get(ref)
      if record is None or record.kind not in {"number", "enum"}:
        continue
      native = record.parameter
      if native in settings:
        value = settings[native]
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
          return False
        continue
      clauses = required.get(native, [])
      domains, clauses, ceiling = constraints.get(
        native, ([fp.param_by_id[clause.param] for clause in clauses], clauses, None)
      )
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
        return False
      constraints = constraints | {native: (domains, clauses, ceiling)}
    return True

  return not possible((negate(condition),), {})


def profile_settings(
  profile: Profile,
  provided: list[Block],
  blocks: list[Block],
  fp: Fingerprint,
  file: Path,
  path: str,
  *,
  derived: bool = False,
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

  for block in provided:
    visible = block_activation(block, fp) if derived else None
    active = visible is None or activation_proven(
      visible, fp, values=values, prerequisites=prerequisite_groups
    )
    if block.when is not None:
      active &= (
        activation_proven(
          authored_activation(block.when), fp, values=values, prerequisites=prerequisite_groups
        )
        if derived
        else _satisfied(block.when, values, prerequisite_groups, fp)
      )
    if not active:
      yield Finding(
        "R08",
        "error",
        file,
        f"{path}.provides",
        f"Settings and prerequisites do not activate {block.id} in version {fp.version}",
      )
