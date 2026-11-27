"""File keys for each drug's published price history."""

import hashlib
import re

_NOT_SLUG = re.compile(r"[^a-z0-9]+")
_HASH_CHARS = 8
_SHARD_CHARS = 2


def slugify(drug: str, unit: str) -> str:
    """Return a unique file-name-safe key for a drug, such as amoxicillin-500-mg-capsule-ea-0c5d2f1e."""
    readable = _NOT_SLUG.sub("-", f"{drug} {unit}".lower()).strip("-")
    digest = hashlib.sha256(f"{drug}|{unit}".encode()).hexdigest()[:_HASH_CHARS]
    return f"{readable}-{digest}"


def shard_of(slug: str) -> str:
    """Return which of the 256 history files holds a drug: the first two characters of its slug's hash."""
    return slug[-_HASH_CHARS:][:_SHARD_CHARS]
