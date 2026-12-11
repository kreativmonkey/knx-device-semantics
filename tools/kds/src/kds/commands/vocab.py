from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path
from typing import TYPE_CHECKING, cast
from zipfile import BadZipFile

from lxml.etree import XMLSyntaxError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.vocab import build_standard_vocab

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _update(args: Namespace) -> int:
  try:
    data = build_standard_vocab(cast(Path, args.source))
    path = Path("vocab/standard.yaml")
    path.parent.mkdir(parents=True, exist_ok=True)
    yaml = YAML()
    yaml.indent(mapping=2, sequence=4, offset=2)
    yaml.dump(data, path)  # pyright: ignore[reportUnknownMemberType]
  except (OSError, ValueError, BadZipFile, XMLSyntaxError, YAMLError, KeyError) as error:
    print(error, file=sys.stderr)
    return 1
  print(path)
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("vocab", help="manage the standard vocabulary")
  verbs = parser.add_subparsers(dest="action", required=True)
  update = verbs.add_parser("update", help="generate vocabulary from KNX master data")
  update.add_argument("source", type=Path)
  update.set_defaults(handler=_update)
