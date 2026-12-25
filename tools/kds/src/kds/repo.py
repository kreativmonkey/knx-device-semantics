from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from kds.fingerprint import (
  FINGERPRINT_SUFFIX,
  Fingerprint,
  load_fingerprint,
  local_fingerprint_directory,
)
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
from kds.vocab import StandardVocabulary, Vocab


@dataclass(frozen=True)
class Finding:
  rule: str
  severity: Literal["error", "warning"]
  file: Path
  yaml_path: str
  message: str
  withheld_profile: tuple[Path, str, str] | None = None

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
  local_versions: frozenset[str] = frozenset()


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
  families: FamiliesFile = field(default_factory=FamiliesFile)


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


def _application_paths(root: Path) -> list[Path]:
  return sorted(
    path
    for section in ("devices", "examples")
    for path in (root / section).glob("*/*/application.yaml")
  )


def _module_paths(root: Path) -> list[Path]:
  return sorted((root / "modules").glob("*/*/module.yaml"))


def _read_module(path: Path, diagnostics: _Diagnostics) -> ModuleEntry | None:
  metadata = _read_model(path, ModuleFile, diagnostics)
  content = _entry_content(path.parent, diagnostics)
  if metadata is None or content is None:
    return None
  return ModuleEntry(path.parent, metadata, *content)


def load_contribution(
  root: Path, directory: Path, fingerprint: Fingerprint
) -> tuple[AppEntry, dict[str, ModuleEntry]]:
  """Load just the contribution needed to select records for one fingerprint."""
  diagnostics = _Diagnostics()
  metadata = _read_model(directory / "application.yaml", ApplicationFile, diagnostics)
  content = _entry_content(directory, diagnostics)
  modules: dict[str, ModuleEntry] = {}
  if metadata is not None:
    for identifier in dict.fromkeys(include.module for include in metadata.includes):
      path = root / "modules" / identifier / "module.yaml"
      if (module := _read_module(path, diagnostics)) is not None and module.module.id == identifier:
        modules[identifier] = module
  if metadata is None or content is None or diagnostics.findings:
    raise ValueError("\n".join(map(str, diagnostics.findings)))
  if (
    (metadata.manufacturer, metadata.application_number)
    != (fingerprint.manufacturer, fingerprint.application_number)
    or directory.name != f"{metadata.application_number}-{metadata.variant}"
    or fingerprint.version not in metadata.versions
  ):
    raise ValueError(
      f"{directory / 'application.yaml'} does not cover {fingerprint.application_id}"
    )
  return AppEntry(directory, metadata, *content, {fingerprint.version: fingerprint}), modules


def catalog_inputs(root: Path) -> set[Path]:
  applications = _application_paths(root)
  definitions = [*applications, *_module_paths(root)]
  contributions = [
    definition.with_name(name)
    for definition in definitions
    for name in ("semantics.yaml", "profiles.yaml")
  ]
  fingerprints = [
    path
    for app in applications
    for path in (app.parent / "fingerprints").glob(f"*{FINGERPRINT_SUFFIX}")
  ]
  return {
    path.resolve()
    for path in (
      *definitions,
      *contributions,
      *fingerprints,
      root / "vocab/standard.yaml",
      root / "vocab/extensions.yaml",
      root / "vocab/dpt-equivalences.yaml",
      root / "library/profiles.yaml",
      root / "library/families.yaml",
    )
    if path.is_file()
  }


def load_repo(root: Path, *, full: bool = False) -> Repo:
  diagnostics = _Diagnostics()
  applications: dict[Path, AppEntry] = {}
  for path in _application_paths(root):
    directory = path.parent
    application = _read_model(path, ApplicationFile, diagnostics)
    content = _entry_content(directory, diagnostics)
    fingerprints = _entry_fingerprints(directory, diagnostics)
    if application is not None and content is not None:
      local_versions: set[str] = set()
      if full:
        local_dir = local_fingerprint_directory(directory)
        local = _entry_fingerprints(local_dir, diagnostics)
        for version in application.versions:
          if version in local:
            fingerprint = local[version]
            canonical = fingerprints.get(version)
            compatible = application.compatible_build_hashes.get(version, {})
            if fingerprint.scope != "full" or (
              canonical is not None
              and fingerprint.hash != canonical.hash
              and fingerprint.hash not in compatible
            ):
              diagnostics.findings.append(
                Finding(
                  "R22", "error", path, f"versions.{version}", "Invalid local full fingerprint"
                )
              )
              continue
            fingerprints[version] = fingerprint
            local_versions.add(version)
          elif version in fingerprints and fingerprints[version].scope == "subset":
            diagnostics.findings.append(
              Finding("R22", "error", path, f"versions.{version}", "Missing local full fingerprint")
            )
      applications[directory] = AppEntry(
        directory, application, *content, fingerprints, frozenset(local_versions)
      )

  modules: dict[str, ModuleEntry] = {}
  for path in _module_paths(root):
    if (module := _read_module(path, diagnostics)) is not None:
      identifier = module.module.id
      if identifier in modules:
        message = f"Duplicate module {identifier}; already defined in {modules[identifier].dir}"
        diagnostics.findings.append(Finding("R01", "error", path, "id", message))
      else:
        modules[identifier] = module

  standard = _read_model(
    root / "vocab/standard.yaml", StandardVocabulary, diagnostics, default=StandardVocabulary()
  )
  extensions = _read_model(
    root / "vocab/extensions.yaml",
    ExtensionsFile,
    diagnostics,
    default=ExtensionsFile(roles=[], blocks=[], properties=[]),
  )
  equivalences = _read_model(
    root / "vocab/dpt-equivalences.yaml",
    DptEquivalencesFile,
    diagnostics,
    default=DptEquivalencesFile(),
  )
  functions = _read_model(
    root / "vocab/functions.yaml", FunctionsFile, diagnostics, default=FunctionsFile([])
  )
  domains = _read_model(
    root / "vocab/domains.yaml", DomainsFile, diagnostics, default=DomainsFile([])
  )
  vocab = Vocab(
    standard.model_dump(exclude_unset=True) if standard else {},
    extensions.model_dump(exclude_unset=True) if extensions else {},
    equivalences.equivalences if equivalences else [],
    functions.root if functions else [],
    domains.root if domains else [],
  )
  empty_library = LibraryProfilesFile(profile_types=[])
  library = _read_model(
    root / "library/profiles.yaml", LibraryProfilesFile, diagnostics, default=empty_library
  )
  families = _read_model(
    root / "library/families.yaml", FamiliesFile, diagnostics, default=FamiliesFile()
  )
  return Repo(
    applications,
    modules,
    vocab,
    library or empty_library,
    diagnostics.findings,
    diagnostics.schema_failures,
    families or FamiliesFile(),
  )
