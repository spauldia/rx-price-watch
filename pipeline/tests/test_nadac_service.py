from datetime import date
from pathlib import Path

import pytest

from app.clients.lake_client import LakeClient
from app.services.nadac_service import NadacService
from tests.factories import nadac_csv, nadac_row

WEEK_1 = date(2026, 11, 18)
WEEK_2 = date(2026, 11, 25)

OLD_HEADERS = [
    "NDC Description,NDC,NADAC_Per_Unit,Effective_Date,Pricing_Unit,Pharmacy_Type_Indicator,OTC,Explanation_Code,"
    "Classification_for_Rate_Setting,Corresponding_Generic_Drug_NADAC_Per_Unit,"
    "Corresponding_Generic_Drug_Effective_Date,As of Date",
    "ndc_description,ndc,nadac_per_unit,effective_date,pricing_unit,pharmacy_type_indicator,otc,explanation_code,"
    "classification_for_rate_setting,corresponding_generic_drug_nadac_per_unit,"
    "corresponding_generic_drug_effective_date,as_of_date",
]


def stage(lake: LakeClient, tmp_path: Path, rows: list[str], header: str | None = None) -> NadacService:
    csv_path = tmp_path / "nadac.csv"
    csv_path.write_text(nadac_csv(rows, header) if header else nadac_csv(rows))
    nadac = NadacService(lake)
    nadac.stage(csv_path, 2026)
    return nadac


def test_profiles_list_weeks_oldest_first(lake: LakeClient, tmp_path: Path) -> None:
    nadac = stage(
        lake, tmp_path, [nadac_row("A", "00000000001", "1.0", WEEK_2), nadac_row("A", "00000000001", "1.0", WEEK_1)]
    )

    assert [profile.as_of for profile in nadac.profiles()] == [WEEK_1, WEEK_2]


def test_stage_keeps_only_weeks_dated_in_the_files_year(lake: LakeClient, tmp_path: Path) -> None:
    rows = [nadac_row("A", "00000000001", "1.0", WEEK_2), nadac_row("A", "00000000001", "1.0", date(2027, 1, 6))]

    nadac = stage(lake, tmp_path, rows)

    assert [profile.as_of for profile in nadac.profiles()] == [WEEK_2]


@pytest.mark.parametrize("header", OLD_HEADERS)
def test_stage_reads_older_header_styles(lake: LakeClient, tmp_path: Path, header: str) -> None:
    nadac = stage(lake, tmp_path, [nadac_row("A", "00000000001", "1.0", WEEK_1)], header)

    assert nadac.profiles()[0].rows == 1


def test_profiles_count_rows_that_fail_checks(lake: LakeClient, tmp_path: Path) -> None:
    rows = [
        nadac_row("A", "00000000001", "1.0", WEEK_1),
        nadac_row("A", "00000000001", "1.0", WEEK_1),
        nadac_row("B", "123", "1.0", WEEK_1),
        nadac_row("C", "00000000003", "0", WEEK_1),
        nadac_row("", "00000000004", "1.0", WEEK_1),
    ]

    [profile] = stage(lake, tmp_path, rows).profiles()

    assert (profile.rows, profile.duplicate_ndcs, profile.bad_ndcs, profile.bad_prices, profile.missing_drugs) == (
        5,
        1,
        1,
        1,
        1,
    )


def test_nothing_is_loaded_in_an_empty_lake(lake: LakeClient) -> None:
    nadac = NadacService(lake)

    assert nadac.loaded_weeks(2026) == set()
    assert nadac.last_week_rows(2026) is None


def test_write_year_saves_ndc_rows_and_median_drug_prices(lake: LakeClient, tmp_path: Path) -> None:
    rows = [
        nadac_row("A", "00000000001", "1.0", WEEK_1),
        nadac_row("A", "00000000002", "3.0", WEEK_1),
        nadac_row("A", "00000000001", "9.0", WEEK_2),
    ]
    nadac = stage(lake, tmp_path, rows)

    nadac.write_year(2026)

    assert nadac.loaded_weeks(2026) == {WEEK_1, WEEK_2}
    assert nadac.last_week_rows(2026) == 1
    drug_file = lake.path("drug_prices", "year=2026", "data.parquet")
    assert lake.execute(
        "SELECT drug, unit, as_of, price, ndc_count FROM read_parquet(?) ORDER BY as_of", [drug_file]
    ).fetchall() == [("A", "EA", WEEK_1, 2.0, 2), ("A", "EA", WEEK_2, 9.0, 1)]


def test_write_year_replaces_the_years_files(lake: LakeClient, tmp_path: Path) -> None:
    stage(lake, tmp_path, [nadac_row("A", "00000000001", "1.0", WEEK_1)] * 2).write_year(2026)
    nadac = stage(lake, tmp_path, [nadac_row("A", "00000000001", "1.0", WEEK_1)])
    nadac.write_year(2026)

    assert nadac.last_week_rows(2026) == 1
