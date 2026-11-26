"""Command-line interface for rangeexpand."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .core import RangeExpandError, expand


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rangeexpand",
        description="Expand numeric and alphabetic ranges, such as 1-3,5 or a-c.",
    )
    parser.add_argument(
        "expression",
        nargs="*",
        help="range expression; reads stdin when omitted",
    )
    parser.add_argument(
        "--sep",
        default="\n",
        help="separator used between values (default: newline)",
    )
    parser.add_argument(
        "--unique",
        action="store_true",
        help="drop repeated values while keeping the first occurrence",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    args = parser.parse_args(argv)

    if args.expression:
        expression = " ".join(args.expression)
    else:
        expression = sys.stdin.read()

    try:
        values = expand(expression)
    except RangeExpandError as exc:
        print(f"rangeexpand: {exc}", file=sys.stderr)
        return 1

    if args.unique:
        seen: set[str] = set()
        unique: list[str] = []
        for value in values:
            if value not in seen:
                seen.add(value)
                unique.append(value)
        values = unique

    sys.stdout.write(args.sep.join(values))
    if values and args.sep == "\n":
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
