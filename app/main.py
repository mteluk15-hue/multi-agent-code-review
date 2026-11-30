import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from openai import APIError, APITimeoutError
from pydantic import BaseModel, Field, StringConstraints, field_validator

from app import database
from app.agents.generator import generate_code
from app.agents.reviewer import review_code
from app.llm_client import LLMConfigurationError, LLMResponseError
from app.workflow import SolveResult, solve_task


PROJECT_NAME = "Мультиагентная система для помощи в генерации и ревью кода"
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    database.initialize_database()
    yield


app = FastAPI(title=PROJECT_NAME, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="frontend")


@app.exception_handler(sqlite3.Error)
async def handle_database_error(_request: Request, error: sqlite3.Error) -> JSONResponse:
    logger.error("Ошибка SQLite", exc_info=error)
    return JSONResponse(status_code=503, content={"detail": "Хранилище временно недоступно."})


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


@dataclass
class SolveResponse(SolveResult):
    result_id: UUID


@dataclass
class StoredResultResponse(SolveResponse):
    task: str
    score: int | None


class RatingRequest(BaseModel):
    score: Annotated[int, Field(strict=True, ge=1, le=5)]


class RatingResponse(BaseModel):
    result_id: UUID
    score: int
    created_at: datetime
    updated_at: datetime


class RatingHistoryItem(RatingResponse):
    task: str


class RatingStats(BaseModel):
    count: int
    average: float | None
    distribution: dict[int, int]


@app.get("/", response_class=FileResponse, include_in_schema=False)
def frontend() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html", media_type="text/html")


@app.get("/api/info")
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
def solve(request: GenerateRequest) -> SolveResponse:
    try:
        result = solve_task(request.task)
    except LLMConfigurationError:
        raise HTTPException(503, "Сервис решения задач не настроен.") from None
    except APITimeoutError:
        raise HTTPException(504, "Сервис решения задач не ответил вовремя.") from None
    except (APIError, LLMResponseError):
        raise HTTPException(502, "Не удалось получить результат от сервиса решения задач.") from None

    result_id = database.save_result(request.task, result)
    return SolveResponse(
        result_id=result_id,
        initial_code=result.initial_code,
        final_code=result.final_code,
        iterations=result.iterations,
        review=result.review,
    )


@app.get("/results/{result_id}", response_model=StoredResultResponse)
def read_result(result_id: str) -> dict[str, str | int | None]:
    result = database.get_result(result_id)
    if result is None:
        raise HTTPException(404, "Результат не найден.")
    return result


@app.put("/results/{result_id}/rating", response_model=RatingResponse)
def rate_result(result_id: str, request: RatingRequest) -> dict[str, str | int]:
    rating = database.save_rating(result_id, request.score)
    if rating is None:
        raise HTTPException(404, "Результат не найден.")
    return rating


@app.get("/ratings", response_model=list[RatingHistoryItem])
def rating_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
) -> list[dict[str, str | int]]:
    return database.list_ratings(limit, offset)


@app.get("/ratings/stats")
def rating_stats() -> RatingStats:
    distribution = database.count_ratings_by_score()
    count = sum(distribution.values())
    total = sum(score * frequency for score, frequency in distribution.items())
    return RatingStats(count=count, average=total / count if count else None, distribution=distribution)
