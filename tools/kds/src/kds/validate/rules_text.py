from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from kds.fingerprint import Fingerprint
from kds.repo import AppEntry, Finding, ModuleEntry, SchemaFailure


def schema_text_findings(failures: list[SchemaFailure]) -> Iterator[Finding]:
  for failure in failures:
    finding, location, kind = failure.finding, failure.location, failure.kind
    field = location[-1] if location else None
    if field == "source":
      yield replace(finding, rule="R19")
    if kind == "extra_forbidden" or (field == "name" and kind == "string_too_long"):
      yield replace(finding, rule="R14")
    if finding.file.suffix == ".yaml" and (
      (field in {"title", "name", "description"} and kind != "string_too_long")
      or ("translations" in location and field == "[key]")
    ):
      yield replace(finding, rule="R13")


def documentation_sources(entry: AppEntry | ModuleEntry) -> Iterator[Finding]:
  semantics, profiles = entry.semantics, entry.profiles
  if semantics.source is None:
    file = entry.dir / "semantics.yaml"
    if semantics.verification == "documentation" and not semantics.blocks:
      yield Finding("R19", "error", file, "source", "Documentation requires a source URL")
    for i, block in enumerate(semantics.blocks):
      verification = block.verification or semantics.verification
      if block.source is None and (
        verification == "documentation"
        or any(dp.verification == "documentation" for dp in block.datapoints)
      ):
        yield Finding(
          "R19", "error", file, f"blocks[{i}].source", "Documentation requires a source URL"
        )
  if profiles.source is None:
    file = entry.dir / "profiles.yaml"
    for i, profile in enumerate(profiles.profiles):
      if profile.verification == "documentation" and profile.source is None:
        yield Finding(
          "R19", "error", file, f"profiles[{i}].source", "Documentation requires a source URL"
        )


def fingerprint_names(fingerprint: Fingerprint, file: Path) -> Iterator[Finding]:
  for index, record in enumerate(fingerprint.com_objects):
    if record.name is not None and len(record.name) > 60:
      yield Finding(
        "R14",
        "error",
        file,
        f"com_objects[{index}].name",
        "Short names may contain at most 60 characters",
      )
