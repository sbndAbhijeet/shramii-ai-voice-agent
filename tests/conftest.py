import pytest

from scripts.demo_fixture import demo_sessions


@pytest.fixture
def sessions():
    with demo_sessions() as factory:
        yield factory
