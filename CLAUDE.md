# Project notes for Claude Code

Portfolio project: synthetic-respondent screening of ad concepts (see README.md).

- `concept_test.py` is the CLI (check / run / report) plus the prompts, scoring (Claude judge by default, SSR optional) and statistics. `html_report.py` renders the self-contained HTML report with hand-built inline SVG; it has no chart libraries or external assets, so keep it that way.
- The example inputs live in `examples/health-system/`. Halderin Health is fictional. Never add real employer names, real creative, or real customer/patient data.
- Run `python -m pytest` after changes. The tests use `--mock` and need no API key. A real run needs `ANTHROPIC_API_KEY` and costs money, so ask before running one.
- The API key lives in `.env` (gitignored) and is loaded by `concept_test.py`. Never open, print, copy or commit `.env`, and never put the key in any other file.
- Never fabricate results or statistics in docs. Numbers in the README must come from a real run or a cited source. The runs behind the README are in `examples/health-system/results/` and `analysis/` reproduces the numbers from them; regenerate those folders with the CLI, never edit them by hand.
- Model `claude-sonnet-5-5` rejects non-default `temperature`; effort is passed as `output_config={"effort": ...}`.
