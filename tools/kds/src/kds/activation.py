from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cached_property
from itertools import chain
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

type _Predicate = (
  bool
  | tuple[Literal["in", "not_in"], str, tuple[int, ...]]
  | tuple[Literal["at_least", "below"], str, int]
)
type Activation = _Predicate | tuple[Literal["all", "any"], tuple[Activation, ...]]
type _Node = _Predicate | tuple[Literal["all", "any"], tuple[int, ...]]


@dataclass(frozen=True)
class Assignment:
  target: str
  guard: Activation
  value: int | None = None
  source: str | None = None


def activation_parameters(
  condition: Activation, *, seen_nodes: set[int] | None = None
) -> Iterable[str]:
  pending = [condition]
  seen: set[int] = set() if seen_nodes is None else seen_nodes
  while pending:
    term = pending.pop()
    identity = id(term)
    if identity in seen or isinstance(term, bool):
      continue
    seen.add(identity)
    if len(term) == 2:
      pending.extend(term[1])
    else:
      yield term[1]


def combine(operator: Literal["all", "any"], conditions: Iterable[Activation]) -> Activation:
  identity = operator == "all"
  pending = iter(conditions)
  first = next(pending, identity)
  second = next(pending, None)
  if second is None:
    return first
  terms: dict[Activation | int, Activation] = {}
  compound = False
  for condition in chain((first, second), pending):
    if isinstance(condition, bool):
      if condition != identity:
        return condition
      continue
    for term in condition[1] if len(condition) == 2 and condition[0] == operator else (condition,):
      if isinstance(term, tuple) and len(term) == 2:
        # Keep shared subexpressions intact. Hashing or printing the nested
        # tuple would repeatedly traverse the full placement graph.
        terms.setdefault(id(term), term)
        compound = True
      else:
        terms.setdefault(term, term)
  if not terms:
    return identity
  if len(terms) == 1:
    return next(iter(terms.values()))
  ordered = terms.values() if compound else sorted(terms.values(), key=repr)
  return operator, tuple(ordered)


def _map_condition(
  condition: Activation,
  transform: Callable[[_Predicate], _Predicate],
  invert: bool = False,
  memo: dict[int, tuple[Activation, Activation]] | None = None,
  *,
  normalize: bool = True,
) -> Activation:
  mapped = {} if memo is None else memo

  pending = [(condition, False)]
  while pending:
    node, children_mapped = pending.pop()
    identity = id(node)
    if identity in mapped:
      continue
    if isinstance(node, tuple) and len(node) == 2:
      if not children_mapped:
        pending.append((node, True))
        pending.extend((child, False) for child in reversed(node[1]) if id(child) not in mapped)
        continue
      operator = node[0]
      if invert:
        operator = "any" if operator == "all" else "all"
      terms = tuple(mapped[id(child)][1] for child in node[1])
      if normalize and all(isinstance(term, bool) or len(term) == 3 for term in terms):
        result = combine(operator, terms)
      else:
        result = operator, terms
    else:
      result = transform(node)
    mapped[identity] = node, result
  return mapped[id(condition)][1]


def negate(condition: Activation) -> Activation:
  def invert(test: _Predicate) -> _Predicate:
    match test:
      case bool():
        return not test
      case ("in", ref, values):
        return "not_in", ref, values
      case ("not_in", ref, values):
        return "in", ref, values
      case ("at_least", ref, value):
        return "below", ref, value
      case ("below", ref, value):
        return "at_least", ref, value

  return _map_condition(condition, invert, invert=True)


def bind_activation(
  condition: Activation,
  qualify: Callable[[str], str],
  *,
  memo: dict[int, tuple[Activation, Activation]] | None = None,
  normalize: bool = True,
) -> Activation:
  def bind(test: _Predicate) -> _Predicate:
    match test:
      case bool():
        return test
      case ("in" | "not_in" as op, ref, values):
        return op, qualify(ref), values
      case ("at_least" | "below" as op, ref, value):
        return op, qualify(ref), value

  return _map_condition(condition, bind, memo=memo, normalize=normalize)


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
  def from_refs(cls, refs: dict[str, Activation], *, include_false: bool = False) -> Self:
    expressions: list[_Node] = []
    indexes: dict[_Node, int] = {}
    decoded: dict[int, int] = {}

    def intern(condition: Activation) -> int:
      pending = [(condition, False)]
      while pending:
        item, children_indexed = pending.pop()
        identity = id(item)
        if identity in decoded:
          continue
        if isinstance(item, tuple) and len(item) == 2:
          if not children_indexed:
            pending.append((item, True))
            pending.extend(
              (child, False) for child in reversed(item[1]) if id(child) not in decoded
            )
            continue
          node: _Node = (item[0], tuple(decoded[id(term)] for term in item[1]))
        else:
          node = item
        index = indexes.setdefault(node, len(expressions))
        if index == len(expressions):
          expressions.append(node)
        decoded[identity] = index
      return decoded[id(condition)]

    return cls(
      expressions=expressions,
      refs={
        ref: intern(condition)
        for ref, condition in sorted(refs.items())
        if include_false or condition is not False
      },
    )
