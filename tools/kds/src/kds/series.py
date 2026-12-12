import re
from collections import defaultdict
from collections.abc import Iterator
from typing import Any

type Row = dict[str, Any]
type Stride = dict[str, int | list[int]]

_DIGITS = re.compile(r"([0-9]+)")
_VARIABLE_FIELDS = {"id", "object", "parameter", "number", "name"}


def _shape(text: str) -> tuple[str, ...]:
  return tuple(_DIGITS.split(text)[::2])


def _stride(before: Row, after: Row, distance: int) -> Stride | None:
  result: Stride = {}
  for field in _VARIABLE_FIELDS:
    left, right = before.get(field), after.get(field)
    if left == right:
      continue
    if isinstance(left, int) and isinstance(right, int):
      if (right - left) % distance:
        return None
      result[field] = (right - left) // distance
    elif isinstance(left, str) and isinstance(right, str) and _shape(left) == _shape(right):
      deltas = [
        int(y) - int(x)
        for x, y in zip(_DIGITS.split(left)[1::2], _DIGITS.split(right)[1::2], strict=True)
      ]
      if any(delta % distance for delta in deltas):
        return None
      result[field] = [delta // distance for delta in deltas]
    else:
      return None
  return result if "id" in result else None


def advance_identifier(
  first: str, stride: list[int], offset: int, *, check_nonnegative: bool = False
) -> str:
  """Advance the numeric parts of an ETS identifier using format-2 strides."""
  parts = _DIGITS.split(first)
  if len(stride) != len(parts) // 2:
    raise ValueError(f"Stride must name each numeric part of {first!r}")
  for i, step in enumerate(stride):
    index = 2 * i + 1
    token = parts[index]
    value = int(token) + offset * step
    if check_nonnegative and value < 0:
      raise ValueError(f"Stride makes a numeric part of {first!r} negative")
    parts[index] = str(value).zfill(len(token))
  return "".join(parts)


def _advance(first: Row, stride: Stride, offset: int) -> Row:
  record = first.copy()
  for field, delta in stride.items():
    if isinstance(delta, int):
      record[field] = first[field] + offset * delta
    else:
      record[field] = advance_identifier(first[field], delta, offset)
  return record


def compact_series(rows: list[tuple[str, Row]]) -> tuple[list[Row], list[Row]]:
  """Use name indexes to identify affine ID and number strides, with explicit exceptions."""
  groups: dict[tuple[object, ...], list[tuple[int, Row]]] = defaultdict(list)
  total = sorted(rows, key=lambda pair: pair[1]["id"])
  for name, row in total:
    parts = _DIGITS.split(name)
    if len(parts) == 1:
      continue
    shape = tuple(
      (field, _shape(value) if field in _VARIABLE_FIELDS and isinstance(value, str) else value)
      for field, value in sorted(row.items())
      if field != "number"
    )
    for i in range(1, len(parts), 2):
      key = (i, tuple(parts[:i] + parts[i + 1 :]), shape)
      groups[key].append((int(parts[i]), row))

  templates: list[Row] = []
  used: set[str] = set()
  for group in sorted(groups.values(), key=len, reverse=True):
    if len(group) < 3:
      break
    by_index: dict[int, list[Row]] = defaultdict(list)
    for index, row in group:
      if row["id"] not in used:
        by_index[index].append(row)
    # Keep ambiguous indexes explicit. A template must describe one row per index.
    ordered = sorted((index, rows[0]) for index, rows in by_index.items() if len(rows) == 1)
    for i, (first, seed) in enumerate(ordered[:-2]):
      if seed["id"] in used:
        continue
      best: list[tuple[int, Row]] = []
      best_stride: Stride = {}
      for second, candidate in ordered[i + 1 : i + 3]:
        stride = _stride(seed, candidate, second - first)
        if stride is None:
          continue
        matching = [(first, seed)]
        for j in range(i + 1, len(ordered)):
          index, row = ordered[j]
          if index > matching[-1][0] + 4:
            break
          if row["id"] not in used and _advance(seed, stride, index - first) == row:
            matching.append((index, row))
        if len(matching) > len(best):
          best, best_stride = matching, stride
      if len(best) >= 3:
        count = best[-1][0] - first + 1
        record: Row = {"first": first, "count": count, "record": seed, "stride": best_stride}
        skip = sorted(set(range(count)) - {index - first for index, _ in best})
        if skip:
          record["skip"] = skip
        templates.append(record)
        used.update(row["id"] for _, row in best)
  return (
    [row for _, row in total if row["id"] not in used],
    sorted(templates, key=lambda series: series["record"]["id"]),
  )


def expand_series(template: Row) -> Iterator[Row]:
  count = template["count"]
  if type(count) is not int or not 3 <= count <= 100_000:
    raise ValueError(f"Invalid series length {count!r}")
  skipped = set(template.get("skip", ()))
  for offset in range(count):
    if offset not in skipped:
      yield _advance(template["record"], template["stride"], offset)
