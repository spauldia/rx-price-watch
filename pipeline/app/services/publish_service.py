"""Publishes the page's JSON files."""

from concurrent.futures import ThreadPoolExecutor
from itertools import groupby

from pydantic import TypeAdapter

from app.clients.cdn_client import CdnClient
from app.clients.site_store import SiteStore, md5_hex
from app.constants import UPLOAD_WORKERS
from app.drug_keys import shard_of
from app.models import DrugHistory, DrugIndexEntry, PublishResult, SiteFile, SiteReports

_INDEX = TypeAdapter(list[DrugIndexEntry])
_SHARD = TypeAdapter(dict[str, DrugHistory])


class PublishService:
    """Writes the site files that changed, then clears the CDN cache."""

    def __init__(self, store: SiteStore, cdn: CdnClient | None) -> None:
        self._store = store
        self._cdn = cdn

    def files(self, reports: SiteReports) -> list[SiteFile]:
        """Return every file the page reads. Drug histories are grouped into up to 256 files by slug."""
        index = [
            DrugIndexEntry(drug=drug.drug, slug=drug.slug, unit=drug.unit, price=drug.points[-1].price)
            for drug in reports.drugs
        ]
        files = [
            SiteFile(key="summary.json", body=reports.summary.model_dump_json().encode()),
            SiteFile(key="movers.json", body=reports.movers.model_dump_json().encode()),
            SiteFile(key="shortages.json", body=reports.shortages.model_dump_json().encode()),
            SiteFile(key="drugs/index.json", body=_INDEX.dump_json(index)),
        ]
        by_shard = sorted(reports.drugs, key=lambda drug: (shard_of(drug.slug), drug.slug))
        for shard, drugs in groupby(by_shard, key=lambda drug: shard_of(drug.slug)):
            histories = {drug.slug: drug for drug in drugs}
            files.append(SiteFile(key=f"drugs/{shard}.json", body=_SHARD.dump_json(histories)))
        return files

    def publish(self, files: list[SiteFile]) -> PublishResult:
        """Write the files whose contents changed.

        Args:
            files: Every file the page reads.

        Returns:
            How many files were written and how many were already up to date.
        """
        published = self._store.checksums()
        changed = [file for file in files if published.get(file.key) != md5_hex(file.body)]
        with ThreadPoolExecutor(max_workers=UPLOAD_WORKERS) as pool:
            list(pool.map(lambda file: self._store.put(file.key, file.body), changed))
        if changed and self._cdn is not None:
            self._cdn.invalidate_all()
        return PublishResult(written=len(changed), unchanged=len(files) - len(changed))
