from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest

from app.clients.lake_client import LakeClient
from app.models import ShortageRecord
from app.services.insight_service import InsightService
from app.services.shortage_service import ShortageService
from tests.factories import nadac_row, shortage

NOW = datetime(2026, 11, 27, 14, 0, tzinfo=UTC)
WEEKS = [date(2026, 10, 28) + timedelta(weeks=n) for n in range(5)]
LoadWeeks = Callable[..., list[date]]


@pytest.fixture
def insights(lake: LakeClient) -> InsightService:
    return InsightService(lake, movers_window_weeks=4, movers_limit=20, movers_min_price=0.05)


def prices(drug: str, ndc: str, weekly_prices: list[str], unit: str = "EA") -> list[str]:
    return [nadac_row(drug, ndc, price, week, unit) for price, week in zip(weekly_prices, WEEKS, strict=True)]


def test_build_returns_none_before_any_weeks_are_loaded(insights: InsightService) -> None:
    assert insights.build(NOW) is None


def test_summary_counts_weeks_and_drugs(insights: InsightService, load_weeks: LoadWeeks) -> None:
    load_weeks(prices("A", "00000000001", ["1.0"] * 5) + prices("B", "00000000002", ["2.0"] * 5))

    summary = insights.build(NOW).summary

    assert (summary.as_of, summary.first_week, summary.weeks, summary.drugs) == (WEEKS[-1], WEEKS[0], 5, 2)
    assert summary.generated_at == NOW


def test_movers_compare_the_latest_week_with_four_weeks_earlier(
    insights: InsightService, load_weeks: LoadWeeks
) -> None:
    load_weeks(
        prices("UP", "00000000001", ["1.00", "1.00", "1.00", "1.00", "1.50"])
        + prices("DOWN", "00000000002", ["2.00", "9.00", "9.00", "9.00", "1.00"])
        + prices("SAME", "00000000003", ["3.00", "3.00", "3.00", "3.00", "3.00"])
        + prices("CHEAP", "00000000004", ["0.01", "0.01", "0.01", "0.01", "0.02"])
    )

    movers = insights.build(NOW).movers

    assert movers.compared_to == WEEKS[0]
    assert [(m.drug, m.change_pct) for m in movers.increases] == [("UP", 50.0)]
    assert [(m.drug, m.change_pct) for m in movers.decreases] == [("DOWN", -50.0)]


def test_movers_are_empty_without_enough_history(insights: InsightService, load_weeks: LoadWeeks) -> None:
    load_weeks([nadac_row("A", "00000000001", "1.0", WEEKS[0])])

    movers = insights.build(NOW).movers

    assert movers.compared_to is None
    assert movers.increases == []


def test_histories_keep_only_weeks_where_the_price_changed(insights: InsightService, load_weeks: LoadWeeks) -> None:
    load_weeks(prices("A", "00000000001", ["1.0", "1.0", "2.0", "2.0", "1.5"]))

    history = insights.build(NOW).drugs[0]

    assert [(point.week, point.price) for point in history.points] == [
        (WEEKS[0], 1.0),
        (WEEKS[2], 2.0),
        (WEEKS[4], 1.5),
    ]


def test_histories_skip_drugs_missing_from_the_latest_week(insights: InsightService, load_weeks: LoadWeeks) -> None:
    load_weeks(prices("A", "00000000001", ["1.0"] * 5) + [nadac_row("GONE", "00000000002", "1.0", WEEKS[0])])

    assert [drug.drug for drug in insights.build(NOW).drugs] == ["A"]


def test_shortages_compare_price_now_with_the_first_week_after_posting(
    insights: InsightService, load_weeks: LoadWeeks, lake: LakeClient
) -> None:
    load_weeks(prices("DRUG A 1 MG VIAL", "00409488802", ["1.0", "1.0", "2.0", "2.0", "3.0"], unit="ML"))
    records = [
        ShortageRecord.model_validate(shortage(package_ndc="0409-4888-02", posted="11/01/2026")),
        ShortageRecord.model_validate(shortage(package_ndc="9999-9999-99")),
        ShortageRecord.model_validate(shortage(package_ndc="0409-4888-02", status="Resolved")),
    ]
    ShortageService(lake).write_snapshot(records, NOW.date())

    report = insights.build(NOW).shortages

    assert report.current_shortages == 2
    [item] = report.items
    assert (item.drug, item.posted, item.baseline_week, item.baseline_price, item.price_now, item.change_pct) == (
        "DRUG A 1 MG VIAL",
        date(2026, 11, 1),
        WEEKS[1],
        1.0,
        3.0,
        200.0,
    )


def test_shortages_posted_before_history_use_the_first_week(
    insights: InsightService, load_weeks: LoadWeeks, lake: LakeClient
) -> None:
    load_weeks(prices("DRUG A", "00409488802", ["1.0", "1.0", "1.0", "1.0", "1.5"]))
    ShortageService(lake).write_snapshot([ShortageRecord.model_validate(shortage(posted="01/01/2012"))], NOW.date())

    [item] = insights.build(NOW).shortages.items

    assert (item.baseline_week, item.change_pct) == (WEEKS[0], 50.0)
