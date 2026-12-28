"""Browse the community vocabulary, including composed points."""

from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path
from typing import TYPE_CHECKING, cast

from kds.model import Function, Point
from kds.vocab import ResolvedFunction, load_vocab

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _name(item: Function | Point, lang: str) -> str:
  translated = item.translations.get(lang)
  return translated.name if translated and translated.name else item.name


def _format(fn: ResolvedFunction, lang: str) -> str:
  definition = fn.definition
  lines = [f"{definition.id}  {_name(definition, lang)}"]
  if definition.extends:
    lines.append("  extends " + ", ".join(definition.extends))
  standard = definition.standard.model_dump(exclude_none=True)
  if standard:
    lines.append("  " + "  ".join(f"{key}={value}" for key, value in standard.items()))
  for p in fn.points.values():
    role = f"  {p.standard}" if p.standard else ""
    lines.append(
      f"  {p.id}  {_name(p, lang)}  {', '.join(p.dpt)}  {p.flow}  senders={p.senders}{role}"
    )
  return "\n".join(lines)


def _run(args: Namespace) -> int:
  try:
    root = cast(Path, args.root)
    vocab = load_vocab(root)
    if not vocab.functions:
      raise ValueError(f"No functions found in {root / 'vocab/functions.yaml'}")
    if args.domain and args.domain not in vocab.domains:
      raise ValueError(f"Unknown domain {args.domain}")
    for definition in sorted(vocab.functions, key=lambda item: item.id):
      if args.domain and definition.id.partition(".")[0] != args.domain:
        continue
      fn = vocab.function(definition.id)
      if fn is None:
        raise ValueError(f"{definition.id}: {vocab.resolution_error(definition.id)}")
      text = _format(fn, cast(str, args.lang))
      if args.query.casefold() in text.casefold():
        print(text)
  except (OSError, ValueError) as error:
    print(error, file=sys.stderr)
    return 1
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("functions", help="list functions and their resolved points")
  parser.add_argument("query", nargs="?", default="", help="filter by name, ID, mapping or DPT")
  parser.add_argument("--domain", help="limit results to one function domain")
  parser.add_argument("--lang", default="en-US", help="prefer translated names, e.g. de-DE")
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.set_defaults(handler=_run)
