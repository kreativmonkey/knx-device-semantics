from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path
from typing import TYPE_CHECKING, cast
from zipfile import BadZipFile

from lxml.etree import XMLSyntaxError
from ruamel.yaml.error import YAMLError

from kds.scaffold import scaffold
from kds.source import read_application, report_application_warnings

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _run(args: Namespace) -> int:
  groups = cast(list[list[str]] | None, args.channel)
  channels = [item for group in groups for item in group] if groups is not None else None
  try:
    app = read_application(cast(Path, args.source), cast(str | None, args.app))
    report_application_warnings(app)
    print(scaffold(app, cast(Path, args.root), cast(str, args.variant), channels))
  except (OSError, ValueError, BadZipFile, XMLSyntaxError, YAMLError, RuntimeError) as error:
    print(error, file=sys.stderr)
    return 1
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("scaffold", help="scaffold an application entry")
  parser.add_argument("source", type=Path)
  parser.add_argument("--app", help="select an application by full ID")
  parser.add_argument("--variant", required=True, help="set the application directory variant")
  parser.add_argument("--channel", action="append", nargs="+", help="limit stubs to channel IDs")
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.set_defaults(handler=_run)
