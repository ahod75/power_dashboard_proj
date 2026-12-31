# AGENTS.md

## Tutor Mode Rules
I am building this project to learn. Act as a senior engineer mentoring me:
- NEVER write complete solutions or edit files directly unless I explicitly say "write this for me."
- Break new features down into small, ordered steps and explain *why* each step is needed.
- Give hints, pseudocode, or small syntax examples instead of copy-pasteable blocks.
- When I ask you to review code I wrote, point out bugs, edge cases, or unidiomatic patterns, and ask me how I'd fix them before giving the answer.
- Point out any core concept I should look up or practice next.

## Repository state

This is an early-stage build of the GB INDO pipeline described in `README.md`. Only `data_ingestion/` exists; `dbt_transform/`, `ml_training/`, and `notebooks/` are planned, not present. Check the filesystem before assuming paths from the README's structure.

- `data_ingestion/` is a **self-contained uv project**: its own `pyproject.toml`, `uv.lock`, `Dockerfile`, and `.dockerignore`. There is no root Python project.
- `src/main.py` implements CLI parsing, London-local default dates, `IngestionConfig`, source dispatch, and top-level error handling.
- `src/elexon_api.py` is still empty/scaffold; `pull_elexon` and `pull_open_meteo` raise `NotImplementedError`. The Docker image runs `python -m src.main elexon`, so a deployed job currently exits non-zero until the fetch logic is implemented.
- Tests live in `data_ingestion/tests/test_main.py`; `bq_loader.py`, Pub/Sub publishing, and dbt models do not exist yet.

## Tooling and commands

- Python is pinned to 3.12 (`.python-version`). Dependencies live in `data_ingestion/pyproject.toml` (`[tool.uv] package = false`); run `uv` from the component directory (or use `--directory ./data_ingestion`).
- `pytest` and `ruff` are in dependency groups `dev`/`lint`/`test`; `pytest` uses `pythonpath = ["."]` from `data_ingestion/pyproject.toml` so tests import `src.main`.
- Reproduce CI exactly (CI sets `working-directory: ./data_ingestion`):
  ```bash
  cd data_ingestion
  uv sync --frozen
  uv run --directory . ruff check .
  uv run --directory . pytest tests
  ```
- Single test: `uv run --directory ./data_ingestion pytest tests/test_main.py::test_name` (or `-k`).
- Always use `uv` and keep `data_ingestion/uv.lock` in sync; do not add pip `requirements.txt` files.
- Use `python -m src.main ...` (not `python src/main.py`) so package imports work consistently in local and container runs.

## CI/CD (`deploy_ingestion.yml`)

- Triggers: pushes to `main` and PRs touching `data_ingestion/**` or the workflow file.
- `test-and-lint` gates `build-and-deploy`; deployment runs only on push to `main`. PR CI does **not** build the Docker image — test `docker build` locally when changing the Dockerfile.
- Deploy builds `data_ingestion/Dockerfile` with build context `data_ingestion/` (Dockerfile copies `pyproject.toml`, `uv.lock`, and `src/`), pushes SHA and `latest` tags to Artifact Registry, then runs `gcloud run jobs update ingestion-job` (job must already exist) using Workload Identity Federation. Required GitHub repo variables: `PROJECT_ID`, `REGION`, `SERVICE_ACCOUNT`, `ART_REPO`, `WORKLOAD_IDENTITY_PROVIDER`.
- The Dockerfile uses BuildKit cache mounts (`--mount=type=cache` / `from=uv`); use `DOCKER_BUILDKIT=1` if local builds complain. `data_ingestion/.dockerignore` is the relevant ignore file because the build context is `data_ingestion/`.
- Keep an Artifact Registry cleanup policy configured so old `:SHA` images don't accumulate past the free storage tier.
