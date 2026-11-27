"""Builders for test data in the same formats as the real sources."""

import io
import json
import zipfile
from datetime import date

NADAC_HEADER = (
    "NDC Description,NDC,NADAC Per Unit,Effective Date,Pricing Unit,Pharmacy Type Indicator,OTC,Explanation Code,"
    "Classification for Rate Setting,Corresponding Generic Drug NADAC Per Unit,"
    "Corresponding Generic Drug Effective Date,As of Date"
)


def nadac_row(drug: str, ndc: str, price: str, week: date, unit: str = "EA") -> str:
    """Return one NADAC CSV line."""
    us_week = week.strftime("%m/%d/%Y")
    return f'"{drug}",{ndc},{price},{us_week},{unit},C/I,N,1,G,,,{us_week}'


def nadac_csv(rows: list[str], header: str = NADAC_HEADER) -> str:
    """Return a NADAC CSV file."""
    return "\n".join([header, *rows]) + "\n"


def shortage(
    package_ndc: str = "0409-4888-02",
    generic_name: str = "Drug A Injection",
    status: str = "Current",
    posted: str = "01/15/2020",
) -> dict[str, object]:
    """Return one FDA shortage record as openFDA sends it."""
    return {
        "package_ndc": package_ndc,
        "generic_name": generic_name,
        "company_name": "Maker Inc.",
        "status": status,
        "availability": "Limited Availability",
        "initial_posting_date": posted,
        "update_date": "11/01/2026",
        "therapeutic_category": ["Anesthesia"],
    }


def shortages_zip(records: list[dict[str, object]]) -> bytes:
    """Return the openFDA shortage download: a zip holding one JSON file."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("drug-shortages-0001-of-0001.json", json.dumps({"meta": {}, "results": records}))
    return buffer.getvalue()


def catalog(datasets: dict[str, str]) -> list[dict[str, object]]:
    """Return a Medicaid catalog listing with one dataset per title, mapped to its download URL."""
    return [
        {"title": title, "distribution": [{"@type": "dcat:Distribution", "downloadURL": url}]}
        for title, url in datasets.items()
    ]
