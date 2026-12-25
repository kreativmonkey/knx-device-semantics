from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel

from kds.bundle import CompactBundle
from kds.model import (
  ApplicationFile,
  DomainsFile,
  DptEquivalencesFile,
  ExtensionsFile,
  FamiliesFile,
  FunctionsFile,
  LibraryProfilesFile,
  ModuleFile,
  ProfilesFile,
  SemanticsFile,
)

if TYPE_CHECKING:
  from kds.cli import Subparsers

_MODELS: dict[str, type[BaseModel]] = {
  "application": ApplicationFile,
  "bundle": CompactBundle,
  "dpt-equivalences": DptEquivalencesFile,
  "extensions": ExtensionsFile,
  "domains": DomainsFile,
  "functions": FunctionsFile,
  "library-profiles": LibraryProfilesFile,
  "library-families": FamiliesFile,
  "module": ModuleFile,
  "profiles": ProfilesFile,
  "semantics": SemanticsFile,
}


def _export(args: Namespace) -> int:
  root = Path("schema")
  check = bool(args.check)
  stale = False
  try:
    if not check:
      root.mkdir(exist_ok=True)
    for name, model in _MODELS.items():
      path = root / f"{name}.schema.json"
      expected = (
        json.dumps(model.model_json_schema(), indent=2, ensure_ascii=False) + "\n"
      ).encode()
      if check:
        if not path.is_file() or path.read_bytes() != expected:
          print(f"{path} is missing or out of date", file=sys.stderr)
          stale = True
      else:
        path.write_bytes(expected)
  except OSError as error:
    print(error, file=sys.stderr)
    return 1
  return int(stale)


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("schema", help="manage source-file JSON Schemas")
  verbs = parser.add_subparsers(dest="action", required=True)
  export = verbs.add_parser("export", help="generate source-file JSON Schemas")
  export.add_argument("--check", action="store_true", help="check for differences without writing")
  export.set_defaults(handler=_export)
