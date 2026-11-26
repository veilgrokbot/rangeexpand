"""Expand numeric and alphabetic ranges such as ``1-3,5,08-10`` or ``a-c``."""

from .core import RangeExpandError, expand

__all__ = ["RangeExpandError", "expand"]
__version__ = "0.1.0"
