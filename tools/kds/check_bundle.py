"""Compare the release reader's expanded output with a saved 1.2 bundle."""

from argparse import ArgumentParser
from pathlib import Path

from kds.bundle import load


def main() -> None:
  parser = ArgumentParser(description=__doc__)
  parser.add_argument("baseline", type=Path)
  parser.add_argument("release", type=Path)
  args = parser.parse_args()
  baseline = load(args.baseline)
  current = load(args.release)
  previous_apps = baseline.pop("applications")
  current_apps = current.pop("applications")
  # The release date may change between builds of the same data.
  baseline.pop("data_version")
  current.pop("data_version")
  if baseline != current:
    raise SystemExit("Expanded bundle metadata differs")
  if len(previous_apps) != len(current_apps):
    raise SystemExit(f"Application count differs: {len(previous_apps)} vs {len(current_apps)}")
  for previous, actual in zip(previous_apps, current_apps, strict=True):
    differences = [key for key, value in previous.items() if actual.get(key) != value]
    if differences or previous.keys() != actual.keys():
      identity = " ".join(
        previous[key] for key in ("manufacturer", "application_number", "version")
      )
      raise SystemExit(f"{identity}: expanded application differs in {differences}")
  print(f"Equivalent expanded bundles for {len(previous_apps)} application versions")


if __name__ == "__main__":
  main()
