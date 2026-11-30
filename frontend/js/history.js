import { getRatings, getRatingStats } from "./api.js";

const pageSize = 8;
const dateFormat = new Intl.DateTimeFormat("ru-RU", { dateStyle: "medium", timeStyle: "short" });
const numberFormat = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 2 });
let statsRequestNumber = 0;

function textElement(tag, text, className) {
    const element = document.createElement(tag);
    element.textContent = text;
    if (className) element.className = className;
    return element;
}

export function initHistory(openResult) {
    const list = document.querySelector("#history-list");
    const status = document.querySelector("#history-status");
    const controls = document.querySelector("#history-pages");
    const previous = document.querySelector("#previous-page");
    const next = document.querySelector("#next-page");
    let page = 0;
    let requestNumber = 0;

    function historyItem(entry) {
        const item = document.createElement("li");
        const row = document.createElement("div");
        row.className = "history-row";
        row.append(textElement("p", entry.task, "history-task"),
            textElement("span", `${entry.score} / 5`, "history-score"));
        const date = textElement("time", dateFormat.format(new Date(entry.updated_at)));
        date.dateTime = entry.updated_at;
        const dateLine = document.createElement("p");
        dateLine.className = "history-date";
        dateLine.append(date);
        const button = textElement("button", "Открыть результат", "secondary");
        button.type = "button";
        button.addEventListener("click", async () => {
            button.disabled = true;
            button.textContent = "Открываем…";
            status.textContent = "";
            status.removeAttribute("data-error");
            try {
                await openResult(entry.result_id);
            } catch (error) {
                if (item.isConnected) {
                    status.textContent = error.message;
                    status.setAttribute("data-error", "");
                }
            } finally {
                button.textContent = "Открыть результат";
                button.disabled = false;
            }
        });
        item.append(row, dateLine, button);
        return item;
    }

    async function load(targetPage = 0) {
        const currentRequest = ++requestNumber;
        const wasPageChange = !controls.hidden;
        previous.disabled = true;
        next.disabled = true;
        status.removeAttribute("data-error");
        status.textContent = "Загружаем историю…";
        try {
            const items = await getRatings(pageSize + 1, targetPage * pageSize);
            if (currentRequest !== requestNumber) return;
            page = targetPage;
            list.replaceChildren(...items.slice(0, pageSize).map(historyItem));
            status.textContent = items.length ? "" : "Оценок пока нет. Они появятся здесь после сохранения.";
            previous.disabled = page === 0;
            next.disabled = items.length <= pageSize;
            controls.hidden = page === 0 && next.disabled;
            document.querySelector("#page-number").textContent = `Страница ${page + 1}`;
        } catch (error) {
            if (currentRequest !== requestNumber) return;
            status.textContent = error.message;
            status.setAttribute("data-error", "");
            previous.disabled = page === 0;
            next.disabled = !wasPageChange || list.children.length < pageSize;
        }
    }

    previous.addEventListener("click", () => load(page - 1));
    next.addEventListener("click", () => load(page + 1));
    return load;
}

export async function loadStats() {
    const currentRequest = ++statsRequestNumber;
    const status = document.querySelector("#stats-status");
    const content = document.querySelector("#stats-content");
    status.removeAttribute("data-error");
    status.textContent = "Загружаем статистику…";
    content.hidden = true;
    try {
        const { count, average, distribution } = await getRatingStats();
        if (currentRequest !== statsRequestNumber) return;
        document.querySelector("#stats-count").textContent = numberFormat.format(count);
        document.querySelector("#stats-average").textContent =
            average === null ? "—" : `${numberFormat.format(average)} / 5`;
        const bars = Object.entries(distribution).map(([score, total]) => {
            const row = document.createElement("li");
            const bar = document.createElement("progress");
            bar.max = count || 1;
            bar.value = total;
            bar.setAttribute("aria-label", `Доля оценок с баллом ${score}`);
            row.append(textElement("span", score), bar, textElement("span", numberFormat.format(total)));
            return row;
        });
        document.querySelector("#stats-distribution").replaceChildren(...bars);
        status.textContent = count ? "" : "Пока ни один результат не оценён.";
        content.hidden = false;
    } catch (error) {
        if (currentRequest !== statsRequestNumber) return;
        status.textContent = error.message;
        status.setAttribute("data-error", "");
    }
}
