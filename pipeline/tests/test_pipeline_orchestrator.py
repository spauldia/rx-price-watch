import json
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from app.clients.lake_client import LakeClient
from app.clients.medicaid_client import MedicaidClient
from app.clients.openfda_client import OpenFdaClient
from app.clients.site_store import LocalSiteStore
from app.constants import CATALOG_URL, SHORTAGES_URL
from app.models import RunRequest
from app.orchestrators.pipeline_orchestrator import PipelineOrchestrator
from app.services.insight_service import InsightService
from app.services.nadac_service import NadacService
from app.services.publish_service import PublishService
from app.services.quality_service import DataQualityError, QualityService
from app.services.shortage_service import ShortageService
from tests.factories import catalog, nadac_csv, nadac_row, shortage, shortages_zip

NOW = datetime(2026, 11, 27, 14, 0, tzinfo=UTC)
URL_2025 = "https://example.com/nadac-2025.csv"
URL_2026 = "https://example.com/nadac-2026.csv"
LAST_WEEK_2025 = date(2025, 12, 31)
WEEK_1 = date(2026, 11, 18)
WEEK_2 = date(2026, 11, 25)


class FakeSources:
    """Serves the catalog, NADAC files and shortage list that a run downloads."""

    def __init__(self) -> None:
        listing = catalog(
            {
                "NADAC (National Average Drug Acquisition Cost) 2025": URL_2025,
                "NADAC (National Average Drug Acquisition Cost) 2026": URL_2026,
            }
        )
        self.files: dict[str, bytes] = {
            CATALOG_URL: json.dumps(listing).encode(),
            URL_2025: nadac_csv([nadac_row("A", "00409488802", "1.0", LAST_WEEK_2025)]).encode(),
            URL_2026: nadac_csv(
                [nadac_row("A", "00409488802", "1.0", WEEK_1), nadac_row("A", "00409488802", "1.2", WEEK_2)]
            ).encode(),
            SHORTAGES_URL: shortages_zip([shortage(package_ndc="0409-4888-02")]),
        }

    def client(self) -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, content=self.files[str(request.url)]))
        )


@pytest.fixture
def sources() -> FakeSources:
    return FakeSources()


@pytest.fixture
def site(tmp_path: Path) -> Path:
    return tmp_path / "site"


def build(sources: FakeSources, lake: LakeClient, site: Path) -> PipelineOrchestrator:
    http = sources.client()
    return PipelineOrchestrator(
        medicaid=MedicaidClient(http),
        openfda=OpenFdaClient(http),
        nadac=NadacService(lake),
        shortages=ShortageService(lake),
        quality=QualityService(max_row_change=0.2, max_unmatched_ndc_share=0.05),
        insights=InsightService(lake, movers_window_weeks=4, movers_limit=20, movers_min_price=0.05),
        publisher=PublishService(LocalSiteStore(site), None),
    )


def test_first_run_loads_the_year_before_the_newest_and_publishes(
    sources: FakeSources, lake: LakeClient, site: Path
) -> None:
    result = build(sources, lake, site).run(RunRequest(), NOW)

    assert (result.nadac_years, result.weeks_loaded, result.shortages) == (
        [2025, 2026],
        [LAST_WEEK_2025, WEEK_1, WEEK_2],
        1,
    )
    assert result.published.written == 5
    assert json.loads((site / "summary.json").read_text())["as_of"] == "2026-11-25"


def test_later_runs_load_only_the_newest_year(sources: FakeSources, lake: LakeClient, site: Path) -> None:
    build(sources, lake, site).run(RunRequest(), NOW)

    result = build(sources, lake, site).run(RunRequest(), datetime(2026, 11, 28, tzinfo=UTC))

    assert (result.nadac_years, result.weeks_loaded) == ([2026], [])
    assert result.published.written == 1


def test_a_past_year_can_be_loaded_without_publishing(sources: FakeSources, lake: LakeClient, site: Path) -> None:
    result = build(sources, lake, site).run(RunRequest(year=2025, publish=False), NOW)

    assert (result.nadac_years, result.weeks_loaded, result.published) == ([2025], [LAST_WEEK_2025], None)
    assert not site.exists()


def test_a_year_with_no_file_raises(sources: FakeSources, lake: LakeClient, site: Path) -> None:
    with pytest.raises(ValueError, match="No NADAC file for 2014"):
        build(sources, lake, site).run(RunRequest(year=2014), NOW)


def test_a_bad_week_stops_the_run_before_the_year_is_saved_or_published(
    sources: FakeSources, lake: LakeClient, site: Path
) -> None:
    sources.files[URL_2026] = nadac_csv(
        [nadac_row("A", "00409488802", "1.0", WEEK_1), nadac_row("A", "00409488802", "0", WEEK_2)]
    ).encode()

    with pytest.raises(DataQualityError, match="NADAC week 2026-11-25"):
        build(sources, lake, site).run(RunRequest(), NOW)

    assert NadacService(lake).loaded_weeks(2025) == {LAST_WEEK_2025}
    assert NadacService(lake).loaded_weeks(2026) == set()
    assert not site.exists()


def test_the_first_week_of_a_year_is_checked_against_the_last_week_before_it(
    sources: FakeSources, lake: LakeClient, site: Path
) -> None:
    sources.files[URL_2025] = nadac_csv(
        [nadac_row("A", f"0040948880{n}", "1.0", LAST_WEEK_2025) for n in range(10)]
    ).encode()

    with pytest.raises(DataQualityError, match="row count changed from 10 to 1"):
        build(sources, lake, site).run(RunRequest(), NOW)
