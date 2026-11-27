from datetime import date

import pytest

from app.models import ShortageRecord, WeekProfile
from app.services.quality_service import DataQualityError, QualityService
from tests.factories import shortage

WEEK = date(2026, 11, 25)


@pytest.fixture
def quality() -> QualityService:
    return QualityService(max_row_change=0.2, max_unmatched_ndc_share=0.05)


def profile(**changes: int) -> WeekProfile:
    counts = {"rows": 30_000, "bad_ndcs": 0, "duplicate_ndcs": 0, "bad_prices": 0, "missing_drugs": 0}
    return WeekProfile(as_of=WEEK, **(counts | changes))


def test_clean_week_passes(quality: QualityService) -> None:
    quality.check_week(profile(), previous_rows=29_000)


def test_first_week_skips_the_row_count_comparison(quality: QualityService) -> None:
    quality.check_week(profile(), previous_rows=None)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"rows": 0}, "no rows"),
        ({"bad_ndcs": 3}, "3 NDCs are not 11 digits"),
        ({"duplicate_ndcs": 2}, "2 duplicate NDCs"),
        ({"bad_prices": 5}, "5 missing or non-positive prices"),
        ({"missing_drugs": 1}, "1 rows with no drug description"),
    ],
)
def test_bad_rows_fail(quality: QualityService, changes: dict[str, int], message: str) -> None:
    with pytest.raises(DataQualityError, match=message):
        quality.check_week(profile(**changes), previous_rows=30_000)


def test_sudden_drop_in_rows_fails(quality: QualityService) -> None:
    with pytest.raises(DataQualityError, match="row count changed from 30000 to 20000"):
        quality.check_week(profile(rows=20_000), previous_rows=30_000)


def test_shortage_list_with_current_shortages_passes(quality: QualityService) -> None:
    quality.check_shortages([ShortageRecord.model_validate(shortage())])


def test_shortage_list_with_no_current_shortages_fails(quality: QualityService) -> None:
    records = [ShortageRecord.model_validate(shortage(status="Resolved"))]

    with pytest.raises(DataQualityError, match="no current shortages"):
        quality.check_shortages(records)


def test_shortage_list_with_many_unreadable_ndcs_fails(quality: QualityService) -> None:
    records = [
        ShortageRecord.model_validate(shortage(package_ndc="unknown")),
        ShortageRecord.model_validate(shortage()),
    ]

    with pytest.raises(DataQualityError, match="1 of 2 current shortages"):
        quality.check_shortages(records)
