
document.addEventListener("DOMContentLoaded", () => {
    const $ = id => document.getElementById(id);

    const state = {
        loggedIn: false,
        username: "",
        monitorRunning: false,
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
        queueSummary: $("queueSummary"),
        groupMsg: $("groupMsg"),
        current: $("current")
    };

    // LOGGING

    function log(message) {
        if (!els.logs) return;

        if (els.logs.textContent.trim() === "Waiting for activity...") {
            els.logs.textContent = "";
        }

        const entry = document.createElement("div");
        entry.textContent =
            `[${new Date().toLocaleTimeString()}] ${message}`;

        els.logs.appendChild(entry);

        while (els.logs.children.length > 200) {
            els.logs.removeChild(els.logs.firstChild);
        }

        els.logs.scrollTop = els.logs.scrollHeight;
    }

    // ACCOUNT STATUS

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

    // API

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
    // The current Flask backend intentionally returns 501
    // because unsupported session-cookie login is disabled.

    els.login?.addEventListener("click", async () => {
        const sessionid = els.session?.value.trim();

        if (!sessionid) {
            els.loginmsg.textContent =
                "Enter your credentials first.";
            return;
        }

        els.login.disabled = true;
        els.loginmsg.textContent = "Checking connection...";

        try {
            const data = await api("/api/login", {
                method: "POST",
                body: JSON.stringify({ sessionid })
            });

            setAccount(
                Boolean(data.logged_in || data.success),
                data.username || ""
            );

            els.loginmsg.textContent = data.message || "Connected.";
            if (els.session) els.session.value = "";

            log("Login request completed.");
        } catch (error) {
            els.loginmsg.textContent = error.message;
            log("Login unavailable: " + error.message);
        } finally {
            els.login.disabled = state.loggedIn;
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
            els.loginmsg.textContent = data.message;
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
            log("Status check failed.");
        }
    }

    // MESSAGE PLANNER

    function buildQueue() {
        const threads = $("messageThreads")?.value
            .split("\n")
            .map(v => v.trim())
            .filter(Boolean) || [];

        const messages = $("messageList")?.value
            .split("\n")
            .map(v => v.trim())
            .filter(Boolean) || [];

        const mode = $("messageMode")?.value || "sequential";

        state.currentQueue = [];

        if (!messages.length) {
            els.queueSummary.textContent =
                "Enter messages to preview.";
            return;
        }

        if (!threads.length) {
            els.queueSummary.textContent =
                "Enter at least one group Thread ID.";
            return;
        }

        const count = mode === "repeat"
            ? threads.length
            : threads.length;

        for (let i = 0; i < count; i++) {
            let message;

            if (mode === "random") {
                message = messages[
                    Math.floor(Math.random() * messages.length)
                ];
            } else {
                message = messages[i % messages.length];
            }

            state.currentQueue.push({
                thread: threads[i],
                message,
                position: i + 1
            });
        }

        const min = Number($("minDelay")?.value);
        const max = Number($("maxDelay")?.value);

        els.queueSummary.textContent =
            `Mode: ${mode.toUpperCase()}\n` +
            `Prepared items: ${state.currentQueue.length}\n` +
            `Preparation interval: ${min}-${max} seconds\n\n` +
            state.currentQueue.map(item =>
                `${item.position}. Group: ${item.thread}\n` +
                `Message: ${item.message}`
            ).join("\n\n");
    }

    els.preview?.addEventListener("click", () => {
        try {
            getSettings();
            buildQueue();

            els.plannerMsg.textContent = "Preview updated.";
            log("Message preview generated.");
        } catch (error) {
            els.plannerMsg.textContent = error.message;
        }
    });

    ["messageThreads", "messageList", "messageMode"].forEach(id => {
        $(id)?.addEventListener("input", buildQueue);
        $(id)?.addEventListener("change", buildQueue);
    });

    // COPY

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
            els.plannerMsg.textContent = "Messages copied.";
            log("Messages copied to clipboard.");
        } catch {
            els.plannerMsg.textContent =
                "Clipboard unavailable. Copy the preview manually.";
        }
    });

    // SETTINGS VALIDATION

    function getSettings() {
        const min = Number($("minDelay")?.value);
        const max = Number($("maxDelay")?.value);
        const interval = Number($("interval")?.value);

        if (!Number.isFinite(min) || min < 1 || min > 3600) {
            throw new Error("Minimum delay must be 1-3600 seconds.");
        }

        if (!Number.isFinite(max) || max < min || max > 3600) {
            throw new Error("Maximum delay must be greater than or equal to minimum.");
        }

        if (!Number.isFinite(interval) || interval < 1 || interval > 300) {
            throw new Error("Monitor interval must be 1-300 seconds.");
        }

        return {
            threads: $("messageThreads")?.value || "",
            messages: $("messageList")?.value || "",
            mode: $("messageMode")?.value || "sequential",
            minDelay: min,
            maxDelay: max,
            thread: $("thread")?.value || "",
            name: $("name")?.value || "",
            interval
        };
    }

    // SAVE SETTINGS

    els.save?.addEventListener("click", () => {
        try {
            const settings = getSettings();

            localStorage.setItem(
                "instaBotPlanner",
                JSON.stringify(settings)
            );

            els.plannerMsg.textContent =
                "All planner settings saved.";

            if (els.groupMsg) {
                els.groupMsg.textContent =
                    "Group configuration saved locally.";
            }

            log("Planner and group settings saved.");
        } catch (error) {
            els.plannerMsg.textContent = error.message;
        }
    });

    // LOAD SETTINGS

    function loadSettings() {
        try {
            const settings = JSON.parse(
                localStorage.getItem("instaBotPlanner") || "{}"
            );

            const fields = {
                messageThreads: "threads",
                messageList: "messages",
                messageMode: "mode",
                minDelay: "minDelay",
                maxDelay: "maxDelay",
                thread: "thread",
                name: "name",
                interval: "interval"
            };

            Object.entries(fields).forEach(([id, key]) => {
                const element = $(id);

                if (element && settings[key] !== undefined) {
                    element.value = settings[key];
                }
            });

            buildQueue();
        } catch {
            log("Could not load saved settings.");
        }
    }

    // LOCAL DASHBOARD MONITOR

    els.start?.addEventListener("click", () => {
        if (state.monitorRunning) return;

        const thread = $("thread")?.value.trim();
        const name = $("name")?.value.trim();

        if (!thread || !name) {
            els.groupMsg.textContent =
                "Enter a Thread ID and locked group name first.";
            return;
        }

        state.monitorRunning = true;
        updateStatus();

        els.groupMsg.textContent =
            "Local monitor active. Instagram group data is not connected.";

        log("Local dashboard monitor started.");
    });

    els.stop?.addEventListener("click", () => {
        state.monitorRunning = false;

        updateStatus();

        if (els.groupMsg) {
            els.groupMsg.textContent = "Monitor stopped.";
        }

        log("Local dashboard monitor stopped.");
    });

    // INITIALIZE

    loadSettings();
    updateStatus();
    checkStatus();

    log("INSTA BOT dashboard initialized.");
});
