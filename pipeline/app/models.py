"""Typed shapes for pipeline inputs, results and the published JSON files."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.ndc import to_ndc11

US_DATE_FORMAT = "%m/%d/%Y"


class CatalogDistribution(BaseModel):
    """One downloadable file of a Medicaid catalog dataset."""

    model_config = ConfigDict(extra="ignore")

    download_url: str | None = Field(default=None, alias="downloadURL")


class CatalogItem(BaseModel):
    """One dataset in the Medicaid data catalog."""

    model_config = ConfigDict(extra="ignore")

    title: str = ""
    distribution: list[CatalogDistribution] = []


class NadacDataset(BaseModel):
    """One yearly NADAC file."""

    year: int
    download_url: str


class ShortageRecord(BaseModel):
    """One package on the FDA drug shortage list."""

    model_config = ConfigDict(extra="ignore")

    package_ndc: str
    generic_name: str
    company_name: str = ""
    status: str
    availability: str = ""
    initial_posting_date: date

    @field_validator("initial_posting_date", mode="before")
    @classmethod
    def parse_us_date(cls, value: object) -> object:
        """Parse FDA's MM/DD/YYYY dates."""
        if isinstance(value, str):
            return datetime.strptime(value, US_DATE_FORMAT).date()
        return value

    @computed_field
    @property
    def ndc11(self) -> str | None:
        """The package NDC as 11 digits, matching NADAC's NDC column."""
        return to_ndc11(self.package_ndc)


class ShortagesFile(BaseModel):
    """The FDA drug shortages download."""

    model_config = ConfigDict(extra="ignore")

    results: list[ShortageRecord]


class WeekProfile(BaseModel):
    """Counts used by the data quality checks for one NADAC week."""

    as_of: date
    rows: int
    bad_ndcs: int
    duplicate_ndcs: int
    bad_prices: int
    missing_drugs: int


class RunRequest(BaseModel):
    """What one pipeline run should do."""

    model_config = ConfigDict(extra="forbid")

    year: int | None = Field(default=None, ge=2013)
    publish: bool = True


class PublishResult(BaseModel):
    """How many site files changed."""

    written: int
    unchanged: int


class RunResult(BaseModel):
    """What one pipeline run did."""

    nadac_years: list[int]
    weeks_loaded: list[date]
    shortages: int
    published: PublishResult | None


class Summary(BaseModel):
    """Headline numbers for the page."""

    as_of: date
    first_week: date
    weeks: int
    drugs: int
    current_shortages: int
    priced_shortages: int
    generated_at: datetime


class Mover(BaseModel):
    """One drug whose price changed."""

    drug: str
    slug: str
    unit: str
    price_before: float
    price_now: float
    change_pct: float


class MoversReport(BaseModel):
    """Biggest price changes between two weeks."""

    as_of: date
    compared_to: date | None
    increases: list[Mover]
    decreases: list[Mover]


class ShortageImpact(BaseModel):
    """A drug on the shortage list and how its price moved since the shortage was posted."""

    drug: str
    slug: str
    unit: str
    generic_name: str
    posted: date
    baseline_week: date
    baseline_price: float
    price_now: float
    change_pct: float


class ShortageReport(BaseModel):
    """Current shortages that have a NADAC price."""

    as_of: date
    current_shortages: int
    items: list[ShortageImpact]


class DrugIndexEntry(BaseModel):
    """One drug in the search list."""

    drug: str
    slug: str
    unit: str
    price: float


class PricePoint(BaseModel):
    """A week where a drug's price changed."""

    week: date
    price: float


class DrugHistory(BaseModel):
    """Every price change for one drug."""

    drug: str
    slug: str
    unit: str
    points: list[PricePoint]


class SiteReports(BaseModel):
    """Everything the page reads."""

    summary: Summary
    movers: MoversReport
    shortages: ShortageReport
    drugs: list[DrugHistory]


class SiteFile(BaseModel):
    """One JSON file to publish."""

    key: str
    body: bytes
