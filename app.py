
import os
import json
import random
import threading
import logging

from pathlib import Path
from datetime import datetime

from flask import Flask, render_template, request, jsonify
from instagrapi import Client

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

DATA_FILE = Path(os.environ.get("CONFIG_FILE", "config.json"))

state_lock = threading.RLock()
client_lock = threading.RLock()
monitor_lock = threading.Lock()

client = None
monitor_thread = None
monitor_stop = threading.Event()

state = {
    "account": None,
    "thread_id": "",
    "locked_name": "",
    "interval": 15,
    "current_name": "—",
    "monitor_running": False,
    "planner": {
        "messages": [],
        "message_type": "sequential",
        "min_delay": 6,
        "max_delay": 7
    },
    "logs": []
}


# -------------------------------
# LOGGING
# -------------------------------

def log(message):
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": str(message)
    }

    with state_lock:
        state["logs"].append(entry)
        state["logs"] = state["logs"][-150:]


# -------------------------------
# CONFIGURATION
# -------------------------------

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
            json.dumps(data, indent=2),
            encoding="utf-8"
        )
    except Exception as exc:
        log(f"Config save error: {exc}")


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

            state["interval"] = max(
                5,
                min(300, int(data.get("interval", 15)))
            )

            planner = data.get("planner", {})

            if isinstance(planner, dict):
                state["planner"].update(planner)

    except Exception as exc:
        logging.exception("Config loading error: %s", exc)


# -------------------------------
# INSTAGRAM CLIENT
# -------------------------------

def get_client():
    with client_lock:
        return client


# -------------------------------
# GROUP MONITOR
# -------------------------------

def stop_monitor():
    monitor_stop.set()

    thread = monitor_thread

    if (
        thread
        and thread.is_alive()
        and thread != threading.current_thread()
    ):
        thread.join(timeout=3)

    with state_lock:
        state["monitor_running"] = False


def monitor_worker():
    log("Group monitor started.")

    try:
        while not monitor_stop.is_set():

            cl = get_client()

            with state_lock:
                thread_id = state["thread_id"].strip()
                locked_name = state["locked_name"]
                interval = state["interval"]

            if not cl or not thread_id or not locked_name:
                break

            try:
                with client_lock:
                    thread_info = cl.direct_thread(
                        int(thread_id)
                    )

                current = (
                    getattr(thread_info, "thread_title", None)
                    or ""
                )

                with state_lock:
                    state["current_name"] = current or "—"

                if current and current != locked_name:
                    log(f"Group title changed: {current}")

                    with client_lock:
                        cl.direct_thread_update_title(
                            int(thread_id),
                            locked_name
                        )

                    log(f"Restored title: {locked_name}")

                else:
                    log(f"Group title checked: {current or 'unnamed'}")

            except Exception as exc:
                log(f"Monitor error: {exc}")

            monitor_stop.wait(interval)

    finally:
        with state_lock:
            state["monitor_running"] = False

        log("Group monitor stopped.")


# -------------------------------
# HOME
# -------------------------------

@app.route("/")
def index():
    return render_template("index.html")


@app.get("/health")
def health():
    return jsonify({"ok": True})


# -------------------------------
# INSTAGRAM LOGIN
# -------------------------------

@app.post("/api/login")
def api_login():
    global client

    data = request.get_json(silent=True) or {}

    session_id = str(
        data.get("sessionid", "")
    ).strip()

    if not session_id:
        return jsonify({
            "ok": False,
            "error": "Enter your Instagram session ID."
        }), 400

    stop_monitor()

    try:
        new_client = Client()

        new_client.login_by_sessionid(session_id)

        username = new_client.username or "Connected"

        with client_lock:
            client = new_client

        with state_lock:
            state["account"] = username

        log(f"Instagram connected: @{username}")

        return jsonify({
            "ok": True,
            "account": username
        })

    except Exception as exc:
        with client_lock:
            client = None

        with state_lock:
            state["account"] = None

        log(f"Login failed: {exc}")

        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# -------------------------------
# LOGOUT
# -------------------------------

@app.post("/api/logout")
def api_logout():
    global client

    stop_monitor()

    with client_lock:
        client = None

    with state_lock:
        state["account"] = None

    log("Instagram disconnected.")

    return jsonify({"ok": True})


# -------------------------------
# LOAD INSTAGRAM CONVERSATIONS
# -------------------------------

@app.get("/api/threads")
def api_threads():
    cl = get_client()

    if not cl:
        return jsonify({
            "ok": False,
            "error": "Log in first."
        }), 401

    try:
        with client_lock:
            threads = cl.direct_threads(amount=30)

        results = []

        for thread in threads:
            results.append({
                "id": str(thread.id),
                "title": (
                    getattr(thread, "thread_title", None)
                    or "Instagram conversation"
                )
            })

        return jsonify({
            "ok": True,
            "threads": results
        })

    except Exception as exc:
        log(f"Conversation loading error: {exc}")

        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# -------------------------------
# SAVE GROUP SETTINGS
# -------------------------------

@app.post("/api/config")
def api_save_config():
    data = request.get_json(silent=True) or {}

    try:
        thread_id = str(
            data.get("thread_id", "")
        ).strip()

        locked_name = str(
            data.get("locked_name", "")
        ).strip()

        interval = int(
            data.get("interval", 15)
        )

        if not 5 <= interval <= 300:
            raise ValueError("Interval must be 5–300 seconds.")

        if thread_id and not thread_id.isdigit():
            raise ValueError("Invalid Instagram conversation ID.")

        with state_lock:
            state["thread_id"] = thread_id
            state["locked_name"] = locked_name
            state["interval"] = interval

        save_config()
        log("Group settings saved.")

        return jsonify({"ok": True})

    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


@app.get("/api/config")
def api_get_config():
    with state_lock:
        return jsonify({
            "ok": True,
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"]
        })


# -------------------------------
# SEND ONE REAL INSTAGRAM MESSAGE
# -------------------------------

@app.post("/api/send/one")
def api_send_one():
    data = request.get_json(silent=True) or {}

    message = str(
        data.get("message", "")
    ).strip()

    supplied_thread = str(
        data.get("thread_id", "")
    ).strip()

    with state_lock:
        thread_id = supplied_thread or state["thread_id"]

    cl = get_client()

    if not cl:
        return jsonify({
            "ok": False,
            "error": "Log in first."
        }), 401

    if not thread_id or not thread_id.isdigit():
        return jsonify({
            "ok": False,
            "error": "Select a valid Instagram conversation."
        }), 400

    if not message:
        return jsonify({
            "ok": False,
            "error": "Message cannot be empty."
        }), 400

    try:
        with client_lock:
            result = cl.direct_send(
                message,
                thread_ids=[int(thread_id)]
            )

        message_id = getattr(result, "id", None)

        log(
            f"Message sent to conversation {thread_id}. "
            f"ID: {message_id}"
        )

        return jsonify({
            "ok": True,
            "message": "Instagram accepted the message.",
            "message_id": str(message_id) if message_id else None
        })

    except Exception as exc:
        log(f"Message sending failed: {exc}")

        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# -------------------------------
# GROUP TITLE MONITOR START
# -------------------------------

@app.post("/api/start")
def api_start():
    global monitor_thread

    if not get_client():
        return jsonify({
            "ok": False,
            "error": "Log in first."
        }), 401

    with state_lock:
        if not state["thread_id"] or not state["locked_name"]:
            return jsonify({
                "ok": False,
                "error": "Save group ID and locked name first."
            }), 400

    with monitor_lock:
        if monitor_thread and monitor_thread.is_alive():
            return jsonify({
                "ok": False,
                "error": "Monitor already running."
            }), 409

        monitor_stop.clear()

        with state_lock:
            state["monitor_running"] = True

        monitor_thread = threading.Thread(
            target=monitor_worker,
            daemon=True
        )

        monitor_thread.start()

    return jsonify({"ok": True})


# -------------------------------
# GROUP TITLE MONITOR STOP
# -------------------------------

@app.post("/api/stop")
def api_stop():
    stop_monitor()
    return jsonify({"ok": True})


# -------------------------------
# LIVE STATE
# -------------------------------

@app.get("/api/state")
def api_state():
    with state_lock:
        return jsonify({
            "ok": True,
            "account": state["account"],
            "current_name": state["current_name"],
            "monitor_running": state["monitor_running"],
            "logs": list(state["logs"])
        })


# -------------------------------
# CLEAR LOGS
# -------------------------------

@app.post("/api/logs/clear")
def api_clear_logs():
    with state_lock:
        state["logs"] = []

    return jsonify({"ok": True})


# -------------------------------
# RUN
# -------------------------------

load_config()

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        threaded=True
    )
