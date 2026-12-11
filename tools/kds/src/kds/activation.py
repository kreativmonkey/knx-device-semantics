from collections.abc import Iterable
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

type Activation = (
  bool
  | tuple[Literal["in", "not_in"], str, tuple[int, ...]]
  | tuple[Literal["at_least", "below"], str, int]
  | tuple[Literal["all", "any"], tuple[Activation, ...]]
)


def combine(operator: Literal["all", "any"], conditions: Iterable[Activation]) -> Activation:
  identity = operator == "all"
  terms: set[Activation] = set()
  for condition in conditions:
    if isinstance(condition, bool):
      if condition != identity:
        return condition
    elif len(condition) == 2 and condition[0] == operator:
      terms.update(condition[1])
    else:
      terms.add(condition)
  if not terms:
    return identity
  if len(terms) == 1:
    return terms.pop()
  return operator, tuple(sorted(terms, key=repr))


def negate(condition: Activation) -> Activation:
  match condition:
    case bool():
      return not condition
    case ("all", terms):
      return combine("any", map(negate, terms))
    case ("any", terms):
      return combine("all", map(negate, terms))
    case ("in", ref, values):
      return "not_in", ref, values
    case ("not_in", ref, values):
      return "in", ref, values
    case ("at_least", ref, value):
      return "below", ref, value
    case ("below", ref, value):
      return "at_least", ref, value


class ActivationTable(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)

  expressions: list[Activation]
  refs: dict[str, int]

  @model_validator(mode="after")
  def check_indexes(self) -> Self:
    if any(not 0 <= index < len(self.expressions) for index in self.refs.values()):
      raise ValueError("Invalid activation expression index")
    return self

  def for_ref(self, ref: str) -> Activation:
    index = self.refs.get(ref)
    return False if index is None else self.expressions[index]

  @classmethod
  def from_refs(cls, refs: dict[str, Activation]) -> Self:
    conditions = sorted(set(refs.values()) - {False}, key=repr)
    indexes = {condition: index for index, condition in enumerate(conditions)}
    return cls(
      expressions=conditions,
      refs={
        ref: indexes[condition] for ref, condition in sorted(refs.items()) if condition is not False
      },
    )
