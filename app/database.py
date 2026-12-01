import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from app.workflow import SolveResult


DB_PATH = Path(__file__).resolve().parent.parent / "kursovaya.sqlite3"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def initialize_database() -> None:
    with connect() as connection:
        connection.executescript(
            """
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS solve_results (
                id TEXT PRIMARY KEY NOT NULL,
                task TEXT NOT NULL,
                initial_code TEXT NOT NULL,
                final_code TEXT NOT NULL,
                iterations INTEGER NOT NULL,
                review TEXT NOT NULL,
                revision_limit_reached INTEGER CHECK (revision_limit_reached IN (0, 1)),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ratings (
                result_id TEXT PRIMARY KEY NOT NULL REFERENCES solve_results(id),
                score INTEGER NOT NULL CHECK (typeof(score) = 'integer' AND score BETWEEN 1 AND 5),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        columns = connection.execute("PRAGMA table_info(solve_results)")
        if not any(column["name"] == "revision_limit_reached" for column in columns):
            connection.execute(
                "ALTER TABLE solve_results ADD COLUMN revision_limit_reached INTEGER "
                "CHECK (revision_limit_reached IN (0, 1))"
            )


def save_result(task: str, result: SolveResult) -> UUID:
    result_id = uuid4()
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO solve_results
                (id, task, initial_code, final_code, iterations, review,
                 revision_limit_reached, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(result_id), task, result.initial_code, result.final_code,
                result.iterations, result.review, result.revision_limit_reached,
                datetime.now(UTC).isoformat(timespec="microseconds"),
            ),
        )
    return result_id


def get_result(result_id: str) -> dict[str, str | int | bool | None] | None:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT s.id AS result_id, s.task, s.initial_code, s.final_code,
                   s.iterations, s.review, s.revision_limit_reached, r.score
            FROM solve_results AS s
            LEFT JOIN ratings AS r ON r.result_id = s.id
            WHERE s.id = ?
            """,
            (result_id,),
        ).fetchone()
    if row is None:
        return None
    result = dict(row)
    if result["revision_limit_reached"] is not None:
        result["revision_limit_reached"] = bool(result["revision_limit_reached"])
    return result


def save_rating(result_id: str, score: int) -> dict[str, str | int] | None:
    now = datetime.now(UTC).isoformat(timespec="microseconds")
    with connect() as connection:
        row = connection.execute(
            """
            INSERT INTO ratings (result_id, score, created_at, updated_at)
            SELECT id, ?, ?, ? FROM solve_results WHERE id = ?
            ON CONFLICT (result_id) DO UPDATE SET
                score = excluded.score,
                updated_at = CASE WHEN ratings.score = excluded.score THEN ratings.updated_at
                                  ELSE excluded.updated_at END
            RETURNING result_id, score, created_at, updated_at
            """,
            (score, now, now, result_id),
        ).fetchone()
    return dict(row) if row is not None else None


def list_ratings(limit: int, offset: int) -> list[dict[str, str | int]]:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT r.result_id, s.task, r.score, r.created_at, r.updated_at
            FROM ratings AS r
            JOIN solve_results AS s ON s.id = r.result_id
            ORDER BY r.updated_at DESC, r.result_id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def count_ratings_by_score() -> dict[int, int]:
    with connect() as connection:
        counts = connection.execute(
            "SELECT score, COUNT(*) AS total FROM ratings GROUP BY score"
        ).fetchall()
    distribution = dict.fromkeys(range(1, 6), 0)
    distribution.update((row["score"], row["total"]) for row in counts)
    return distribution
