"""Shared test setup.

The route tests read the demo stub PDFs from ``stubs/``, which is gitignored and
normally built by the README setup step or the Dockerfile. On a fresh clone the
directory is missing and 62 route tests fail with 404s. Generate the seed-42
stubs once per session when the directory holds no PDFs, so ``pytest`` works
from a clean checkout. Existing stubs are left alone.
"""

from pathlib import Path

from src.stub_generator import generate_all_stubs

STUBS_DIR = Path(__file__).resolve().parent.parent / "stubs"


def pytest_sessionstart(session):
    if not any(STUBS_DIR.glob("*.pdf")):
        generate_all_stubs(STUBS_DIR)
