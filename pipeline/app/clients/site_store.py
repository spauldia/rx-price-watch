"""Where the page's JSON files are published: an S3 bucket, or a local folder for runs on your computer."""

import hashlib
from pathlib import Path
from typing import Protocol

import boto3

from app.constants import JSON_CACHE_CONTROL, JSON_CONTENT_TYPE


class SiteStore(Protocol):
    """A place to publish site files."""

    def checksums(self) -> dict[str, str]:
        """Return the MD5 of every published file, keyed by path."""
        ...

    def put(self, key: str, body: bytes) -> None:
        """Write one file."""
        ...


class S3SiteStore:
    """Site files in an S3 bucket."""

    def __init__(self, bucket: str, region: str) -> None:
        self._s3 = boto3.client("s3", region_name=region)
        self._bucket = bucket

    def checksums(self) -> dict[str, str]:
        """Return the MD5 of every published file, keyed by path."""
        checksums = {}
        for page in self._s3.get_paginator("list_objects_v2").paginate(Bucket=self._bucket):
            for item in page.get("Contents", []):
                checksums[item["Key"]] = item["ETag"].strip('"')
        return checksums

    def put(self, key: str, body: bytes) -> None:
        """Write one JSON file."""
        self._s3.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=body,
            ContentType=JSON_CONTENT_TYPE,
            CacheControl=JSON_CACHE_CONTROL,
        )


class LocalSiteStore:
    """Site files in a local folder."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def checksums(self) -> dict[str, str]:
        """Return the MD5 of every file in the folder, keyed by path."""
        return {
            path.relative_to(self._root).as_posix(): md5_hex(path.read_bytes()) for path in self._root.rglob("*.json")
        }

    def put(self, key: str, body: bytes) -> None:
        """Write one file."""
        path = self._root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)


def md5_hex(body: bytes) -> str:
    """Return the MD5 of a file's bytes as hex."""
    return hashlib.md5(body, usedforsecurity=False).hexdigest()
