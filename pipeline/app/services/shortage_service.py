"""Saves the FDA shortage list to the lake."""

from datetime import date

from app.clients.lake_client import LakeClient
from app.constants import DATA_FILE, DAY_PARTITION, SHORTAGES_TABLE
from app.models import ShortageRecord

STAGED_TABLE = "staged_shortages"


class ShortageService:
    """Writes one Parquet snapshot of the shortage list per day."""

    def __init__(self, lake: LakeClient) -> None:
        self._lake = lake

    def write_snapshot(self, records: list[ShortageRecord], day: date) -> None:
        """Save the shortage list as it was on the given day, replacing any snapshot already saved that day."""
        self._lake.execute(
            f"""
            CREATE OR REPLACE TABLE {STAGED_TABLE} (
                package_ndc VARCHAR,
                ndc11 VARCHAR,
                generic_name VARCHAR,
                company_name VARCHAR,
                status VARCHAR,
                availability VARCHAR,
                initial_posting_date DATE
            )
            """
        )
        self._lake.executemany(
            f"INSERT INTO {STAGED_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                [
                    record.package_ndc,
                    record.ndc11,
                    record.generic_name,
                    record.company_name,
                    record.status,
                    record.availability,
                    record.initial_posting_date,
                ]
                for record in records
            ],
        )
        path = self._lake.path(SHORTAGES_TABLE, f"{DAY_PARTITION}={day.isoformat()}", DATA_FILE)
        self._lake.copy_to_parquet(f"SELECT * FROM {STAGED_TABLE} ORDER BY package_ndc", path)
