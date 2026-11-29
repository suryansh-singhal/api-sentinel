import pytest

from app.utils.status_codes import normalize_status_spec, parse_status_spec, status_matches


@pytest.mark.parametrize(
    ("spec", "code", "expected"),
    [
        ("200", 200, True),
        ("200", 201, False),
        ("200-299", 204, True),
        ("200-299", 300, False),
        ("2xx", 299, True),
        ("2XX", 301, False),
        ("200,204,301-302", 302, True),
        ("200,204,301-302", 303, False),
        ("500-599", 503, True),
    ],
)
def test_status_matches(spec: str, code: int, expected: bool) -> None:
    assert status_matches(spec, code) is expected


@pytest.mark.parametrize("spec", ["", "  ", "abc", "99", "600", "300-200", "2x", "200-", "200;204"])
def test_invalid_specs_are_rejected(spec: str) -> None:
    with pytest.raises(ValueError):
        parse_status_spec(spec)


def test_normalize() -> None:
    assert normalize_status_spec("2xx") == "200-299"
    assert normalize_status_spec(" 200 , 301 - 302 ") == "200,301-302"


def test_too_many_parts_rejected() -> None:
    with pytest.raises(ValueError):
        parse_status_spec(",".join(["200"] * 11))
