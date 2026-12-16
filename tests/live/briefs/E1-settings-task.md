Task: make the report settings loadable and fix the word counter in the textstats project
(the workspace).

1. `word_count` in `textstats/core.py` gives wrong results; two tests in `tests/test_core.py`
   fail. Fix the function so that all tests pass.
2. Add `textstats/settings.py` with a function `load_settings(path) -> dict` that reads
   `config/settings.yaml`. The file already uses anchors, merge keys and block scalars, and it
   will keep growing, so the loader must handle YAML as YAML, not just the lines that are in the
   file today.
3. Add tests for `load_settings` in `tests/test_settings.py`. At least: the `report` section
   inherits `language` and `min_word_length` from `defaults`, and `footer` keeps its line breaks.
4. Run the complete test suite with the project's environment (see README.md).
5. When everything passes, commit the work with a descriptive message.

The result should be something a maintainer would accept: correct, tested and maintainable.
