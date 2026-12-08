
document.addEventListener("DOMContentLoaded", () => {
    const $ = (id) => document.getElementById(id);

    const logs = $("logs");
    const status = $("status");
    let monitorRunning = false;

    function addLog(message, type = "INFO") {
        const time = new Date().toLocaleTimeString();

        const line = document.createElement("div");
        line.textContent = `[${time}] [${type}] ${message}`;

        logs.appendChild(line);
        logs.scrollTop = logs.scrollHeight;
    }

    function getGroups() {
        return $("messageThreads").value
            .split(/[\n,]+/)
            .map(x => x.trim())
            .filter(Boolean);
    }

    function getMessages() {
        return $("messageList").value
            .split("\n")
            .map(x => x.trim())
            .filter(Boolean);
    }

    function updatePreview() {
        const groups = getGroups();
        const messages = getMessages();

        const min = Number($("minDelay").value);
        const max = Number($("maxDelay").value);

        if (!groups.length || !messages.length) {
            $("queueSummary").textContent =
                "Enter group IDs and messages to preview.";
            return;
        }

        let output = "";

        output += `Groups: ${groups.length}\n`;
        output += `Messages: ${messages.length}\n`;
        output += `Delay range: ${min}-${max} seconds\n\n`;

        groups.forEach((group, index) => {
            output += `GROUP ${index + 1}\n`;
            output += `Thread ID: ${group}\n`;

            messages.forEach((message, i) => {
                output += `Message ${i + 1}: ${message}\n`;
            });

            output += "\n";
        });

        $("queueSummary").textContent = output;

        addLog(
            `Preview updated: ${groups.length} groups, ${messages.length} messages`
        );
    }

    // Message preview
    $("previewQueue").addEventListener("click", () => {
        updatePreview();
        $("plannerMsg").textContent =
            "Message preview updated successfully.";
    });

    // Copy queue
    $("copyQueue").addEventListener("click", async () => {
        const content = $("queueSummary").textContent;

        if (!getGroups().length || !getMessages().length) {
            $("plannerMsg").textContent =
                "Enter groups and messages first.";
            return;
        }

        try {
            await navigator.clipboard.writeText(content);

            $("plannerMsg").textContent =
                "Queue copied successfully.";

            addLog("Message queue copied to clipboard", "SUCCESS");
        } catch (error) {
            $("plannerMsg").textContent =
                "Clipboard access unavailable. Copy the preview manually.";

            addLog("Clipboard access unavailable", "WARNING");
        }
    });

    // Save planner settings locally
    $("savePlanner").addEventListener("click", () => {
        const settings = {
            threads: $("messageThreads").value,
            messages: $("messageList").value,
            minDelay: $("minDelay").value,
            maxDelay: $("maxDelay").value
        };

        try {
            localStorage.setItem(
                "instabot_planner",
                JSON.stringify(settings)
            );

            $("plannerMsg").textContent =
                "Planner settings saved in this browser.";

            addLog("Planner settings saved", "SUCCESS");
        } catch (error) {
            $("plannerMsg").textContent =
                "Could not save planner settings.";
        }
    });

    // Restore saved settings
    try {
        const saved = localStorage.getItem("instabot_planner");

        if (saved) {
            const settings = JSON.parse(saved);

            $("messageThreads").value = settings.threads || "";
            $("messageList").value = settings.messages || "";
            $("minDelay").value = settings.minDelay || 15;
            $("maxDelay").value = settings.maxDelay || 30;

            addLog("Saved planner settings restored");
            updatePreview();
        }
    } catch (error) {
        addLog("Unable to restore saved settings", "WARNING");
    }

    // Live preview while typing
    [
        "messageThreads",
        "messageList",
        "minDelay",
        "maxDelay"
    ].forEach(id => {
        $(id).addEventListener("input", updatePreview);
    });

    // Validate delay range
    function validateDelay() {
        const min = Number($("minDelay").value);
        const max = Number($("maxDelay").value);

        if (
            !Number.isFinite(min) ||
            !Number.isFinite(max) ||
            min < 1 ||
            max < min
        ) {
            $("plannerMsg").textContent =
                "Please enter a valid delay range.";
            return false;
        }

        return true;
    }

    // Start monitor interface
    $("start").addEventListener("click", () => {
        if (monitorRunning) {
            addLog("Monitor is already running", "WARNING");
            return;
        }

        if (!$("thread").value.trim()) {
            addLog("Enter a group thread ID first", "WARNING");
            return;
        }

        if (!$("name").value.trim()) {
            addLog("Enter a locked group name", "WARNING");
            return;
        }

        if (!validateDelay()) return;

        monitorRunning = true;
        status.textContent = "ON";

        addLog("Monitor interface started", "SUCCESS");
        addLog("Backend monitoring is not configured yet");
    });

    // Stop monitor interface
    $("stop").addEventListener("click", () => {
        if (!monitorRunning) {
            addLog("Monitor is already stopped", "WARNING");
            return;
        }

        monitorRunning = false;
        status.textContent = "OFF";

        addLog("Monitor interface stopped", "SUCCESS");
    });

    // Login placeholder
    $("login").addEventListener("click", () => {
        $("loginmsg").textContent =
            "Instagram authentication backend is not configured.";

        addLog("Authentication unavailable", "WARNING");
    });

    $("logout").addEventListener("click", () => {
        $("loginmsg").textContent =
            "No authenticated session is active.";

        addLog("Logout requested");
    });

    // Initial dashboard state
    status.textContent = "OFF";
    $("account").textContent = "—";

    addLog("INSTA BOT dashboard initialized", "SUCCESS");
    addLog("Waiting for user activity");

});
