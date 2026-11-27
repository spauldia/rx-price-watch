"""Data quality checks that stop a bad file from reaching the lake or the page."""

from app.constants import CURRENT_SHORTAGE
from app.models import ShortageRecord, WeekProfile


class DataQualityError(Exception):
    """Raised when incoming data fails a check."""


class QualityService:
    """Checks each NADAC week and each shortage list before they are saved."""

    def __init__(self, max_row_change: float, max_unmatched_ndc_share: float) -> None:
        self._max_row_change = max_row_change
        self._max_unmatched_ndc_share = max_unmatched_ndc_share

    def check_week(self, profile: WeekProfile, previous_rows: int | None) -> None:
        """Raise DataQualityError if a NADAC week has bad rows or a sudden change in size.

        Args:
            profile: Counts for the incoming week.
            previous_rows: Row count of the latest week already loaded, or None for the first week.
        """
        problems = []
        if profile.rows == 0:
            problems.append("no rows")
        if profile.bad_ndcs:
            problems.append(f"{profile.bad_ndcs} NDCs are not 11 digits")
        if profile.duplicate_ndcs:
            problems.append(f"{profile.duplicate_ndcs} duplicate NDCs")
        if profile.bad_prices:
            problems.append(f"{profile.bad_prices} missing or non-positive prices")
        if profile.missing_drugs:
            problems.append(f"{profile.missing_drugs} rows with no drug description")
        if previous_rows and abs(profile.rows - previous_rows) / previous_rows > self._max_row_change:
            problems.append(f"row count changed from {previous_rows} to {profile.rows}")
        if problems:
            raise DataQualityError(f"NADAC week {profile.as_of}: {'; '.join(problems)}")

    def check_shortages(self, records: list[ShortageRecord]) -> None:
        """Raise DataQualityError if the shortage list is empty or too many NDCs can't be read."""
        current = [record for record in records if record.status == CURRENT_SHORTAGE]
        if not current:
            raise DataQualityError("FDA shortage list has no current shortages")
        unmatched = sum(1 for record in current if record.ndc11 is None)
        if unmatched / len(current) > self._max_unmatched_ndc_share:
            raise DataQualityError(f"{unmatched} of {len(current)} current shortages have an unreadable NDC")
