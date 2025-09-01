# Repository Guidelines

## Project Structure & Module Organization
- `app/`: FastAPI app (`app.main:app`) and UI.
  - `main.py` (routes/UI), `reporting.py` (HTML report generation), `state.py` (settings), `templates/`, `static/`.
- `scripts/`: CLI pipeline for CSV → reports.
  - `add_flow_from_notes.py`, `generate_basic_reports.py`, `generate_quantstats_reports.py`, `summarize_reports.py`, `run_reports.py`.
- `data/`: `uploads/` and `reports/` for the web admin (gitignored); `logs/` for runtime logs.
- `reports/`: CLI outputs per investor and `summary.csv`.
- `requirements.txt`: runtime dependencies.

## Build, Test, and Development Commands
- Setup: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
- Run web admin: `uvicorn app.main:app --reload` (http://127.0.0.1:8000)
- Pipeline (end‑to‑end): `python scripts/run_reports.py --clean --csv "NAV-binance - Sheet1-2.csv"`
- Individual step example: `python scripts/generate_basic_reports.py --csv data.csv --out-dir reports`

## Coding Style & Naming Conventions
- Python 3.10+, PEP 8, 4‑space indent; add type hints in new/modified code.
- Names: snake_case (functions/modules), PascalCase (classes), UPPER_SNAKE (constants).
- Prefer `pathlib` for paths; keep user‑facing text in English; use long CLI flags (e.g., `--only-investor`).

## Testing Guidelines
- No formal test suite yet. Use `pytest` for new code; place tests under `tests/` named `test_*.py`.
- Focus on pure units in `scripts/` and `app/reporting.py`; use small sample CSVs in `data/` as fixtures.
- Run: `pip install pytest` then `pytest -q`.

## Commit & Pull Request Guidelines
- Commits: imperative subject (≤50 chars) + body explaining what/why. Prefix when relevant: `feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:`, `perf:`.
- PRs: include scope, how to run/verify, before/after notes or screenshots for UI, linked issues, and data‑privacy notes (redact client data).
- Keep changes atomic; update `README.md` or CLI `--help` when flags/paths change.

## Security & Configuration
- Local‑only admin; do not expose publicly. Avoid committing CSVs or secrets; keep `data/` gitignored. Use `--note-col`/`--flow-col` flags instead of editing production data unless backed up.

