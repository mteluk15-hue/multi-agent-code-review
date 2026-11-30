from typing import Annotated

from fastapi import FastAPI, HTTPException
from openai import APIError, APITimeoutError
from pydantic import BaseModel, StringConstraints

from app.agents.generator import generate_code
from app.llm_client import LLMConfigurationError, LLMResponseError


PROJECT_NAME = "Мультиагентная система для помощи в генерации и ревью кода"

app = FastAPI(title=PROJECT_NAME)


class GenerateRequest(BaseModel):
    task: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class GenerateResponse(BaseModel):
    code: str


@app.get("/")
def root() -> dict[str, str]:
    return {"name": PROJECT_NAME, "status": "ok"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/generate")
def generate(request: GenerateRequest) -> GenerateResponse:
    try:
        code = generate_code(request.task)
    except LLMConfigurationError:
        raise HTTPException(503, "Сервис генерации не настроен.") from None
    except APITimeoutError:
        raise HTTPException(504, "Сервис генерации не ответил вовремя.") from None
    except (APIError, LLMResponseError):
        raise HTTPException(502, "Не удалось получить код от сервиса генерации.") from None

    return GenerateResponse(code=code)
