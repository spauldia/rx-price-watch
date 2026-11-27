"""Runs the pipeline from download to published page data."""

import logging
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from app.clients.medicaid_client import MedicaidClient
from app.clients.openfda_client import OpenFdaClient
from app.models import NadacDataset, PublishResult, RunRequest, RunResult
from app.services.insight_service import InsightService
from app.services.nadac_service import NadacService
from app.services.publish_service import PublishService
from app.services.quality_service import QualityService
from app.services.shortage_service import ShortageService

logger = logging.getLogger(__name__)


class PipelineOrchestrator:
    """Loads new NADAC weeks, saves the shortage list, then publishes the page data."""

    def __init__(
        self,
        medicaid: MedicaidClient,
        openfda: OpenFdaClient,
        nadac: NadacService,
        shortages: ShortageService,
        quality: QualityService,
        insights: InsightService,
        publisher: PublishService,
    ) -> None:
        self._medicaid = medicaid
        self._openfda = openfda
        self._nadac = nadac
        self._shortages = shortages
        self._quality = quality
        self._insights = insights
        self._publisher = publisher

    def run(self, request: RunRequest, now: datetime) -> RunResult:
        """Run the pipeline once. Every step is safe to repeat.

        Args:
            request: Which NADAC year to load and whether to publish.
            now: The time of the run, used to date the shortage snapshot.

        Returns:
            What the run loaded and published.
        """
        datasets = self._pick_datasets(request.year)
        weeks = [week for dataset in datasets for week in self._load_nadac(dataset)]
        records = self._openfda.download_shortages()
        self._quality.check_shortages(records)
        self._shortages.write_snapshot(records, now.date())
        logger.info("Saved %d shortage records", len(records))
        published = self._publish(now) if request.publish else None
        return RunResult(
            nadac_years=[dataset.year for dataset in datasets],
            weeks_loaded=weeks,
            shortages=len(records),
            published=published,
        )

    def _pick_datasets(self, year: int | None) -> list[NadacDataset]:
        datasets = self._medicaid.list_nadac_datasets()
        if not datasets:
            raise ValueError("The Medicaid catalog lists no NADAC files")
        if year is not None:
            matches = [dataset for dataset in datasets if dataset.year == year]
            if not matches:
                raise ValueError(f"No NADAC file for {year}")
            return matches
        newest = datasets[-1]
        if len(datasets) > 1 and not self._nadac.loaded_weeks(newest.year):
            return datasets[-2:]
        return [newest]

    def _load_nadac(self, dataset: NadacDataset) -> list[date]:
        loaded = self._nadac.loaded_weeks(dataset.year)
        with TemporaryDirectory() as folder:
            self._nadac.stage(self._medicaid.download(dataset, Path(folder)), dataset.year)
        profiles = self._nadac.profiles()
        new_weeks = [profile.as_of for profile in profiles if profile.as_of not in loaded]
        logger.info("NADAC %d: %d weeks in file, %d new", dataset.year, len(profiles), len(new_weeks))
        if not new_weeks:
            return []
        first_week_is_new = profiles[0].as_of not in loaded
        previous_rows = self._nadac.last_week_rows(dataset.year - 1) if first_week_is_new else None
        for profile in profiles:
            if profile.as_of not in loaded:
                self._quality.check_week(profile, previous_rows)
            previous_rows = profile.rows
        self._nadac.write_year(dataset.year)
        return new_weeks

    def _publish(self, now: datetime) -> PublishResult | None:
        reports = self._insights.build(now)
        if reports is None:
            logger.info("No NADAC weeks loaded yet, nothing to publish")
            return None
        result = self._publisher.publish(self._publisher.files(reports))
        logger.info("Published %d files, %d unchanged", result.written, result.unchanged)
        return result
