import json

from app.llm_client import complete_chat


def generate_code(task: str) -> str:
    return complete_chat(
        [
            {
                "role": "system",
                "content": (
                    "Сгенерируй исходный код по задаче пользователя. "
                    "Верни только код, без разметки Markdown и пояснений вне кода."
                ),
            },
            {"role": "user", "content": task},
        ]
    )


def revise_code(task: str, code: str, review: str) -> str:
    return complete_chat(
        [
            {
                "role": "system",
                "content": (
                    "Исправь текущий исходный код с учётом исходной задачи "
                    "и замечаний ревьюера. Сохрани требования исходной задачи. "
                    "Верни полный исправленный код без разметки Markdown и пояснений."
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
