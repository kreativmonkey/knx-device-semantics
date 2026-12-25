from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kds.activation import ActivationTable
from kds.expand import expand_application
from kds.model import (
  BlockFields,
  BuildHash,
  Datapoint,
  ExtensionsFile,
  FamiliesFile,
  FeatureStatus,
  LibraryProfilesFile,
  Profile,
)
from kds.repo import Finding, load_repo
from kds.validate import validate_repo
from kds.validate.rules_profiles import block_activation
from kds.vocab import StandardVocabulary


class BundleModel(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)


class BundleVocabulary(BundleModel):
  standard: StandardVocabulary
  extensions: ExtensionsFile


class BundleIdentity(BundleModel):
  manufacturer: Annotated[str, StringConstraints(pattern=r"^M-[0-9A-F]{4}$")]
  application_number: Annotated[str, StringConstraints(pattern=r"^[0-9A-F]{4}$")]
  version: Annotated[str, StringConstraints(pattern=r"^[0-9A-F]{2}$")]
  hash: BuildHash
  compatible_build_hashes: list[BuildHash] = Field(default_factory=list[BuildHash])
  name: str
  family: str | None = None
  coverage: dict[str, FeatureStatus] | None = None


class BundleDatapoint(Datapoint):
  dpt: str | None = None


class BundleBlock(BlockFields):
  datapoints: list[BundleDatapoint]


class BundleApplication(BundleIdentity):
  blocks: list[BundleBlock]
  profiles: list[Profile]
  activation: ActivationTable | None = None


class BundleMetadata(BundleModel):
  data_version: Annotated[
    str, StringConstraints(pattern=r"^[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[1-9][0-9]*)?$")
  ]
  vocabulary: BundleVocabulary
  library: LibraryProfilesFile
  families: FamiliesFile


class Bundle(BundleMetadata):
  bundle_version: Literal["1.2.0"]
  applications: list[BundleApplication]


class BundleValidationError(ValueError):
  def __init__(self, findings: list[Finding]) -> None:
    self.findings = findings
    super().__init__("\n".join(str(finding) for finding in findings))


def build_model(root: Path, data_version: str) -> Bundle:
  repo = load_repo(root)
  findings = validate_repo(repo, root)
  errors = [item for item in findings if item.severity == "error"]
  if errors:
    raise BundleValidationError(errors)

  withheld = {item.withheld_profile for item in findings if item.withheld_profile is not None}
  applications: list[BundleApplication] = []
  for entry in repo.applications.values():
    if not entry.dir.is_relative_to(root / "devices"):
      continue
    for version in entry.application.versions:
      expanded = expand_application(repo, entry, version)
      fp = entry.fingerprints[version]
      conditions = {
        block.id: condition
        for block in expanded.blocks
        if (condition := block_activation(block, fp)) is not None
      }
      applications.append(
        BundleApplication(
          manufacturer=entry.application.manufacturer,
          application_number=entry.application.application_number,
          version=version,
          hash=fp.hash,
          compatible_build_hashes=sorted(
            entry.application.compatible_build_hashes.get(version, {})
          ),
          name=entry.application.name,
          blocks=[
            BundleBlock.model_validate(
              block.model_dump(by_alias=True, exclude={"datapoints"})
              | {
                "datapoints": [
                  BundleDatapoint.model_validate(
                    point.model_dump() | {"dpt": fp.ko_by_id[point.com_object].dpt}
                  )
                  for point in block.datapoints
                ]
              }
            )
            for block in expanded.blocks
          ],
          profiles=[
            profile
            for profile in expanded.profiles
            if (entry.dir, version, profile.id) not in withheld
          ],
          activation=ActivationTable.from_refs(conditions) if fp.activation is not None else None,
          family=entry.application.family,
          coverage=entry.application.coverage.get(version),
        )
      )
  applications.sort(key=lambda item: (item.manufacturer, item.application_number, item.version))
  return Bundle(
    bundle_version="1.2.0",
    data_version=data_version,
    vocabulary=BundleVocabulary(
      standard=StandardVocabulary.model_validate(repo.vocab.standard),
      extensions=ExtensionsFile.model_validate(repo.vocab.extensions),
    ),
    library=repo.library,
    families=repo.families,
    applications=applications,
  )


def build_bundle(root: Path, data_version: str) -> dict[str, Any]:
  return build_model(root, data_version).model_dump(mode="json", by_alias=True)
