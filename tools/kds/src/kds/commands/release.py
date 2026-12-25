from __future__ import annotations

import subprocess
import sys
from argparse import Namespace
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from kds.release import next_version

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _next_version(args: Namespace) -> int:
  try:
    tags = subprocess.check_output(["git", "tag", "--list", "v*"], text=True)
  except (OSError, subprocess.CalledProcessError) as error:
    print(error, file=sys.stderr)
    return 1
  print("v" + next_version(args.date, tags.splitlines()))
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("release", help="prepare a release")
  verbs = parser.add_subparsers(dest="action", required=True)
  version = verbs.add_parser("next-version", help="print the next unused release tag")
  version.add_argument(
    "--date",
    type=date.fromisoformat,
    default=datetime.now(UTC).date(),
    metavar="YYYY-MM-DD",
    help="override today's UTC date",
  )
  version.set_defaults(handler=_next_version)
