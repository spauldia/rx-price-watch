"""Builds the page's reports from the lake."""

from datetime import date, datetime, timedelta
from itertools import groupby

from app.clients.lake_client import LakeClient
from app.constants import CURRENT_SHORTAGE, DATA_FILE, DRUG_PRICES_TABLE, NADAC_TABLE, SHORTAGES_TABLE, YEAR_PARTITION
from app.drug_keys import slugify
from app.models import (
    DrugHistory,
    Mover,
    MoversReport,
    PricePoint,
    ShortageImpact,
    ShortageReport,
    SiteReports,
    Summary,
)

DRUG_WEEKS_TABLE = "drug_weeks"


class InsightService:
    """Turns weekly drug prices and the latest shortage list into the page's reports."""

    def __init__(self, lake: LakeClient, movers_window_weeks: int, movers_limit: int, movers_min_price: float) -> None:
        self._lake = lake
        self._movers_window = timedelta(weeks=movers_window_weeks)
        self._movers_limit = movers_limit
        self._movers_min_price = movers_min_price

    def build(self, generated_at: datetime) -> SiteReports | None:
        """Return every report the page reads, or None when no NADAC weeks are loaded yet."""
        drug_files = self._lake.path(DRUG_PRICES_TABLE, "*", DATA_FILE)
        if not self._lake.glob(drug_files):
            return None
        self._lake.execute(
            f"CREATE OR REPLACE TABLE {DRUG_WEEKS_TABLE} AS SELECT drug, unit, as_of, price FROM read_parquet(?)",
            [drug_files],
        )
        latest, first, weeks = self._lake.execute(
            f"SELECT max(as_of), min(as_of), count(DISTINCT as_of) FROM {DRUG_WEEKS_TABLE}"
        ).fetchone()
        drugs = self._drug_histories(latest)
        shortages = self._shortages(latest)
        return SiteReports(
            summary=Summary(
                as_of=latest,
                first_week=first,
                weeks=weeks,
                drugs=len(drugs),
                current_shortages=shortages.current_shortages,
                priced_shortages=len(shortages.items),
                generated_at=generated_at,
            ),
            movers=self._movers(latest),
            shortages=shortages,
            drugs=drugs,
        )

    def _movers(self, latest: date) -> MoversReport:
        compared_to = self._lake.execute(
            f"SELECT max(as_of) FROM {DRUG_WEEKS_TABLE} WHERE as_of <= ?", [latest - self._movers_window]
        ).fetchone()[0]
        if compared_to is None:
            return MoversReport(as_of=latest, compared_to=None, increases=[], decreases=[])
        rows = self._lake.execute(
            f"""
            SELECT cur.drug, cur.unit, prev.price, cur.price,
                   round(100 * (cur.price - prev.price) / prev.price, 1) AS change_pct
            FROM {DRUG_WEEKS_TABLE} cur
            JOIN {DRUG_WEEKS_TABLE} prev
              ON prev.drug = cur.drug AND prev.unit = cur.unit AND prev.as_of = ?
            WHERE cur.as_of = ? AND prev.price >= ? AND cur.price <> prev.price
            ORDER BY change_pct DESC, cur.drug
            """,
            [compared_to, latest, self._movers_min_price],
        ).fetchall()
        movers = [
            Mover(
                drug=drug,
                slug=slugify(drug, unit),
                unit=unit,
                price_before=price_before,
                price_now=price_now,
                change_pct=change_pct,
            )
            for drug, unit, price_before, price_now, change_pct in rows
        ]
        increases = [mover for mover in movers if mover.change_pct > 0]
        decreases = sorted((mover for mover in movers if mover.change_pct < 0), key=lambda mover: mover.change_pct)
        return MoversReport(
            as_of=latest,
            compared_to=compared_to,
            increases=increases[: self._movers_limit],
            decreases=decreases[: self._movers_limit],
        )

    def _shortages(self, latest: date) -> ShortageReport:
        snapshots = self._lake.glob(self._lake.path(SHORTAGES_TABLE, "*", DATA_FILE))
        if not snapshots:
            return ShortageReport(as_of=latest, current_shortages=0, items=[])
        snapshot = max(snapshots)
        current_shortages = self._lake.execute(
            "SELECT count(*) FROM read_parquet(?) WHERE status = ?", [snapshot, CURRENT_SHORTAGE]
        ).fetchone()[0]
        latest_year_ndcs = self._lake.path(NADAC_TABLE, f"{YEAR_PARTITION}={latest.year}", DATA_FILE)
        rows = self._lake.execute(
            f"""
            WITH matched AS (
                SELECT nadac.drug, nadac.unit, fda.generic_name, fda.initial_posting_date
                FROM read_parquet(?) fda
                JOIN read_parquet(?) nadac ON nadac.ndc = fda.ndc11 AND nadac.as_of = ?
                WHERE fda.status = ?
            ),
            per_drug AS (
                SELECT drug, unit, min(generic_name) AS generic_name, min(initial_posting_date) AS posted
                FROM matched
                GROUP BY drug, unit
            )
            SELECT p.drug, p.unit, p.generic_name, p.posted, base.as_of, base.price, cur.price,
                   round(100 * (cur.price - base.price) / base.price, 1) AS change_pct
            FROM per_drug p
            ASOF JOIN {DRUG_WEEKS_TABLE} base
              ON base.drug = p.drug AND base.unit = p.unit AND base.as_of >= p.posted
            JOIN {DRUG_WEEKS_TABLE} cur
              ON cur.drug = p.drug AND cur.unit = p.unit AND cur.as_of = ?
            ORDER BY change_pct DESC, p.drug
            """,
            [snapshot, latest_year_ndcs, latest, CURRENT_SHORTAGE, latest],
        ).fetchall()
        items = [
            ShortageImpact(
                drug=drug,
                slug=slugify(drug, unit),
                unit=unit,
                generic_name=generic_name,
                posted=posted,
                baseline_week=baseline_week,
                baseline_price=baseline_price,
                price_now=price_now,
                change_pct=change_pct,
            )
            for drug, unit, generic_name, posted, baseline_week, baseline_price, price_now, change_pct in rows
        ]
        return ShortageReport(as_of=latest, current_shortages=current_shortages, items=items)

    def _drug_histories(self, latest: date) -> list[DrugHistory]:
        rows = self._lake.execute(
            f"""
            WITH listed AS (
                SELECT drug, unit FROM {DRUG_WEEKS_TABLE} WHERE as_of = ?
            ),
            series AS (
                SELECT w.drug, w.unit, w.as_of, w.price,
                       lag(w.price) OVER (PARTITION BY w.drug, w.unit ORDER BY w.as_of) AS previous_price
                FROM {DRUG_WEEKS_TABLE} w
                SEMI JOIN listed ON listed.drug = w.drug AND listed.unit = w.unit
            )
            SELECT drug, unit, as_of, price
            FROM series
            WHERE previous_price IS NULL OR price <> previous_price
            ORDER BY drug, unit, as_of
            """,
            [latest],
        ).fetchall()
        return [
            DrugHistory(
                drug=drug,
                slug=slugify(drug, unit),
                unit=unit,
                points=[PricePoint(week=week, price=price) for _, _, week, price in points],
            )
            for (drug, unit), points in groupby(rows, key=lambda row: (row[0], row[1]))
        ]
