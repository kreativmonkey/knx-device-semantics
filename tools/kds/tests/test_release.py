from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from kds.build import build_model
from kds.bundle import pack
from kds.cli import main
from kds.release import next_version

_TODAY = date(2026, 12, 25)


def test_first_release_of_day() -> None:
  assert next_version(_TODAY, []) == "2026.12.25"


def test_second_and_third_release_same_day() -> None:
  tags = ["v2026.12.25"]
  assert next_version(_TODAY, tags) == "2026.12.25.1"
  assert next_version(_TODAY, [*tags, "v2026.12.25.1"]) == "2026.12.25.2"
  assert next_version(_TODAY, [*tags, "v2026.12.25.2"]) == "2026.12.25.1"


def test_ignores_other_days_and_non_calver_tags() -> None:
  assert next_version(_TODAY, ["v2026.12.24", "v1.0"]) == "2026.12.25"


def test_bundle_accepts_suffixed_data_version(tmp_path: Path) -> None:
  bundle = build_model(tmp_path, "2026.12.25.1")
  assert pack(bundle).data_version == "2026.12.25.1"
  with pytest.raises(ValidationError, match="data_version"):
    build_model(tmp_path, "2026.12.25.0")


def test_next_version_cli(capsys: pytest.CaptureFixture[str]) -> None:
  with patch("subprocess.check_output", return_value="v2026.12.25\n") as git:
    assert main(["release", "next-version", "--date", "2026-12-25"]) == 0
  git.assert_called_once_with(["git", "tag", "--list", "v*"], text=True)
  assert capsys.readouterr().out == "v2026.12.25.1\n"
