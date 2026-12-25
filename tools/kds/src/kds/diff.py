from dataclasses import dataclass

from kds.activation import combine, negate
from kds.fingerprint import Fingerprint
from kds.validate.rules_profiles import activation_proven


@dataclass(frozen=True)
class FingerprintDiff:
  added: dict[str, list[str]]
  removed: dict[str, list[str]]
  changed: dict[str, list[str]]
  visibility: dict[str, list[str]] | None = None


def _shapes(fingerprint: Fingerprint) -> dict[str, dict[str, tuple[object, ...]]]:
  return {
    "channels": dict.fromkeys(fingerprint.channel_ids, ()),
    "com_objects": {ko.id: (ko.dpt, ko.flags) for ko in fingerprint.com_objects},
    "parameters": {
      p.id: (p.kind, frozenset(p.values) if p.values is not None else None, p.minimum, p.maximum)
      for p in fingerprint.parameters
    },
  }


def _visibility_changes(old: Fingerprint, new: Fingerprint) -> dict[str, list[str]] | None:
  previous, current = old.activation, new.activation
  if previous is None or current is None:
    return None

  def differs(ref: str) -> bool:
    before = previous.for_ref(ref)
    after = current.for_ref(ref)
    if before == after:
      return False
    equal = combine(
      "any", (combine("all", (before, after)), combine("all", (negate(before), negate(after))))
    )
    return not (activation_proven(equal, old) and activation_proven(equal, new))

  return {
    "com_objects": [
      ref for ref in sorted(old.ko_by_id.keys() & new.ko_by_id.keys()) if differs(ref)
    ],
    "parameters": [
      ref for ref in sorted(old.param_by_id.keys() & new.param_by_id.keys()) if differs(ref)
    ],
  }


def diff_fingerprints(old: Fingerprint, new: Fingerprint) -> FingerprintDiff:
  before, after = _shapes(old), _shapes(new)
  return FingerprintDiff(
    added={
      section: sorted(after[section].keys() - rows.keys()) for section, rows in before.items()
    },
    removed={
      section: sorted(rows.keys() - after[section].keys()) for section, rows in before.items()
    },
    visibility=_visibility_changes(old, new),
    changed={
      section: sorted(
        identifier
        for identifier in rows.keys() & after[section].keys()
        if rows[identifier] != after[section][identifier]
      )
      for section, rows in before.items()
    },
  )


def describe_changes(
  old: Fingerprint, new: Fingerprint, changes: FingerprintDiff
) -> FingerprintDiff:
  """Summarize uniform changes to complete templates while retaining individual exceptions."""
  before, after = _shapes(old), _shapes(new)

  def summarize(sections: dict[str, list[str]], catalog: Fingerprint) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for section, identifiers in sections.items():
      pending = set(identifiers)
      grouped: list[str] = []
      for label, members in catalog.templates.get(section, {}).items():
        if len(members) < 2 or not pending.issuperset(members):
          continue
        shapes = {(before[section].get(member), after[section].get(member)) for member in members}
        if len(shapes) == 1:
          grouped.append(f"{label} ({len(members)} records)")
          pending.difference_update(members)
      result[section] = sorted([*pending, *grouped])
    return result

  return FingerprintDiff(
    added=summarize(changes.added, new),
    removed=summarize(changes.removed, old),
    changed=summarize(changes.changed, old),
    visibility=changes.visibility,
  )
