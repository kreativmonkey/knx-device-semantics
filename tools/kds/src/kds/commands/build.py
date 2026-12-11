from __future__ import annotations

import json
import sys
from argparse import Namespace
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, cast

from kds.build import build_bundle
from kds.files import write_text

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _run(args: Namespace) -> int:
  root = cast(Path, args.root)
  output = root / cast(Path, args.out)
  try:
    bundle = build_bundle(root, cast(str, args.data_version))
    output.parent.mkdir(parents=True, exist_ok=True)
    write_text(output, json.dumps(bundle, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
  except (OSError, ValueError) as error:
    print(error, file=sys.stderr)
    return 1
  print(f"Built {output}")
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("build", help="build the release JSON bundle")
  parser.add_argument("--out", type=Path, default=Path("dist/knx-device-semantics.json"))
  parser.add_argument("--data-version", default=date.today().strftime("%Y.%m.%d"))
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.set_defaults(handler=_run)
