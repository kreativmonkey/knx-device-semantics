from collections.abc import Callable, Iterable
from functools import cached_property
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

type _Predicate = (
  bool
  | tuple[Literal["in", "not_in"], str, tuple[int, ...]]
  | tuple[Literal["at_least", "below"], str, int]
)
type Activation = _Predicate | tuple[Literal["all", "any"], tuple[Activation, ...]]
type _Node = _Predicate | tuple[Literal["all", "any"], tuple[int, ...]]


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


def bind_activation(condition: Activation, qualify: Callable[[str], str]) -> Activation:
  match condition:
    case bool():
      return condition
    case ("all" | "any" as op, terms):
      return combine(op, (bind_activation(term, qualify) for term in terms))
    case ("in" | "not_in" as op, ref, values):
      return op, qualify(ref), values
    case ("at_least" | "below" as op, ref, value):
      return op, qualify(ref), value


class ActivationTable(BaseModel):
  model_config = ConfigDict(extra="forbid", strict=True)

  expressions: list[_Node]
  refs: dict[str, int]

  @model_validator(mode="after")
  def check_indexes(self) -> Self:
    for index, node in enumerate(self.expressions):
      if (
        isinstance(node, tuple)
        and len(node) == 2
        and any(not 0 <= child < index for child in node[1])
      ):
        raise ValueError("Invalid activation operand index")
    if any(not 0 <= index < len(self.expressions) for index in self.refs.values()):
      raise ValueError("Invalid activation expression index")
    return self

  def for_ref(self, ref: str) -> Activation:
    index = self.refs.get(ref)
    return False if index is None else self._decoded[index]

  @cached_property
  def _decoded(self) -> list[Activation]:
    result: list[Activation] = []
    for node in self.expressions:
      if isinstance(node, tuple) and len(node) == 2:
        result.append((node[0], tuple(result[index] for index in node[1])))
      else:
        result.append(node)
    return result

  @classmethod
  def from_refs(cls, refs: dict[str, Activation]) -> Self:
    expressions: list[_Node] = []
    indexes: dict[Activation, int] = {}

    def intern(condition: Activation) -> int:
      if condition in indexes:
        return indexes[condition]
      node: _Node = (
        (condition[0], tuple(intern(term) for term in condition[1]))
        if isinstance(condition, tuple) and len(condition) == 2
        else condition
      )
      index = len(expressions)
      indexes[condition] = index
      expressions.append(node)
      return index

    return cls(
      expressions=expressions,
      refs={
        ref: intern(condition) for ref, condition in sorted(refs.items()) if condition is not False
      },
    )
