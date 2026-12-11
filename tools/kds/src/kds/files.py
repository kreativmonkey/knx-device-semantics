from pathlib import Path
from tempfile import NamedTemporaryFile


def write_text(path: Path, text: str) -> None:
  temporary: Path | None = None
  try:
    with NamedTemporaryFile(
      mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False
    ) as stream:
      temporary = Path(stream.name)
      stream.write(text)
    temporary.replace(path)
  finally:
    if temporary is not None:
      temporary.unlink(missing_ok=True)
