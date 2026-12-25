from __future__ import annotations

import json
import sys
from argparse import Namespace
from pathlib import Path
from typing import TYPE_CHECKING, cast
from zipfile import BadZipFile

from lxml.etree import XMLSyntaxError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.appdata import AppId, parse_app_id
from kds.fingerprint import (
  check_fingerprint,
  compare_builds,
  fingerprint_path,
  load_fingerprint,
  write_fingerprint,
)
from kds.model import ApplicationFile, BuildCompatibility
from kds.source import (
  list_applications,
  read_application,
  report_application_warnings,
)
from kds.subset import catalog_fingerprint

if TYPE_CHECKING:
  from kds.cli import Subparsers


def _mapped_variant(root: Path, app: AppId, hint: str | None) -> str:
  matches: list[str] = []
  prefix = f"{app.number}-"
  paths = sorted((root / "devices" / app.manufacturer).glob(f"{prefix}*/application.yaml"))
  yaml = YAML(typ="safe")
  for path in paths:
    variant = path.parent.name.removeprefix(prefix)
    if hint is not None and variant != hint:
      continue
    document: object = yaml.load(path)  # pyright: ignore[reportUnknownMemberType]
    if not isinstance(document, dict):
      raise ValueError(f"Expected an application mapping in {path}")
    data = cast(dict[str, object], document)
    versions = data.get("versions")
    if (
      data.get("manufacturer") == app.manufacturer
      and data.get("application_number") == app.number
      and data.get("variant", variant) == variant
      and isinstance(versions, list)
      and app.version in versions
    ):
      matches.append(variant)
  if len(matches) != 1:
    reason = "Ambiguous" if matches else "Missing"
    raise ValueError(f"{reason} application.yaml mapping for {app.full} under {root / 'devices'}")
  return matches[0]


def _compatible_hashes(root: Path, app: AppId, variant: str) -> dict[str, BuildCompatibility]:
  path = fingerprint_path(root, app, variant).parent.parent / "application.yaml"
  if not path.is_file():
    return {}
  data: object = YAML(typ="safe").load(path)  # pyright: ignore[reportUnknownMemberType]
  metadata = ApplicationFile.model_validate(data)
  if (metadata.manufacturer, metadata.application_number, metadata.variant) != (
    app.manufacturer,
    app.number,
    variant,
  ) or app.version not in metadata.versions:
    return {}
  return metadata.compatible_build_hashes.get(app.version, {})


def _run(args: Namespace) -> int:
  root = cast(Path, args.root)
  source = cast(Path, args.source)
  variant = cast(str | None, args.variant)
  try:
    if args.all:
      ids = list_applications(source)
      if not ids:
        raise ValueError(f"No applications found in {source}")
      applications = [(full, _mapped_variant(root, parse_app_id(full), variant)) for full in ids]
    else:
      if variant is None:
        raise ValueError("--variant is required when fingerprinting a single application")
      applications = [(cast(str | None, args.app), variant)]
    for full, target_variant in applications:
      app = read_application(source, full)
      directory = fingerprint_path(root, app.app_id, target_variant).parent.parent
      if args.compare is not None:
        canonical_source = cast(Path, args.compare)
        fingerprint = load_fingerprint(fingerprint_path(root, app.app_id, target_variant))
        canonical = read_application(canonical_source, fingerprint.application_id)
        proof = compare_builds(
          canonical,
          canonical.activation_sha256,
          app,
          app.activation_sha256,
          root,
          target_variant,
          data=catalog_fingerprint(canonical, root, directory),
        )
        print(json.dumps({app.app_id.version: {app.app_id.hash: proof.model_dump()}}))
      elif args.check:
        proofs = _compatible_hashes(root, app.app_id, target_variant)
        print(
          check_fingerprint(
            app,
            root,
            target_variant,
            compatible_builds=proofs,
            activation_sha256=app.activation_sha256 if app.app_id.hash in proofs else None,
            data=catalog_fingerprint(app, root, directory),
          )
        )
      elif args.subset:
        print(
          write_fingerprint(
            app,
            root,
            target_variant,
            force=bool(args.force),
            data=catalog_fingerprint(app, root, directory),
          )
        )
      else:
        print(write_fingerprint(app, root / "local", target_variant, force=bool(args.force)))
      report_application_warnings(app)
  except (OSError, ValueError, BadZipFile, XMLSyntaxError, YAMLError, RuntimeError) as error:
    print(error, file=sys.stderr)
    return 1
  return 0


def register(subparsers: Subparsers) -> None:
  parser = subparsers.add_parser("fingerprint", help="write application fingerprints")
  parser.add_argument("source", type=Path)
  selector = parser.add_mutually_exclusive_group()
  selector.add_argument("--app", help="select an application by full ID")
  selector.add_argument("--all", action="store_true", help="use repository mappings for all apps")
  parser.add_argument("--variant", help="set the application directory variant")
  parser.add_argument("--root", type=Path, default=Path("."))
  parser.add_argument(
    "--subset", action="store_true", help="write the publishable catalogue fingerprint"
  )
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument("--force", action="store_true", help="replace a conflicting fingerprint")
  mode.add_argument("--check", action="store_true", help="verify the fingerprint without writing")
  mode.add_argument(
    "--compare",
    type=Path,
    metavar="CANONICAL_SOURCE",
    help="compare activation and fingerprint records with a reviewed canonical source",
  )
  parser.set_defaults(handler=_run)
