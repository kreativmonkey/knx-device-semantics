from __future__ import annotations

import gzip
import sys
from argparse import Namespace
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, cast

from kds.build import build_model
from kds.bundle import pack

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _run(args: Namespace) -> int:
  root = cast(Path, args.root)
  output = root / cast(Path, args.out)
  try:
    bundle = pack(build_model(root, cast(str, args.data_version)))
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as stream:
      temporary = Path(stream.name)
      try:
        with gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as archive:
          archive.write(bundle.model_dump_json(by_alias=True).encode("utf-8"))
          archive.write(b"\n")
        stream.close()
        temporary.replace(output)
      finally:
        temporary.unlink(missing_ok=True)
  except (OSError, ValueError) as error:
    print(error, file=sys.stderr)
    return 1
  print(f"Built {output}")
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("build", help="build the compressed release bundle")
  parser.add_argument("--out", type=Path, default=Path("dist/knx-device-semantics.json.gz"))
  parser.add_argument("--data-version", default=date.today().strftime("%Y.%m.%d"))
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.set_defaults(handler=_run)
