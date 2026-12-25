"""One-off migration from the reviewed v1 snapshot. Run from the repository root."""

import argparse
import re
import subprocess
from pathlib import Path
from shutil import copyfile

from ruamel.yaml import YAML

yaml = YAML()
yaml.preserve_quotes = True
yaml.width = 98
yaml.indent(mapping=2, sequence=4, offset=2)
here = Path(__file__).parent
rows = {(row["block"], row["role"]): row for row in yaml.load(here / "function-mapping.yaml")}
parser = argparse.ArgumentParser()
parser.add_argument("--check", action="store_true")
check = parser.parse_args().check


def before(path: Path) -> str:
  return subprocess.check_output(["git", "show", f"512e3e7:{path}"], text=True)


count = 0
for folder in ("devices", "modules", "examples"):
  for path in sorted(Path(folder).glob("*/*/semantics.yaml")):
    text = before(path)
    original = yaml.load(text)
    lines = text.splitlines(keepends=True)
    for b in original["blocks"]:
      targets = []
      for dp in b["datapoints"]:
        row = rows[b["block"], dp["role"]]
        target = next(
          (
            o
            for o in row.get("overrides", [])
            if o["file"] == str(path) and o["block_id"] == b["id"]
          ),
          row,
        )
        side = target["side"]
        if dp["com_object"] in ("$day-night-status-b", "$day-night-switch-status"):
          side = "control"
        targets.append((target["function"], target["point"], side))
      assert len({t[0] for t in targets}) == 1
      fn = targets[0][0]
      side = "actuator" if any(t[2] == "actuator" for t in targets) else "control"
      i, col = b.lc.key("block")
      assert lines[i].strip().startswith("block:")
      lines[i] = lines[i].replace(
        "block: " + b["block"], f"function: {fn}\n" + " " * col + "side: " + side
      )
      if "function_types" in b:
        j, _ = b.lc.key("function_types")
        lines[j] = ""
        while j + 1 < len(lines) and re.match(r"\s*- FT-", lines[j + 1]):
          j += 1
          lines[j] = ""
        del b["function_types"]
      del b["block"]
      b.update(function=fn, side=side)
      for dp, (_, point, effective) in zip(b["datapoints"], targets, strict=True):
        j, col = dp.lc.key("role")
        new = f"point: {point}"
        if effective != side:
          dp["side"] = effective
          new += "\n" + " " * col + "side: " + effective
        lines[j] = lines[j].replace("role: " + dp.pop("role"), new, 1)
        dp["point"] = point
        count += 1
    if not check:
      path.write_text("".join(lines))
    assert yaml.load(path) == original, path
print(f"Verified {count} datapoints")
if not check:
  path = Path("library/profiles.yaml")
  profiles = yaml.load(before(path))
  for profile in profiles["profile_types"]:
    for item in profile["requires"]:
      block = item.pop("block")
      entries = [rows[block, r] for r in item.pop("roles")]
      assert len({(e["function"], e["side"]) for e in entries}) == 1, profile
      item.update(
        function=entries[0]["function"],
        side=entries[0]["side"],
        points=[e["point"] for e in entries],
      )
      if profile["id"] == "button.short-switch-long-blind" and item["function"] == "input.button":
        item["side"] = "control"
    profile.pop("standard_candidate", None)
  yaml.dump(profiles, path)
  path.write_text("\n".join(line.rstrip() for line in path.read_text().splitlines()) + "\n")
  path = Path("vocab/dpt-equivalences.yaml")
  text = before(path)
  for role, fn, point in [
    ("DR-1", "light.switch", "switch"),
    ("DR-2", "light.switch", "status"),
    ("DR-5", "shading.blind", "move"),
    ("DR-6", "shading.blind", "step-stop"),
    ("DR-7", "weather.alarm", "wind"),
    ("XDR-RawButton", "input.button", "state"),
  ]:
    text = text.replace(f"- role: {role}\n", f"- function: {fn}\n    point: {point}\n")
  path.write_text(text)
  copyfile(here / "functions-draft.yaml", "vocab/functions.yaml")
  Path("vocab/extensions.yaml").unlink(missing_ok=True)
