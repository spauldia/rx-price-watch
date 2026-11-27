from datetime import date, datetime
from pathlib import Path

import pytest

from app import handler as handler_module
from app.clients.site_store import LocalSiteStore, S3SiteStore
from app.config import Settings
from app.dependencies import build_site_store
from app.models import PublishResult, RunRequest, RunResult


class StubOrchestrator:
    def __init__(self) -> None:
        self.requests: list[RunRequest] = []

    def run(self, request: RunRequest, now: datetime) -> RunResult:
        self.requests.append(request)
        return RunResult(
            nadac_years=[2026],
            weeks_loaded=[date(2026, 11, 25)],
            shortages=10,
            published=PublishResult(written=3, unchanged=1),
        )


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> StubOrchestrator:
    orchestrator = StubOrchestrator()
    monkeypatch.setattr(handler_module, "build_orchestrator", lambda: orchestrator)
    return orchestrator


def test_scheduled_event_runs_with_defaults(stub: StubOrchestrator) -> None:
    result = handler_module.handler({}, None)

    assert stub.requests == [RunRequest()]
    assert result == {
        "nadac_years": [2026],
        "weeks_loaded": ["2026-11-25"],
        "shortages": 10,
        "published": {"written": 3, "unchanged": 1},
    }


def test_backfill_event_sets_year_and_publish(stub: StubOrchestrator) -> None:
    handler_module.handler({"year": 2014, "publish": False}, None)

    assert stub.requests == [RunRequest(year=2014, publish=False)]


def test_site_store_is_s3_for_an_s3_root() -> None:
    assert isinstance(build_site_store(Settings(site_root="s3://bucket")), S3SiteStore)


def test_site_store_is_a_folder_otherwise(tmp_path: Path) -> None:
    assert isinstance(build_site_store(Settings(site_root=str(tmp_path))), LocalSiteStore)
