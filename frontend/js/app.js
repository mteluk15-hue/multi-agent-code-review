import { getResult, saveRating, solveTask } from "./api.js";
import { initHistory, loadStats } from "./history.js";

const byId = (id) => document.getElementById(id);
const taskForm = byId("task-form");
const taskInput = byId("task");
const ratingForm = byId("rating-form");
const resultPanel = byId("result");
const runButton = byId("run");
const spinner = runButton.querySelector(".spinner");
const sections = [...document.querySelectorAll("main > section")];
const links = [...document.querySelectorAll("nav a")];
let currentResult = null;
let openingResult = false;
let activeSection = "";

function message(id, text = "", error = false) {
    const element = byId(id);
    element.textContent = text;
    element.toggleAttribute("data-error", error);
}

function displayResult(result) {
    currentResult = result;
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

const loadHistory = initHistory(async (id) => {
    if (runButton.disabled || openingResult) {
        throw new Error("Дождитесь завершения текущего запроса.");
    }
    openingResult = true;
    try {
        const result = await getResult(id);
        if (activeSection === "history" && !runButton.disabled) {
            taskInput.value = result.task;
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

taskInput.addEventListener("input", () => taskInput.setCustomValidity(""));
taskForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (runButton.disabled) return;
    const task = taskInput.value.trim();
    if (!task) {
        taskInput.setCustomValidity("Опишите задачу.");
        taskInput.reportValidity();
        return;
    }

    runButton.disabled = true;
    spinner.hidden = false;
    byId("run-label").textContent = "Агенты работают…";
    message("solve-status", "Генерация и ревью могут занять несколько минут.");
    try {
        displayResult(await solveTask(task));
        message("solve-status");
    } catch (error) {
        message("solve-status", error.message, true);
    } finally {
        runButton.disabled = false;
        spinner.hidden = true;
        byId("run-label").textContent = "Сгенерировать код";
    }
});

ratingForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = ratingForm.querySelector("button");
    if (!currentResult || button.disabled) return;
    const result = currentResult;
    const score = Number(ratingForm.elements.score.value);
    const fieldset = ratingForm.querySelector("fieldset");
    button.disabled = true;
    fieldset.disabled = true;
    message("rating-status", "Сохраняем оценку…");
    try {
        const rating = await saveRating(result.result_id, score);
        if (currentResult === result) {
            message("rating-status", `Оценка ${rating.score} из 5 сохранена.`);
        }
        if (activeSection === "history") loadHistory();
        if (activeSection === "statistics") loadStats();
    } catch (error) {
        if (currentResult === result) message("rating-status", error.message, true);
    } finally {
        button.disabled = false;
        fieldset.disabled = false;
    }
});

for (const button of document.querySelectorAll("[data-copy]")) {
    button.addEventListener("click", async () => {
        try {
            await navigator.clipboard.writeText(byId(button.dataset.copy).textContent);
            message("copy-status", "Код скопирован.");
        } catch {
            message("copy-status", "Копирование недоступно. Выделите код и скопируйте его вручную.", true);
        }
    });
}
