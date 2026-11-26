# rangeexpand

A tiny zero-dependency Python library and CLI that expands numeric and alphabetic ranges.

```bash
rangeexpand 1-3,5,08-10
# 1
# 2
# 3
# 5
# 08
# 09
# 10
```

It is useful in shell scripts and small tools when you want inclusive ranges, optional zero-padding, descending sequences, or letter runs without pulling in a larger dependency.

## Install

```bash
pip install .
```

Or run it from a clone with no install:

```bash
PYTHONPATH=src python -m rangeexpand 1-3,5
```

## Usage

```bash
rangeexpand 1-3,5,8-10
rangeexpand --sep , 08-11
rangeexpand --unique 1-3,2,5
echo 'a-c' | rangeexpand
```

From Python:

```python
from rangeexpand import expand

expand("1-3,5,08-10")
# ['1', '2', '3', '5', '08', '09', '10']

expand("C-A")
# ['C', 'B', 'A']
```

Rules:

- Tokens may be separated by commas or whitespace.
- Integer ranges are inclusive and may go up or down.
- Zero-padding is preserved when an endpoint is padded (`08-11` → `08 09 10 11`).
- Letter ranges must use the same case (`a-c` or `C-A`).
- Negative integers work as values and as range endpoints (`-3--1`).

## Development

```bash
pip install pytest
python -m pytest -q
```

## License

MIT
