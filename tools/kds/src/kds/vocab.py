from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, cast
from zipfile import ZipFile

from lxml import etree
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.source import Element

type VocabEntry = dict[str, Any]
type VocabData = dict[str, list[VocabEntry]]
type _Labels = dict[tuple[str, str], str]


def _english_labels(root: Element) -> _Labels:
  labels: _Labels = {}
  languages = root.findall(".//{*}Language")
  for language in sorted(languages, key=lambda node: node.get("Identifier") == "en-US"):
    if (language.get("Identifier") or "").split("-")[0] != "en":
      continue
    for element in language.findall(".//{*}TranslationElement"):
      ref = element.get("RefId")
      if ref is None:
        continue
      for translation in element.findall("{*}Translation"):
        attr, text = translation.get("AttributeName"), translation.get("Text")
        if attr in {"Name", "Text"} and text is not None:
          labels[ref, attr] = text
  return labels


def _label(element: Element, attr: str, labels: _Labels) -> str:
  return labels.get((element.get("Id", ""), attr), element.get(attr, ""))


def _named(element: Element, labels: _Labels) -> VocabEntry:
  return {
    "id": element.get("Id"),
    "number": int(element.get("Number", "0")),
    "name": _label(element, "Name", labels),
  }


def _function_type(element: Element, labels: _Labels) -> VocabEntry:
  return {
    "id": element.get("Id"),
    "number": int(element.get("Number", "0")),
    "text": _label(element, "Text", labels),
    "status": element.get("Status"),
    "function_points": [
      {
        "id": point.get("Id"),
        "text": _label(point, "Text", labels),
        "role": point.get("Role") or point.get("DatapointRole"),
        "dpt": point.get("DatapointType"),
        "characteristics": point.get("Characteristics"),
      }
      for point in element.findall(".//{*}FunctionPoint")
    ],
  }


def _block(element: Element, labels: _Labels) -> VocabEntry:
  parameters = element.find("{*}Parameters")
  object_type = (
    parameters.get("ObjectType") if parameters is not None else element.get("ObjectType")
  )
  return {
    "id": element.get("Id"),
    "name": _label(element, "Name", labels),
    "object_type": int(object_type.removeprefix("OT-")) if object_type is not None else None,
    "properties": [
      {"id": property_id}
      for node in element.findall(".//{*}Parameter")
      if (property_id := node.get("Property") or node.get("Id")) is not None
      and property_id.startswith("PID-")
    ],
  }


def build_standard_vocab(master: Path) -> VocabData:
  parser = etree.XMLParser(resolve_entities=False, no_network=True)
  if master.suffix.lower() == ".knxprod":
    with ZipFile(master) as archive, archive.open("knx_master.xml") as stream:
      root = etree.parse(stream, parser).getroot()
  else:
    root = etree.parse(master, parser).getroot()
  if root.find("{*}MasterData") is None and root.tag.rpartition("}")[2] != "MasterData":
    raise ValueError(f"No KNX master data found in {master}")
  labels = _english_labels(root)
  return {
    "datapoint_roles": [
      _named(node, labels) for node in root.findall(".//{*}DatapointRole") if node.get("Id")
    ],
    "function_types": [
      _function_type(node, labels) for node in root.findall(".//{*}FunctionType") if node.get("Id")
    ],
    "functional_blocks": [
      _block(node, labels) for node in root.findall(".//{*}FunctionalBlock") if node.get("Id")
    ],
    "datapoint_types": [
      _named(node, labels)
      | {"subtypes": [_named(sub, labels) for sub in node.findall(".//{*}DatapointSubtype")]}
      for node in root.findall(".//{*}DatapointType")
      if node.get("Id")
    ],
  }


def _index(entries: list[VocabEntry]) -> dict[str, VocabEntry]:
  return {entry["id"]: entry for entry in entries}


@dataclass
class Vocab:
  standard: VocabData
  extensions: VocabData

  @cached_property
  def _roles(self) -> dict[str, VocabEntry]:
    return _index(self.extensions.get("roles", []) + self.standard.get("datapoint_roles", []))

  @cached_property
  def _blocks(self) -> dict[str, VocabEntry]:
    return _index(self.extensions.get("blocks", []) + self.standard.get("functional_blocks", []))

  @cached_property
  def _properties(self) -> dict[str, VocabEntry]:
    properties = self.extensions.get("properties", []) + [
      prop
      for block in self.standard.get("functional_blocks", [])
      for prop in block.get("properties", [])
    ]
    return _index(properties)

  @cached_property
  def _functions(self) -> dict[str, VocabEntry]:
    return _index(self.standard.get("function_types", []))

  def role(self, id: str) -> VocabEntry | None:
    return self._roles.get(id)

  def block(self, id: str) -> VocabEntry | None:
    return self._blocks.get(id)

  def property(self, id: str) -> VocabEntry | None:
    return self._properties.get(id)

  def function_type(self, id: str) -> VocabEntry | None:
    return self._functions.get(id)

  def dpts_for_role(self, role_id: str) -> set[str]:
    extension: str | list[str] = self._roles.get(role_id, {}).get("dpt", [])
    dpts = set(extension.split() if isinstance(extension, str) else extension)
    for function in self._functions.values():
      for point in function.get("function_points", []):
        if point.get("role") == role_id and point.get("dpt"):
          dpts.update(point["dpt"].split())
    return dpts


class VocabularyFileError(ValueError):
  def __init__(self, path: Path, message: str) -> None:
    super().__init__(message)
    self.path = path


def load_vocabulary_file(path: Path) -> VocabData:
  if not path.exists():
    return {}
  yaml = YAML(typ="safe")
  try:
    data: object = yaml.load(path)  # pyright: ignore[reportUnknownMemberType]
  except (OSError, YAMLError) as error:
    raise VocabularyFileError(path, str(error)) from error
  if not isinstance(data, dict):
    raise VocabularyFileError(path, "Expected a mapping of vocabulary entries")
  for section, entries in cast(dict[object, object], data).items():
    if not isinstance(section, str) or not isinstance(entries, list):
      raise VocabularyFileError(path, "Expected named vocabulary lists")
    for entry in cast(list[object], entries):
      if not isinstance(entry, dict) or not isinstance(cast(VocabEntry, entry).get("id"), str):
        raise VocabularyFileError(path, f"Expected vocabulary entries with an ID in {section}")
  return cast(VocabData, data)


def load_vocab(root: Path) -> Vocab:
  directory = root / "vocab"
  return Vocab(
    load_vocabulary_file(directory / "standard.yaml"),
    load_vocabulary_file(directory / "extensions.yaml"),
  )
