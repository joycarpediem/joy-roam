import pytest


@pytest.fixture
def db():
    """In-memory SQLite database for testing.

    Stub — will call init_db(":memory:") once database module exists.
    """
    pass


@pytest.fixture
def sample_content():
    """Real-ish Roam content for parser tests."""
    return (
        "- Read about [[Iran]] war\n"
        "    - Sanctions and oil\n"
        "- Worked on [[Python]] project\n"
        "    - Refactored parser\n"
        "    - Fixed [[SQLite]] bug\n"
    )
