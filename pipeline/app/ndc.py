"""NDC format helpers."""

import re

_DASHED_NDC = re.compile(r"^(\d{4,5})-(\d{3,4})-(\d{1,2})$")
_SEGMENT_WIDTHS = (5, 4, 2)
_VALID_DIGIT_COUNTS = (10, 11)


def to_ndc11(package_ndc: str) -> str | None:
    """Return the 11-digit (5-4-2) form of a dashed NDC, or None if the format is not a real NDC format.

    Args:
        package_ndc: A dashed NDC such as 0409-4888-02, 70860-776-41 or 16729-0526-8.

    Returns:
        The NDC as 11 digits with no dashes, or None.
    """
    match = _DASHED_NDC.match(package_ndc.strip())
    if match is None:
        return None
    segments = match.groups()
    if sum(len(segment) for segment in segments) not in _VALID_DIGIT_COUNTS:
        return None
    return "".join(segment.zfill(width) for segment, width in zip(segments, _SEGMENT_WIDTHS, strict=True))
