
<!DOCTYPE html>
<html lang="en">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">

    <title>INSTA BOT - Group Dashboard</title>

    <link rel="stylesheet"
          href="{{ url_for('static', filename='style.css') }}">
</head>

<body>

<div class="dashboard">

    <header class="header">
        <div>
            <h1>INSTA BOT</h1>
            <p>Instagram Group Dashboard</p>
        </div>

        <div class="status-indicator">
            <span class="status-dot"></span>
            <span>Dashboard Ready</span>
        </div>
    </header>


    <!-- 01 LOGIN -->

    <section class="panel">

        <h2>01. Instagram Login</h2>

        <div class="form-group">
            <label for="sessionId">Instagram Session ID</label>

            <input
                type="password"
                id="sessionId"
                placeholder="Enter your session ID"
                autocomplete="off"
            >
        </div>

        <div class="button-group">

            <button id="loginBtn" class="btn primary">
                LOGIN
            </button>

            <button id="logoutBtn" class="btn danger">
                LOGOUT
            </button>

        </div>

        <p id="loginStatus" class="status-text">
            Not logged in
        </p>

    </section>


    <!-- 02 GROUP CONFIGURATION -->

    <section class="panel">

        <h2>02. Group Configuration</h2>

        <div class="form-group">

            <label for="threadId">Group Thread ID</label>

            <input
                type="text"
                id="threadId"
                placeholder="Enter Instagram group thread ID"
            >

        </div>

        <div class="form-group">

            <label for="lockedName">Locked Group Name</label>

            <input
                type="text"
                id="lockedName"
                placeholder="Enter group name"
            >

        </div>

        <div class="form-group">

            <label for="interval">Name Check Interval (Seconds)</label>

            <input
                type="number"
                id="interval"
                value="30"
                min="10"
                max="300"
            >

        </div>

        <div class="form-group">

            <label for="currentName">Current Group Name</label>

            <input
                type="text"
                id="currentName"
                readonly
                placeholder="Not checked yet"
            >

        </div>

        <button id="saveConfigBtn" class="btn primary">
            SAVE CONFIGURATION
        </button>

    </section>


    <!-- 03 MESSAGE PLANNER -->

    <section class="panel">

        <h2>03. Message Planner</h2>

        <div class="form-group">

            <label for="messages">
                Messages (One message per line)
            </label>

            <textarea
                id="messages"
                rows="7"
                placeholder="Enter message 1&#10;Enter message 2&#10;Enter message 3&#10;Enter message 4"
            ></textarea>

        </div>

        <div class="form-group">

            <label for="messageType">Message Order</label>

            <select id="messageType">

                <option value="sequential">
                    Sequential
                </option>

                <option value="random">
                    Random
                </option>

            </select>

        </div>

        <div class="form-row">

            <div class="form-group">

                <label for="minDelay">Minimum Delay</label>

                <input
                    type="number"
                    id="minDelay"
                    value="5"
                    min="1"
                >

            </div>

            <div class="form-group">

                <label for="maxDelay">Maximum Delay</label>

                <input
                    type="number"
                    id="maxDelay"
                    value="10"
                    min="1"
                >

            </div>

        </div>

        <div class="button-group">

            <button id="previewBtn" class="btn secondary">
                PREVIEW
            </button>

            <button id="copyBtn" class="btn secondary">
                COPY MESSAGES
            </button>

            <button id="savePlannerBtn" class="btn primary">
                SAVE PLANNER
            </button>

        </div>

        <div id="messagePreview" class="preview-box">
            Message preview will appear here.
        </div>

        <p id="plannerStatus" class="status-text"></p>

    </section>


    <!-- 04 MESSAGE SENDER -->

    <section class="panel">

        <h2>04. Four-Message Batch Sender</h2>

        <p class="description">
            Send a manually confirmed batch of up to four messages.
            Each batch runs once.
        </p>

        <div id="sendBatchPreview" class="preview-box">
            Batch preview will appear here.
        </div>

        <p id="senderStatus" class="status-text">
            Sender idle.
        </p>

        <div class="button-group">

            <button id="sendBatchBtn" class="btn primary">
                SEND CONFIRMED BATCH
            </button>

            <button id="stopSenderBtn" class="btn danger">
                STOP SENDER
            </button>

        </div>

    </section>


    <!-- 05 MONITOR STATUS -->

    <section class="panel">

        <h2>05. Monitor Status</h2>

        <div class="status-card">

            <div class="status-item">

                <span>Group Name Monitor</span>

                <strong id="monitorStatus">
                    OFF
                </strong>

            </div>

            <div class="status-item">

                <span>Instagram Account</span>

                <strong id="accountStatus">
                    Not connected
                </strong>

            </div>

        </div>

    </section>


    <!-- 06 LIVE LOGS -->

    <section class="panel">

        <div class="section-heading">

            <h2>06. Live Logs</h2>

            <button id="clearLogsBtn" class="btn secondary">
                CLEAR LOGS
            </button>

        </div>

        <div id="liveLogs" class="logs-container">

            <p>No logs available.</p>

        </div>

    </section>


    <!-- 07 CONTROL PANEL -->

    <section class="panel control-panel">

        <h2>07. Control Panel</h2>

        <div class="button-group">

            <button id="startBtn" class="btn success">
                START MONITOR
            </button>

            <button id="stopBtn" class="btn danger">
                STOP ALL ACTIVITY
            </button>

        </div>

        <p class="description">
            STOP ALL ACTIVITY stops both the group-name monitor
            and any active message batch.
        </p>

    </section>


    <footer class="footer">
        INSTA BOT Dashboard
    </footer>

</div>


<script src="{{ url_for('static', filename='app.js') }}"></script>

</body>
</html>
