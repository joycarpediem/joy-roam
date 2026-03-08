import pytest

from src.database import init_db


@pytest.fixture
def db():
    """In-memory SQLite database for testing."""
    conn = init_db(":memory:")
    yield conn
    conn.close()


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
