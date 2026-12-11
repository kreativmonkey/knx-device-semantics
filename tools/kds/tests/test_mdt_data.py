from pathlib import Path

import pytest

from kds.expand import expand_application
from kds.repo import Repo, load_repo

_ROOT = Path(__file__).parents[3]


@pytest.fixture(scope="module")
def mdt_repo() -> Repo:
  return load_repo(_ROOT)


def test_fan_feedback_supports_fan_stage_encoding(mdt_repo: Repo) -> None:
  assert "DPST-5-100" in mdt_repo.vocab.dpts_for_role("XDR-ActiveFanStage", [])


def test_central_panels_share_ventilation_and_keep_aliases(mdt_repo: Repo) -> None:
  expected = [
    ("0048-glass-central-panel", "mdt/glass-central-panel-layout-6"),
    ("0054-smart-central-panel", "mdt/smart-central-panel-layout-7"),
  ]
  for variant, alias in expected:
    entry = mdt_repo.applications[_ROOT / "devices/M-0083" / variant]
    assert any(
      include.module == "mdt/panel-ventilation" and include.scope_id == alias
      for include in entry.application.includes
    )


def test_dedicated_schedules_implement_timed_switch(mdt_repo: Repo) -> None:
  for module in ("mdt/time-switch", "mdt/time-switch-flat"):
    assert mdt_repo.modules[module].profiles.profiles[0].implements == "logic.timed-switch"


def test_legacy_temperature_humidity_version_reuses_current_variant(mdt_repo: Repo) -> None:
  devices = _ROOT / "devices/M-0083"
  variant = mdt_repo.applications[devices / "005E-temperature-humidity-sensor"]
  assert variant.application.versions == ["13", "14"]
  older = expand_application(mdt_repo, variant, "13")
  current = expand_application(mdt_repo, variant, "14")
  assert not older.findings
  assert len(older.blocks) == len(current.blocks) == 4
  assert len(older.profiles) == len(current.profiles) == 2
  coupler = mdt_repo.applications[devices / "0035-line-coupler"]
  assert coupler.application.versions == ["30", "31"]
  assert not list(devices.glob("*-archive"))
