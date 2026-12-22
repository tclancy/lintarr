# lintarr

A read-only consistency checker for the *arr stack (Sonarr, Radarr, qBittorrent). Python command line, `lintarr check`.

## Commands

```bash
uv sync
uv run pytest
uv run ruff check src/ tests/
uv run ruff format --check src/ tests/
pre-commit install -f   # the -f matters; README.md says why
```

Tests that drive a real qBittorrent container are left out by default. With Docker running: `uv run pytest -m container`.

## Where things are

- `src/lintarr/` is the code. Each download client is one package under `src/lintarr/clients/`.
- `docs/adding-a-backend.md` says what a new client must provide.
- The numbered files in `docs/` record what was measured for that issue. `CONTINUATION.md` says where things stand.

## Rules

- Work on a branch and open a pull request. Do not push to `main`.
- Base each claim about Sonarr, Radarr or qBittorrent on a measurement or their source, and record it in `docs/`. Do not write a check from memory.
- FAIL, ERROR, SKIP and N/A mean different things. A check that could not run must not look like a pass.
- With `--state-file` the exit code is non-zero only for problems the last run did not have. Without it, for any problem. Keep both.
- `itguy restart lintarr` exits 1 by design, because there is no long-running unit. Use `itguy deploy lintarr`.
