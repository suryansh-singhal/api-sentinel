"""Parsing and matching of expected HTTP status code expressions.

Supported syntax (comma separated, any combination):

* ``200``          – a single status code
* ``200-299``      – an inclusive range
* ``2xx``          – a status class
* ``200,204,301-302``
"""

from __future__ import annotations

import re

_SINGLE = re.compile(r"^[1-5]\d\d$")
_RANGE = re.compile(r"^([1-5]\d\d)\s*-\s*([1-5]\d\d)$")
_CLASS = re.compile(r"^([1-5])xx$", re.IGNORECASE)
_MAX_PARTS = 10


def parse_status_spec(spec: str) -> list[tuple[int, int]]:
    """Parse ``spec`` into a list of inclusive ``(low, high)`` ranges."""
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("Expected status must not be empty")

    parts = [part.strip() for part in spec.split(",")]
    if len(parts) > _MAX_PARTS:
        raise ValueError(f"Expected status may contain at most {_MAX_PARTS} items")

    ranges: list[tuple[int, int]] = []
    for part in parts:
        if _SINGLE.match(part):
            code = int(part)
            ranges.append((code, code))
        elif match := _RANGE.match(part):
            low, high = int(match.group(1)), int(match.group(2))
            if low > high:
                raise ValueError(f"Invalid status range {part!r}: start is greater than end")
            ranges.append((low, high))
        elif match := _CLASS.match(part):
            base = int(match.group(1)) * 100
            ranges.append((base, base + 99))
        else:
            raise ValueError(f"Invalid status code expression {part!r}; use e.g. '200', '200-299' or '2xx'")
    return ranges


def normalize_status_spec(spec: str) -> str:
    """Return a canonical string form, e.g. ``'2xx'`` -> ``'200-299'``."""
    return ",".join(str(low) if low == high else f"{low}-{high}" for low, high in parse_status_spec(spec))


def status_matches(spec: str, status_code: int) -> bool:
    """Return True if ``status_code`` satisfies the expression ``spec``."""
    return any(low <= status_code <= high for low, high in parse_status_spec(spec))
