import argparse
from collections.abc import Callable
from typing import cast

from kds import __version__
from kds.commands import build, diff, fingerprint, functions, scaffold, schema, validate, vocab

# argparse exposes this type through ArgumentParser.add_subparsers().
type Subparsers = argparse._SubParsersAction[argparse.ArgumentParser]  # pyright: ignore[reportPrivateUsage]


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(prog="kds", description="KNX device semantics tools")
  parser.add_argument("--version", action="store_true", help="show the kds version")
  subparsers = parser.add_subparsers(dest="command")
  fingerprint.register(subparsers)
  vocab.register(subparsers)
  functions.register(subparsers)
  schema.register(subparsers)
  validate.register(subparsers)
  scaffold.register(subparsers)
  diff.register(subparsers)
  build.register(subparsers)
  args = parser.parse_args(argv)
  if args.version:
    print(f"kds {__version__}")
    return 0
  if args.command is None:
    parser.print_help()
    return 0
  handler = cast(Callable[[argparse.Namespace], int], args.handler)
  return handler(args)
