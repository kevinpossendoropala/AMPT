"""Fixtures of the AMPT tests: the program, and runs shared between tests."""

import os
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import ampt_tools as at  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "known_issue: states the expected behaviour where AMPT does something else; "
        "expected to fail, run apart (tests/README.md)",
    )


@pytest.fixture(scope="session")
def build_dir():
    """Where `make ampt` ran: AMPT_BUILD, or the repository."""
    return pathlib.Path(os.environ.get("AMPT_BUILD", at.REPO)).resolve()


@pytest.fixture(scope="session")
def exe(build_dir):
    path = build_dir / "ampt"
    if not path.exists():
        pytest.fail(f"{path} does not exist: run `make ampt` first")
    return path


@pytest.fixture(scope="session")
def run(exe, tmp_path_factory):
    """run(name, changes, seed=..., env=..., deck_text=...): each distinct run happens once."""
    done = {}

    def get(name, changes=None, **kwargs):
        if name not in done:
            done[name] = at.run_ampt(exe, tmp_path_factory.mktemp(name), changes, **kwargs)
        return done[name]

    return get
