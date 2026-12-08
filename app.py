
import os
import json
import threading
import logging
from pathlib import Path
from datetime import datetime

from flask import Flask, render_template, request, jsonify
from instagrapi import Client


# =====================================
# CONFIGURATION
# =====================================

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

DATA_FILE = Path(
    os.environ.get("CONFIG_FILE", "config.json")
)

MAX_BATCH_SIZE = 4

state_lock = threading.RLock()
client_lock = threading.RLock()

client = None
monitor_thread = None
sender_thread = None

monitor_stop = threading.Event()
sender_stop = threading.Event()


# =====================================
# APPLICATION STATE
# =====================================

state = {
    "account": "",
    "thread_id": "",
    "locked_name": "",
    "interval": 30,
    "current_name": "",

    "monitor_running": False,
    "sender_running": False,

    "planner": {
        "messages": [],
        "message_type": "sequential",
        "min_delay": 5,
        "max_delay": 10
    },

    "logs": []
}


# =====================================
# LOGGING
# =====================================

logging.basicConfig(level=logging.INFO)


def log(message):

    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": str(message)
    }

    with state_lock:

        state["logs"].append(entry)

        if len(state["logs"]) > 200:
            state["logs"] = state["logs"][-200:]

    logging.info(message)


# =====================================
# CONFIGURATION SAVE / LOAD
# =====================================

def save_config():

    with state_lock:

        data = {
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"],
            "planner": state["planner"]
        }

    try:

        DATA_FILE.write_text(
            json.dumps(data, indent=4),
            encoding="utf-8"
        )

        return True

    except Exception as error:

        log(f"Configuration error: {error}")
        return False


def load_config():

    if not DATA_FILE.exists():
        return

    try:

        data = json.loads(
            DATA_FILE.read_text(encoding="utf-8")
        )

        with state_lock:

            state["thread_id"] = str(
                data.get("thread_id", "")
            )

            state["locked_name"] = str(
                data.get("locked_name", "")
            )

            state["interval"] = int(
                data.get("interval", 30)
            )

            state["planner"] = data.get(
                "planner",
                state["planner"]
            )

        log("Configuration loaded.")

    except Exception as error:

        log(f"Configuration load error: {error}")


# =====================================
# INSTAGRAM CLIENT
# =====================================

def get_client():

    with client_lock:

        if client is None:
            raise RuntimeError("Please login first.")

        return client


# =====================================
# STOP FUNCTIONS
# =====================================

def stop_monitor():

    monitor_stop.set()

    with state_lock:
        state["monitor_running"] = False

    log("Monitor stop requested.")


def stop_sender():

    sender_stop.set()

    with state_lock:
        state["sender_running"] = False

    log("Sender stop requested.")


def stop_all_activity():

    stop_monitor()
    stop_sender()

    log("All background activities stopped.")


# =====================================
# GROUP NAME MONITOR
# =====================================

def monitor_worker():

    log("Group name monitor started.")

    try:

        while not monitor_stop.is_set():

            with state_lock:

                thread_id = state["thread_id"]
                locked_name = state["locked_name"]

                interval = int(state["interval"])

            interval = max(10, min(interval, 300))

            if not thread_id or not locked_name:

                log("Group ID or locked name missing.")

                monitor_stop.wait(interval)
                continue

            try:

                cl = get_client()

                # Read current group title
                with client_lock:

                    thread = cl.direct_thread(
                        thread_id,
                        amount=1
                    )

                current_name = getattr(
                    thread,
                    "thread_title",
                    ""
                )

                with state_lock:
                    state["current_name"] = current_name or ""

                # Restore locked name if changed
                if current_name != locked_name:

                    log("Group name changed.")

                    with client_lock:

                        cl.direct_thread_update_title(
                            thread_id,
                            locked_name
                        )

                    log("Group name restoration requested.")

                    # Verify title
                    with client_lock:

                        updated_thread = cl.direct_thread(
                            thread_id,
                            amount=1
                        )

                    updated_name = getattr(
                        updated_thread,
                        "thread_title",
                        ""
                    )

                    with state_lock:
                        state["current_name"] = updated_name or ""

                    if updated_name == locked_name:
                        log("Group name restored successfully.")
                    else:
                        log("Group name verification failed.")

                else:

                    log("Group name is correct.")

            except Exception as error:

                log(f"Monitor error: {error}")

            monitor_stop.wait(interval)

    finally:

        with state_lock:
            state["monitor_running"] = False

        log("Group name monitor stopped.")


# =====================================
# CONFIRMED MESSAGE BATCH
# =====================================

def sender_worker(
    messages,
    message_type,
    min_delay,
    max_delay
):

    log("Confirmed message batch started.")

    try:

        cl = get_client()

        messages = messages[:MAX_BATCH_SIZE]

        if message_type == "random":
            import random
            random.shuffle(messages)

        for index, message in enumerate(messages):

            if sender_stop.is_set():
                break

            with state_lock:
                thread_id = state["thread_id"]

            if not thread_id:
                log("Group thread ID missing.")
                break

            try:

                with client_lock:

                    cl.direct_send(
                        message,
                        thread_ids=[thread_id]
                    )

                log(
                    f"Message {index + 1}/{len(messages)} sent."
                )

            except Exception as error:

                log(f"Message sending error: {error}")
                break

            if index < len(messages) - 1:

                import random

                delay = random.randint(
                    min_delay,
                    max_delay
                )

                if sender_stop.wait(delay):
                    break

    except Exception as error:

        log(f"Sender error: {error}")

    finally:

        with state_lock:
            state["sender_running"] = False

        log("Message batch finished.")


# =====================================
# HOME PAGE
# =====================================

@app.get("/")
def index():

    return render_template("index.html")


# =====================================
# HEALTH CHECK
# =====================================

@app.get("/health")
def health():

    return jsonify({
        "ok": True,
        "status": "running"
    })


# =====================================
# LOGIN
# =====================================

@app.post("/api/login")
def api_login():

    global client

    data = request.get_json(silent=True) or {}

    session_id = str(
        data.get("session_id", "")
    ).strip()

    if not session_id:

        return jsonify({
            "ok": False,
            "error": "Session ID required."
        }), 400

    try:

        new_client = Client()

        new_client.login_by_sessionid(session_id)

        username = new_client.username or "Instagram user"

        with client_lock:
            client = new_client

        with state_lock:
            state["account"] = username

        log(f"Logged in as {username}.")

        return jsonify({
            "ok": True,
            "account": username,
            "message": "Login successful."
        })

    except Exception as error:

        log(f"Login failed: {error}")

        return jsonify({
            "ok": False,
            "error": str(error)
        }), 400


# =====================================
# LOGOUT
# =====================================

@app.post("/api/logout")
def api_logout():

    global client

    stop_all_activity()

    with client_lock:
        client = None

    with state_lock:
        state["account"] = ""

    log("Logged out.")

    return jsonify({
        "ok": True,
        "message": "Logged out."
    })


# =====================================
# GROUP CONFIGURATION
# =====================================

@app.route("/api/config", methods=["GET", "POST"])
def api_config():

    if request.method == "GET":

        with state_lock:

            return jsonify({
                "ok": True,
                "thread_id": state["thread_id"],
                "locked_name": state["locked_name"],
                "interval": state["interval"]
            })

    data = request.get_json(silent=True) or {}

    thread_id = str(
        data.get("thread_id", "")
    ).strip()

    locked_name = str(
        data.get("locked_name", "")
    ).strip()

    try:

        interval = int(data.get("interval", 30))

    except (ValueError, TypeError):

        return jsonify({
            "ok": False,
            "error": "Invalid interval."
        }), 400

    interval = max(10, min(interval, 300))

    with state_lock:

        state["thread_id"] = thread_id
        state["locked_name"] = locked_name
        state["interval"] = interval

    saved = save_config()

    log("Group configuration saved.")

    return jsonify({
        "ok": saved,
        "message": "Configuration saved."
    })


# =====================================
# MESSAGE PLANNER
# =====================================

@app.post("/api/planner")
def api_planner():

    data = request.get_json(silent=True) or {}

    messages = data.get("messages", [])

    if isinstance(messages, str):
        messages = messages.splitlines()

    messages = [
        str(message).strip()
        for message in messages
        if str(message).strip()
    ]

    message_type = data.get(
        "message_type",
        "sequential"
    )

    if message_type not in ["sequential", "random"]:
        message_type = "sequential"

    try:

        min_delay = int(data.get("min_delay", 5))
        max_delay = int(data.get("max_delay", 10))

    except (ValueError, TypeError):

        return jsonify({
            "ok": False,
            "error": "Invalid delay."
        }), 400

    min_delay = max(1, min(min_delay, 300))
    max_delay = max(min_delay, min(max_delay, 600))

    with state_lock:

        state["planner"] = {
            "messages": messages,
            "message_type": message_type,
            "min_delay": min_delay,
            "max_delay": max_delay
        }

    saved = save_config()

    log("Message planner saved.")

    return jsonify({
        "ok": saved,
        "message": "Planner saved."
    })


# =====================================
# START CONFIRMED MESSAGE BATCH
# =====================================

@app.post("/api/send/start")
def api_send_start():

    global sender_thread

    data = request.get_json(silent=True) or {}

    messages = data.get("messages", [])

    if not isinstance(messages, list):

        return jsonify({
            "ok": False,
            "error": "Messages must be a list."
        }), 400

    messages = [
        str(message).strip()
        for message in messages
        if str(message).strip()
    ]

    if not messages:

        return jsonify({
            "ok": False,
            "error": "No messages provided."
        }), 400

    if len(messages) > MAX_BATCH_SIZE:

        return jsonify({
            "ok": False,
            "error": "Maximum 4 messages per batch."
        }), 400

    try:
        get_client()

    except Exception as error:

        return jsonify({
            "ok": False,
            "error": str(error)
        }), 401

    with state_lock:

        if not state["thread_id"]:

            return jsonify({
                "ok": False,
                "error": "Save group thread ID first."
            }), 400

        if state["sender_running"]:

            return jsonify({
                "ok": False,
                "error": "Sender already running."
            }), 400

        planner = state["planner"]

        message_type = planner.get(
            "message_type",
            "sequential"
        )

        min_delay = int(
            planner.get("min_delay", 5)
        )

        max_delay = int(
            planner.get("max_delay", 10)
        )

        state["sender_running"] = True

    sender_stop.clear()

    sender_thread = threading.Thread(
        target=sender_worker,
        args=(
            messages,
            message_type,
            min_delay,
            max_delay
        ),
        daemon=True
    )

    sender_thread.start()

    log("Confirmed message batch accepted.")

    return jsonify({
        "ok": True,
        "message": "Message batch started."
    })


# =====================================
# STOP MESSAGE SENDER
# =====================================

@app.post("/api/send/stop")
def api_send_stop():

    stop_sender()

    return jsonify({
        "ok": True,
        "message": "Sender stopped."
    })


# =====================================
# START CONTINUOUS GROUP MONITOR
# =====================================

@app.post("/api/start")
def api_start():

    global monitor_thread

    try:
        get_client()

    except Exception as error:

        return jsonify({
            "ok": False,
            "error": str(error)
        }), 401

    with state_lock:

        thread_id = state["thread_id"]
        locked_name = state["locked_name"]

        if not thread_id or not thread_id.isdigit():

            return jsonify({
                "ok": False,
                "error": "Enter a valid numeric group thread ID."
            }), 400

        if not locked_name:

            return jsonify({
                "ok": False,
                "error": "Enter a locked group name."
            }), 400

        if state["monitor_running"]:

            return jsonify({
                "ok": False,
                "error": "Monitor already running."
            }), 400

        state["monitor_running"] = True

    monitor_stop.clear()

    monitor_thread = threading.Thread(
        target=monitor_worker,
        daemon=True
    )

    monitor_thread.start()

    log("Continuous group monitor enabled.")

    return jsonify({
        "ok": True,
        "message": "Monitor started."
    })


# =====================================
# MASTER STOP BUTTON
# =====================================

@app.post("/api/stop")
def api_stop():

    stop_all_activity()

    return jsonify({
        "ok": True,
        "message": "All background activity stopped."
    })


# =====================================
# STATE API
# =====================================

@app.get("/api/state")
def api_state():

    with state_lock:

        return jsonify({
            "ok": True,
            "account": state["account"],
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"],
            "current_name": state["current_name"],
            "monitor_running": state["monitor_running"],
            "sender_running": state["sender_running"]
        })


# =====================================
# LOGS
# =====================================

@app.get("/api/logs")
def api_logs():

    with state_lock:

        return jsonify({
            "ok": True,
            "logs": state["logs"]
        })


@app.post("/api/logs/clear")
def api_clear_logs():

    with state_lock:
        state["logs"] = []

    return jsonify({
        "ok": True,
        "message": "Logs cleared."
    })


# =====================================
# ERROR HANDLERS
# =====================================

@app.errorhandler(404)
def not_found(error):

    return jsonify({
        "ok": False,
        "error": "Endpoint not found."
    }), 404


@app.errorhandler(413)
def request_too_large(error):

    return jsonify({
        "ok": False,
        "error": "Request too large."
    }), 413


# =====================================
# START SERVER
# =====================================

load_config()


if __name__ == "__main__":

    print("================================")
    print("       INSTA BOT DASHBOARD")
    print("================================")
    print("Open http://127.0.0.1:5000")
    print("================================")

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        threaded=True
    )
