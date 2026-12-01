from dataclasses import dataclass

from app.agents.generator import generate_code, revise_code
from app.agents.reviewer import review_code_with_result
from app.llm_client import ProgrammingLanguage


MAX_REVISIONS = 2


@dataclass
class SolveResult:
    initial_code: str
    final_code: str
    iterations: int
    review: str
    revision_limit_reached: bool


def solve_task(task: str, language: ProgrammingLanguage = "Python") -> SolveResult:
    initial_code = generate_code(task, language)
    current_code = initial_code
    result = review_code_with_result(task, current_code, language)
    iterations = 0

    while result.has_significant_issues and iterations < MAX_REVISIONS:
        current_code = revise_code(task, current_code, result.review, language)
        iterations += 1
        result = review_code_with_result(task, current_code, language)

    return SolveResult(
        initial_code=initial_code,
        final_code=current_code,
        iterations=iterations,
        review=result.review,
        revision_limit_reached=iterations == MAX_REVISIONS and result.has_significant_issues,
    )
