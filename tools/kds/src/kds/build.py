from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from kds.activation import ActivationTable
from kds.expand import block_activation, expand_application
from kds.fingerprint import Fingerprint
from kds.model import (
  Block,
  BlockFields,
  BuildHash,
  Datapoint,
  FamiliesFile,
  FeatureStatus,
  FunctionFields,
  LibraryProfilesFile,
  Point,
  Profile,
)
from kds.repo import Finding, load_repo
from kds.validate import validate_repo
from kds.vocab import StandardBlockIdentity, StandardFields, Vocab


class BundleModel(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)


class StandardVocabulary(StandardFields):
  functional_blocks: list[StandardBlockIdentity] = Field(
    default_factory=list[StandardBlockIdentity]
  )


class BundlePoint(Point):
  origin: str


class BundleFunction(FunctionFields):
  points: list[BundlePoint]


class BundleVocabulary(BundleModel):
  standard: StandardVocabulary
  functions: list[BundleFunction]


def _vocabulary(vocab: Vocab) -> BundleVocabulary:
  standard = StandardVocabulary.model_validate(vocab.standard, extra="ignore")
  functions: list[BundleFunction] = []
  for definition in vocab.functions:
    resolved = vocab.function(definition.id)
    assert resolved is not None
    functions.append(
      BundleFunction(
        **definition.model_dump(exclude={"points"}),
        points=[
          BundlePoint(**point.model_dump(), origin=f"{resolved.origins[point.id]}/{point.id}")
          for point in resolved.points.values()
        ],
      )
    )
  return BundleVocabulary(standard=standard, functions=functions)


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
  standard_role: str | None = None
  activation: ActivationTable | None = None
  dpt: str | None = None


class BundleBlock(BlockFields):
  standard_block: str | None = None
  datapoints: list[BundleDatapoint]


def _block(block: Block, fp: Fingerprint, vocab: Vocab) -> BundleBlock:
  fn = vocab.function(block.function)
  assert fn is not None
  standard = fn.definition.standard
  points: list[BundleDatapoint] = []
  for dp in block.datapoints:
    activation = None
    if dp.when and fp.activation is not None:
      activation = ActivationTable.from_refs({"": fp.activation.for_ref(dp.com_object)})
    points.append(
      BundleDatapoint(
        **dp.model_dump(by_alias=True),
        dpt=fp.ko_by_id[dp.com_object].dpt,
        standard_role=fn.points[dp.point].standard,
        activation=activation,
      )
    )
  return BundleBlock(
    **block.model_dump(by_alias=True, exclude={"datapoints"}),
    standard_block=standard.actuator if block.side == "actuator" else standard.control,
    datapoints=points,
  )


class BundleApplication(BundleIdentity):
  blocks: list[BundleBlock]
  profiles: list[Profile]
  activation: ActivationTable | None = None


class BundleMetadata(BundleModel):
  data_version: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}\.[0-9]{2}\.[0-9]{2}$")]
  vocabulary: BundleVocabulary
  library: LibraryProfilesFile
  families: FamiliesFile


class Bundle(BundleMetadata):
  bundle_version: Literal["3.0.0"]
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
          blocks=[_block(block, fp, repo.vocab) for block in expanded.blocks],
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
    bundle_version="3.0.0",
    data_version=data_version,
    vocabulary=_vocabulary(repo.vocab),
    library=repo.library,
    families=repo.families,
    applications=applications,
  )


def build_bundle(root: Path, data_version: str) -> dict[str, Any]:
  return build_model(root, data_version).model_dump(mode="json", by_alias=True)
