import { getResult, saveRating, solveTask, TaskClarificationError } from "./api.js";
import { initHistory, loadStats } from "./history.js";

const byId = (id) => document.getElementById(id);
const taskForm = byId("task-form");
const taskInput = byId("task");
const languageField = byId("languages");
const ratingForm = byId("rating-form");
const ratingField = ratingForm.querySelector("fieldset");
const ratingButton = ratingForm.querySelector("button");
const resultPanel = byId("result");
const runButton = byId("run");
const spinner = runButton.querySelector(".spinner");
const sections = [...document.querySelectorAll("main > section")];
const links = [...document.querySelectorAll("nav a")];
let currentResult = null;
let savingRating = false;
let openingResult = false;
let activeSection = "";

function message(id, text = "", kind = "info") {
    const element = byId(id);
    element.toggleAttribute("data-error", kind === "error");
    element.toggleAttribute("data-clarification", kind === "clarification");
    element.textContent = text;
}

function displayResult(result) {
    currentResult = result;
    byId("result-task").textContent = result.task;
    message("result-status");
    message("result-warning", result.revision_limit_reached
        ? "Достигнут предел исправлений. В итоговом коде могут оставаться существенные ошибки"
        : "");
    byId("result-id").textContent = result.result_id;
    byId("iterations").textContent = result.iterations;
    byId("initial-code").textContent = result.initial_code;
    byId("final-code").textContent = result.final_code;
    byId("review-text").textContent = result.review;
    ratingForm.reset();
    if (result.score != null) {
        ratingForm.elements.score.value = String(result.score);
    }
    message("rating-status");
    message("copy-status");
    byId("result-empty").hidden = true;
    resultPanel.hidden = false;
}

function updateRatingAvailability() {
    const disabled = runButton.disabled || savingRating;
    ratingField.disabled = disabled;
    ratingButton.disabled = disabled;
}

const loadHistory = initHistory(async (id) => {
    if (runButton.disabled || openingResult) {
        throw new Error("Дождитесь завершения текущего запроса.");
    }
    openingResult = true;
    try {
        const result = await getResult(id);
        if (activeSection === "history" && !runButton.disabled) {
            if (taskInput.value && taskInput.value !== result.task
                && !window.confirm("Заменить текущий текст задачи текстом из истории?")) {
                return;
            }
            taskInput.value = result.task;
            taskInput.removeAttribute("aria-invalid");
            message("solve-status");
            displayResult(result);
            location.hash = "workspace";
        }
    } finally {
        openingResult = false;
    }
});

function navigate() {
    const fragment = location.hash.slice(1);
    const target = sections.some((section) => section.id === fragment) ? fragment : "workspace";
    if (activeSection !== target) {
        for (const section of sections) section.hidden = section.id !== target;
        for (const link of links) {
            if (link.hash === `#${target}`) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
        }
        activeSection = target;
        window.scrollTo(0, 0);
    }
    if (target === "history") loadHistory();
    if (target === "statistics") loadStats();
}

window.addEventListener("hashchange", navigate);
for (const link of links) {
    link.addEventListener("click", () => {
        if (location.hash === link.hash) navigate();
    });
}
navigate();

function showTaskError(text) {
    taskInput.setAttribute("aria-invalid", "true");
    message("solve-status", text, "error");
    taskInput.focus();
}

taskInput.addEventListener("invalid", (event) => {
    event.preventDefault();
    showTaskError(taskInput.validity.tooLong
        ? "Сократите задачу до 8 000 символов."
        : "Опишите задачу словами и укажите ожидаемый результат.");
});
taskInput.addEventListener("input", () => {
    if (taskInput.hasAttribute("aria-invalid")) {
        taskInput.removeAttribute("aria-invalid");
        message("solve-status");
    }
});
taskForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (runButton.disabled) return;
    const task = taskInput.value.trim();
    if (!/[\p{L}\p{N}]/u.test(task)) {
        showTaskError("Опишите задачу словами и укажите ожидаемый результат.");
        return;
    }
    if (task.length > taskInput.maxLength) {
        showTaskError("Сократите задачу до 8 000 символов.");
        return;
    }

    const language = taskForm.elements.language.value;
    runButton.disabled = true;
    updateRatingAvailability();
    languageField.disabled = true;
    taskInput.readOnly = true;
    spinner.hidden = false;
    byId("run-label").textContent = "Агенты работают…";
    message("solve-status", "Генерация и ревью могут занять несколько минут.");
    if (currentResult) {
        message("result-status", "Идёт новая генерация. Здесь показан предыдущий результат.");
    }
    try {
        displayResult(await solveTask(task, language));
        message("solve-status");
    } catch (error) {
        if (currentResult) {
            message("result-status", "Новый результат не получен. Здесь показан предыдущий результат.");
        }
        if (error instanceof TaskClarificationError) {
            message("solve-status", `Уточните задание. ${error.message}`, "clarification");
        } else {
            message("solve-status", error.message, "error");
        }
    } finally {
        runButton.disabled = false;
        updateRatingAvailability();
        languageField.disabled = false;
        taskInput.readOnly = false;
        spinner.hidden = true;
        byId("run-label").textContent = "Сгенерировать код";
    }
});

ratingForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!currentResult || ratingButton.disabled) return;
    const result = currentResult;
    const score = Number(ratingForm.elements.score.value);
    savingRating = true;
    updateRatingAvailability();
    message("rating-status", "Сохраняем оценку…");
    try {
        const rating = await saveRating(result.result_id, score);
        if (currentResult === result) {
            message("rating-status", `Оценка ${rating.score} из 5 сохранена.`);
        }
        if (activeSection === "history") loadHistory();
        if (activeSection === "statistics") loadStats();
    } catch (error) {
        if (currentResult === result) message("rating-status", error.message, "error");
    } finally {
        savingRating = false;
        updateRatingAvailability();
    }
});

for (const button of document.querySelectorAll("[data-copy]")) {
    button.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(byId(button.dataset.copy).textContent);
            message("copy-status", "Код скопирован.");
        } catch {
            message("copy-status", "Копирование недоступно. Выделите код и скопируйте его вручную.", "error");
        }
    });
}
