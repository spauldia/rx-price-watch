"""Loads NADAC prices into the lake, one Parquet file per year."""

from datetime import date
from pathlib import Path

from app.clients.lake_client import LakeClient
from app.constants import DATA_FILE, DRUG_PRICES_TABLE, NADAC_TABLE, PRICE_DECIMALS, YEAR_PARTITION
from app.models import WeekProfile

STAGED_TABLE = "staged_nadac"


class NadacService:
    """Reads a yearly NADAC CSV and replaces that year's files in the lake."""

    def __init__(self, lake: LakeClient) -> None:
        self._lake = lake

    def loaded_weeks(self, year: int) -> set[date]:
        """Return the weeks of a year already in the lake."""
        path = self._year_path(NADAC_TABLE, year)
        if not self._lake.glob(path):
            return set()
        return {row[0] for row in self._lake.execute("SELECT DISTINCT as_of FROM read_parquet(?)", [path]).fetchall()}

    def last_week_rows(self, year: int) -> int | None:
        """Return how many NDCs the latest loaded week of a year has, or None if the year isn't loaded."""
        path = self._year_path(NADAC_TABLE, year)
        if not self._lake.glob(path):
            return None
        return self._lake.execute(
            "SELECT count(*) FROM read_parquet(?) GROUP BY as_of ORDER BY as_of DESC LIMIT 1", [path]
        ).fetchone()[0]

    def stage(self, csv_path: Path, year: int) -> None:
        """Load a yearly NADAC CSV into a working table, keeping only weeks dated in that year."""
        self._lake.execute(
            f"""
            CREATE OR REPLACE TABLE {STAGED_TABLE} AS
            SELECT
                ndc,
                ndc_description AS drug,
                TRY_CAST(nadac_per_unit AS DOUBLE) AS price,
                pricing_unit AS unit,
                otc,
                classification_for_rate_setting AS classification,
                TRY_STRPTIME(effective_date, '%m/%d/%Y')::DATE AS effective_date,
                STRPTIME(as_of_date, '%m/%d/%Y')::DATE AS as_of
            FROM read_csv(?, header = true, all_varchar = true, normalize_names = true)
            WHERE year(STRPTIME(as_of_date, '%m/%d/%Y')) = ?
            """,
            [str(csv_path), year],
        )

    def profiles(self) -> list[WeekProfile]:
        """Return the data quality counts for every staged week, oldest first."""
        rows = self._lake.execute(
            f"""
            SELECT
                as_of,
                count(*),
                count(*) FILTER (WHERE ndc IS NULL OR NOT regexp_full_match(ndc, '[0-9]{{11}}')),
                count(*) - count(DISTINCT ndc),
                count(*) FILTER (WHERE price IS NULL OR price <= 0),
                count(*) FILTER (WHERE drug IS NULL OR trim(drug) = '')
            FROM {STAGED_TABLE}
            GROUP BY as_of
            ORDER BY as_of
            """
        ).fetchall()
        return [
            WeekProfile(
                as_of=as_of,
                rows=row_count,
                bad_ndcs=bad_ndcs,
                duplicate_ndcs=duplicate_ndcs,
                bad_prices=bad_prices,
                missing_drugs=missing_drugs,
            )
            for as_of, row_count, bad_ndcs, duplicate_ndcs, bad_prices, missing_drugs in rows
        ]

    def write_year(self, year: int) -> None:
        """Replace a year's drug prices, then its NDC prices, with everything staged."""
        self._lake.copy_to_parquet(
            f"""
            SELECT drug, unit, as_of, round(median(price), {PRICE_DECIMALS}) AS price, count(*) AS ndc_count
            FROM {STAGED_TABLE}
            GROUP BY drug, unit, as_of
            ORDER BY as_of, drug, unit
            """,
            self._year_path(DRUG_PRICES_TABLE, year),
        )
        self._lake.copy_to_parquet(
            f"""
            SELECT ndc, drug, price, unit, otc, classification, effective_date, as_of
            FROM {STAGED_TABLE}
            ORDER BY as_of, ndc
            """,
            self._year_path(NADAC_TABLE, year),
        )

    def _year_path(self, table: str, year: int) -> str:
        return self._lake.path(table, f"{YEAR_PARTITION}={year}", DATA_FILE)
