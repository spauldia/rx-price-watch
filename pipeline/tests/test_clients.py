import json
from datetime import date
from pathlib import Path

import boto3
import httpx
import pytest
from moto import mock_aws

from app.clients.cdn_client import CdnClient
from app.clients.lake_client import LakeClient
from app.clients.medicaid_client import MedicaidClient
from app.clients.openfda_client import OpenFdaClient
from app.constants import CATALOG_URL, SHORTAGES_URL
from app.models import NadacDataset
from tests.factories import catalog, shortage, shortages_zip


def http_returning(routes: dict[str, bytes]) -> httpx.Client:
    def handle(request: httpx.Request) -> httpx.Response:
        url = str(request.url).split("?")[0]
        if url not in routes:
            return httpx.Response(404)
        return httpx.Response(200, content=routes[url])

    return httpx.Client(transport=httpx.MockTransport(handle))


def test_lists_only_yearly_nadac_files_oldest_first() -> None:
    listing = catalog(
        {
            "NADAC (National Average Drug Acquisition Cost) 2026": "https://example.com/2026.csv",
            "NADAC (National Average Drug Acquisition Cost) 2013": "https://example.com/2013.csv",
            "NADAC Comparison": "https://example.com/comparison.csv",
            "First Time NADAC Rates": "https://example.com/first.csv",
        }
    )
    client = MedicaidClient(http_returning({CATALOG_URL: json.dumps(listing).encode()}))

    assert client.list_nadac_datasets() == [
        NadacDataset(year=2013, download_url="https://example.com/2013.csv"),
        NadacDataset(year=2026, download_url="https://example.com/2026.csv"),
    ]


def test_download_saves_the_csv(tmp_path: Path) -> None:
    client = MedicaidClient(http_returning({"https://example.com/2026.csv": b"a,b\n1,2\n"}))

    path = client.download(NadacDataset(year=2026, download_url="https://example.com/2026.csv"), tmp_path)

    assert path.read_bytes() == b"a,b\n1,2\n"


def test_download_raises_on_http_errors(tmp_path: Path) -> None:
    client = MedicaidClient(http_returning({}))

    with pytest.raises(httpx.HTTPStatusError):
        client.download(NadacDataset(year=2026, download_url="https://example.com/missing.csv"), tmp_path)


def test_download_shortages_reads_the_zipped_json() -> None:
    client = OpenFdaClient(http_returning({SHORTAGES_URL: shortages_zip([shortage(posted="02/03/2024")])}))

    [record] = client.download_shortages()

    assert (record.ndc11, record.initial_posting_date) == ("00409488802", date(2024, 2, 3))


@mock_aws
def test_invalidate_all_clears_every_path() -> None:
    cloudfront = boto3.client("cloudfront")
    distribution = cloudfront.create_distribution(
        DistributionConfig={
            "CallerReference": "test",
            "Comment": "test",
            "Enabled": True,
            "Origins": {
                "Quantity": 1,
                "Items": [
                    {
                        "Id": "site",
                        "DomainName": "site.s3.amazonaws.com",
                        "S3OriginConfig": {"OriginAccessIdentity": ""},
                    }
                ],
            },
            "DefaultCacheBehavior": {"TargetOriginId": "site", "ViewerProtocolPolicy": "redirect-to-https"},
        }
    )["Distribution"]

    CdnClient(distribution["Id"]).invalidate_all()

    invalidations = cloudfront.list_invalidations(DistributionId=distribution["Id"])["InvalidationList"]
    assert invalidations["Quantity"] == 1


def test_exact_s3_path_matches_only_when_the_file_exists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lake = LakeClient(str(tmp_path), "us-east-1")
    lake.root = "s3://lake"
    listings = {"s3://lake/nadac/year=2013/data.parquet*": ["s3://lake/nadac/year=2013/data.parquet"]}
    monkeypatch.setattr(lake, "_glob", lambda pattern: listings.get(pattern, []))

    assert lake.glob("s3://lake/nadac/year=2013/data.parquet") == ["s3://lake/nadac/year=2013/data.parquet"]
    assert lake.glob("s3://lake/nadac/year=2014/data.parquet") == []


def test_local_exact_path_matches_only_when_the_file_exists(tmp_path: Path) -> None:
    lake = LakeClient(str(tmp_path), "us-east-1")
    existing = tmp_path / "data.parquet"
    existing.write_bytes(b"")

    assert lake.glob(str(existing)) == [str(existing)]
    assert lake.glob(str(tmp_path / "missing.parquet")) == []
