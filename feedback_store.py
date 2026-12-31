"""Minimal persistent storage for consented, anonymous feedback metadata."""

import os


def save_feedback(choice_code, language):
    """Persist only a feedback category and UI language to configured Postgres."""
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured")

    import psycopg

    with psycopg.connect(database_url, connect_timeout=5, sslmode="require") as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS scamshield_feedback (
                    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                    choice_code TEXT NOT NULL CHECK (choice_code IN ('incorrect_warning', 'missed_risk', 'other')),
                    language TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor.execute(
                "INSERT INTO scamshield_feedback (choice_code, language) VALUES (%s, %s)",
                (choice_code, language),
            )
