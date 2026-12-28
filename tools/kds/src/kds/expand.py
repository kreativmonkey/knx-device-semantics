import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from pydantic import HttpUrl

from kds.activation import Activation, combine
from kds.appdata import module_element_id
from kds.fingerprint import ComObjectFingerprint, Fingerprint, ParameterFingerprint
from kds.model import (
  Block,
  Condition,
  Datapoint,
  ModuleInclude,
  Profile,
  ProfileSetting,
  Verification,
  When,
)
from kds.repo import AppEntry, Finding, ModuleEntry, Repo

type ExpandedBlock = Block
type ExpandedProfile = Profile


@dataclass
class ExpandedApplication:
  blocks: list[ExpandedBlock]
  profiles: list[ExpandedProfile]
  findings: list[Finding]
  block_origins: list[tuple[Path, str]]
  profile_origins: list[tuple[Path, str]]
  named_objects: set[str] = field(default_factory=set[str])
  module_instances: set[str] = field(default_factory=set[str])
  include_parameters: set[str] = field(default_factory=set[str])


class MissingReference(ValueError):
  """A selector does not resolve against the fingerprint."""


def module_instances(include: ModuleInclude) -> range:
  first, last = map(int, include.instances.split(".."))
  return range(first, last + 1)


def render_instance(template: str, instance: int) -> str:
  concrete = template.replace("{n}", str(instance)).replace("{n:02d}", f"{instance:02d}")
  if "{" in concrete or "}" in concrete:
    raise ValueError(f"Unknown template variable in {template!r}")
  return concrete


def _output_label(instance: int) -> str:
  label = ""
  while instance > 0:
    instance, letter = divmod(instance - 1, 26)
    label = chr(ord("A") + letter) + label
  return label


def instance_selector(template: str, include: ModuleInclude, instance: int) -> str:
  concrete = render_instance(template, instance)
  if not concrete.startswith("$"):
    return concrete
  key = concrete[1:]
  values = include.binding_values.get(key)
  if values is None:
    raise ValueError(f"No instance binding for {concrete!r}")
  if isinstance(values, str):
    return render_instance(values, instance)
  return values[instance - module_instances(include).start]


def module_instance_id(include: ModuleInclude, instance: int) -> str:
  if include.module_def is None:
    raise ValueError("module_def addressing requires a ModuleDef ID")
  concrete = module_element_id(instance_selector(include.module_def, include, instance))
  if "_M-" not in concrete:
    concrete += f"_M-{instance}"
  if "_MI-" not in concrete:
    concrete += "_MI-1"
  return concrete


@dataclass
class _Resolver:
  fingerprint: Fingerprint
  include: ModuleInclude
  instance: int
  warnings: list[str] = field(default_factory=list[str])
  named_objects: set[str] = field(default_factory=set[str])

  @cached_property
  def module_instance(self) -> str | None:
    if self.include.addressing != "module_def":
      return None
    identity = module_instance_id(self.include, self.instance)
    if not any(item.id == identity for item in self.fingerprint.module_defs):
      raise MissingReference(f"Missing module instance {identity}")
    return identity

  @cached_property
  def prefix(self) -> str:
    return f"{self.include.scope_id}#{self.instance}/"

  def _shift(self, selector: str, prefix: str, offset: int | None) -> tuple[int, str]:
    match = re.fullmatch(rf"{prefix}-(\d+)(?:_(R-.+))?", selector)
    if match is None:
      raise ValueError(f"Expected a relative {prefix}-number in {selector!r}")
    number = int(match[1]) + (offset or 0) + (self.instance - 1) * (self.include.stride or 0)
    return number, match[2] or ""

  def _pick[T: (ComObjectFingerprint, ParameterFingerprint)](
    self, matches: list[T], selector: str, ref: str | None
  ) -> T:
    if ref:
      matches = [item for item in matches if item.id.endswith(f"_{ref.lstrip('_')}")]
    if not matches:
      detail = f" with ref {ref}" if ref else ""
      raise MissingReference(f"No match for {selector!r}{detail}")
    identifiers = {
      item.object if isinstance(item, ComObjectFingerprint) else item.parameter for item in matches
    }
    if len(identifiers) != 1:
      raise ValueError(f"Multiple objects match {selector!r}")
    first = min(matches, key=lambda item: item.id)
    if len(matches) > 1:
      self.warnings.append(f"Multiple refs match {selector!r}; using {first.id}")
    return first

  def _ko_candidates(self, selector: str) -> Iterator[ComObjectFingerprint]:
    if selector.startswith("name:"):
      ids = self.fingerprint.ko_names.get(selector.removeprefix("name:"), [])
      if self.module_instance is not None:
        ids = [item for item in ids if item.startswith(f"{self.module_instance}_")]
      yield from (self.fingerprint.ko_by_id[item] for item in ids)
      return
    if self.module_instance is not None:
      selector = f"{self.module_instance}_{module_element_id(selector)}"
    if selector in self.fingerprint.ko_by_id:
      yield self.fingerprint.ko_by_id[selector]
    else:
      yield from (ko for ko in self.fingerprint.com_objects if ko.object == selector)

  def ko(self, datapoint: Datapoint) -> Datapoint:
    selector = instance_selector(datapoint.com_object, self.include, self.instance)
    ref = render_instance(datapoint.ref, self.instance) if datapoint.ref is not None else None
    if ref is not None and self.module_instance is not None:
      ref = module_element_id(ref)
    if self.include.addressing == "offset":
      number, suffix = self._shift(selector, "O", self.include.ko_offset)
      matches = [ko for ko in self.fingerprint.com_objects if ko.number == number]
      ref = ref or suffix
    else:
      matches = list(self._ko_candidates(selector))
    ko = self._pick(matches, selector, ref)
    if selector.startswith("name:"):
      self.named_objects.add(ko.id)
    side = datapoint.side
    if self.include.datapoint_sides and datapoint.com_object.startswith("$"):
      binding = render_instance(datapoint.com_object, self.instance)
      side = self.include.datapoint_sides.get(binding[1:], side)
    return datapoint.model_copy(update={"com_object": ko.id, "ref": None, "side": side})

  def param(self, value: str) -> str:
    selector = render_instance(value, self.instance)
    if selector.startswith("$"):
      binding = selector.removeprefix("$")
      if binding in self.include.local_parameter_bindings:
        ref = self.include.local_parameter_bindings[binding]
        return self.application_param(f"{self.module_instance}_{module_element_id(ref)}")
      if binding in self.include.instance_bindings:
        return self.application_param(instance_selector(selector, self.include, self.instance))
      if binding not in self.include.parameter_bindings:
        raise ValueError(f"No parameter binding for {selector!r}")
      return self.application_param(self.include.parameter_bindings[binding])
    ref: str | None = None
    if self.include.addressing == "offset":
      number, ref = self._shift(selector, "P", self.include.param_offset)
      matches = [
        param
        for param in self.fingerprint.parameters
        if param.parameter.rsplit("_", 1)[-1] == f"P-{number}"
      ]
    else:
      if self.module_instance is not None:
        selector = f"{self.module_instance}_{module_element_id(selector)}"
      if selector in self.fingerprint.param_by_id:
        return selector
      matches = [p for p in self.fingerprint.parameters if p.parameter == selector]
    return self._pick(matches, selector, ref).id

  def application_param(self, value: str) -> str:
    selector = render_instance(value, self.instance)
    if selector not in self.fingerprint.param_by_id:
      raise MissingReference(f"No application parameter matches {selector!r}")
    return selector

  def channel(self, value: str) -> str:
    selector = instance_selector(value, self.include, self.instance)
    if self.module_instance is not None:
      local = f"{self.module_instance}_{module_element_id(selector)}"
      if local in self.fingerprint.channel_ids or not value.startswith("$"):
        selector = local
    if selector not in self.fingerprint.channel_ids:
      raise MissingReference(f"No channel matches {selector!r}")
    return selector

  @cached_property
  def count_condition(self) -> Condition | None:
    if (selector := self.include.instance_count_param) is not None:
      return Condition(param=self.application_param(selector), at_least=self.instance)
    return None

  @cached_property
  def activation_conditions(self) -> list[Condition]:
    return [
      condition.model_copy(
        update={
          "param": self.param(condition.param)
          if condition.param.startswith("$")
          else self.application_param(condition.param)
        }
      )
      for condition in self.include.activation_conditions
    ]

  def when(self, when: When | None, *, datapoint: bool = False) -> When | None:
    activation = self.activation_conditions + (
      [self.count_condition] if self.count_condition else []
    )
    if datapoint:
      activation = []
    if when is None:
      return When(all=activation) if activation else None
    if activation and when.any is not None:
      raise ValueError(
        "Include activation_conditions or instance_count_param cannot accompany a block's when.any"
      )
    key = "all" if when.all is not None else "any"
    conditions = when.all if when.all is not None else when.any
    return when.model_copy(
      update={
        key: activation
        + [cond.model_copy(update={"param": self.param(cond.param)}) for cond in conditions or []]
      }
    )

  def block(self, block: Block, default: Verification, source: HttpUrl | None) -> ExpandedBlock:
    if block.output and self.include.output:
      raise ValueError("Specify output on the block or its include only once")
    selector = block.output or self.include.output
    if isinstance(selector, list):
      selector = selector[self.instance - module_instances(self.include).start]
    output = instance_selector(selector, self.include, self.instance) if selector else None
    if output is not None and not output.strip():
      raise ValueError("An output binding must be non-empty")
    central = block.central or self.include.central
    if central and (block.channel is not None or output is not None):
      raise ValueError("A central block cannot have a channel or output")
    return block.model_copy(
      update={
        "id": self.prefix + render_instance(block.id, self.instance),
        "output": output,
        "central": central,
        "channel": (
          self.channel(block.channel) if block.channel not in (None, "auto") else block.channel
        ),
        "when": self.when(block.when),
        "datapoints": [
          self.ko(dp).model_copy(update={"when": self.when(dp.when, datapoint=True)})
          if dp.when
          else self.ko(dp)
          for dp in block.datapoints
        ],
        "verification": block.verification or self.include.verification or default,
        "source": block.source or self.include.source or source,
      }
    )

  def profile(self, profile: Profile, source: HttpUrl | None) -> ExpandedProfile:
    scope = profile.scope
    if scope.channel is not None:
      scope = scope.model_copy(update={"channel": self.channel(scope.channel)})
    elif scope.module == self.include.module:
      scope = scope.model_copy(update={"module": self.include.scope_id, "instance": self.instance})
    prerequisites = [
      condition.model_copy(update={"param": self.param(condition.param)})
      for condition in profile.prerequisites
    ]
    prerequisites.extend(
      condition.model_copy(update={"param": self.application_param(condition.param)})
      for condition in self.include.profile_prerequisites
    )
    if self.count_condition is not None:
      prerequisites.append(self.count_condition)
    prerequisites.extend(self.activation_conditions)
    return profile.model_copy(
      update={
        "id": self.prefix + render_instance(profile.id, self.instance),
        "title": profile.title.replace("{n:letter}", _output_label(self.instance)).replace(
          "{n}", str(self.instance)
        ),
        "scope": scope,
        "prerequisites": prerequisites,
        "verification": self.include.verification or profile.verification,
        "source": profile.source or self.include.source or source,
        "set": [
          setting.model_copy(update={"param": self.param(setting.param)}) for setting in profile.set
        ],
        "provides": [
          render_instance(block_id if "#" in block_id else self.prefix + block_id, self.instance)
          for block_id in profile.provides
        ],
      }
    )


def _module(
  module: ModuleEntry, resolver: _Resolver, version: str
) -> tuple[list[ExpandedBlock], list[ExpandedProfile]]:
  # Resolve the instance even when a module contains no references.
  _ = resolver.module_instance
  _ = resolver.activation_conditions
  selected = resolver.include.blocks
  if selected is not None:
    unknown = set(selected) - {block.id for block in module.semantics.blocks}
    if unknown:
      raise ValueError(f"Unknown module blocks: {', '.join(sorted(unknown))}")
  return (
    [
      resolver.block(block, module.semantics.verification, module.semantics.source)
      for block in module.semantics.blocks
      if selected is None or block.id in selected
    ],
    [
      resolver.profile(profile, module.profiles.source)
      for profile in module.profiles.profiles
      if (profile.versions is None or version in profile.versions)
      and (selected is None or all(block in selected for block in profile.provides))
    ],
  )


def _origins(directory: Path, file: str, section: str, count: int) -> list[tuple[Path, str]]:
  return [(directory / file, f"{section}[{i}]") for i in range(count)]


def expand_application(repo: Repo, entry: AppEntry, version: str) -> ExpandedApplication:
  return expand_entry(entry, version, repo.modules)


def block_activation(block: Block, fp: Fingerprint) -> Activation | None:
  if fp.activation is None:
    return None
  return combine(
    "all",
    (fp.activation.for_ref(point.com_object) for point in block.datapoints if point.when is None),
  )


def _merge_feedback(
  result: ExpandedApplication, entry: AppEntry, version: str, fp: Fingerprint
) -> None:
  positions = {block.id: index for index, block in enumerate(result.blocks)}
  used: set[str] = set()
  replacements: dict[str, str] = {}
  for row, merge in enumerate(entry.application.block_merges):
    if merge.versions is not None and version not in merge.versions:
      continue
    for command, feedback in merge.pairs():
      left, right = positions.get(command), positions.get(feedback)
      error = None
      if left is None or right is None:
        error = "both block IDs must resolve"
      elif command == feedback or command in used or feedback in used:
        error = "each block ID can appear in only one pair"
      else:
        primary, companion = result.blocks[left], result.blocks[right]
        if (
          primary.function != companion.function
          or primary.channel != companion.channel
          or primary.output != companion.output
          or primary.central != companion.central
          or primary.alternative_functions != companion.alternative_functions
          or primary.side != companion.side
          or primary.when != companion.when
          or primary.verification != companion.verification
          or primary.source != companion.source
        ):
          error = "both blocks must describe one function in the same scope and mode"
        elif (guard := block_activation(primary, fp)) is None or guard != block_activation(
          companion, fp
        ):
          error = "both blocks must have the same ETS visibility"
        else:
          result.blocks[left] = primary.model_copy(
            update={"datapoints": primary.datapoints + companion.datapoints}
          )
          replacements[feedback] = command
          used.update((command, feedback))
      if error is not None:
        result.findings.append(
          Finding(
            "R07",
            "error",
            entry.dir / "application.yaml",
            f"block_merges[{row}]",
            f"{command} and {feedback} in version {version}: {error}",
          )
        )
  for position in sorted((positions[block] for block in replacements), reverse=True):
    del result.blocks[position]
    del result.block_origins[position]
  for index, profile in enumerate(result.profiles):
    if any(ref in replacements for ref in profile.provides):
      provides = list(dict.fromkeys(replacements.get(ref, ref) for ref in profile.provides))
      result.profiles[index] = profile.model_copy(update={"provides": provides})


def expand_entry(
  entry: AppEntry, version: str, modules: dict[str, ModuleEntry]
) -> ExpandedApplication:
  default = entry.semantics.verification
  profiles = entry.profiles.profiles
  profile_origins = _origins(entry.dir, "profiles.yaml", "profiles", len(profiles))
  result = ExpandedApplication(
    [
      block.model_copy(
        update={
          "verification": block.verification or default,
          "source": block.source or entry.semantics.source,
        }
      )
      for block in entry.semantics.blocks
    ],
    [
      profile.model_copy(update={"source": profile.source or entry.profiles.source})
      for profile in profiles
      if profile.versions is None or version in profile.versions
    ],
    [],
    _origins(entry.dir, "semantics.yaml", "blocks", len(entry.semantics.blocks)),
    [
      origin
      for profile, origin in zip(profiles, profile_origins, strict=True)
      if profile.versions is None or version in profile.versions
    ],
  )
  fingerprint = entry.fingerprints.get(version)
  if fingerprint is None:
    return result
  file = entry.dir / "application.yaml"
  seen: set[tuple[str, int]] = set()
  for index, include in enumerate(entry.application.includes):
    path = f"includes[{index}]"
    if include.versions is not None and version not in include.versions:
      continue
    module = modules.get(include.module)
    if module is None:
      result.findings.append(
        Finding("R16", "error", file, path, f"Unknown module {include.module}")
      )
      continue
    for instance in module_instances(include):
      identity = (include.scope_id, instance)
      context = f"Module {include.scope_id}, instance {instance}, version {version}"
      if identity in seen:
        result.findings.append(Finding("R16", "error", file, path, f"{context}: duplicate include"))
        continue
      seen.add(identity)
      resolver = _Resolver(fingerprint, include, instance)
      try:
        blocks, profiles = _module(module, resolver, version)
      except ValueError as error:
        rule = (
          "R22" if fingerprint.scope == "subset" and isinstance(error, MissingReference) else "R16"
        )
        result.findings.append(Finding(rule, "error", file, path, f"{context}: {error}"))
      else:
        if resolver.module_instance is not None:
          result.module_instances.add(resolver.module_instance)
        result.include_parameters.update(
          condition.param for condition in resolver.activation_conditions
        )
        result.named_objects.update(resolver.named_objects)
        result.blocks.extend(blocks)
        result.profiles.extend(profiles)
        selected = include.blocks
        result.block_origins.extend(
          (module.dir / "semantics.yaml", f"blocks[{i}]")
          for i, block in enumerate(module.semantics.blocks)
          if selected is None or block.id in selected
        )
        result.profile_origins.extend(
          (module.dir / "profiles.yaml", f"profiles[{i}]")
          for i, profile in enumerate(module.profiles.profiles)
          if (profile.versions is None or version in profile.versions)
          and (selected is None or all(block in selected for block in profile.provides))
        )
      result.findings.extend(
        Finding("R16", "warning", file, path, f"{context}: {message}")
        for message in resolver.warnings
      )
  for index, block in enumerate(result.blocks):
    if block.channel == "auto":
      channel = fingerprint.common_channel(point.com_object for point in block.datapoints)
      result.blocks[index] = block.model_copy(update={"channel": channel})
  if entry.profiles.adjustments:
    file = entry.dir / "profiles.yaml"
    positions = {profile.id: index for index, profile in enumerate(result.profiles)}
    omitted: set[int] = set()
    for row, adjustment in enumerate(entry.profiles.adjustments):
      if adjustment.versions is not None and version not in adjustment.versions:
        continue
      for ref in adjustment.profiles:
        position = positions.get(ref)
        if position is None:
          result.findings.append(
            Finding(
              "R07",
              "error",
              file,
              f"adjustments[{row}].profiles",
              f"Unknown profile {ref} in version {version}",
            )
          )
        elif adjustment.omit is not None:
          omitted.add(position)
        else:
          profile = result.profiles[position]
          result.profiles[position] = profile.model_copy(
            update={
              "prerequisites": profile.prerequisites + adjustment.prerequisites,
              "set": profile.set
              + [
                ProfileSetting(param=param, value=value) for param, value in adjustment.set.items()
              ],
            }
          )
    for position in sorted(omitted, reverse=True):
      del result.profiles[position]
      del result.profile_origins[position]
  if entry.application.block_merges:
    _merge_feedback(result, entry, version, fingerprint)
  return result
