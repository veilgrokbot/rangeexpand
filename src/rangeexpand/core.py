"""Pure-Python range expansion with no third-party dependencies."""

from __future__ import annotations

import re

_TOKEN_SPLIT = re.compile(r"\s*,\s*|\s+")
_NUMERIC = re.compile(r"^(-?\d+)(?:\s*-\s*(-?\d+))?$")
_ALPHA = re.compile(r"^([A-Za-z])(?:-([A-Za-z]))?$")


class RangeExpandError(ValueError):
    """Raised when an expression cannot be parsed or expanded."""


def expand(expression: str) -> list[str]:
    """Return the inclusive expansion of ``expression``.

    Tokens may be separated by commas or whitespace. A token is either a
    single integer, an inclusive integer range, a single letter, or an
    inclusive letter range of the same case. Zero-padding is preserved
    when any endpoint of a numeric range (or a single number) is padded.
    Descending ranges are expanded in descending order.
    """
    if expression is None:
        raise RangeExpandError("expression is required")
    text = expression.strip()
    if not text:
        raise RangeExpandError("expression is empty")

    tokens = [token for token in _TOKEN_SPLIT.split(text) if token]
    if not tokens:
        raise RangeExpandError("expression is empty")

    values: list[str] = []
    for token in tokens:
        values.extend(_expand_token(token))
    return values


def _expand_token(token: str) -> list[str]:
    numeric = _NUMERIC.fullmatch(token)
    if numeric:
        start_raw, end_raw = numeric.group(1), numeric.group(2)
        if end_raw is None:
            return [_format_int(int(start_raw), _width(start_raw))]
        start, end = int(start_raw), int(end_raw)
        width = max(_width(start_raw), _width(end_raw))
        step = 1 if end >= start else -1
        return [_format_int(value, width) for value in range(start, end + step, step)]

    alpha = _ALPHA.fullmatch(token)
    if alpha:
        start_raw, end_raw = alpha.group(1), alpha.group(2)
        if end_raw is None:
            return [start_raw]
        if start_raw.isupper() != end_raw.isupper():
            raise RangeExpandError(
                f"letter range must use the same case: {token!r}"
            )
        start, end = ord(start_raw), ord(end_raw)
        step = 1 if end >= start else -1
        return [chr(value) for value in range(start, end + step, step)]

    raise RangeExpandError(f"invalid range token: {token!r}")


def _width(raw: str) -> int:
    # Padding is only meaningful for non-negative values.
    if raw.startswith("-"):
        return 0
    if raw.startswith("0") and len(raw) > 1:
        return len(raw)
    return 0


def _format_int(value: int, width: int) -> str:
    if value < 0 or width <= 0:
        return str(value)
    return f"{value:0{width}d}"
