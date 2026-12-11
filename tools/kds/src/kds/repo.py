from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.fingerprint import FINGERPRINT_SUFFIX, Fingerprint, load_fingerprint
from kds.model import (
  ApplicationFile,
  ExtensionsFile,
  LibraryProfilesFile,
  ModuleFile,
  ProfilesFile,
  SemanticsFile,
)
from kds.vocab import Vocab, VocabData, VocabularyFileError, load_vocabulary_file


@dataclass(frozen=True)
class Finding:
  rule: str
  severity: Literal["error", "warning"]
  file: Path
  yaml_path: str
  message: str

  def __str__(self) -> str:
    return f"{self.file}:{self.yaml_path}: {self.rule} {self.severity}: {self.message}"


@dataclass(frozen=True)
class SchemaFailure:
  finding: Finding
  location: tuple[str | int, ...]
  kind: str


@dataclass
class AppEntry:
  dir: Path
  application: ApplicationFile
  semantics: SemanticsFile
  profiles: ProfilesFile
  fingerprints: dict[str, Fingerprint]


@dataclass
class ModuleEntry:
  dir: Path
  module: ModuleFile
  semantics: SemanticsFile
  profiles: ProfilesFile


@dataclass
class Repo:
  applications: dict[Path, AppEntry]
  modules: dict[str, ModuleEntry]
  vocab: Vocab
  library: LibraryProfilesFile
  findings: list[Finding] = field(default_factory=list[Finding])
  schema_failures: list[SchemaFailure] = field(default_factory=list[SchemaFailure])


@dataclass
class _Diagnostics:
  findings: list[Finding] = field(default_factory=list[Finding])
  schema_failures: list[SchemaFailure] = field(default_factory=list[SchemaFailure])


def _yaml_path(location: tuple[str | int, ...]) -> str:
  if not location:
    return "$"
  result = ""
  for part in location:
    if isinstance(part, int):
      result += f"[{part}]"
    else:
      result += f".{part}" if result else part
  return result


def _validation_errors(path: Path, error: ValidationError, diagnostics: _Diagnostics) -> None:
  for detail in error.errors(include_url=False, include_context=False, include_input=False):
    location = detail["loc"]
    finding = Finding("R01", "error", path, _yaml_path(location), detail["msg"])
    diagnostics.findings.append(finding)
    diagnostics.schema_failures.append(SchemaFailure(finding, location, detail["type"]))


def _read_model[T: BaseModel](
  path: Path, model: type[T], diagnostics: _Diagnostics, *, default: T | None = None
) -> T | None:
  if default is not None and not path.exists():
    return default
  yaml = YAML(typ="safe")
  try:
    data: object = yaml.load(path)  # pyright: ignore[reportUnknownMemberType]
    return model.model_validate(data)
  except ValidationError as error:
    _validation_errors(path, error, diagnostics)
  except (OSError, YAMLError, UnicodeError) as error:
    diagnostics.findings.append(Finding("R01", "error", path, "$", str(error)))
  return None


def _entry_content(
  directory: Path, diagnostics: _Diagnostics
) -> tuple[SemanticsFile, ProfilesFile] | None:
  semantics = _read_model(
    directory / "semantics.yaml",
    SemanticsFile,
    diagnostics,
    default=SemanticsFile(verification="inferred", blocks=[]),
  )
  profiles = _read_model(
    directory / "profiles.yaml", ProfilesFile, diagnostics, default=ProfilesFile(profiles=[])
  )
  if semantics is None or profiles is None:
    return None
  return semantics, profiles


def _entry_fingerprints(directory: Path, diagnostics: _Diagnostics) -> dict[str, Fingerprint]:
  fingerprints: dict[str, Fingerprint] = {}
  for path in sorted((directory / "fingerprints").glob(f"*{FINGERPRINT_SUFFIX}")):
    try:
      fingerprints[path.name.removesuffix(FINGERPRINT_SUFFIX)] = load_fingerprint(path)
    except ValidationError as error:
      _validation_errors(path, error, diagnostics)
    except (OSError, ValueError) as error:
      diagnostics.findings.append(Finding("R01", "error", path, "$", str(error)))
  return fingerprints


def load_repo(root: Path) -> Repo:
  diagnostics = _Diagnostics()
  applications: dict[Path, AppEntry] = {}
  app_paths = [
    path
    for section in ("devices", "examples")
    for path in (root / section).glob("*/*/application.yaml")
  ]
  for path in sorted(app_paths):
    directory = path.parent
    application = _read_model(path, ApplicationFile, diagnostics)
    content = _entry_content(directory, diagnostics)
    fingerprints = _entry_fingerprints(directory, diagnostics)
    if application is not None and content is not None:
      applications[directory] = AppEntry(directory, application, *content, fingerprints)

  modules: dict[str, ModuleEntry] = {}
  for path in sorted((root / "modules").glob("*/*/module.yaml")):
    module = _read_model(path, ModuleFile, diagnostics)
    content = _entry_content(path.parent, diagnostics)
    if module is not None and content is not None:
      if module.id in modules:
        message = f"Duplicate module {module.id}; already defined in {modules[module.id].dir}"
        diagnostics.findings.append(Finding("R01", "error", path, "id", message))
      else:
        modules[module.id] = ModuleEntry(path.parent, module, *content)

  standard: VocabData = {}
  try:
    standard = load_vocabulary_file(root / "vocab/standard.yaml")
  except VocabularyFileError as error:
    diagnostics.findings.append(Finding("R01", "error", error.path, "$", str(error)))

  extensions = _read_model(
    root / "vocab/extensions.yaml",
    ExtensionsFile,
    diagnostics,
    default=ExtensionsFile(roles=[], blocks=[], properties=[]),
  )
  vocab = Vocab(standard, extensions.model_dump(exclude_unset=True) if extensions else {})
  empty_library = LibraryProfilesFile(profile_types=[])
  library = _read_model(
    root / "library/profiles.yaml", LibraryProfilesFile, diagnostics, default=empty_library
  )
  return Repo(
    applications,
    modules,
    vocab,
    library or empty_library,
    diagnostics.findings,
    diagnostics.schema_failures,
  )
