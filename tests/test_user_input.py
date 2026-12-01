import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import MAX_REVIEW_CODE_LENGTH, MAX_TASK_LENGTH, app


class UserInputTests(unittest.TestCase):
    def setUp(self) -> None:
        # Skip the application lifespan to leave the on-disk database untouched.
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.generate = self.enterContext(patch("app.agents.generator.complete_chat"))
        self.review = self.enterContext(patch("app.agents.reviewer.complete_chat"))
        self.save = self.enterContext(patch("app.main.database.save_result", return_value=uuid4()))

    def test_invalid_tasks_never_reach_model(self) -> None:
        for task in ("", " \t\n", "!?… —", "а" * (MAX_TASK_LENGTH + 1)):
            with self.subTest(length=len(task), prefix=task[:10]):
                response = self.client.post("/solve", json={"task": task})
                self.assertEqual(response.status_code, 422)
        self.generate.assert_not_called()
        self.review.assert_not_called()
        self.save.assert_not_called()

    def test_language_conflict_is_explained_before_generation(self) -> None:
        response = self.client.post("/solve", json={"task": "Напиши сортировку на JavaScript."})
        self.assertEqual(response.status_code, 422)
        self.assertIn("указан JavaScript, а выбран Python", response.json()["detail"])
        self.assertNotIn("X-Task-Status", response.headers)
        self.generate.assert_not_called()
        self.save.assert_not_called()

    def test_unknown_language_is_rejected(self) -> None:
        response = self.client.post("/solve", json={"task": "Сортировка", "language": "Ruby"})
        self.assertEqual(response.status_code, 422)
        self.generate.assert_not_called()

    def test_clarification_is_returned_without_review_or_save(self) -> None:
        message = "Опишите, какую задачу должна решать программа."
        self.generate.return_value = json.dumps({"kind": "clarification", "text": message})
        for task in ("Привет", "Какая сегодня погода?", "Сделай что-нибудь"):
            for path in ("/solve", "/generate"):
                with self.subTest(task=task, path=path):
                    response = self.client.post(path, json={"task": task})
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json(), {"detail": message})
                    if path == "/solve":
                        self.assertEqual(response.headers.get("X-Task-Status"), "clarification")
        self.review.assert_not_called()
        self.save.assert_not_called()

    def test_malformed_model_reply_is_not_reviewed_or_saved(self) -> None:
        self.generate.return_value = "Что должна делать программа?"
        response = self.client.post("/solve", json={"task": "Сделай программу"})
        self.assertEqual(response.status_code, 502)
        self.review.assert_not_called()
        self.save.assert_not_called()

    def test_clarification_during_revision_stops_workflow(self) -> None:
        self.generate.side_effect = [
            '{"kind":"code","text":"sorted(items)"}',
            '{"kind":"clarification","text":"Укажите порядок сортировки."}',
        ]
        self.review.return_value = '{"has_significant_issues":true,"review":"Не указан порядок."}'
        response = self.client.post("/solve", json={"task": "Сортировка"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json(), {"detail": "Укажите порядок сортировки."})
        self.review.assert_called_once()
        self.save.assert_not_called()

    def test_short_task_with_explicit_language_is_accepted(self) -> None:
        code = "const sort = a => [...a].sort((x, y) => x - y);"
        self.generate.return_value = json.dumps({"kind": "code", "text": code})
        self.review.return_value = '{"has_significant_issues":false,"review":"OK"}'
        response = self.client.post(
            "/solve", json={"task": "Сортировка на JavaScript", "language": "JavaScript"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["final_code"], code)
        for agent in (self.generate, self.review):
            self.assertIn(
                "Выбранный язык программирования: JavaScript.",
                agent.call_args.args[0][0]["content"],
            )
        self.save.assert_called_once()

    def test_generate_keeps_original_response_and_defaults_to_python(self) -> None:
        self.generate.return_value = '{"kind":"code","text":"sorted(items)"}'
        response = self.client.post("/generate", json={"task": "Сортировка"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"code": "sorted(items)"})
        self.assertIn("Python.", self.generate.call_args.args[0][0]["content"])

    def test_review_has_separate_code_limit(self) -> None:
        for code in ("  ", "x" * (MAX_REVIEW_CODE_LENGTH + 1)):
            response = self.client.post("/review", json={"task": "Сортировка", "code": code})
            self.assertEqual(response.status_code, 422)
        self.review.assert_not_called()
        self.review.return_value = '{"has_significant_issues":false,"review":"OK"}'
        response = self.client.post("/review", json={"task": "Сортировка", "code": "x"})
        self.assertEqual(response.json(), {"review": "OK"})
        self.assertIn("Python.", self.review.call_args.args[0][0]["content"])
