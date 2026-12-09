# First-ADE Agent Instructions

1. You own implementation under `src/` and unit tests under `tests/unit/`. Humans own `axioms/`.
2. Never edit, delete, or rename files under `axioms/`, `.github/workflows/`, `.claude/settings.json`, or `tests/falsification/`.
3. Before finishing any change, run:
   - `uv run first-ade verify axioms/`
   - `uv run first-ade guard --base origin/main`
   - `uv run ruff check . && uv run ruff format --check . && uv run mypy src/ axioms/ && uv run lint-imports && uv run pytest`
4. If `first-ade verify` exits `2`, fix the implementation in `src/` — never weaken contracts in `axioms/`.
