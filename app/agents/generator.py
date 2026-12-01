import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from app.llm_client import LLMResponseError, ProgrammingLanguage, complete_chat


class TaskClarificationRequired(ValueError):
    """The user needs to clarify the programming task."""


class GenerationResult(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    kind: Literal["code", "clarification"]
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def generate_code(task: str, language: ProgrammingLanguage = "Python") -> str:
    response = complete_chat(
        [
            {
                "role": "system",
                "content": (
                    f"Выбранный язык программирования: {language}. "
                    "Если задание понятно и относится к программированию, сгенерируй код "
                    "на выбранном языке. Если задача требует другой язык, не относится "
                    "к программированию или для решения не хватает существенных данных, "
                    "кратко попроси уточнить задание по-русски. "
                    "Короткое, но понятное задание решай. "
                    'Верни только JSON с полями kind и text. Для кода kind равен "code", '
                    'а text содержит только исходный код без Markdown. Для уточнения '
                    'kind равен "clarification", а text содержит сообщение пользователю.'
                ),
            },
            {"role": "user", "content": task},
        ]
    )
    return parse_generation(response)


def revise_code(
    task: str, code: str, review: str, language: ProgrammingLanguage = "Python"
) -> str:
    response = complete_chat(
        [
            {
                "role": "system",
                "content": (
                    f"Выбранный язык программирования: {language}. "
                    "Верни исправленный код на выбранном языке. "
                    "Исправь текущий исходный код с учётом исходной задачи "
                    "и замечаний ревьюера. Сохрани требования исходной задачи. "
                    'Верни только JSON с полями kind и text. Для кода kind равен "code", '
                    "а text содержит полный исправленный код без Markdown и пояснений. "
                    'Если без уточнения исправление невозможно, kind равен "clarification", '
                    "а text содержит краткий вопрос по-русски."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"task": task, "code": code, "review": review}, ensure_ascii=False
                ),
            },
        ]
    )
    return parse_generation(response)


def parse_generation(response: str) -> str:
    try:
        result = GenerationResult.model_validate_json(response)
    except ValidationError:
        raise LLMResponseError("Модель вернула генерацию в некорректном формате.") from None
    if result.kind == "clarification":
        raise TaskClarificationRequired(result.text)
    return result.text
