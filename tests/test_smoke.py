"""Smoke test to verify project scaffolding works."""


def test_project_imports():
    """Verify src package is importable."""
    import src.config  # noqa: F401
