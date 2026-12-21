"""Identifica las suites con MySQL sin exigir pytest al ejecutar unittest."""

import pytest


def pytest_collection_modifyitems(items):
    for item in items:
        if item.path.name in {"test_financial_flow.py", "test_sessions.py"}:
            item.add_marker(pytest.mark.integracion)
