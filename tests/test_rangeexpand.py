import subprocess
import sys
import unittest
from pathlib import Path

from rangeexpand import RangeExpandError, expand
from rangeexpand.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


class ExpandTests(unittest.TestCase):
    def test_single_number(self):
        self.assertEqual(expand("7"), ["7"])

    def test_numeric_range(self):
        self.assertEqual(expand("1-3,5,8-10"), ["1", "2", "3", "5", "8", "9", "10"])

    def test_whitespace_and_commas(self):
        self.assertEqual(expand(" 1-2  4, 6 "), ["1", "2", "4", "6"])

    def test_descending_numeric_range(self):
        self.assertEqual(expand("5-2"), ["5", "4", "3", "2"])

    def test_zero_padding_is_preserved(self):
        self.assertEqual(expand("08-11"), ["08", "09", "10", "11"])

    def test_padding_uses_the_wider_endpoint(self):
        self.assertEqual(expand("9-011"), ["009", "010", "011"])

    def test_negative_numbers_and_ranges(self):
        self.assertEqual(expand("-3--1,0"), ["-3", "-2", "-1", "0"])

    def test_letter_range_same_case(self):
        self.assertEqual(expand("a-c"), ["a", "b", "c"])
        self.assertEqual(expand("C-A"), ["C", "B", "A"])

    def test_mixed_tokens(self):
        self.assertEqual(expand("1-2,a-b"), ["1", "2", "a", "b"])

    def test_same_start_and_end(self):
        self.assertEqual(expand("4-4"), ["4"])
        self.assertEqual(expand("m-m"), ["m"])

    def test_empty_expression_fails(self):
        with self.assertRaises(RangeExpandError):
            expand("")
        with self.assertRaises(RangeExpandError):
            expand("   ,  ")

    def test_invalid_token_fails(self):
        with self.assertRaises(RangeExpandError):
            expand("1-3,?")

    def test_mixed_case_letter_range_fails(self):
        with self.assertRaises(RangeExpandError):
            expand("a-C")


class CliTests(unittest.TestCase):
    def test_cli_newline_output(self):
        from io import StringIO
        from unittest.mock import patch
        with patch("sys.stdout", new=StringIO()) as out:
            self.assertEqual(main(["1-3"]), 0)
            self.assertEqual(out.getvalue(), "1\n2\n3\n")

    def test_cli_rejects_bad_input(self):
        from io import StringIO
        from unittest.mock import patch
        with patch("sys.stderr", new=StringIO()) as err:
            self.assertEqual(main(["1-3,zzz"]), 1)
            self.assertIn("invalid range token", err.getvalue())

    def test_cli_unique_and_separator(self):
        result = subprocess.run(
            [sys.executable, "-m", "rangeexpand", "--unique", "--sep", ",", "1-3,2,4"],
            capture_output=True,
            text=True,
            check=True,
            env={**dict(**__import__("os").environ), "PYTHONPATH": str(SRC)},
        )
        self.assertEqual(result.stdout, "1,2,3,4")
        self.assertEqual(result.stderr, "")

    def test_cli_reads_stdin(self):
        result = subprocess.run(
            [sys.executable, "-m", "rangeexpand"],
            input="08-10\n",
            capture_output=True,
            text=True,
            check=True,
            env={**dict(**__import__("os").environ), "PYTHONPATH": str(SRC)},
        )
        self.assertEqual(result.stdout, "08\n09\n10\n")


if __name__ == "__main__":
    unittest.main()
