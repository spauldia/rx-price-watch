"""FDA drug shortage list."""

import io
import zipfile

import httpx

from app.constants import SHORTAGES_URL
from app.models import ShortageRecord, ShortagesFile


class OpenFdaClient:
    """Downloads the FDA drug shortage list from openFDA."""

    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    def download_shortages(self) -> list[ShortageRecord]:
        """Return every record on the FDA drug shortage list."""
        response = self._http.get(SHORTAGES_URL)
        response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            json_name = next(name for name in archive.namelist() if name.endswith(".json"))
            return ShortagesFile.model_validate_json(archive.read(json_name)).results
