import re
from collections import defaultdict
from io import StringIO
from pathlib import Path
from typing import cast

from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from kds.appdata import ApplicationData, ComObjectInfo
from kds.files import write_text
from kds.fingerprint import (
  FingerprintConflict,
  fingerprint_path,
  load_fingerprint,
  write_fingerprint,
)
from kds.model import ApplicationFile, Point
from kds.subset import catalog_fingerprint
from kds.vocab import Vocab, load_vocab

_COMMENTED_OBJECT = re.compile(r"^\s*#\s*-\s*com_object:\s+(\S+)", re.MULTILINE)
_EMPTY_SEMANTICS = "verification: inferred\nblocks: []\n"


def _application_update(path: Path, app: ApplicationData, variant: str) -> str | None:
  yaml = YAML(typ="rt")
  yaml.preserve_quotes = True
  yaml.indent(mapping=2, sequence=4, offset=2)
  identity = {
    "manufacturer": app.app_id.manufacturer,
    "application_number": app.app_id.number,
    "variant": variant,
  }
  version = app.app_id.version
  if path.exists():
    raw: object = yaml.load(path)  # pyright: ignore[reportUnknownMemberType]
    current = ApplicationFile.model_validate(raw)
    if any(getattr(current, key) != value for key, value in identity.items()):
      raise ValueError(f"{path} belongs to a different application")
    if version in current.versions:
      return None
    data = cast(dict[str, object], raw)
    cast(list[str], data["versions"]).append(DoubleQuotedScalarString(version))
  else:
    data = {
      "manufacturer": identity["manufacturer"],
      "application_number": DoubleQuotedScalarString(identity["application_number"]),
      "name": f"Application {app.app_id.number}",
      "variant": variant,
      "versions": [DoubleQuotedScalarString(version)],
      "derived_activation": app.activation is not None,
    }
    ApplicationFile.model_validate(data)
  output = StringIO()
  yaml.dump(data, output)  # pyright: ignore[reportUnknownMemberType]
  return output.getvalue()


def _mappings(value: object) -> list[dict[str, object]]:
  if not isinstance(value, list):
    return []
  return [
    cast(dict[str, object], item) for item in cast(list[object], value) if isinstance(item, dict)
  ]


def _known_objects(text: str) -> set[str]:
  ids = {identifier.strip("\"'") for identifier in _COMMENTED_OBJECT.findall(text)}
  yaml = YAML(typ="rt")
  document: object = yaml.load(text)  # pyright: ignore[reportUnknownMemberType]
  if not isinstance(document, dict):
    raise ValueError("Expected a mapping in semantics.yaml")
  for block in _mappings(cast(dict[str, object], document).get("blocks")):
    for datapoint in _mappings(block.get("datapoints")):
      identifier = datapoint.get("com_object")
      if isinstance(identifier, str):
        ids.add(identifier)
  return ids


def _words(text: str) -> set[str]:
  return set(re.findall(r"[^\W_]+", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text).casefold()))


def _suggest(ko: ComObjectInfo, vocab: Vocab) -> str | None:
  if not ko.dpt or not ("T" in ko.flags or "W" in ko.flags):
    return None
  types = set(ko.dpt.split())
  words: set[str] = _words(ko.name) if len(ko.name) <= 60 else set()
  ranked: list[tuple[tuple[bool, int, bool, bool], str]] = []
  for fn in vocab.functions:
    for point in fn.points:
      # Prefer the defining function over every descendant inheriting the point.
      if not isinstance(point, Point) or not types.intersection(point.dpt):
        continue
      names = [point.id, point.name, fn.name, *(t.name or "" for t in point.translations.values())]
      overlap = len(words & _words(" ".join(names))) + len(words & _words(point.id))
      rank = (point.dpt[0] in types, overlap, point.standard is not None, point.standard == "DR-1")
      if point.flow == "both":
        sides = ("actuator", "control")
      else:
        sender, receiver = point.flow.split("-to-")
        sides = (sender if "T" in ko.flags else receiver,)
      for side in sides:
        ranked.append((rank, f"{fn.id}/{point.id} ({side})"))
  if not ranked:
    return None
  best = max(rank for rank, _ in ranked)
  return ", ".join(sorted(label for rank, label in ranked if rank == best)[:3])


def _stub(channel: str | None, objects: list[ComObjectInfo], vocab: Vocab) -> str:
  if channel is None:
    lines = ["# Communication objects without a channel", "# - id: unassigned"]
  else:
    lines = [f"# {channel}", f"# - id: {channel.lower()}"]
  lines.extend(["#   function: <function-id>", "#   side: <actuator or control>"])
  if channel is not None:
    lines.append(f"#   channel: {channel}")
  lines.append("#   datapoints:")
  for ko in sorted(objects, key=lambda item: (item.number is None, item.number or 0, item.id)):
    name = " ".join(ko.name.split()) if len(ko.name) <= 60 else ""
    number = "?" if ko.number is None else str(ko.number)
    label = f"{number} {name}".rstrip()
    if ko.dpt:
      label += " | " + " ".join(ko.dpt.split())
    if suggestion := _suggest(ko, vocab):
      lines.append(f"# suggest: {suggestion}")
    lines.extend([f"#     - com_object: {ko.id}  # {label}", "#       point: <point-id>"])
  return "\n".join(lines)


def _append_stubs(
  app: ApplicationData, path: Path, channels: list[str] | None, vocab: Vocab
) -> str | None:
  channel_ids = dict.fromkeys(channel.id for channel in app.channels)
  if channels is not None and (unknown := set(channels) - channel_ids.keys()):
    raise ValueError("Unknown channel IDs: " + ", ".join(sorted(unknown)))
  existing = path.exists()
  text = path.read_bytes().decode("utf-8") if existing else _EMPTY_SEMANTICS
  known = _known_objects(text)
  objects: dict[str | None, list[ComObjectInfo]] = defaultdict(list)
  for ko in app.com_objects:
    if ko.id not in known and (channels is None or ko.channel in channels):
      objects[ko.channel].append(ko)
  selected = channel_ids if channels is None else dict.fromkeys(channels)
  stubs = [
    _stub(channel, objects[channel], vocab)
    for channel in selected
    if not existing or objects[channel]
  ]
  if objects[None]:
    stubs.append(_stub(None, objects[None], vocab))
  if not stubs:
    return None if existing else text
  end = "\n" if text.endswith("\n") else "\n\n"
  return text + end + "\n\n".join(stubs) + "\n"


def _write_local_help(app: ApplicationData, root: Path) -> None:
  path = root / "local" / "scaffold" / f"{app.app_id.full}.txt"
  path.parent.mkdir(parents=True, exist_ok=True)
  lines = [app.app_id.full]
  for item in (*app.channels, *app.com_objects, *app.parameters):
    labels = [("Text", item.text)]
    if isinstance(item, ComObjectInfo):
      labels.append(("FunctionText", item.function_text))
    for label, value in labels:
      if value:
        lines.append(f"{item.id} {label}: {value}")
  write_text(path, "\n".join(lines) + "\n")


def scaffold(
  app: ApplicationData, root: Path, variant: str, channels: list[str] | None = None
) -> Path:
  fingerprint = fingerprint_path(root, app.app_id, variant)
  directory = fingerprint.parent.parent
  application = directory / "application.yaml"
  semantics = directory / "semantics.yaml"
  profiles = directory / "profiles.yaml"
  application_text = _application_update(application, app, variant)
  semantics_text = _append_stubs(app, semantics, channels, load_vocab(root))
  if fingerprint.is_file() and (previous := load_fingerprint(fingerprint)).hash != app.app_id.hash:
    raise FingerprintConflict(
      f"R15: {fingerprint} already has hash {previous.hash}; new hash is {app.app_id.hash}"
    )
  write_fingerprint(app, root / "local", variant)
  directory.mkdir(parents=True, exist_ok=True)
  _write_local_help(app, root)
  if application_text is not None:
    write_text(application, application_text)
  if semantics_text is not None:
    write_text(semantics, semantics_text)
  try:
    with profiles.open("x", encoding="utf-8") as stream:
      stream.write("profiles: []\n")
  except FileExistsError:
    pass
  if not fingerprint.exists():
    write_fingerprint(app, root, variant, data=catalog_fingerprint(app, root, directory))
  return directory
