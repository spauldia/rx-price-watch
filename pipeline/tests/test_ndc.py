import pytest

from app.ndc import to_ndc11


@pytest.mark.parametrize(
    ("package_ndc", "expected"),
    [
        ("0409-4888-02", "00409488802"),
        ("16729-526-08", "16729052608"),
        ("50242-0040-6", "50242004006"),
        ("16729-0526-08", "16729052608"),
        (" 0409-4888-02 ", "00409488802"),
    ],
)
def test_pads_each_ten_digit_format_to_eleven_digits(package_ndc: str, expected: str) -> None:
    assert to_ndc11(package_ndc) == expected


@pytest.mark.parametrize(
    "package_ndc", ["", "00409488802", "0409-488-02", "123-4567-89", "04O9-4888-02", "0409/4888/02"]
)
def test_returns_none_for_formats_that_are_not_ndcs(package_ndc: str) -> None:
    assert to_ndc11(package_ndc) is None
