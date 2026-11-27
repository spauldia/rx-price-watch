from datetime import date

import pytest
from pydantic import ValidationError

from app.models import CatalogItem, RunRequest, ShortageRecord
from tests.factories import shortage


def test_shortage_record_parses_fda_dates_and_ndc() -> None:
    record = ShortageRecord.model_validate(shortage(package_ndc="0409-4888-02", posted="03/09/2021"))

    assert record.initial_posting_date == date(2021, 3, 9)
    assert record.ndc11 == "00409488802"


def test_shortage_record_keeps_unreadable_ndc_as_none() -> None:
    record = ShortageRecord.model_validate(shortage(package_ndc="see label"))

    assert record.ndc11 is None


def test_shortage_record_rejects_a_bad_date() -> None:
    with pytest.raises(ValidationError):
        ShortageRecord.model_validate(shortage(posted="2021-03-09"))


def test_catalog_item_reads_download_url() -> None:
    item = CatalogItem.model_validate({"title": "X", "distribution": [{"downloadURL": "https://example.com/x.csv"}]})

    assert item.distribution[0].download_url == "https://example.com/x.csv"


def test_run_request_defaults_to_newest_year_and_publishing() -> None:
    request = RunRequest.model_validate({})

    assert request.year is None
    assert request.publish is True


@pytest.mark.parametrize("event", [{"year": 2012}, {"yaer": 2024}])
def test_run_request_rejects_bad_events(event: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        RunRequest.model_validate(event)
