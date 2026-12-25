"""Find reachable candidate references for checklist features marked absent."""

import argparse
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import cast

from kds.appdata import parse_app_id
from kds.expand import expand_entry
from kds.fingerprint import FINGERPRINT_SUFFIX, Fingerprint, load_fingerprint
from kds.model import AbsenceEvidence, Block, BuildCompatibility
from kds.repo import load_contribution, load_repo
from kds.source import list_applications, read_object_labels
from kds.validate.rules_profiles import activation_proven
from kds.vocab import Vocab

_TERMS = {
  "scenes": {"scene"},
  "display-alarm": {"alarm", "message"},
  "changeover": {"changeover", "switchover"},
  "slats": {"slat", "lamella"},
  "solar": {"solar", "sunrise", "sunset"},
  "temperature": {"temperature", "temperatur"},
}
_DPTS = {
  "scenes": {"DPST-17-1", "DPST-18-1", "DPT-17", "DPT-18"},
  "changeover": {"DPST-1-100"},
  "forced-operation": {"DPST-2-1"},
}
_POINTS = {
  ("rf-devices", "contact-alarm"): {"climate.window/timeout"},
  ("power-and-energy", "supply-fault"): {"diagnostics.bus/voltage-fault", "system.threshold/low"},
  ("room-climate", "protection"): {
    "safety.condensation/alarm",
    "system.threshold/high",
    "system.threshold/low",
  },
}
_FUNCTIONS = {
  ("rf-devices", "contact-alarm"): r"window.{0,30}alarm|fenster.{0,30}alarm",
  ("power-and-energy", "supply-fault"): r"under.?voltage|over.?voltage|supply.{0,20}fault",
  (
    "room-climate",
    "protection",
  ): r"(frost|heat|temperature|condensation|dew point).{0,30}(alarm|threshold)",
  ("room-climate", "day-night"): r"day.{0,12}night|tag.{0,12}nacht|night\s+mode|mode\s+night",
}
_NATIVE_SLOT = re.compile(r"_M-\d+_MI-\d+")
_STOP = {
  "and",
  "input",
  "output",
  "state",
  "operation",
  "function",
  "command",
  "control",
  "status",
  "trigger",
  "switch",
  "mode",
  "configured",
  "measurement",
}


def _words(text: str) -> set[str]:
  joined = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
  return {word.rstrip("s") for word in re.findall(r"[a-z]{3,}", joined.casefold())} - _STOP


def target(feature: str, description: str) -> tuple[set[str], set[str]]:
  terms = _TERMS.get(feature, _words(feature) or _words(description))
  if not terms:
    terms = _words(description)
  return terms, _DPTS.get(feature, set())


def reachable_candidates(
  fp: Fingerprint,
  terms: set[str],
  dpts: set[str],
  *,
  labels: Mapping[str, str] | None = None,
  function: str | None = None,
) -> Iterable[str]:
  if fp.activation is None:
    raise ValueError(f"{fp.application_id} lacks derived activation")
  labels = labels or {}
  for ko in fp.com_objects:
    text = labels.get(ko.id, labels.get(_NATIVE_SLOT.sub("", ko.id), ""))
    relevant_text = bool(text) and (
      re.search(function, text, re.IGNORECASE) is not None
      if function is not None
      else bool(terms) and terms <= _words(text)
    )
    matches = terms & _words(ko.name or "") or dpts & set((ko.dpt or "").split()) or relevant_text
    if matches and not activation_proven(False, fp, when=fp.activation.for_ref(ko.id)):
      yield ko.id


def _approved_identity(
  fp: Fingerprint,
  canonical: tuple[str, str | None],
  alternatives: dict[str, BuildCompatibility],
) -> bool:
  try:
    actual = parse_app_id(fp.application_id)
    expected = parse_app_id(canonical[0])
  except ValueError:
    return False
  if (fp.manufacturer, fp.application_number, fp.version, fp.hash) != (
    actual.manufacturer,
    actual.number,
    actual.version,
    actual.hash,
  ) or (actual.manufacturer, actual.number, actual.version) != (
    expected.manufacturer,
    expected.number,
    expected.version,
  ):
    return False
  alternate = alternatives.get(actual.hash)
  return actual == expected or (
    actual.hash != expected.hash
    and alternate is not None
    and alternate.fingerprint_sha256 == canonical[1]
  )


def mapped_points(blocks: Iterable[Block], vocab: Vocab) -> dict[str, set[str]]:
  mapped: dict[str, set[str]] = {}
  for block in blocks:
    for owner in vocab.function_chain(block.function):
      function = vocab.function(owner)
      for point in block.datapoints:
        if function and point.point in function.points:
          mapped.setdefault(f"{owner}/{point.point}", set()).add(point.com_object)
  return mapped


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.add_argument("--full-root", type=Path, default=Path("local"))
  parser.add_argument(
    "--source", type=Path, action="append", default=[], help="local ETS archive or directory"
  )
  args = parser.parse_args()
  root = Path(args.root).resolve()
  full_root = root / args.full_root
  source_paths = cast(list[Path], args.source)
  sources: dict[str, Path] = {}
  for path in source_paths:
    archives = sorted(path.rglob("*.knxprod")) if path.is_dir() else [path]
    for archive in archives:
      for identity in list_applications(archive):
        sources.setdefault(identity, archive)
  repo = load_repo(root)
  if errors := [str(finding) for finding in repo.findings if finding.severity == "error"]:
    raise SystemExit("\n".join(errors))
  applications = [
    (
      entry.dir,
      entry.application,
      {version: (fp.application_id, fp.sha256) for version, fp in entry.fingerprints.items()},
    )
    for entry in repo.applications.values()
  ]
  families = repo.families.families
  vocab = repo.vocab
  # Retain the published identities and checksums without keeping their full data in memory.
  del repo
  checked = reviewed = suspicious = missing = missing_xml = stale = 0
  for directory, application, fingerprints in applications:
    family = application.family
    if family is None:
      continue
    for version, features in application.coverage.items():
      absent = sorted(feature for feature, status in features.items() if status == "not_present")
      if not absent:
        continue
      relative = directory.relative_to(root)
      path = full_root / relative / "fingerprints" / f"{version}{FINGERPRINT_SUFFIX}"
      fp = load_fingerprint(path) if path.is_file() else None
      if fp is None or fp.scope != "full" or fp.activation is None:
        print(f"Missing full fingerprint for {relative}:{version} ({len(absent)} claims)")
        missing += len(absent)
        continue
      identity = fingerprints.get(version)
      if identity is None or not _approved_identity(
        fp, identity, application.compatible_build_hashes.get(version, {})
      ):
        print(f"{relative}:{version} unapproved full fingerprint {fp.application_id}")
        missing += len(absent)
        continue
      archive = sources.get(fp.application_id)
      if source_paths and archive is None:
        print(f"Missing ETS XML for {fp.application_id} ({len(absent)} claims)")
        missing_xml += len(absent)
        continue
      labels = read_object_labels(archive, fp.application_id) if archive is not None else {}
      mapped: dict[str, set[str]] = {}
      if any((family, feature) in _POINTS for feature in absent):
        entry, modules = load_contribution(root, directory, fp)
        mapped = mapped_points(expand_entry(entry, version, modules).blocks, vocab)
      for feature in absent:
        checked += 1
        terms, dpts = target(feature, families[family].features[feature])
        evidence = application.absence_evidence.get(version, {}).get(feature)
        refs = set(
          reachable_candidates(
            fp, terms, dpts, labels=labels, function=_FUNCTIONS.get((family, feature))
          )
        )
        mapped_refs = {
          ref
          for role in _POINTS.get((family, feature), set())
          for ref in mapped.get(role, set())
          if ref in fp.ko_by_id
          and not activation_proven(False, fp, when=fp.activation.for_ref(ref))
        }
        if isinstance(evidence, AbsenceEvidence):
          covered = {evidence.ref}
        else:
          covered = {ref for review in evidence or [] for ref in review.references()}
        unreviewed = (refs - covered) | mapped_refs
        outdated = {
          ref
          for ref in covered - refs
          if ref not in fp.ko_by_id or activation_proven(False, fp, when=fp.activation.for_ref(ref))
        }
        if covered and not (unreviewed or outdated):
          reviewed += 1
        if unreviewed:
          suspicious += 1
          for ref in sorted(unreviewed):
            print(f"{relative}:{version} {family}/{feature} candidate {ref}")
        if outdated:
          stale += 1
          for ref in sorted(outdated):
            print(f"{relative}:{version} {family}/{feature} has stale evidence for {ref}")
      del fp
  print(
    f"{checked} absence claims checked, {reviewed} with reviewed evidence, "
    f"{suspicious} with unreviewed candidates, {missing} missing fingerprints, "
    f"{missing_xml} missing XML, {stale} stale"
  )
  if suspicious or missing or missing_xml or stale:
    raise SystemExit(1)


if __name__ == "__main__":
  main()
