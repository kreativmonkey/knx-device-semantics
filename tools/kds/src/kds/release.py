from collections.abc import Iterable
from datetime import date


def next_version(today: date, existing_tags: Iterable[str]) -> str:
  """Return the first unused data version for this UTC date."""
  tags = set(existing_tags)
  day = today.isoformat().replace("-", ".")
  version = day
  suffix = 0
  while f"v{version}" in tags:
    suffix += 1
    version = f"{day}.{suffix}"
  return version
