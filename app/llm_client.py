import os
from typing import Literal

from dotenv import load_dotenv
from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam


ProgrammingLanguage = Literal["Python", "C++", "JavaScript", "Java", "C#"]


class LLMConfigurationError(RuntimeError):
    """Required LLM settings are missing."""


class LLMResponseError(RuntimeError):
    """The model returned no usable text."""


def complete_chat(messages: list[ChatCompletionMessageParam]) -> str:
    load_dotenv()

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_API_BASE_URL", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()

    if not all((api_key, base_url, model)):
        raise LLMConfigurationError("Не все настройки LLM заполнены.")

    with OpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=90.0,
        max_retries=0,
    ) as client:
        response = client.chat.completions.create(model=model, messages=messages)

    content = response.choices[0].message.content if response.choices else None
    if not content or not content.strip():
        raise LLMResponseError("Модель вернула пустой ответ.")

    return content
