"""Shared test fixtures."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from app.clients.lake_client import LakeClient
from app.services.nadac_service import NadacService
from tests.factories import nadac_csv


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use fake AWS credentials and default settings in every test."""
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    for name in ("RX_LAKE_ROOT", "RX_SITE_ROOT", "RX_DISTRIBUTION_ID"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def lake(tmp_path: Path) -> LakeClient:
    """A lake in a temporary folder."""
    return LakeClient(str(tmp_path / "lake"), "us-east-1")


@pytest.fixture
def load_weeks(lake: LakeClient, tmp_path: Path) -> Callable[..., list[date]]:
    """Return a function that writes one year of NADAC CSV rows straight into the lake."""

    def load(rows: list[str], year: int = 2026) -> list[date]:
        csv_path = tmp_path / "nadac.csv"
        csv_path.write_text(nadac_csv(rows))
        nadac = NadacService(lake)
        nadac.stage(csv_path, year)
        nadac.write_year(year)
        return [profile.as_of for profile in nadac.profiles()]

    return load
