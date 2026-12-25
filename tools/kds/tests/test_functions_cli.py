from pathlib import Path

import pytest

from kds.cli import main

ROOT = Path(__file__).parents[3]


def test_functions_search(capsys: pytest.CaptureFixture[str]) -> None:
  assert main(["functions", "blind", "--root", str(ROOT)]) == 0
  text = capsys.readouterr().out
  for term in (
    "shading.blind",
    "move",
    "DPST-1-8",
    "control-to-actuator",
    "FT-7",
    "DR-5",
    "FB-Sunblind",
  ):
    assert term in text


def test_functions_domain_and_translation(capsys: pytest.CaptureFixture[str]) -> None:
  assert main(["functions", "--domain", "light", "--lang", "de-DE", "--root", str(ROOT)]) == 0
  text = capsys.readouterr().out
  assert "light.dim" in text and "Licht schalten" in text and "Schaltbefehl" in text
  assert "shading.blind" not in text


def test_functions_fallback_and_inheritance(capsys: pytest.CaptureFixture[str]) -> None:
  assert main(["functions", "presence.light-control", "--lang", "fr-FR", "--root", str(ROOT)]) == 0
  text = capsys.readouterr().out
  assert "Switch command" in text and "senders=one" in text
