from pathlib import Path
from zipfile import ZipFile

import pytest

from kds.cli import main
from kds.vocab import build_standard_vocab, load_vocab

MASTER = Path(__file__).parent / "fixtures" / "knx_master_min.xml"


def test_vocab_from_master() -> None:
  vocab = build_standard_vocab(MASTER)
  assert vocab["datapoint_roles"] == [
    {"id": "DR-1", "number": 1, "name": "Switch"},
    {"id": "DR-2", "number": 2, "name": "Status"},
    {"id": "DR-3", "number": 3, "name": "Scene"},
  ]
  function = vocab["function_types"][0]
  assert (function["id"], function["number"], function["text"], function["status"]) == (
    "FT-1",
    1,
    "Example light",
    "Released",
  )
  assert function["function_points"] == [
    {
      "id": "FT-1_FP-1",
      "text": "Command",
      "role": "DR-1",
      "dpt": "DPST-1-1",
      "characteristics": "Command",
    },
    {
      "id": "FT-1_FP-2",
      "text": "Feedback",
      "role": "DR-2",
      "dpt": "DPST-1-8",
      "characteristics": "Feedback",
    },
  ]
  assert vocab["functional_blocks"][0] == {
    "id": "FB-Example",
    "name": "Example block",
    "object_type": 999,
    "properties": [{"id": "PID-999-1"}, {"id": "PID-999-2"}],
  }
  assert vocab["datapoint_types"][0]["subtypes"] == [
    {"id": "DPST-1-1", "number": 1, "name": "Switch"},
    {"id": "DPST-1-8", "number": 8, "name": "Priority"},
  ]


def test_vocab_from_knxprod(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  archive = tmp_path / "master.knxprod"
  with ZipFile(archive, "w") as package:
    package.write(MASTER, "knx_master.xml")
  assert build_standard_vocab(archive) == build_standard_vocab(MASTER)
  monkeypatch.chdir(tmp_path)
  assert main(["vocab", "update", str(archive)]) == 0
  assert load_vocab(tmp_path).standard == build_standard_vocab(MASTER)


def test_dpts_for_role(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  monkeypatch.chdir(tmp_path)
  assert main(["vocab", "update", str(MASTER)]) == 0
  vocab = load_vocab(tmp_path)
  assert vocab.dpts_for_role("DR-1") == {"DPST-1-1"}
  assert vocab.dpts_for_role("DR-2") == {"DPST-1-8"}
  assert vocab.dpts_for_role("DR-3") == set()
  assert vocab.role("DR-1") == {"id": "DR-1", "number": 1, "name": "Switch"}
  assert vocab.function_type("FT-1") is not None
  assert vocab.property("PID-999-1") == {"id": "PID-999-1"}


def test_extension_lookup(tmp_path: Path) -> None:
  vocab_dir = tmp_path / "vocab"
  vocab_dir.mkdir()
  (vocab_dir / "extensions.yaml").write_text(
    """roles:
  - id: XDR-RawInput
    name: Raw input
    description: An uninterpreted binary input.
    rationale: The use case is outside the standard role set.
    dpt: [DPST-1-1]
blocks:
  - id: XFB-RawInput
    name: Raw input block
    description: A binary input.
    roles: [XDR-RawInput]
    rationale: The input has no assigned application function.
properties:
  - id: XPID-input-mode
    name: Input mode
    description: Sets the input mode.
    rationale: Used for raw inputs.
""",
    encoding="utf-8",
  )
  vocab = load_vocab(tmp_path)
  assert vocab.role("XDR-RawInput") is not None
  assert vocab.block("XFB-RawInput") is not None
  assert vocab.property("XPID-input-mode") is not None
  assert vocab.dpts_for_role("XDR-RawInput") == {"DPST-1-1"}
