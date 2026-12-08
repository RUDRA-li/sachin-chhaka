
document.addEventListener("DOMContentLoaded", () => {
    const $ = (id) => document.getElementById(id);

    const loginBtn = $("login");
    const logoutBtn = $("logout");
    const sessionInput = $("session");
    const loginMsg = $("loginmsg");

    const statusEl = $("status");
    const accountEl = $("account");

    const startBtn = $("start");
    const stopBtn = $("stop");
    const logsEl = $("logs");

    const previewBtn = $("previewQueue");
    const copyBtn = $("copyQueue");
    const saveBtn = $("savePlanner");

    const plannerMsg = $("plannerMsg");
    const queueSummary = $("queueSummary");

    let monitorRunning = false;
    let monitorTimer = null;
    let currentQueue = [];

    // ----------------------------------------
    // LOGS
    // ----------------------------------------

    function addLog(message) {
        if (!logsEl) return;

        if (logsEl.textContent.trim() === "Waiting for activity...") {
            logsEl.textContent = "";
        }

        const entry = document.createElement("div");
        entry.textContent =
            `[${new Date().toLocaleTimeString()}] ${message}`;

        logsEl.appendChild(entry);
        logsEl.scrollTop = logsEl.scrollHeight;
    }

    // ----------------------------------------
    // API
    // ----------------------------------------

    async function api(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            headers: {
                "Content-Type": "application/json",
                ...(options.headers || {})
            }
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.message || "Request failed.");
        }

        return data;
    }

    // ----------------------------------------
    // ACCOUNT STATUS
    // ----------------------------------------

    function setAccount(connected, username = "") {
        if (statusEl) {
            statusEl.textContent = monitorRunning ? "ON" : "OFF";
        }

        if (accountEl) {
            accountEl.textContent = connected ? `@${username}` : "—";
        }

        if (loginBtn) loginBtn.disabled = connected;
        if (logoutBtn) logoutBtn.disabled = !connected;
    }

    async function checkStatus() {
        try {
            const data = await api("/api/status");

            setAccount(data.logged_in, data.username || "");

            if (data.logged_in) {
                addLog(`Connected to @${data.username}`);
            }
        } catch (error) {
            addLog("Could not check Instagram account status.");
        }
    }

    // ----------------------------------------
    // LOGIN
    // ----------------------------------------

    loginBtn?.addEventListener("click", async () => {
        const sessionid = sessionInput.value.trim();

        if (!sessionid) {
            loginMsg.textContent = "Enter your Session ID first.";
            return;
        }

        loginBtn.disabled = true;
        loginMsg.textContent = "Connecting...";

        try {
            const data = await api("/api/login", {
                method: "POST",
                body: JSON.stringify({ sessionid })
            });

            setAccount(true, data.username);

            loginMsg.textContent = data.message;
            sessionInput.value = "";

            addLog(`Instagram account connected: @${data.username}`);
        } catch (error) {
            loginMsg.textContent = error.message;
            addLog(`Login failed: ${error.message}`);
        } finally {
            loginBtn.disabled = false;
        }
    });

    // ----------------------------------------
    // LOGOUT
    // ----------------------------------------

    logoutBtn?.addEventListener("click", async () => {
        logoutBtn.disabled = true;

        try {
            const data = await api("/api/logout", {
                method: "POST",
                body: JSON.stringify({})
            });

            setAccount(false);
            loginMsg.textContent = data.message;

            addLog("Instagram account disconnected.");
        } catch (error) {
            loginMsg.textContent = error.message;
            logoutBtn.disabled = false;
        }
    });

    // ----------------------------------------
    // MESSAGE PLANNER
    // ----------------------------------------

    function buildQueue() {
        const threads = $("messageThreads").value
            .split("\n")
            .map(value => value.trim())
            .filter(Boolean);

        const messages = $("messageList").value
            .split("\n")
            .map(value => value.trim())
            .filter(Boolean);

        currentQueue = [];

        if (!threads.length || !messages.length) {
            queueSummary.textContent =
                "Enter group IDs and messages to preview.";
            return;
        }

        threads.forEach((thread, index) => {
            currentQueue.push({
                thread,
                message: messages[index % messages.length]
            });
        });

        queueSummary.textContent =
            `${currentQueue.length} preview item(s) prepared.\n\n` +
            currentQueue.map((item, index) =>
                `${index + 1}. Group: ${item.thread}\nMessage: ${item.message}`
            ).join("\n\n");
    }

    previewBtn?.addEventListener("click", () => {
        buildQueue();
        plannerMsg.textContent = "Queue preview updated.";
        addLog("Message queue preview generated.");
    });

    $("messageThreads")?.addEventListener("input", buildQueue);
    $("messageList")?.addEventListener("input", buildQueue);

    copyBtn?.addEventListener("click", async () => {
        buildQueue();

        if (!currentQueue.length) {
            plannerMsg.textContent = "Nothing to copy.";
            return;
        }

        const text = currentQueue.map((item, index) =>
            `${index + 1}. Group: ${item.thread}\n${item.message}`
        ).join("\n\n");

        try {
            await navigator.clipboard.writeText(text);
            plannerMsg.textContent = "Queue copied.";
            addLog("Queue copied to clipboard.");
        } catch {
            plannerMsg.textContent =
                "Clipboard unavailable. Copy the preview manually.";
        }
    });

    // ----------------------------------------
    // SAVE PLANNER SETTINGS
    // ----------------------------------------

    saveBtn?.addEventListener("click", () => {
        const settings = {
            threads: $("messageThreads").value,
            messages: $("messageList").value,
            minDelay: $("minDelay").value,
            maxDelay: $("maxDelay").value,
            thread: $("thread").value,
            name: $("name").value,
            interval: $("interval").value
        };

        try {
            localStorage.setItem(
                "instaBotPlanner",
                JSON.stringify(settings)
            );

            plannerMsg.textContent = "Settings saved in this browser.";
            addLog("Planner settings saved.");
        } catch {
            plannerMsg.textContent = "Could not save settings.";
        }
    });

    function loadSettings() {
        try {
            const settings = JSON.parse(
                localStorage.getItem("instaBotPlanner") || "{}"
            );

            if (settings.threads !== undefined)
                $("messageThreads").value = settings.threads;

            if (settings.messages !== undefined)
                $("messageList").value = settings.messages;

            if (settings.minDelay !== undefined)
                $("minDelay").value = settings.minDelay;

            if (settings.maxDelay !== undefined)
                $("maxDelay").value = settings.maxDelay;

            if (settings.thread !== undefined)
                $("thread").value = settings.thread;

            if (settings.name !== undefined)
                $("name").value = settings.name;

            if (settings.interval !== undefined)
                $("interval").value = settings.interval;

            buildQueue();
        } catch {
            addLog("Could not load saved planner settings.");
        }
    }

    // ----------------------------------------
    // START / STOP MONITOR DISPLAY
    // ----------------------------------------

    function updateMonitorStatus() {
        if (statusEl) {
            statusEl.textContent = monitorRunning ? "ON" : "OFF";
        }
    }

    startBtn?.addEventListener("click", () => {
        if (monitorRunning) return;

        monitorRunning = true;

        if (startBtn) startBtn.disabled = true;
        if (stopBtn) stopBtn.disabled = false;

        updateMonitorStatus();
        addLog("Dashboard monitor started.");
    });

    stopBtn?.addEventListener("click", () => {
        monitorRunning = false;

        if (monitorTimer) {
            clearInterval(monitorTimer);
            monitorTimer = null;
        }

        if (startBtn) startBtn.disabled = false;
        if (stopBtn) stopBtn.disabled = true;

        updateMonitorStatus();
        addLog("Dashboard monitor stopped.");
    });

    // ----------------------------------------
    // INITIALIZE
    // ----------------------------------------

    if (stopBtn) stopBtn.disabled = true;

    loadSettings();
    checkStatus();

    addLog("INSTA BOT dashboard ready.");
});
