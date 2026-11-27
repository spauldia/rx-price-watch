from datetime import date

from app.clients.lake_client import LakeClient
from app.models import ShortageRecord
from app.services.shortage_service import ShortageService
from tests.factories import shortage

DAY = date(2026, 11, 27)


def test_write_snapshot_saves_records_with_eleven_digit_ndcs(lake: LakeClient) -> None:
    records = [ShortageRecord.model_validate(shortage(package_ndc="0409-4888-02"))]

    ShortageService(lake).write_snapshot(records, DAY)

    path = lake.path("shortages", "as_of=2026-11-27", "data.parquet")
    assert lake.execute("SELECT package_ndc, ndc11, status FROM read_parquet(?)", [path]).fetchall() == [
        ("0409-4888-02", "00409488802", "Current")
    ]


def test_write_snapshot_replaces_the_same_day(lake: LakeClient) -> None:
    service = ShortageService(lake)
    service.write_snapshot([ShortageRecord.model_validate(shortage(package_ndc="0409-4888-02"))] * 3, DAY)
    service.write_snapshot([ShortageRecord.model_validate(shortage(package_ndc="0409-4888-02"))], DAY)

    path = lake.path("shortages", "as_of=2026-11-27", "data.parquet")
    assert lake.execute("SELECT count(*) FROM read_parquet(?)", [path]).fetchone()[0] == 1
