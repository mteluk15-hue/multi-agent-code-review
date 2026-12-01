export class TaskClarificationError extends Error {}

async function request(path, options) {
    let response;
    try {
        response = await fetch(path, options);
    } catch {
        throw new Error("Нет связи с сервером. Проверьте, запущен ли FastAPI.");
    }

    const data = await response.json().catch(() => null);
    if (!response.ok) {
        if (typeof data?.detail === "string") {
            if (response.status === 422 && response.headers.get("X-Task-Status") === "clarification") {
                throw new TaskClarificationError(data.detail);
            }
            throw new Error(data.detail);
        }
        if (response.status === 422) {
            const taskError = Array.isArray(data?.detail)
                ? data.detail.find((error) => error.loc?.at(-1) === "task")
                : null;
            if (taskError?.type === "string_too_long") {
                throw new Error("Сократите задачу до 8 000 символов.");
            }
            if (taskError?.type === "string_too_short" || taskError?.type === "value_error") {
                throw new Error("Опишите задачу словами и укажите ожидаемый результат.");
            }
            throw new Error("Проверьте введённые данные.");
        }
        throw new Error(`Сервер вернул ошибку (${response.status}).`);
    }
    if (data === null) {
        throw new Error("Сервер вернул пустой или некорректный ответ.");
    }
    return data;
}

function sendJson(method, path, body) {
    return request(path, {
        method,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
}

export const solveTask = (task, language) => sendJson("POST", "/solve", { task, language });
export const getResult = (id) => request(`/results/${encodeURIComponent(id)}`);
export const saveRating = (id, score) => sendJson("PUT", `/results/${encodeURIComponent(id)}/rating`, { score });
export const getRatings = (limit, offset) => request(`/ratings?${new URLSearchParams({ limit, offset })}`);
export const getRatingStats = () => request("/ratings/stats");
