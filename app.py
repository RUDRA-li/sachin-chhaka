
import os
import json
import threading
from datetime import datetime

from flask import Flask, render_template, request, jsonify
from instagrapi import Client

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

# Shared state. Use one Gunicorn worker because this app keeps
# the active Instagram client and monitor state in memory.
instagram_client = None
client_lock = threading.RLock()
state_lock = threading.RLock()
monitor_stop = threading.Event()
monitor_thread = None

state = {
    "logged_in": False,
    "username": None,
    "thread_id": "",
    "locked_name": "",
    "interval": 15,
    "current_name": "",
    "monitor_running": False,
    "logs": [],
    "planner": {
        "messages": [],
        "message_type": "random",
        "min_delay": 6,
        "max_delay": 7
    }
}


# -------------------------
# Logging
# -------------------------

def add_log(message):
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": str(message)
    }

    with state_lock:
        state["logs"].append(entry)
        state["logs"] = state["logs"][-200:]


# -------------------------
# Configuration storage
# -------------------------

def save_config():
    with state_lock:
        data = {
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"],
            "planner": state["planner"]
        }

    with open(CONFIG_FILE, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)


def load_config():
    if not os.path.exists(CONFIG_FILE):
        return

    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        with state_lock:
            state["thread_id"] = str(data.get("thread_id", ""))
            state["locked_name"] = str(data.get("locked_name", ""))
            state["interval"] = max(1, min(
                300, int(data.get("interval", 15))
            ))

            planner = data.get("planner", {})
            if isinstance(planner, dict):
                state["planner"].update(planner)

        add_log("Configuration loaded.")

    except Exception as error:
        add_log(f"Configuration load error: {error}")


# -------------------------
# Instagram client
# -------------------------

def get_client():
    with client_lock:
        if instagram_client is None:
            raise RuntimeError("Please log in to Instagram first.")

        return instagram_client


def valid_thread_id(value):
    value = str(value).strip()

    if not value.isdigit():
        return None

    number = int(value)
    return number if number > 0 else None


# -------------------------
# Homepage and health check
# -------------------------

@app.route("/")
def home():
    return render_template("index.html")


@app.route("/healthz")
def healthz():
    return jsonify({"status": "ok"})


# -------------------------
# Instagram login
# -------------------------

@app.route("/api/login", methods=["POST"])
def api_login():
    global instagram_client

    data = request.get_json(silent=True) or {}
    session_id = str(data.get("session_id", "")).strip()

    if not session_id:
        return jsonify({
            "success": False,
            "error": "Please enter your Instagram session ID."
        }), 400

    try:
        new_client = Client()
        new_client.login_by_sessionid(session_id)

        username = new_client.username or "Instagram user"

        with client_lock:
            instagram_client = new_client

        with state_lock:
            state["logged_in"] = True
            state["username"] = username

        add_log(f"Logged in as @{username}")

        return jsonify({
            "success": True,
            "username": username
        })

    except Exception as error:
        add_log(f"Instagram login failed: {error}")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 400


# -------------------------
# Instagram logout
# -------------------------

@app.route("/api/logout", methods=["POST"])
def api_logout():
    global instagram_client

    stop_monitor()

    with client_lock:
        instagram_client = None

    with state_lock:
        state["logged_in"] = False
        state["username"] = None
        state["current_name"] = ""

    add_log("Instagram account logged out.")

    return jsonify({"success": True})


# -------------------------
# Group configuration
# -------------------------

@app.route("/api/config", methods=["GET", "POST"])
def api_config():

    if request.method == "GET":
        with state_lock:
            return jsonify({
                "success": True,
                "thread_id": state["thread_id"],
                "locked_name": state["locked_name"],
                "interval": state["interval"],
                "current_name": state["current_name"]
            })

    data = request.get_json(silent=True) or {}

    thread_id = str(data.get("thread_id", "")).strip()
    locked_name = str(data.get("locked_name", "")).strip()

    try:
        interval = int(data.get("interval", 15))
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "error": "Interval must be a number."
        }), 400

    if interval < 1 or interval > 300:
        return jsonify({
            "success": False,
            "error": "Interval must be between 1 and 300 seconds."
        }), 400

    if thread_id and not valid_thread_id(thread_id):
        return jsonify({
            "success": False,
            "error": "Group Thread ID must contain digits only."
        }), 400

    with state_lock:
        state["thread_id"] = thread_id
        state["locked_name"] = locked_name
        state["interval"] = interval

    try:
        save_config()
    except OSError as error:
        return jsonify({
            "success": False,
            "error": f"Could not save settings: {error}"
        }), 500

    add_log("Group settings saved.")

    return jsonify({"success": True})


# -------------------------
# Message planner
# -------------------------

@app.route("/api/planner", methods=["GET", "POST"])
def api_planner():

    if request.method == "GET":
        with state_lock:
            return jsonify({
                "success": True,
                **state["planner"]
            })

    data = request.get_json(silent=True) or {}
    messages = data.get("messages", [])

    if not isinstance(messages, list):
        return jsonify({
            "success": False,
            "error": "Messages must be a list."
        }), 400

    messages = [
        str(message).strip()
        for message in messages
        if str(message).strip()
    ]

    message_type = data.get("message_type", "random")

    if message_type not in ("random", "sequential"):
        return jsonify({
            "success": False,
            "error": "Invalid message type."
        }), 400

    try:
        min_delay = int(data.get("min_delay", 6))
        max_delay = int(data.get("max_delay", 7))
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "error": "Delay values must be numbers."
        }), 400

    if min_delay < 1 or max_delay < min_delay or max_delay > 3600:
        return jsonify({
            "success": False,
            "error": "Check the minimum and maximum delay values."
        }), 400

    with state_lock:
        state["planner"] = {
            "messages": messages,
            "message_type": message_type,
            "min_delay": min_delay,
            "max_delay": max_delay
        }

    try:
        save_config()
    except OSError as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500

    add_log(f"Planner saved: {len(messages)} messages.")

    return jsonify({
        "success": True,
        "message_count": len(messages)
    })


# -------------------------
# Send one confirmed message
# -------------------------

@app.route("/api/send/one", methods=["POST"])
def api_send_one():
    data = request.get_json(silent=True) or {}

    thread_id = valid_thread_id(data.get("thread_id", ""))
    message = str(data.get("message", "")).strip()

    if not thread_id or not message:
        return jsonify({
            "success": False,
            "error": "A valid Group Thread ID and message are required."
        }), 400

    try:
        instagram = get_client()

        with client_lock:
            result = instagram.direct_send(
                message,
                thread_ids=[thread_id]
            )

        message_id = getattr(result, "id", "sent")
        add_log(f"Message sent to group {thread_id}.")

        return jsonify({
            "success": True,
            "message_id": str(message_id)
        })

    except Exception as error:
        add_log(f"Message sending failed: {error}")

        return jsonify({
            "success": False,
            "error": str(error)
        }), 400


# -------------------------
# Group title monitor
# -------------------------

def monitor_worker():
    add_log("Group monitor started.")

    try:
        while not monitor_stop.is_set():

            with state_lock:
                thread_id = state["thread_id"]
                locked_name = state["locked_name"]
                interval = state["interval"]

            numeric_id = valid_thread_id(thread_id)

            if not numeric_id or not locked_name:
                add_log("Enter and save a valid Thread ID and locked name.")
                break

            try:
                instagram = get_client()

                with client_lock:
                    thread = instagram.direct_thread(numeric_id)

                current_name = getattr(thread, "thread_title", "") or ""

                with state_lock:
                    state["current_name"] = current_name

                if current_name != locked_name:
                    with client_lock:
                        instagram.direct_thread_update_title(
                            numeric_id,
                            locked_name
                        )

                    add_log(f"Group name changed to: {locked_name}")

                if monitor_stop.wait(interval):
                    break

            except Exception as error:
                add_log(f"Monitor error: {error}")

                if monitor_stop.wait(10):
                    break

    finally:
        with state_lock:
            state["monitor_running"] = False

        add_log("Group monitor stopped.")


@app.route("/api/start", methods=["POST"])
def api_start():
    global monitor_thread

    try:
        get_client()
    except RuntimeError as error:
        return jsonify({
            "success": False,
            "error": str(error)
        }), 400

    with state_lock:
        numeric_id = valid_thread_id(state["thread_id"])

        if not numeric_id or not state["locked_name"]:
            return jsonify({
                "success": False,
                "error": "Save a valid Group Thread ID and locked name first."
            }), 400

        if state["monitor_running"]:
            return jsonify({
                "success": True,
                "message": "Monitor is already running."
            })

        if monitor_thread and monitor_thread.is_alive():
            return jsonify({
                "success": False,
                "error": "The previous monitor is still stopping. Try again shortly."
            }), 409

        state["monitor_running"] = True

    monitor_stop.clear()

    monitor_thread = threading.Thread(
        target=monitor_worker,
        daemon=True
    )
    monitor_thread.start()

    return jsonify({"success": True})


def stop_monitor():
    monitor_stop.set()

    with state_lock:
        state["monitor_running"] = False


@app.route("/api/stop", methods=["POST"])
def api_stop():
    stop_monitor()
    add_log("Monitor stop requested.")

    return jsonify({"success": True})


# -------------------------
# Dashboard state
# -------------------------

@app.route("/api/state", methods=["GET"])
def api_state():
    with state_lock:
        return jsonify({
            "success": True,
            "logged_in": state["logged_in"],
            "username": state["username"],
            "monitor_running": state["monitor_running"],
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"],
            "current_name": state["current_name"]
        })


# -------------------------
# Live logs
# -------------------------

@app.route("/api/logs", methods=["GET"])
def api_logs():
    with state_lock:
        return jsonify({
            "success": True,
            "logs": list(state["logs"])
        })


@app.route("/api/logs/clear", methods=["POST"])
def api_clear_logs():
    with state_lock:
        state["logs"] = []

    return jsonify({"success": True})


# -------------------------
# Start locally
# Render uses Gunicorn, not this block.
# -------------------------

load_config()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
        threaded=True
    )
