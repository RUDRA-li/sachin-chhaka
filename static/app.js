
document.addEventListener("DOMContentLoaded", () => {
    const $ = id => document.getElementById(id);

    const state = {
        loggedIn: false,
        username: "",
        monitorRunning: false,
        monitorTimer: null,
        currentQueue: [],
        currentIndex: 0
    };

    const els = {
        login: $("login"),
        logout: $("logout"),
        session: $("session"),
        loginmsg: $("loginmsg"),
        status: $("status"),
        account: $("account"),
        start: $("start"),
        stop: $("stop"),
        logs: $("logs"),
        preview: $("previewQueue"),
        copy: $("copyQueue"),
        save: $("savePlanner"),
        plannerMsg: $("plannerMsg"),
        queueSummary: $("queueSummary")
    };

    function log(message) {
        if (!els.logs) return;

        if (els.logs.textContent.trim() === "Waiting for activity...") {
            els.logs.textContent = "";
        }

        const entry = document.createElement("div");
        entry.textContent =
            `[${new Date().toLocaleTimeString()}] ${message}`;

        els.logs.appendChild(entry);
        els.logs.scrollTop = els.logs.scrollHeight;
    }

    function setAccount(connected, username = "") {
        state.loggedIn = connected;
        state.username = username;

        if (els.account) {
            els.account.textContent =
                connected ? `@${username}` : "—";
        }

        if (els.login) els.login.disabled = connected;
        if (els.logout) els.logout.disabled = !connected;
    }

    function updateStatus() {
        if (els.status) {
            els.status.textContent =
                state.monitorRunning ? "ON" : "OFF";
        }

        if (els.start) {
            els.start.disabled = state.monitorRunning;
        }

        if (els.stop) {
            els.stop.disabled = !state.monitorRunning;
        }
    }

    async function api(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error("Invalid server response.");
        }

        if (!response.ok) {
            throw new Error(data.message || "Request failed.");
        }

        return data;
    }

    // LOGIN

    els.login?.addEventListener("click", async () => {
        const sessionid = els.session?.value.trim();

        if (!sessionid) {
            els.loginmsg.textContent =
                "Enter your Session ID first.";
            return;
        }

        els.login.disabled = true;
        els.loginmsg.textContent = "Connecting...";

        try {
            const data = await api("/api/login", {
                method: "POST",
                body: JSON.stringify({ sessionid })
            });

            setAccount(true, data.username || "Instagram");

            els.loginmsg.textContent =
                data.message || "Connected successfully.";

            if (els.session) els.session.value = "";

            log("Account connected.");
        } catch (error) {
            els.loginmsg.textContent = error.message;
            log("Login failed: " + error.message);
        } finally {
            if (els.login) {
                els.login.disabled = state.loggedIn;
            }
        }
    });

    // LOGOUT

    els.logout?.addEventListener("click", async () => {
        els.logout.disabled = true;

        try {
            const data = await api("/api/logout", {
                method: "POST",
                body: JSON.stringify({})
            });

            setAccount(false);
            els.loginmsg.textContent =
                data.message || "Disconnected.";

            log("Account disconnected.");
        } catch (error) {
            els.loginmsg.textContent = error.message;
            els.logout.disabled = false;
        }
    });

    // STATUS

    async function checkStatus() {
        try {
            const data = await api("/api/status");

            setAccount(
                Boolean(data.logged_in),
                data.username || ""
            );
        } catch (error) {
            log("Status check failed: " + error.message);
        }
    }

    // MESSAGE QUEUE

    function buildQueue() {
        const threads = $("messageThreads")?.value
            .split("\n")
            .map(v => v.trim())
            .filter(Boolean) || [];

        const messages = $("messageList")?.value
            .split("\n")
            .map(v => v.trim())
            .filter(Boolean) || [];

        state.currentQueue = [];

        if (!threads.length || !messages.length) {
            if (els.queueSummary) {
                els.queueSummary.textContent =
                    "Enter group IDs and messages to preview.";
            }
            return;
        }

        threads.forEach((thread, index) => {
            state.currentQueue.push({
                thread,
                message: messages[index % messages.length]
            });
        });

        if (els.queueSummary) {
            els.queueSummary.textContent =
                state.currentQueue.map((item, index) =>
                    `${index + 1}. Group: ${item.thread}\n` +
                    `Message: ${item.message}`
                ).join("\n\n");
        }
    }

    els.preview?.addEventListener("click", () => {
        buildQueue();
        els.plannerMsg.textContent = "Preview updated.";
        log("Queue preview generated.");
    });

    $("messageThreads")?.addEventListener("input", buildQueue);
    $("messageList")?.addEventListener("input", buildQueue);

    els.copy?.addEventListener("click", async () => {
        buildQueue();

        if (!state.currentQueue.length) {
            els.plannerMsg.textContent = "Nothing to copy.";
            return;
        }

        const text = state.currentQueue.map(item =>
            `Group: ${item.thread}\n${item.message}`
        ).join("\n\n");

        try {
            await navigator.clipboard.writeText(text);
            els.plannerMsg.textContent = "Copied successfully.";
        } catch {
            els.plannerMsg.textContent = "Clipboard unavailable.";
        }
    });

    // SETTINGS

    function getSettings() {
        const min = Number($("minDelay")?.value);
        const max = Number($("maxDelay")?.value);
        const interval = Number($("interval")?.value);

        if (!Number.isFinite(min) || min < 1 ||
            !Number.isFinite(max) || max < min) {
            throw new Error("Invalid minimum or maximum delay.");
        }

        if (!Number.isFinite(interval) || interval < 1) {
            throw new Error("Monitor interval must be at least 1 second.");
        }

        return {
            threads: $("messageThreads")?.value || "",
            messages: $("messageList")?.value || "",
            minDelay: min,
            maxDelay: max,
            thread: $("thread")?.value || "",
            name: $("name")?.value || "",
            interval
        };
    }

    els.save?.addEventListener("click", () => {
        try {
            const settings = getSettings();

            localStorage.setItem(
                "instaBotPlanner",
                JSON.stringify(settings)
            );

            els.plannerMsg.textContent = "Settings saved.";
            log("Settings saved.");
        } catch (error) {
            els.plannerMsg.textContent = error.message;
        }
    });

    function loadSettings() {
        try {
            const settings = JSON.parse(
                localStorage.getItem("instaBotPlanner") || "{}"
            );

            Object.entries({
                messageThreads: "threads",
                messageList: "messages",
                minDelay: "minDelay",
                maxDelay: "maxDelay",
                thread: "thread",
                name: "name",
                interval: "interval"
            }).forEach(([elementId, key]) => {
                const element = $(elementId);

                if (element && settings[key] !== undefined) {
                    element.value = settings[key];
                }
            });

            buildQueue();
        } catch (error) {
            log("Settings loading failed.");
        }
    }

    // MONITOR CONTROL
    // This is a local dashboard monitor, not an Instagram
    // group-monitoring or messaging integration.

    els.start?.addEventListener("click", () => {
        if (state.monitorRunning) return;

        state.monitorRunning = true;
        updateStatus();

        log("Dashboard monitor started.");
    });

    els.stop?.addEventListener("click", () => {
        state.monitorRunning = false;

        if (state.monitorTimer) {
            clearInterval(state.monitorTimer);
            state.monitorTimer = null;
        }

        updateStatus();
        log("Dashboard monitor stopped.");
    });

    // INITIALIZE

    loadSettings();
    updateStatus();
    checkStatus();

    log("INSTA BOT dashboard initialized.");
});
