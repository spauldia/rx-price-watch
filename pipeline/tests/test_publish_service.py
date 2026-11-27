import json
from datetime import UTC, date, datetime
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from app.clients.site_store import LocalSiteStore, S3SiteStore, md5_hex
from app.models import DrugHistory, MoversReport, PricePoint, ShortageReport, SiteFile, SiteReports, Summary
from app.services.publish_service import PublishService

WEEK = date(2026, 11, 25)


class FakeCdn:
    def __init__(self) -> None:
        self.invalidations = 0

    def invalidate_all(self) -> None:
        self.invalidations += 1


def reports(price: float = 1.0) -> SiteReports:
    return SiteReports(
        summary=Summary(
            as_of=WEEK,
            first_week=WEEK,
            weeks=1,
            drugs=1,
            current_shortages=0,
            priced_shortages=0,
            generated_at=datetime(2026, 11, 27, tzinfo=UTC),
        ),
        movers=MoversReport(as_of=WEEK, compared_to=None, increases=[], decreases=[]),
        shortages=ShortageReport(as_of=WEEK, current_shortages=0, items=[]),
        drugs=[DrugHistory(drug="A", slug="a-ea-12345678", unit="EA", points=[PricePoint(week=WEEK, price=price)])],
    )


def test_files_cover_every_report_and_drug(tmp_path: Path) -> None:
    files = PublishService(LocalSiteStore(tmp_path), None).files(reports())

    assert [file.key for file in files] == [
        "summary.json",
        "movers.json",
        "shortages.json",
        "drugs/index.json",
        "drugs/12.json",
    ]
    assert json.loads(files[3].body) == [{"drug": "A", "slug": "a-ea-12345678", "unit": "EA", "price": 1.0}]


def test_publish_writes_only_changed_files_and_clears_the_cache(tmp_path: Path) -> None:
    cdn = FakeCdn()
    service = PublishService(LocalSiteStore(tmp_path), cdn)

    first = service.publish(service.files(reports()))
    second = service.publish(service.files(reports()))
    third = service.publish(service.files(reports(price=2.0)))

    assert (first.written, first.unchanged) == (5, 0)
    assert (second.written, second.unchanged) == (0, 5)
    assert (third.written, third.unchanged) == (2, 3)
    assert cdn.invalidations == 2
    shard = json.loads((tmp_path / "drugs" / "12.json").read_text())
    assert shard["a-ea-12345678"]["points"][0]["price"] == 2.0


@mock_aws
def test_s3_store_checksums_match_what_was_uploaded() -> None:
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="site")
    store = S3SiteStore("site", "us-east-1")
    body = b'{"a": 1}'

    store.put("drugs/a.json", body)

    assert store.checksums() == {"drugs/a.json": md5_hex(body)}
    head = boto3.client("s3", region_name="us-east-1").head_object(Bucket="site", Key="drugs/a.json")
    assert (head["ContentType"], head["CacheControl"]) == ("application/json", "public, max-age=300")


@mock_aws
def test_publish_to_s3_skips_unchanged_files() -> None:
    boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="site")
    service = PublishService(S3SiteStore("site", "us-east-1"), None)
    files = [SiteFile(key="summary.json", body=b"{}")]

    service.publish(files)

    assert service.publish(files).written == 0


@pytest.mark.parametrize("body", [b"", b"{}", b'{"drug": "A"}'])
def test_md5_hex_matches_s3_etag_format(body: bytes) -> None:
    assert len(md5_hex(body)) == 32
