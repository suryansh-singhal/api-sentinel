import pytest

from app.utils.headers import MASK, mask_headers, validate_headers


def test_valid_headers_pass() -> None:
    assert validate_headers({"Accept": "application/json", "X-Trace": "abc"}) == {
        "Accept": "application/json",
        "X-Trace": "abc",
    }


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "internal"},
        {"content-length": "5"},
        {"Transfer-Encoding": "chunked"},
        {"Bad Name": "x"},
        {"X-A": "line1\r\nInjected: yes"},
        {"X-A": "café"},
        {"X-A": "x", "x-a": "y"},
        {"": "x"},
        {f"X-{i}": "v" for i in range(25)},
        {"X-Long": "a" * 3000},
    ],
)
def test_invalid_headers_rejected(headers: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        validate_headers(headers)


def test_sensitive_values_are_masked() -> None:
    masked = mask_headers(
        {"Authorization": "Bearer abc", "X-API-Key": "k", "Cookie": "s=1", "Accept": "text/plain"}
    )
    assert masked == {"Authorization": MASK, "X-API-Key": MASK, "Cookie": MASK, "Accept": "text/plain"}
