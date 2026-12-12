import pytest

from kds.cli import main


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
  assert main(["--version"]) == 0
  assert capsys.readouterr().out == "kds 0.1.0\n"
