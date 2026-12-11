from dataclasses import dataclass

from kds.fingerprint import Fingerprint


@dataclass(frozen=True)
class FingerprintDiff:
  added: dict[str, list[str]]
  removed: dict[str, list[str]]
  changed: dict[str, list[str]]


def _shapes(fingerprint: Fingerprint) -> dict[str, dict[str, tuple[object, ...]]]:
  return {
    "channels": dict.fromkeys(fingerprint.channel_ids, ()),
    "com_objects": {ko.id: (ko.dpt, ko.flags) for ko in fingerprint.com_objects},
    "parameters": {
      p.id: (p.kind, frozenset(p.values) if p.values is not None else None, p.minimum, p.maximum)
      for p in fingerprint.parameters
    },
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
  )
