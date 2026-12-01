import json
import unittest
from unittest.mock import Mock, patch

from app.workflow import MAX_REVISIONS, SolveResult, solve_task


TASK = "Верни последний элемент списка или None для пустого списка. Не изменяй список."
FIRST_ELEMENT_CODE = "def last(items):\n    return items[0]"
LAST_ELEMENT_CODE = "def last(items):\n    return items[-1]"
MUTATING_CODE = "def last(items):\n    return items.pop() if items else None"
CORRECT_CODE = "def last(items):\n    return items[-1] if items else None"
NO_ISSUES = "Существенных ошибок нет."


def review_response(has_significant_issues: bool, review: str) -> str:
    return json.dumps(
        {"has_significant_issues": has_significant_issues, "review": review},
        ensure_ascii=False,
    )


def generation_response(text: str, kind: str = "code") -> str:
    return json.dumps({"kind": kind, "text": text}, ensure_ascii=False)


class SolveTaskTests(unittest.TestCase):
    def setUp(self) -> None:
        self.llm = Mock()
        self.enterContext(patch("app.agents.generator.complete_chat", self.llm.generator))
        self.enterContext(patch("app.agents.reviewer.complete_chat", self.llm.reviewer))

    def assert_agent_requests(
        self, expected: list[tuple[str, str | dict[str, str]]], language: str = "Python"
    ) -> None:
        actual = []
        for index, request in enumerate(self.llm.mock_calls):
            agent, args, kwargs = request
            self.assertEqual(kwargs, {})
            (messages,) = args
            self.assertEqual([message["role"] for message in messages], ["system", "user"])
            self.assertIn(f"Выбранный язык программирования: {language}.", messages[0]["content"])
            content = messages[-1]["content"]
            actual.append((agent, content if index == 0 else json.loads(content)))
        self.assertEqual(actual, expected)

    def test_revises_code_after_review_and_checks_revised_version(self) -> None:
        feedback = "Проверь пустой список и используй индекс -1 для последнего элемента."
        self.llm.generator.side_effect = [
            generation_response(FIRST_ELEMENT_CODE), generation_response(CORRECT_CODE)
        ]
        self.llm.reviewer.side_effect = [
            review_response(True, feedback),
            review_response(False, NO_ISSUES),
        ]

        result = solve_task(TASK)

        self.assertEqual(result, SolveResult(FIRST_ELEMENT_CODE, CORRECT_CODE, 1, NO_ISSUES, False))
        self.assert_agent_requests([
            ("generator", TASK),
            ("reviewer", {"task": TASK, "code": FIRST_ELEMENT_CODE}),
            ("generator", {"task": TASK, "code": FIRST_ELEMENT_CODE, "review": feedback}),
            ("reviewer", {"task": TASK, "code": CORRECT_CODE}),
        ])

    def test_skips_revision_when_first_review_has_no_significant_issues(self) -> None:
        self.llm.generator.side_effect = [generation_response(CORRECT_CODE)]
        self.llm.reviewer.side_effect = [review_response(False, NO_ISSUES)]

        result = solve_task(TASK)

        self.assertEqual(result, SolveResult(CORRECT_CODE, CORRECT_CODE, 0, NO_ISSUES, False))
        self.assert_agent_requests([
            ("generator", TASK),
            ("reviewer", {"task": TASK, "code": CORRECT_CODE}),
        ])

    def test_stops_after_two_revisions_even_when_issues_remain(self) -> None:
        first_feedback = "Индекс 0 возвращает первый элемент. Используй -1."
        second_feedback = "Пустой список вызывает IndexError. Верни None для пустого списка."
        remaining_feedback = "Метод pop изменяет исходный список. Используй обращение по индексу."
        self.llm.generator.side_effect = [
            generation_response(FIRST_ELEMENT_CODE),
            generation_response(LAST_ELEMENT_CODE),
            generation_response(MUTATING_CODE),
        ]
        self.llm.reviewer.side_effect = [
            review_response(True, first_feedback),
            review_response(True, second_feedback),
            review_response(True, remaining_feedback),
        ]

        result = solve_task(TASK)

        self.assertEqual(MAX_REVISIONS, 2)
        self.assertEqual(
            result, SolveResult(FIRST_ELEMENT_CODE, MUTATING_CODE, 2, remaining_feedback, True)
        )
        self.assert_agent_requests([
            ("generator", TASK),
            ("reviewer", {"task": TASK, "code": FIRST_ELEMENT_CODE}),
            ("generator", {"task": TASK, "code": FIRST_ELEMENT_CODE, "review": first_feedback}),
            ("reviewer", {"task": TASK, "code": LAST_ELEMENT_CODE}),
            ("generator", {"task": TASK, "code": LAST_ELEMENT_CODE, "review": second_feedback}),
            ("reviewer", {"task": TASK, "code": MUTATING_CODE}),
        ])

    def test_second_revision_can_resolve_all_significant_issues(self) -> None:
        self.llm.generator.side_effect = [
            generation_response(FIRST_ELEMENT_CODE),
            generation_response(LAST_ELEMENT_CODE),
            generation_response(CORRECT_CODE),
        ]
        self.llm.reviewer.side_effect = [
            review_response(True, "Используй последний элемент."),
            review_response(True, "Учти пустой список."),
            review_response(False, NO_ISSUES),
        ]

        result = solve_task(TASK)

        self.assertEqual(result, SolveResult(FIRST_ELEMENT_CODE, CORRECT_CODE, 2, NO_ISSUES, False))
        self.assertEqual(self.llm.generator.call_count, 3)
        self.assertEqual(self.llm.reviewer.call_count, 3)

    def test_explicit_language_is_used_at_every_step(self) -> None:
        task = "Переверни строку."
        initial = "const reverse = s => s.split('').reverse().join('');"
        revised = "const reverse = s => [...s].reverse().join('');"
        feedback = "Учти символы вне базовой многоязычной плоскости."
        self.llm.generator.side_effect = [generation_response(initial), generation_response(revised)]
        self.llm.reviewer.side_effect = [
            review_response(True, feedback),
            review_response(False, NO_ISSUES),
        ]

        self.assertEqual(solve_task(task, "JavaScript").final_code, revised)
        self.assert_agent_requests([
            ("generator", task),
            ("reviewer", {"task": task, "code": initial}),
            ("generator", {"task": task, "code": initial, "review": feedback}),
            ("reviewer", {"task": task, "code": revised}),
        ], language="JavaScript")
