from dataclasses import dataclass

from app.agents.generator import generate_code, revise_code
from app.agents.reviewer import review_code_with_result


MAX_REVISIONS = 2


@dataclass
class SolveResult:
    initial_code: str
    final_code: str
    iterations: int
    review: str


def solve_task(task: str) -> SolveResult:
    initial_code = generate_code(task)
    current_code = initial_code
    result = review_code_with_result(task, current_code)
    iterations = 0

    while result.has_significant_issues and iterations < MAX_REVISIONS:
        current_code = revise_code(task, current_code, result.review)
        iterations += 1
        result = review_code_with_result(task, current_code)

    return SolveResult(
        initial_code=initial_code,
        final_code=current_code,
        iterations=iterations,
        review=result.review,
    )
