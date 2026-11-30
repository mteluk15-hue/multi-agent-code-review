from typing import Annotated

from fastapi import FastAPI, HTTPException
from openai import APIError, APITimeoutError
from pydantic import BaseModel, StringConstraints, field_validator

from app.agents.generator import generate_code
from app.agents.reviewer import review_code
from app.llm_client import LLMConfigurationError, LLMResponseError
from app.workflow import SolveResult, solve_task


PROJECT_NAME = "Мультиагентная система для помощи в генерации и ревью кода"

app = FastAPI(title=PROJECT_NAME)


class GenerateRequest(BaseModel):
    task: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class GenerateResponse(BaseModel):
    code: str


class ReviewRequest(BaseModel):
    task: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    code: str

    @field_validator("code")
    @classmethod
    def validate_code(cls, code: str) -> str:
        if not code.strip():
            raise ValueError("Код для ревью не может быть пустым.")
        return code


class ReviewResponse(BaseModel):
    review: str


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


@app.post("/review")
def review(request: ReviewRequest) -> ReviewResponse:
    try:
        comments = review_code(request.task, request.code)
    except LLMConfigurationError:
        raise HTTPException(503, "Сервис ревью не настроен.") from None
    except APITimeoutError:
        raise HTTPException(504, "Сервис ревью не ответил вовремя.") from None
    except (APIError, LLMResponseError):
        raise HTTPException(502, "Не удалось получить замечания от сервиса ревью.") from None

    return ReviewResponse(review=comments)


@app.post("/solve")
def solve(request: GenerateRequest) -> SolveResult:
    try:
        return solve_task(request.task)
    except LLMConfigurationError:
        raise HTTPException(503, "Сервис решения задач не настроен.") from None
    except APITimeoutError:
        raise HTTPException(504, "Сервис решения задач не ответил вовремя.") from None
    except (APIError, LLMResponseError):
        raise HTTPException(502, "Не удалось получить результат от сервиса решения задач.") from None
