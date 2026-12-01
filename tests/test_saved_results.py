import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.workflow import SolveResult


class SavedResultTests(unittest.TestCase):
    def setUp(self) -> None:
        temp_dir = self.enterContext(TemporaryDirectory())
        self.db_path = Path(temp_dir) / "test.sqlite3"
        self.enterContext(patch.object(database, "DB_PATH", self.db_path))

    def test_task_code_review_and_warning_survive_reopening_rated_result(self) -> None:
        task = "Верни последний элемент списка."
        result = SolveResult("initial", "final", 2, "Осталась существенная ошибка.", True)
        with TestClient(app) as client, patch("app.main.solve_task", return_value=result):
            solved = client.post("/solve", json={"task": f"  {task}  "})
            self.assertEqual(solved.status_code, 200)
            saved = solved.json()
            self.assertEqual(saved["task"], task)
            self.assertIs(saved["revision_limit_reached"], True)
            result_id = saved["result_id"]
            rated = client.put(f"/results/{result_id}/rating", json={"score": 4})
            self.assertEqual(rated.status_code, 200)

        with TestClient(app) as client:
            history = client.get("/ratings").json()
            self.assertEqual(history[0]["result_id"], result_id)
            reopened = client.get(f"/results/{result_id}")
            self.assertEqual(reopened.status_code, 200)
            self.assertEqual(reopened.json(), {**saved, "score": 4})
            self.assertEqual(reopened.json()["final_code"], result.final_code)
            self.assertEqual(reopened.json()["review"], result.review)

    def test_existing_database_keeps_results_and_ratings_after_migration(self) -> None:
        result_id = str(uuid4())
        timestamp = "2026-01-01T00:00:00Z"
        with closing(sqlite3.connect(self.db_path)) as connection, connection:
            connection.executescript(
                """
                CREATE TABLE solve_results (
                    id TEXT PRIMARY KEY NOT NULL, task TEXT NOT NULL, initial_code TEXT NOT NULL,
                    final_code TEXT NOT NULL, iterations INTEGER NOT NULL, review TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE ratings (
                    result_id TEXT PRIMARY KEY NOT NULL REFERENCES solve_results(id),
                    score INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                """
            )
            connection.execute(
                "INSERT INTO solve_results VALUES (?, ?, ?, ?, ?, ?, ?)",
                (result_id, "Исходная задача", "old initial", "old final", 2, "Отзыв", timestamp),
            )
            connection.execute("INSERT INTO ratings VALUES (?, ?, ?, ?)", (result_id, 5, timestamp, timestamp))

        with TestClient(app) as client:
            old_result = client.get(f"/results/{result_id}").json()
            self.assertEqual(old_result["task"], "Исходная задача")
            self.assertEqual(old_result["final_code"], "old final")
            self.assertEqual(old_result["review"], "Отзыв")
            self.assertIsNone(old_result["revision_limit_reached"])
            self.assertEqual(old_result["score"], 5)
            self.assertEqual(client.get("/ratings").json()[0]["score"], 5)
