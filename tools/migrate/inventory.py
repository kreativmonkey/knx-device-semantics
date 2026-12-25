"""Run from the repository root with uv run python tools/migrate/inventory.py [--check]."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from ruamel.yaml import YAML

from kds.expand import expand_application
from kds.model import FunctionsFile
from kds.repo import Repo, load_repo
from kds.validate.rules_library import library_findings

type Pair = tuple[str, str]
HERE = Path(__file__).parent


def inventory(repo: Repo) -> set[Pair]:
  counts: Counter[Pair] = Counter()
  files: dict[Pair, set[str]] = defaultdict(set)
  observations: dict[Pair, Counter[str]] = defaultdict(Counter)
  for entry in [*repo.applications.values(), *repo.modules.values()]:
    for block in entry.semantics.blocks:
      for point in block.datapoints:
        pair = block.block, point.role
        counts[pair] += 1
        files[pair].add(str(entry.dir / "semantics.yaml"))

  for app in repo.applications.values():
    for version, fingerprint in app.fingerprints.items():
      objects = {ko.id: ko for ko in fingerprint.com_objects}
      # Collect concrete KO evidence across versions and module instances.
      for block in expand_application(repo, app, version).blocks:
        for point in block.datapoints:
          ko = objects[point.com_object]
          observations[block.block, point.role][f"{ko.dpt or 'unknown'} {ko.flags}"] += 1

  assert len(counts) == 218, len(counts)
  print(f"{len(counts)} pairs, {counts.total()} authored datapoints")
  for pair, count in sorted(counts.items()):
    print(
      json.dumps(
        dict(
          block=pair[0],
          role=pair[1],
          count=count,
          examples=sorted(files[pair])[:3],
          expanded=observations[pair],
        ),
        sort_keys=True,
      )
    )
  return set(counts)


def check(repo: Repo, pairs: set[Pair]) -> None:
  yaml = YAML(typ="safe")
  rows = yaml.load(HERE / "function-mapping.yaml")
  table = {(row["block"], row["role"]): row for row in rows}
  assert len(rows) == len(table) and table.keys() == pairs
  repo.vocab.functions = FunctionsFile.model_validate(yaml.load(HERE / "functions-draft.yaml")).root
  findings = list(library_findings(repo, Path(".")))
  assert not findings, "\n".join(map(str, findings))
  used: set[str] = set()
  matched: set[tuple[Pair, str, str]] = set()
  for entry in [*repo.applications.values(), *repo.modules.values()]:
    file = str(entry.dir / "semantics.yaml")
    for block in entry.semantics.blocks:
      targets: set[Pair] = set()
      for point in block.datapoints:
        pair = block.block, point.role
        row = table[pair]
        overrides = [
          o for o in row.get("overrides", []) if (o["file"], o["block_id"]) == (file, block.id)
        ]
        if overrides:
          matched.add((pair, file, block.id))
        target = overrides[0] if overrides else row
        fn = repo.vocab.function(target["function"])
        assert fn and target["point"] in fn.points, target
        assert set(fn.points[target["point"]].dpt) == repo.vocab.dpts_for_role(point.role), target
        assert target["side"] in {"actuator", "control"}
        used.add(target["function"])
        targets.add((target["function"], target["side"]))
      assert len(targets) == 1, (file, block.id, targets)
  assert len(matched) == sum(len(row.get("overrides", [])) for row in rows)
  definitions = {fn.id for fn in repo.vocab.functions}
  assert definitions == used, definitions - used
  print(f"Checked {len(used)} functions and {len(matched)} overrides")


if __name__ == "__main__":
  parser = argparse.ArgumentParser(description=__doc__)
  parser.add_argument("--check", action="store_true")
  args = parser.parse_args()
  repo = load_repo(Path("."))
  assert not repo.findings, repo.findings
  pairs = inventory(repo)
  if args.check:
    check(repo, pairs)
