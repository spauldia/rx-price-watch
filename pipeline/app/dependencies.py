"""Builds the orchestrator and its clients from settings."""

from functools import cache
from pathlib import Path

import httpx

from app.clients.cdn_client import CdnClient
from app.clients.lake_client import S3_PREFIX, LakeClient
from app.clients.medicaid_client import MedicaidClient
from app.clients.openfda_client import OpenFdaClient
from app.clients.site_store import LocalSiteStore, S3SiteStore, SiteStore
from app.config import Settings, get_settings
from app.constants import HTTP_TIMEOUT_SECONDS, USER_AGENT
from app.orchestrators.pipeline_orchestrator import PipelineOrchestrator
from app.services.insight_service import InsightService
from app.services.nadac_service import NadacService
from app.services.publish_service import PublishService
from app.services.quality_service import QualityService
from app.services.shortage_service import ShortageService


@cache
def get_http() -> httpx.Client:
    """Return the HTTP client shared by the download clients."""
    return httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT}, follow_redirects=True)


def build_site_store(settings: Settings) -> SiteStore:
    """Return an S3 store for an s3:// site root, otherwise a local folder store."""
    if settings.site_root.startswith(S3_PREFIX):
        return S3SiteStore(settings.site_root.removeprefix(S3_PREFIX).rstrip("/"), settings.aws_region)
    return LocalSiteStore(Path(settings.site_root))


def build_orchestrator() -> PipelineOrchestrator:
    """Return a new orchestrator with a fresh DuckDB connection."""
    settings = get_settings()
    lake = LakeClient(settings.lake_root, settings.aws_region)
    http = get_http()
    return PipelineOrchestrator(
        medicaid=MedicaidClient(http),
        openfda=OpenFdaClient(http),
        nadac=NadacService(lake),
        shortages=ShortageService(lake),
        quality=QualityService(settings.max_row_change, settings.max_unmatched_ndc_share),
        insights=InsightService(
            lake,
            settings.movers_window_weeks,
            settings.movers_limit,
            settings.movers_min_price,
        ),
        publisher=PublishService(
            build_site_store(settings),
            CdnClient(settings.distribution_id) if settings.distribution_id else None,
        ),
    )
