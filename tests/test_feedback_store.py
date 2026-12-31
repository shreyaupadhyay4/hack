from types import SimpleNamespace

import pytest

import feedback_store


def test_feedback_store_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        feedback_store.save_feedback("other", "English")


def test_feedback_store_uses_parameterized_category_and_language_only(monkeypatch):
    statements = []
    connection_options = []

    class Cursor:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, statement, parameters=None):
            statements.append((statement, parameters))

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def cursor(self):
            return Cursor()

    monkeypatch.setenv("DATABASE_URL", "postgresql://example.invalid/test")
    def connect(*args, **kwargs):
        connection_options.append((args, kwargs))
        return Connection()

    monkeypatch.setitem(__import__("sys").modules, "psycopg", SimpleNamespace(connect=connect))

    feedback_store.save_feedback("missed_risk", "বাংলা")

    assert "CHECK (choice_code IN" in statements[0][0]
    assert "%s, %s" in statements[1][0]
    assert statements[1][1] == ("missed_risk", "বাংলা")
    assert len(statements) == 2
    assert connection_options == [(("postgresql://example.invalid/test",), {"connect_timeout": 5, "sslmode": "require"})]
