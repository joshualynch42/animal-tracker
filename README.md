## Animal Tracker

Animal Tracker publishes static marine and wildlife tracking data to a touch-friendly
Angular display. The Python backend collects provider data and writes JSON consumed by
the frontend.

## Backend setup

The backend requires Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv sync
uv run animal-tracker --help
```

Run the backend tests and linter:

```bash
cd backend
uv run ruff check .
uv run pytest
```