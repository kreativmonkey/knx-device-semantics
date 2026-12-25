import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any, cast
from zipfile import ZipFile

from lxml import etree
from pydantic import BaseModel, ConfigDict, Field
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.model import DomainsFile, DptEquivalence, ExtensionsFile, Function, FunctionsFile, Point
from kds.source import Element

type VocabEntry = dict[str, Any]
type VocabData = dict[str, list[VocabEntry]]
type _Labels = dict[tuple[str, str], str]


class _StandardEntry(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)

  id: str


class StandardManufacturer(_StandardEntry):
  name: str


class StandardNamed(StandardManufacturer):
  number: int


class StandardDatapointType(StandardNamed):
  subtypes: list[StandardNamed]


class StandardFunctionPoint(_StandardEntry):
  text: str
  role: str
  dpt: str
  characteristics: str | None


class StandardFunctionType(_StandardEntry):
  number: int
  text: str
  status: str | None
  function_points: list[StandardFunctionPoint]


class StandardFunctionalBlock(StandardManufacturer):
  object_type: int | None
  properties: list[_StandardEntry]


class StandardVocabulary(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)

  datapoint_roles: list[StandardNamed] = Field(default_factory=list[StandardNamed])
  function_types: list[StandardFunctionType] = Field(default_factory=list[StandardFunctionType])
  functional_blocks: list[StandardFunctionalBlock] = Field(
    default_factory=list[StandardFunctionalBlock]
  )
  datapoint_types: list[StandardDatapointType] = Field(default_factory=list[StandardDatapointType])
  manufacturers: list[StandardManufacturer] = Field(default_factory=list[StandardManufacturer])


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
class ResolvedFunction:
  definition: Function
  points: dict[str, Point]
  origins: dict[str, str]


@dataclass
class Vocab:
  standard: VocabData
  extensions: VocabData
  equivalences: list[DptEquivalence] = field(default_factory=list[DptEquivalence])
  functions: list[Function] = field(default_factory=list[Function])
  domains: list[str] = field(default_factory=list[str])

  @cached_property
  def _definitions(self) -> dict[str, Function]:
    return {fn.id: fn for fn in self.functions}

  def function_chain(self, id: str) -> list[str]:
    chain: list[str] = []
    pending = [id]
    while pending:
      current = pending.pop()
      if current in self._definitions and current not in chain:
        chain.append(current)
        pending.extend(reversed(self._definitions[current].extends))
    return chain

  @cached_property
  def _resolved(self) -> dict[str, ResolvedFunction | str]:
    results: dict[str, ResolvedFunction | str] = {}

    def visit(key: str) -> ResolvedFunction | str:
      if key not in results:
        results[key] = resolve(key)
      return results[key]

    def resolve(key: str) -> ResolvedFunction | str:
      if key in results:
        return results[key]
      if key not in self._definitions:
        return f"Unknown function {key}"
      results[key] = "Function inheritance cycle"
      fn = self._definitions[key]
      points: dict[str, Point] = {}
      origins: dict[str, str] = {}
      for ancestor in fn.extends:
        parent = visit(ancestor)
        if isinstance(parent, str):
          return parent
        for pid, point in parent.points.items():
          if pid in points:
            if origins[pid] != parent.origins[pid]:
              return f"Conflicting origins for {pid}"
            prev = points[pid]
            common = [d for d in prev.dpt if d in point.dpt]
            if not common:
              return f"Incompatible restrictions on {pid}"
            point = point.model_copy(
              update={
                "dpt": common,
                "senders": "one" if "one" in (prev.senders, point.senders) else "many",
              }
            )
          points[pid] = point
          origins[pid] = parent.origins[pid]
      seen: set[str] = set()
      for item in fn.points:
        pid = item.id
        if pid in seen:
          return f"Duplicate point {pid}"
        seen.add(pid)
        if isinstance(item, Point):
          if pid in points:
            return f"Redefines inherited point {pid}"
          points[pid] = item
          origins[pid] = key
        else:
          inherited = points.get(pid)
          if not inherited or not (item.dpt or item.senders):
            return f"Invalid restriction on {pid}"
          if (item.dpt and not set(item.dpt) <= set(inherited.dpt)) or (
            item.senders == "many" and inherited.senders == "one"
          ):
            return f"Restriction widens {pid}"
          points[pid] = inherited.model_copy(update=item.model_dump(exclude_none=True))
      return ResolvedFunction(fn, points, origins)

    for name in self._definitions:
      results[name] = visit(name)
    return results

  def resolution_error(self, id: str) -> str | None:
    result = self._resolved.get(id)
    return result if isinstance(result, str) else None

  def function(self, id: str) -> ResolvedFunction | None:
    result = self._resolved.get(id)
    return result if isinstance(result, ResolvedFunction) else None

  def pairs(self, fn_a: str, fn_b: str, point: str) -> bool:
    a, b = self.function(fn_a), self.function(fn_b)
    return bool(a and b and point in a.origins and a.origins[point] == b.origins.get(point))

  @cached_property
  def _equivalence_contexts(
    self,
  ) -> dict[tuple[str, str], list[tuple[str, re.Pattern[str], list[str]]]]:
    contexts: dict[tuple[str, str], list[tuple[str, re.Pattern[str], list[str]]]] = {}
    for equivalence in self.equivalences:
      for location, refs in equivalence.contexts.items():
        file, _, block = location.partition("#")
        rules = contexts.setdefault((file, equivalence.role), [])
        for ref in refs:
          if ref.startswith("native:"):
            pattern = f".+_MI-[0-9-]+_(?:SM-[0-9]+_)*{re.escape(ref.removeprefix('native:'))}"
          elif ref.startswith("pattern:"):
            pattern = ref.removeprefix("pattern:")
          else:
            pattern = re.escape(ref)
          rules.append((block, re.compile(pattern), equivalence.dpts))
    return contexts

  def equivalent_dpts(self, file: str, block_id: str, role: str, ref: str) -> set[str]:
    local_block = block_id.partition("#")[2].partition("/")[2] if "#" in block_id else block_id
    return {
      dpt
      for block, pattern, dpts in self._equivalence_contexts.get((file, role), [])
      if (not block or block == local_block) and pattern.fullmatch(ref)
      for dpt in dpts
    }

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

  def function_points_for_role(
    self, role_id: str, function_types: list[str] | None = None
  ) -> list[VocabEntry]:
    functions = self._functions
    return [
      point
      for key, function in functions.items()
      if function_types is None or key in function_types
      for point in function.get("function_points", [])
      if point["role"] == role_id
    ]

  def dpts_for_role(self, role_id: str, function_types: list[str] | None = None) -> set[str]:
    extension: str | list[str] = self._roles.get(role_id, {}).get("dpt", [])
    dpts = set(extension.split() if isinstance(extension, str) else extension)
    for point in self.function_points_for_role(role_id, function_types):
      dpts.update(point["dpt"].split())
    return dpts


class VocabularyFileError(ValueError):
  def __init__(self, path: Path, message: str) -> None:
    super().__init__(message)
    self.path = path


def _read_yaml(path: Path) -> object:
  yaml = YAML(typ="safe")
  try:
    data: object = yaml.load(path)  # pyright: ignore[reportUnknownMemberType]
  except (OSError, YAMLError) as error:
    raise VocabularyFileError(path, str(error)) from error
  return data


def load_vocabulary_file(path: Path) -> VocabData:
  if not path.exists():
    return {}
  data = _read_yaml(path)
  model = ExtensionsFile if path.name == "extensions.yaml" else StandardVocabulary
  return cast(VocabData, model.model_validate(data).model_dump(exclude_unset=True))


def load_vocab(root: Path) -> Vocab:
  directory = root / "vocab"
  functions = directory / "functions.yaml"
  domains = directory / "domains.yaml"
  return Vocab(
    load_vocabulary_file(directory / "standard.yaml"),
    load_vocabulary_file(directory / "extensions.yaml"),
    functions=FunctionsFile.model_validate(_read_yaml(functions)).root
    if functions.exists()
    else [],
    domains=DomainsFile.model_validate(_read_yaml(domains)).root if domains.exists() else [],
  )
