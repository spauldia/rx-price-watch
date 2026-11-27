"""Medicaid data catalog and NADAC downloads."""

from pathlib import Path

import httpx
from pydantic import TypeAdapter

from app.constants import CATALOG_URL, NADAC_TITLE_PREFIX
from app.models import CatalogItem, NadacDataset

_CATALOG = TypeAdapter(list[CatalogItem])


class MedicaidClient:
    """Finds and downloads the yearly NADAC files."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def list_nadac_datasets(self) -> list[NadacDataset]:
        """Return the yearly NADAC files, oldest first."""
        response = self._http.get(CATALOG_URL)
        response.raise_for_status()
        datasets = []
        for item in _CATALOG.validate_json(response.content):
            year = item.title.removeprefix(NADAC_TITLE_PREFIX)
            url = next((file.download_url for file in item.distribution if file.download_url), None)
            if year != item.title and year.isdigit() and url:
                datasets.append(NadacDataset(year=int(year), download_url=url))
        return sorted(datasets, key=lambda dataset: dataset.year)

    def download(self, dataset: NadacDataset, folder: Path) -> Path:
        """Download one yearly NADAC CSV into the folder.

        Args:
            dataset: The file to download.
            folder: Where to save it.

        Returns:
            The path of the saved CSV.
        """
        path = folder / f"nadac-{dataset.year}.csv"
        with self._http.stream("GET", dataset.download_url) as response:
            response.raise_for_status()
            with path.open("wb") as file:
                for chunk in response.iter_bytes():
                    file.write(chunk)
        return path
