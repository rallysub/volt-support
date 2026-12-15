"use strict";

const ui = Object.fromEntries([
    "sidebar", "toggle-history", "account-name", "account-button", "account-icon", "account-label",
    "history-empty", "history-placeholder", "session-list", "new-chat", "clear-chat", "chat-scroll",
    "transcript", "suggestions", "chat-feedback", "composer", "message-input", "send-button",
    "auth-dialog", "auth-title", "auth-intro", "auth-form", "auth-switch", "auth-switch-prompt",
    "auth-submit", "close-auth", "username", "password", "password-hint", "auth-feedback",
    "clear-dialog", "bot-avatar-template", "typing-template",
].map((id) => [id, document.getElementById(id)]));
const topicButtons = [...ui.suggestions.querySelectorAll("[data-question]")];
const AUTH_KEY = "volt.auth";
const dateFormat = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", year: "numeric" });
const timeFormat = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" });
const welcome = "Здравствуйте! Я помощник магазина «Вольт». Подскажу, где посмотреть статус заказа, как оформить возврат и что делать с гарантийным случаем.";

let auth = readStoredAuth();
let sessions = [];
let activeSession = null;
let messages = [];
let busy = false;
let authWorking = false;
let authMode = "login";
let afterAuth = null;

function readStorage(key) {
    try {
        return localStorage.getItem(key);
    } catch {
        return null;
    }
}

function writeStorage(key, value) {
    try {
        if (value === null) {
            localStorage.removeItem(key);
        } else {
            localStorage.setItem(key, value);
        }
    } catch {
        // The chat remains usable if the browser blocks local storage.
    }
}

function readStoredAuth() {
    try {
        const value = JSON.parse(readStorage(AUTH_KEY));
        if (typeof value?.access_token === "string" && Number.isInteger(value.user?.id)
            && typeof value.user.username === "string") {
            return value;
        }
    } catch {
        return null;
    }
    return null;
}

class ApiError extends Error {
    constructor(status, message) {
        super(message);
        this.status = status;
    }
}

async function request(path, { method = "GET", body, authenticated = true } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) {
        headers["Content-Type"] = "application/json";
    }
    if (authenticated && auth) {
        headers.Authorization = `Bearer ${auth.access_token}`;
    }
    let response;
    try {
        response = await fetch(path, { method, headers, body: JSON.stringify(body), cache: "no-store" });
    } catch {
        throw new ApiError(0, "Нет связи с сервером. Проверьте подключение и попробуйте ещё раз.");
    }
    if (response.status === 204) {
        return null;
    }
    const data = await response.json().catch(() => null);
    if (!response.ok) {
        const message = typeof data?.detail === "string" ? data.detail : data?.detail?.[0]?.msg;
        throw new ApiError(response.status, message || "Не удалось выполнить запрос. Попробуйте ещё раз.");
    }
    return data;
}

function showFeedback(element, text = "") {
    element.textContent = text;
    element.hidden = !text;
}

function setSidebarOpen(open) {
    ui.sidebar.classList.toggle("is-open", open);
    ui["toggle-history"].setAttribute("aria-expanded", String(open));
    ui["toggle-history"].setAttribute("aria-label", open ? "Закрыть список диалогов" : "Открыть список диалогов");
}

function renderAccount() {
    ui["account-name"].hidden = !auth;
    ui["account-name"].textContent = auth?.user.username || "";
    ui["account-label"].textContent = auth ? "Выйти" : "Войти";
    ui["account-icon"].classList.toggle("icon-user", !auth);
    ui["account-icon"].classList.toggle("icon-logout", Boolean(auth));
}

function renderSessions() {
    ui["history-empty"].hidden = sessions.length > 0;
    ui["history-placeholder"].textContent = auth
        ? "Ваши новые диалоги появятся здесь."
        : "Войдите, чтобы сохранять здесь переписку.";
    const items = sessions.map((session) => {
        const item = document.createElement("li");
        const button = document.createElement("button");
        const icon = document.createElement("span");
        const title = document.createElement("span");
        button.type = "button";
        button.className = "button session-button";
        button.disabled = busy;
        if (session.id === activeSession) {
            button.setAttribute("aria-current", "true");
        }
        icon.className = "icon icon-messages";
        icon.setAttribute("aria-hidden", "true");
        title.textContent = session.title || "Новый чат";
        button.append(icon, title);
        button.addEventListener("click", () => runAction(async () => {
            if (session.id !== activeSession) {
                await loadConversation(session.id);
            }
            setSidebarOpen(false);
        }));
        item.append(button);
        return item;
    });
    ui["session-list"].replaceChildren(...items);
}

function scrollToLatest() {
    ui["chat-scroll"].scrollTop = ui["chat-scroll"].scrollHeight;
}

function dateDivider(date) {
    const element = document.createElement("p");
    element.className = "date-divider";
    element.textContent = date.toDateString() === new Date().toDateString() ? "Сегодня" : dateFormat.format(date);
    return element;
}

function messageElement(message, greeting = false) {
    const row = document.createElement("div");
    const content = document.createElement("div");
    const bubble = document.createElement("p");
    const isBot = message.sender === "bot";
    row.className = isBot ? "message message-bot" : "message message-user";
    content.className = "message-content";
    bubble.className = "message-bubble";
    bubble.textContent = message.text;
    if (isBot) {
        row.append(ui["bot-avatar-template"].content.cloneNode(true));
    }
    if (greeting) {
        content.classList.add("welcome");
    }
    const author = document.createElement("span");
    author.className = "visually-hidden";
    author.textContent = isBot ? "Бот: " : "Вы: ";
    bubble.prepend(author);
    content.append(bubble);
    if (message.created_at) {
        const time = document.createElement("time");
        time.className = "message-time";
        time.dateTime = message.created_at;
        time.textContent = timeFormat.format(new Date(message.created_at));
        content.append(time);
    }
    row.append(content);
    return row;
}

function renderConversation(pending = null) {
    const timeline = document.createDocumentFragment();
    let previousDate = "";
    const visibleMessages = pending ? [...messages, pending] : messages;
    if (!visibleMessages.length) {
        timeline.append(dateDivider(new Date()), messageElement({ sender: "bot", text: welcome }, true));
    }
    for (const message of visibleMessages) {
        const date = new Date(message.created_at);
        if (date.toDateString() !== previousDate) {
            timeline.append(dateDivider(date));
            previousDate = date.toDateString();
        }
        timeline.append(messageElement(message));
    }
    if (pending) {
        timeline.append(ui["typing-template"].content.cloneNode(true));
    }
    ui.transcript.replaceChildren(timeline);
    ui.suggestions.hidden = visibleMessages.length > 0;
    updateControls();
    scrollToLatest();
}

function resizeComposer() {
    const field = ui["message-input"];
    field.style.height = "auto";
    field.style.height = `${Math.min(field.scrollHeight, 112)}px`;
}

function updateControls() {
    ui["send-button"].disabled = busy || !ui["message-input"].value.trim();
    ui["clear-chat"].disabled = busy || !activeSession || messages.length === 0;
    ui["message-input"].disabled = busy;
    ui["new-chat"].disabled = busy;
    ui["account-button"].disabled = busy;
    for (const button of topicButtons) {
        button.disabled = busy;
    }
    for (const button of ui["session-list"].querySelectorAll("button")) {
        button.disabled = busy;
    }
}

function rememberSession(id) {
    activeSession = id;
    if (auth) {
        writeStorage(`volt.session.${auth.user.id}`, id);
    }
}

async function loadConversation(id) {
    const history = id ? await request(`/chat/history/${id}`) : [];
    rememberSession(id);
    messages = history;
    renderSessions();
    renderConversation();
}

async function loadAccount() {
    sessions = await request("/chat/sessions");
    const preferred = readStorage(`volt.session.${auth.user.id}`);
    const selected = sessions.find((session) => session.id === preferred) || sessions[0];
    await loadConversation(selected?.id || null);
}

async function createConversation() {
    const session = await request("/chat/session", { method: "POST" });
    sessions.unshift(session);
    rememberSession(session.id);
    messages = [];
    renderSessions();
    return session.id;
}

function signOut() {
    auth = null;
    writeStorage(AUTH_KEY, null);
    activeSession = null;
    messages = [];
    sessions = [];
    renderAccount();
    renderSessions();
    renderConversation();
}

async function runAction(action) {
    if (busy) {
        return;
    }
    busy = true;
    showFeedback(ui["chat-feedback"]);
    updateControls();
    try {
        await action();
    } catch (error) {
        if (error.status === 401) {
            signOut();
        }
        showFeedback(ui["chat-feedback"], error instanceof ApiError ? error.message : "Не удалось завершить действие.");
    } finally {
        busy = false;
        updateControls();
    }
}

function setAuthMode(mode) {
    authMode = mode;
    const registering = mode === "register";
    ui["auth-title"].textContent = registering ? "Создать аккаунт" : "Войти в аккаунт";
    ui["auth-intro"].textContent = registering
        ? "Аккаунт нужен, чтобы сохранять переписку в магазине «Вольт»."
        : "Войдите, чтобы писать боту и сохранять диалоги.";
    ui["auth-switch-prompt"].textContent = registering ? "Уже есть аккаунт?" : "Впервые здесь?";
    ui["auth-switch"].textContent = registering ? "Войти" : "Создать аккаунт";
    ui["auth-submit"].textContent = registering ? "Зарегистрироваться" : "Войти";
    ui.password.autocomplete = registering ? "new-password" : "current-password";
    ui["password-hint"].hidden = !registering;
    showFeedback(ui["auth-feedback"]);
}

function openAuth(action = null) {
    afterAuth = action;
    ui["auth-form"].reset();
    setAuthMode("login");
    ui["auth-dialog"].showModal();
}

function setAuthWorking(value) {
    authWorking = value;
    for (const control of [ui.username, ui.password, ui["auth-submit"], ui["auth-switch"], ui["close-auth"]]) {
        control.disabled = value;
    }
}

function requireAccount(action) {
    if (busy) {
        return;
    }
    if (auth) {
        return runAction(action);
    }
    openAuth(action);
}

async function sendMessage(text) {
    const field = ui["message-input"];
    const pending = { sender: "user", text, created_at: new Date().toISOString() };
    field.value = "";
    resizeComposer();
    renderConversation(pending);
    try {
        const sessionId = activeSession || await createConversation();
        const [result] = await Promise.all([
            request("/chat/message", { method: "POST", body: { session_id: sessionId, text } }),
            new Promise((resolve) => setTimeout(resolve, 950)),
        ]);
        messages.push(result.user_message, result.bot_message);
        const session = sessions.find((item) => item.id === sessionId);
        if (session && !session.title) {
            session.title = [...result.user_message.text].slice(0, 60).join("");
            renderSessions();
        }
    } catch (error) {
        field.value = text;
        resizeComposer();
        throw error;
    } finally {
        renderConversation();
    }
}

ui.composer.addEventListener("submit", async (event) => {
    event.preventDefault();
    const text = ui["message-input"].value.trim();
    if (text && !busy && auth) {
        await runAction(() => sendMessage(text));
        ui["message-input"].focus();
    } else if (text && !busy) {
        openAuth(() => sendMessage(text));
    }
});

ui["message-input"].addEventListener("input", () => {
    resizeComposer();
    updateControls();
});
ui["message-input"].addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        if (!ui["send-button"].disabled && !event.repeat) {
            ui.composer.requestSubmit();
        }
    }
});

for (const button of topicButtons) {
    button.addEventListener("click", () => {
        ui["message-input"].value = button.dataset.question;
        resizeComposer();
        requireAccount(() => sendMessage(button.dataset.question));
    });
}

ui["account-button"].addEventListener("click", () => {
    if (auth) {
        ui["message-input"].value = "";
        resizeComposer();
        showFeedback(ui["chat-feedback"]);
        signOut();
    } else {
        openAuth();
    }
});

ui["new-chat"].addEventListener("click", () => requireAccount(async () => {
    await createConversation();
    ui["message-input"].value = "";
    resizeComposer();
    setSidebarOpen(false);
    renderConversation();
}));

ui["toggle-history"].addEventListener("click", () => {
    setSidebarOpen(!ui.sidebar.classList.contains("is-open"));
});

ui["clear-chat"].addEventListener("click", () => {
    ui["clear-dialog"].returnValue = "";
    ui["clear-dialog"].showModal();
});
ui["clear-dialog"].addEventListener("close", () => {
    if (ui["clear-dialog"].returnValue !== "clear" || !activeSession) {
        return;
    }
    runAction(async () => {
        await request(`/chat/history/${activeSession}`, { method: "DELETE" });
        const session = sessions.find((item) => item.id === activeSession);
        if (session) {
            session.title = null;
        }
        messages = [];
        ui["message-input"].value = "";
        resizeComposer();
        renderSessions();
        renderConversation();
    });
});

ui["auth-switch"].addEventListener("click", () => {
    setAuthMode(authMode === "login" ? "register" : "login");
});
ui["close-auth"].addEventListener("click", () => ui["auth-dialog"].close());
ui["auth-dialog"].addEventListener("cancel", (event) => {
    if (authWorking) {
        event.preventDefault();
    }
});
ui["auth-dialog"].addEventListener("close", () => {
    afterAuth = null;
    ui.password.value = "";
});
ui["auth-form"].addEventListener("submit", async (event) => {
    event.preventDefault();
    if (authWorking) {
        return;
    }
    setAuthWorking(true);
    showFeedback(ui["auth-feedback"]);
    try {
        auth = await request(`/auth/${authMode}`, {
            method: "POST",
            authenticated: false,
            body: { username: ui.username.value, password: ui.password.value },
        });
    } catch (error) {
        showFeedback(ui["auth-feedback"], error instanceof ApiError ? error.message : "Не удалось войти.");
        return;
    } finally {
        setAuthWorking(false);
    }
    const continuation = afterAuth;
    writeStorage(AUTH_KEY, JSON.stringify(auth));
    ui["auth-dialog"].close();
    renderAccount();
    await runAction(async () => {
        await loadAccount();
        if (continuation) {
            await continuation();
        }
    });
});

renderAccount();
renderSessions();
renderConversation();
if (auth) {
    runAction(loadAccount);
}
