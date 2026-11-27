"""DuckDB connection to the data lake."""

import tempfile
from pathlib import Path

import boto3
import duckdb

S3_PREFIX = "s3://"
WILDCARDS = ("*", "?", "[")


class LakeClient:
    """Runs SQL and reads and writes Parquet files under the lake root, on local disk or in S3."""

    def __init__(self, root: str, region: str) -> None:
        self.root = root.rstrip("/")
        self._con = duckdb.connect(config={"home_directory": tempfile.gettempdir()})
        self._con.execute("SET temp_directory = ?", [str(Path(tempfile.gettempdir()) / "duckdb_spill")])
        if self.is_s3:
            self._add_s3_secret(region)

    @property
    def is_s3(self) -> bool:
        """True when the lake root is an S3 bucket."""
        return self.root.startswith(S3_PREFIX)

    def path(self, *parts: str) -> str:
        """Return a path under the lake root."""
        return "/".join([self.root, *parts])

    def execute(self, query: str, params: list[object] | None = None) -> duckdb.DuckDBPyConnection:
        """Run one SQL statement."""
        return self._con.execute(query, params)

    def executemany(self, query: str, rows: list[list[object]]) -> None:
        """Run one SQL statement once per row."""
        self._con.executemany(query, rows)

    def glob(self, pattern: str) -> list[str]:
        """Return the files matching a pattern, or an empty list. A path with no wildcards matches only if it exists."""
        if self.is_s3 and not any(char in pattern for char in WILDCARDS):
            return [file for file in self._glob(f"{pattern}*") if file == pattern]
        return self._glob(pattern)

    def _glob(self, pattern: str) -> list[str]:
        return [row[0] for row in self._con.execute("SELECT file FROM glob(?)", [pattern]).fetchall()]

    def copy_to_parquet(self, query: str, path: str, params: list[object] | None = None) -> None:
        """Write a query's rows to one Parquet file, replacing any file already there."""
        if not self.is_s3:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._con.execute(f"COPY ({query}) TO {_quote(path)} (FORMAT parquet, COMPRESSION zstd)", params)

    def _add_s3_secret(self, region: str) -> None:
        credentials = boto3.Session(region_name=region).get_credentials()
        if credentials is None:
            raise RuntimeError("No AWS credentials found for the S3 lake")
        frozen = credentials.get_frozen_credentials()
        options = [
            "TYPE s3",
            f"KEY_ID {_quote(frozen.access_key)}",
            f"SECRET {_quote(frozen.secret_key)}",
            f"REGION {_quote(region)}",
        ]
        if frozen.token:
            options.append(f"SESSION_TOKEN {_quote(frozen.token)}")
        self._con.execute(f"CREATE OR REPLACE SECRET lake ({', '.join(options)})")


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
