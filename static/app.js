
document.addEventListener("DOMContentLoaded", () => {
    const $ = (id) => document.getElementById(id);

    const loginBtn = $("loginBtn");
    const logoutBtn = $("logoutBtn");
    const sessionInput = $("sessionId");
    const statusText = $("connectionStatus");
    const usernameText = $("username");

    const startBtn = $("startBtn");
    const stopBtn = $("stopBtn");
    const logsContainer = $("logs");

    let isRunning = false;
    let logTimer = null;

    // ------------------------------------------------
    // HELPERS
    // ------------------------------------------------

    function addLog(message, type = "info") {
        if (!logsContainer) return;

        const line = document.createElement("div");
        line.className = `log-entry ${type}`;
        line.textContent = `[${new Date().toLocaleTimeString()}] ${message}`;

        logsContainer.appendChild(line);
        logsContainer.scrollTop = logsContainer.scrollHeight;
    }

    function setConnectionStatus(connected, username = "") {
        if (statusText) {
            statusText.textContent = connected ? "Connected" : "Disconnected";
            statusText.classList.toggle("connected", connected);
            statusText.classList.toggle("disconnected", !connected);
        }

        if (usernameText) {
            usernameText.textContent = connected ? `@${username}` : "Not connected";
        }

        if (loginBtn) loginBtn.disabled = connected;
        if (logoutBtn) logoutBtn.disabled = !connected;
    }

    async function apiRequest(url, options = {}) {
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

    // ------------------------------------------------
    // LOGIN
    // ------------------------------------------------

    if (loginBtn) {
        loginBtn.addEventListener("click", async () => {
            const sessionid = sessionInput?.value.trim();

            if (!sessionid) {
                addLog("Please enter your Instagram Session ID.", "error");
                return;
            }

            loginBtn.disabled = true;
            loginBtn.textContent = "Connecting...";

            try {
                const data = await apiRequest("/api/login", {
                    method: "POST",
                    body: JSON.stringify({ sessionid })
                });

                setConnectionStatus(true, data.username);
                addLog(`Instagram connected: @${data.username}`, "success");

                if (sessionInput) sessionInput.value = "";

            } catch (error) {
                addLog(error.message, "error");
                setConnectionStatus(false);

            } finally {
                loginBtn.disabled = false;
                loginBtn.textContent = "Connect";
            }
        });
    }

    // ------------------------------------------------
    // LOGOUT
    // ------------------------------------------------

    if (logoutBtn) {
        logoutBtn.addEventListener("click", async () => {
            logoutBtn.disabled = true;

            try {
                const data = await apiRequest("/api/logout", {
                    method: "POST",
                    body: JSON.stringify({})
                });

                setConnectionStatus(false);
                addLog(data.message, "info");

            } catch (error) {
                addLog(error.message, "error");
                logoutBtn.disabled = false;
            }
        });
    }

    // ------------------------------------------------
    // CHECK LOGIN STATUS
    // ------------------------------------------------

    async function checkStatus() {
        try {
            const data = await apiRequest("/api/status");

            if (data.logged_in) {
                setConnectionStatus(true, data.username);
            } else {
                setConnectionStatus(false);
            }
        } catch (error) {
            addLog("Unable to check account status.", "error");
        }
    }

    // ------------------------------------------------
    // START / STOP DASHBOARD MONITOR
    // ------------------------------------------------

    function startMonitor() {
        if (isRunning) return;

        isRunning = true;

        if (startBtn) startBtn.disabled = true;
        if (stopBtn) stopBtn.disabled = false;

        addLog("Dashboard monitor started.", "success");

        logTimer = setInterval(() => {
            addLog("Dashboard is running.");
        }, 10000);
    }

    function stopMonitor() {
        if (!isRunning) return;

        isRunning = false;

        if (logTimer) {
            clearInterval(logTimer);
            logTimer = null;
        }

        if (startBtn) startBtn.disabled = false;
        if (stopBtn) stopBtn.disabled = true;

        addLog("Dashboard monitor stopped.", "info");
    }

    if (startBtn) {
        startBtn.addEventListener("click", startMonitor);
    }

    if (stopBtn) {
        stopBtn.addEventListener("click", stopMonitor);
        stopBtn.disabled = true;
    }

    // ------------------------------------------------
    // INITIALIZE
    // ------------------------------------------------

    setConnectionStatus(false);
    checkStatus();

    addLog("INSTA BOT dashboard initialized.", "success");
});
