"""Find reachable candidate references for checklist features marked absent."""

import argparse
import re
from collections.abc import Iterable
from pathlib import Path

from kds.activation import negate
from kds.fingerprint import FINGERPRINT_SUFFIX, Fingerprint, load_fingerprint
from kds.repo import load_repo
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
}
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
  return {word.rstrip("s") for word in re.findall(r"[a-z]{3,}", text.casefold())} - _STOP


def target(feature: str, description: str, vocab: Vocab) -> tuple[set[str], set[str]]:
  terms = _TERMS.get(feature, _words(feature) or _words(description))
  if not terms:
    terms = _words(description)
  roles = vocab.extensions.get("roles", []) + vocab.standard.get("datapoint_roles", [])
  dpts = _DPTS.get(feature, set()) | {
    dpt
    for role in roles
    if (name := role.get("name")) and terms & _words(name)
    for dpt in vocab.dpts_for_role(role["id"])
  }
  return terms, dpts


def reachable_candidates(fp: Fingerprint, terms: set[str], dpts: set[str]) -> Iterable[str]:
  if fp.activation is None:
    raise ValueError(f"{fp.application_id} lacks derived activation")
  for ko in fp.com_objects:
    matches = terms & _words(ko.name or "") or dpts & set((ko.dpt or "").split())
    if matches and not activation_proven(negate(fp.activation.for_ref(ko.id)), fp):
      yield ko.id


def main() -> None:
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.add_argument("--full-root", type=Path, default=Path("local"))
  args = parser.parse_args()
  root = Path(args.root).resolve()
  full_root = Path(args.full_root)
  repo = load_repo(root)
  reviewed = suspicious = missing = 0
  for entry in repo.applications.values():
    family = entry.application.family
    if family is None:
      continue
    for version, features in entry.application.coverage.items():
      absent = sorted(feature for feature, status in features.items() if status == "not_present")
      if not absent:
        continue
      relative = entry.dir.relative_to(root)
      path = full_root / relative / "fingerprints" / f"{version}{FINGERPRINT_SUFFIX}"
      if not path.is_file() or (fp := load_fingerprint(path)).scope != "full":
        print(f"Missing full fingerprint for {relative}:{version} ({len(absent)} claims)")
        missing += len(absent)
        continue
      for feature in absent:
        reviewed += 1
        terms, dpts = target(feature, repo.families.families[family].features[feature], repo.vocab)
        refs = list(reachable_candidates(fp, terms, dpts))
        if refs:
          suspicious += 1
          print(
            f"{relative}:{version} {family}/{feature} ({len(refs)} refs): {', '.join(refs[:8])}"
          )
  print(
    f"{reviewed} absence claims checked, {suspicious} with reachable candidates, {missing} missing"
  )
  if missing:
    raise SystemExit(1)


if __name__ == "__main__":
  main()
