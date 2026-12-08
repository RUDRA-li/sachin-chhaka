
"use strict";

/* ==========================================
   INSTA BOT - DASHBOARD JAVASCRIPT
========================================== */

const $ = (id) => document.getElementById(id);

let lastLogCount = 0;
let previewMessages = [];
let polling = false;


/* ==========================================
   API HELPER
========================================== */

async function api(url, data = null) {
    const options = {
        method: data === null ? "GET" : "POST",
        headers: {}
    };

    if (data !== null) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(data);
    }

    const response = await fetch(url, options);

    let result;

    try {
        result = await response.json();
    } catch {
        throw new Error("Invalid server response.");
    }

    if (!response.ok || result.ok === false) {
        throw new Error(result.error || "Request failed.");
    }

    return result;
}


/* ==========================================
   NOTIFICATIONS
========================================== */

function notify(element, message, success = true) {
    if (!element) return;

    element.textContent = message;
    element.style.color = success ? "#00e6ad" : "#ff5375";
}


/* ==========================================
   INSTAGRAM LOGIN
========================================== */

$("loginBtn").addEventListener("click", async () => {

    const sessionid = $("sessionId").value.trim();

    if (!sessionid) {
        notify($("loginStatus"), "Enter your session ID.", false);
        return;
    }

    const button = $("loginBtn");

    button.disabled = true;
    button.textContent = "CONNECTING...";

    try {
        const result = await api("/api/login", {
            sessionid
        });

        notify(
            $("loginStatus"),
            "Connected as @" + result.account
        );

        $("sessionId").value = "";

        await refreshState();

    } catch (error) {
        notify(
            $("loginStatus"),
            error.message,
            false
        );
    } finally {
        button.disabled = false;
        button.textContent = "➜ LOGIN";
    }

});


/* ==========================================
   LOGOUT
========================================== */

$("logoutBtn").addEventListener("click", async () => {

    if (!confirm("Disconnect Instagram?")) return;

    try {
        await api("/api/logout", {});

        notify(
            $("loginStatus"),
            "Instagram disconnected."
        );

        await refreshState();

    } catch (error) {
        notify(
            $("loginStatus"),
            error.message,
            false
        );
    }

});


/* ==========================================
   SAVE GROUP SETTINGS
========================================== */

function getGroupSettings() {

    return {
        thread_id: $("threadId").value.trim(),

        locked_name: $("lockedName").value.trim(),

        interval: Number($("interval").value)
    };

}


$("saveConfigBtn").addEventListener("click", async () => {

    const button = $("saveConfigBtn");

    button.disabled = true;
    button.textContent = "SAVING...";

    try {

        const result = await api(
            "/api/config",
            getGroupSettings()
        );

        notify(
            $("loginStatus"),
            "Group settings saved."
        );

        button.textContent = "SAVED ✓";

    } catch (error) {

        alert(error.message);
        button.textContent = "SAVE GROUP SETTINGS";

    } finally {

        button.disabled = false;

    }

});


/* ==========================================
   MESSAGE INPUT
========================================== */

function getMessages() {

    return $("messages").value
        .split(/\r?\n/)
        .map(message => message.trim())
        .filter(Boolean);

}


function updatePreview() {

    const messages = getMessages();

    const preview = $("messagePreview");

    if (!messages.length) {

        preview.textContent = "Enter messages to preview.";

        return;

    }

    preview.textContent = messages
        .map((message, index) => {
            return `${index + 1}. ${message}`;
        })
        .join("\n");

}


$("messages").addEventListener(
    "input",
    updatePreview
);


/* ==========================================
   SAVE MESSAGE PLANNER
========================================== */

function getPlannerSettings() {

    return {

        messages: $("messages").value,

        message_type: $("messageType").value,

        min_delay: Number($("minDelay").value),

        max_delay: Number($("maxDelay").value)

    };

}


$("savePlannerBtn").addEventListener("click", async () => {

    const button = $("savePlannerBtn");

    button.disabled = true;
    button.textContent = "SAVING...";

    try {

        const result = await api(
            "/api/planner",
            getPlannerSettings()
        );

        notify(
            $("plannerStatus"),
            `${result.count} messages saved successfully.`
        );

        button.textContent = "SAVED ✓";

    } catch (error) {

        notify(
            $("plannerStatus"),
            error.message,
            false
        );

    } finally {

        button.disabled = false;

        setTimeout(() => {
            button.textContent = "SAVE SETTINGS";
        }, 1500);

    }

});


/* ==========================================
   MESSAGE PREVIEW
========================================== */

$("previewBtn").addEventListener("click", async () => {

    const button = $("previewBtn");

    button.disabled = true;
    button.textContent = "PREPARING...";

    try {

        const result = await api(
            "/api/planner/preview",
            {
                messages: $("messages").value,
                message_type: $("messageType").value
            }
        );

        previewMessages = result.messages;

        $("messagePreview").textContent =
            previewMessages
                .map((message, index) => {
                    return `${index + 1}. ${message}`;
                })
                .join("\n");

        notify(
            $("plannerStatus"),
            `Preview prepared: ${result.count} messages.`
        );

    } catch (error) {

        notify(
            $("plannerStatus"),
            error.message,
            false
        );

    } finally {

        button.disabled = false;
        button.textContent = "PREVIEW";

    }

});


/* ==========================================
   COPY MESSAGES
========================================== */

$("copyBtn").addEventListener("click", async () => {

    const messages = previewMessages.length
        ? previewMessages
        : getMessages();

    if (!messages.length) {

        notify(
            $("plannerStatus"),
            "No messages available.",
            false
        );

        return;

    }

    try {

        await navigator.clipboard.writeText(
            messages.join("\n")
        );

        notify(
            $("plannerStatus"),
            `${messages.length} messages copied successfully.`
        );

    } catch {

        notify(
            $("plannerStatus"),
            "Clipboard permission denied.",
            false
        );

    }

});


/* ==========================================
   START GROUP MONITOR
========================================== */

$("startBtn").addEventListener("click", async () => {

    const button = $("startBtn");

    button.disabled = true;
    button.textContent = "STARTING...";

    try {

        await api(
            "/api/start",
            getGroupSettings()
        );

        notify(
            $("loginStatus"),
            "Group monitor started."
        );

        await refreshState();

    } catch (error) {

        alert(error.message);

    } finally {

        button.disabled = false;
        button.textContent = "▶ START MONITOR";

    }

});


/* ==========================================
   STOP GROUP MONITOR
========================================== */

$("stopBtn").addEventListener("click", async () => {

    const button = $("stopBtn");

    button.disabled = true;

    try {

        await api("/api/stop", {});

        notify(
            $("loginStatus"),
            "Stop requested."
        );

        await refreshState();

    } catch (error) {

        alert(error.message);

    } finally {

        button.disabled = false;

    }

});


/* ==========================================
   DISPLAY LIVE LOGS
========================================== */

function renderLogs(logs) {

    const container = $("liveLogs");

    if (!logs || !logs.length) {

        container.textContent = "Waiting for activity...";

        return;

    }

    container.replaceChildren();

    logs.forEach(log => {

        const entry = document.createElement("div");

        entry.className =
            "log-entry " + (log.level || "INFO");

        entry.textContent =
            `[${log.time}] [${log.level}] ${log.message}`;

        container.appendChild(entry);

    });

    container.scrollTop = container.scrollHeight;

}


/* ==========================================
   CLEAR DISPLAYED LOGS
========================================== */

$("clearLogsBtn").addEventListener("click", () => {

    $("liveLogs").textContent = "Logs hidden from this display.";

    lastLogCount = 0;

});


/* ==========================================
   REFRESH DASHBOARD STATE
========================================== */

async function refreshState() {

    try {

        const result = await api("/api/state");

        $("monitorStatus").textContent =
            result.running ? "RUNNING" : "OFF";

        $("monitorStatus").style.color =
            result.running ? "#00e6ad" : "#ff5375";

        $("accountStatus").textContent =
            result.connected
                ? result.account
                : "Not connected";

        $("currentName").textContent =
            result.current_name || "—";

        if (result.connected) {

            notify(
                $("loginStatus"),
                "Connected as @" + result.account
            );

        } else {

            notify(
                $("loginStatus"),
                "Not connected.",
                false
            );

        }

        // Restore settings on initial load.
        if (!polling) {

            $("threadId").value =
                result.thread_id || "";

            $("lockedName").value =
                result.locked_name || "";

            $("interval").value =
                result.interval || 15;

            if (result.planner) {

                $("messages").value =
                    result.planner.messages || "";

                $("messageType").value =
                    result.planner.message_type || "random";

                $("minDelay").value =
                    result.planner.min_delay || 6;

                $("maxDelay").value =
                    result.planner.max_delay || 7;

                updatePreview();

            }

        }

        // Only refresh logs when new entries appear.
        if (result.logs && result.logs.length !== lastLogCount) {

            renderLogs(result.logs);

            lastLogCount = result.logs.length;

        }

    } catch (error) {

        console.error("Dashboard refresh:", error.message);

    }

}


/* ==========================================
   AUTOMATIC STATUS REFRESH
========================================== */

async function startPolling() {

    if (polling) return;

    polling = true;

    await refreshState();

    setInterval(refreshState, 2500);

}


/* ==========================================
   INITIALIZE DASHBOARD
========================================== */

document.addEventListener("DOMContentLoaded", () => {

    startPolling();

    updatePreview();

    console.log(
        "INSTA BOT dashboard initialized."
    );

});
