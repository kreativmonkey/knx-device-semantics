from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from kds.validate import validate

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _run(args: Namespace) -> int:
  findings = validate(
    cast(Path, args.root), cast(list[Path], args.paths) or None, full=bool(args.full)
  )
  for item in findings:
    print(item)
  if not findings:
    print("Validation passed.")
  return int(any(item.severity == "error" for item in findings))


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("validate", help="validate repository source data")
  parser.add_argument("paths", type=Path, nargs="*")
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.add_argument("--full", action="store_true", help="use full local fingerprints")
  parser.set_defaults(handler=_run)
