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
