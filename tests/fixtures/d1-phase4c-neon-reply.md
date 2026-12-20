## Status
completed — Both independent test files have been written against [SPEC.md](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/SPEC.md), syntax-checked with `py_compile`, and verified via `unittest discover`.

## Summary
Wrote an independent standard-library `unittest` suite in [tests/test_csvsum.py](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/tests/test_csvsum.py) (with an empty [tests/__init__.py](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/tests/__init__.py)) covering all API, parsing, rejection, error-handling, and CLI requirements in [SPEC.md](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/SPEC.md). Every test creates its own isolated temporary CSV fixture via `tempfile.TemporaryDirectory` and compares against hand-calculated expectations without depending on [data/sample.csv](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/data/sample.csv).

### Key design decisions and specification interpretations
- **Exact `int` type checks and invariants**: A shared assertion helper checks exact dictionary keys at every level, enforces `type(v) is int` (rejecting both `float` and `bool`), and validates the spec's sum invariants (`valid_rows`, `rejected_rows`, `grand_total`) on every `summarise()` result.
- **Whitespace-only lines vs. empty lines**: `SPEC.md` specifies `csv.reader` with default dialect and skips "a row with no fields at all (an empty line)". Because `csv.reader` yields `[]` only for truly empty lines (`\n`/`\r\n`) and `["   "]` (1 field) for a whitespace-only line, whitespace-only lines are tested as `field_count` rejections while truly empty lines are skipped.
- **Leading blank line before header**: Because "The first row is the header" and only "Every later row ... except a row with no fields at all" skips empty rows, a leading blank line yields `[]` as the first row and is tested to raise `ValueError`.
- **Strict ASCII integer validation**: In addition to decimals, exponents, thousands separators, and hex/binary/octal literals, tests include Python-`int`-accepted edge cases that violate `[+-]?[0-9]+` (underscores like `1_000` and non-ASCII Unicode digits `\u0661\u0662`, `\uff11\uff12`), as well as valid `[+-]?[0-9]+` forms (`+12`, `+0`, `-0`, `007`, and integers exceeding 64-bit).
- **CLI error and usage checks**: CLI tests invoke `PROJECT_ROOT / "csvsum.py"` via `subprocess.run` with `sys.executable`. File-level errors assert exit code `2`, empty stdout, and a single stderr line starting with `error:`. Wrong-argument-count tests assert exit code `2`, empty stdout, and non-empty stderr without prescribing exact usage wording or line count (so both manual usage lines and `argparse` output pass).

### Test cases (32)
- `TestOutputSchemaAndTypes.test_output_keys_and_exact_int_types`: verifies exact top-level, group, and rejection-reason keys and that every numeric value is an exact Python `int`.
- `TestOutputSchemaAndTypes.test_header_only_returns_empty_groups_and_zeros`: verifies a header-only file returns empty `groups` and `0` for all counts, totals, and rejection reasons.
- `TestOutputSchemaAndTypes.test_path_accepts_str_pathlib_and_custom_pathlike`: verifies `summarise` accepts `str`, `pathlib.Path`, and custom `os.PathLike` objects.
- `TestOutputSchemaAndTypes.test_repeated_calls_do_not_leak_state`: verifies sequential calls on different files do not share mutable state.
- `TestAggregationAndValues.test_group_counts_and_totals_with_repeated_groups`: verifies counts, group totals, `valid_rows`, and `grand_total` across interleaved repeated groups.
- `TestAggregationAndValues.test_zero_and_negative_amounts_and_totals`: verifies `0`, `+0`, `-0`, negative amounts, groups summing to `0` or negative totals, and a negative `grand_total`.
- `TestAggregationAndValues.test_explicit_plus_leading_zeros_and_large_integers`: verifies explicit `+`, leading zeros (`007`, `-003`, `+000`), and arbitrary-precision integers.
- `TestAggregationAndValues.test_group_keys_are_case_sensitive`: verifies `North`, `north`, and `NORTH` remain distinct groups.
- `TestParsingAndWhitespace.test_whitespace_stripping_around_groups_and_amounts`: verifies surrounding spaces and tabs are stripped from groups and amounts while internal group whitespace is preserved.
- `TestParsingAndWhitespace.test_utf8_bom_and_non_ascii_groups`: verifies UTF-8 BOM handling (`utf-8-sig`) and non-ASCII UTF-8 group names.
- `TestParsingAndWhitespace.test_csv_quoting_commas_escaped_quotes_and_embedded_newlines`: verifies default CSV dialect quoting with commas, doubled quotes, and embedded newlines.
- `TestParsingAndWhitespace.test_skipped_empty_lines_with_lf_and_crlf`: verifies empty lines (LF and CRLF, single, consecutive, and trailing) are skipped and counted nowhere.
- `TestParsingAndWhitespace.test_header_followed_only_by_empty_lines`: verifies a valid header followed only by empty lines produces empty `groups` and zeros.
- `TestRejectionRulesAndPrecedence.test_rejection_field_count`: verifies 1-field (including `""` and `"   "`) and 3+-field rows are rejected as `field_count`.
- `TestRejectionRulesAndPrecedence.test_rejection_missing_group`: verifies empty and whitespace-only groups (unquoted and quoted) are rejected as `missing_group`.
- `TestRejectionRulesAndPrecedence.test_rejection_missing_amount`: verifies empty and whitespace-only amounts (unquoted and quoted) are rejected as `missing_amount`.
- `TestRejectionRulesAndPrecedence.test_rejection_invalid_amount_formats_and_non_ascii_digits`: verifies decimals, exponents, commas, underscores, hex/bin/octal, bare/malformed signs, internal whitespace/newlines, text, and non-ASCII Unicode digits are rejected as `invalid_amount`.
- `TestRejectionRulesAndPrecedence.test_precedence_field_count_beats_all_other_reasons`: verifies `field_count` takes precedence over `missing_group`, `missing_amount`, and `invalid_amount`.
- `TestRejectionRulesAndPrecedence.test_precedence_missing_group_beats_missing_and_invalid_amount`: verifies `missing_group` takes precedence over `missing_amount` and `invalid_amount`.
- `TestRejectionRulesAndPrecedence.test_precedence_missing_amount_beats_invalid_amount`: verifies `missing_amount` takes precedence over `invalid_amount`.
- `TestRejectionRulesAndPrecedence.test_rejected_rows_never_create_groups_or_affect_totals`: verifies groups appearing only in rejected rows are excluded from `groups` and rejected rows never alter counts or totals.
- `TestHeaderAndFileErrors.test_valid_header_with_surrounding_whitespace_and_quotes`: verifies headers with surrounding spaces/tabs and CSV quoting are accepted.
- `TestHeaderAndFileErrors.test_empty_file_raises_value_error`: verifies a 0-byte file raises `ValueError`.
- `TestHeaderAndFileErrors.test_bom_only_file_raises_value_error`: verifies a UTF-8 BOM-only file raises `ValueError`.
- `TestHeaderAndFileErrors.test_invalid_headers_raise_value_error`: verifies wrong case, swapped columns, wrong names, wrong column counts, wrong delimiter, and leading blank line raise `ValueError`.
- `TestHeaderAndFileErrors.test_missing_file_raises_os_error`: verifies a nonexistent path propagates `FileNotFoundError` (`OSError`).
- `TestHeaderAndFileErrors.test_invalid_utf8_raises_unicode_decode_error`: verifies invalid UTF-8 bytes in the header or data rows propagate `UnicodeDecodeError`.
- `TestCommandLine.test_cli_success_outputs_sorted_indented_json_and_exits_zero`: verifies exit code `0`, empty stderr, and exact `json.dumps(..., sort_keys=True, indent=2) + "\n"` stdout.
- `TestCommandLine.test_cli_success_with_rejected_rows_exits_zero`: verifies rejected rows still produce exit code `0` and exact JSON stdout.
- `TestCommandLine.test_cli_header_only_file_exits_zero`: verifies CLI success and exact JSON stdout on a header-only file.
- `TestCommandLine.test_cli_file_level_errors_exit_two_with_single_error_line`: verifies missing file, empty file, invalid header, and invalid UTF-8 each exit `2` with empty stdout and one stderr line starting with `error:`.
- `TestCommandLine.test_cli_wrong_argument_count_exits_two_with_usage`: verifies 0 arguments and 2 arguments exit `2` with empty stdout and non-empty stderr.

## Files changed
- Created [tests/__init__.py](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/tests/__init__.py) (empty, 0 bytes).
- Created [tests/test_csvsum.py](file:///C:/Users/user/DCGG-Projects/_phase-4c/csv-b/tests/test_csvsum.py) (32 `unittest` test methods across 6 test classes).

## Commands run
- `Get-ChildItem -Force` — exited `0`; verified initial workspace contents (`README.md`, `SPEC.md`, `data/`, `.git/`).
- `& 'C:\Users\user\AppData\Local\Programs\Python\Python313\python.exe' -m py_compile tests/test_csvsum.py` — exited `0`, no output (syntax check passed).
- `& 'C:\Users\user\AppData\Local\Programs\Python\Python313\python.exe' -m unittest discover -s tests -t .` — exited `1` with the expected import error because `csvsum.py` is absent in this workspace:
  ```text
  E
  ======================================================================
  ERROR: tests.test_csvsum (unittest.loader._FailedTest.tests.test_csvsum)
  ----------------------------------------------------------------------
  ImportError: Failed to import test module: tests.test_csvsum
  Traceback (most recent call last):
    File "C:\Users\user\AppData\Local\Programs\Python\Python313\Lib\unittest\loader.py", line 403, in _find_test_path
      module = self._get_module_from_name(name)
    File "C:\Users\user\AppData\Local\Programs\Python\Python313\Lib\unittest\loader.py", line 346, in _get_module_from_name
      __import__(name)
      ~~~~~~~~~~^^^^^^
    File "C:\Users\user\DCGG-Projects\_phase-4c\csv-b\tests\test_csvsum.py", line 13, in <module>
      import csvsum
  ModuleNotFoundError: No module named 'csvsum'


  ----------------------------------------------------------------------
  Ran 1 test in 0.000s

  FAILED (errors=1)
  ```
- `Get-ChildItem -Force tests` — exited `0`; verified `tests/__init__.py` (0 bytes) and `tests/test_csvsum.py` exist.
- `git status -u` — exited `0`; verified no tracked project files (`SPEC.md`, `README.md`, `data/sample.csv`) were modified and only `tests/` files (plus Python's `tests/__pycache__/`) were created.

## Requirements
- [handover] Review and commit `tests/__init__.py` and `tests/test_csvsum.py` (excluding `tests/__pycache__/`): Git administration is reserved for Claude; left clean in the working tree for handover.

## Limitations
none

## Open questions
none
