
import os
import json
import time
import random
import threading
import logging

from pathlib import Path
from datetime import datetime

from flask import Flask, render_template, request, jsonify
from instagrapi import Client


# ==========================================
# FLASK CONFIGURATION
# ==========================================

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

DATA_FILE = Path(os.environ.get("CONFIG_FILE", "config.json"))

MAX_BATCH_SIZE = 5
MIN_MONITOR_INTERVAL = 10
MAX_MONITOR_INTERVAL = 300


# ==========================================
# LOCKS AND THREADS
# ==========================================

state_lock = threading.RLock()
client_lock = threading.RLock()

monitor_lock = threading.Lock()
sender_lock = threading.Lock()

client = None

monitor_thread = None
sender_thread = None

monitor_stop = threading.Event()
sender_stop = threading.Event()


# ==========================================
# APPLICATION STATE
# ==========================================

state = {
    "account": None,

    "thread_id": "",
    "locked_name": "",
    "interval": 15,

    "current_name": "—",

    "monitor_running": False,
    "sender_running": False,

    "planner": {
        "messages": [],
        "message_type": "sequential",
        "min_delay": 6,
        "max_delay": 7
    },

    "logs": []
}


# ==========================================
# LOGGING
# ==========================================

def log(message):

    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": str(message)
    }

    with state_lock:
        state["logs"].append(entry)
        state["logs"] = state["logs"][-150:]

    logging.info(message)


# ==========================================
# CONFIGURATION
# ==========================================

def save_config():

    with state_lock:

        data = {
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"],
            "planner": state["planner"]
        }

    try:

        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)

        DATA_FILE.write_text(
            json.dumps(data, indent=2),
            encoding="utf-8"
        )

    except Exception as exc:

        log(f"Configuration save error: {exc}")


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
                data.get("interval", 15)
            )

            planner = data.get("planner", {})

            if isinstance(planner, dict):

                state["planner"].update(planner)

    except Exception as exc:

        logging.exception("Configuration load failed: %s", exc)


# ==========================================
# CLIENT HELPER
# ==========================================

def get_client():

    with client_lock:
        return client


# ==========================================
# STOP FUNCTIONS
# ==========================================

def stop_monitor():

    global monitor_thread

    monitor_stop.set()

    thread = monitor_thread

    if (
        thread
        and thread.is_alive()
        and thread is not threading.current_thread()
    ):

        thread.join(timeout=5)

    with state_lock:
        state["monitor_running"] = False


def stop_sender():

    global sender_thread

    sender_stop.set()

    thread = sender_thread

    if (
        thread
        and thread.is_alive()
        and thread is not threading.current_thread()
    ):

        thread.join(timeout=5)

    with state_lock:
        state["sender_running"] = False


# ==========================================
# CONTINUOUS GROUP NAME MONITOR
# ==========================================

def monitor_worker():

    log("Group name monitor started.")

    try:

        while not monitor_stop.is_set():

            cl = get_client()

            with state_lock:

                raw_thread_id = state["thread_id"].strip()

                locked_name = state["locked_name"].strip()

                interval = max(
                    MIN_MONITOR_INTERVAL,
                    min(
                        MAX_MONITOR_INTERVAL,
                        int(state["interval"])
                    )
                )

            if not cl:

                log("Monitor stopped: Instagram disconnected.")
                break

            if not raw_thread_id or not locked_name:

                log("Monitor stopped: group settings are missing.")
                break

            try:

                thread_id = int(raw_thread_id)

                # Fetch current group information.
                with client_lock:

                    thread = cl.direct_thread(
                        thread_id,
                        amount=1
                    )

                current_name = (
                    getattr(thread, "thread_title", None) or ""
                )

                with state_lock:

                    state["current_name"] = (
                        current_name or "Unnamed group"
                    )

                log(
                    f"Checked group name: "
                    f"{current_name or 'Unnamed group'}"
                )

                # Compare with configured title.
                if current_name != locked_name:

                    log(
                        f"Name mismatch detected. "
                        f"Target: {locked_name}"
                    )

                    with client_lock:

                        success = cl.direct_thread_update_title(
                            thread_id,
                            locked_name
                        )

                    if not success:

                        log(
                            "ERROR: Instagram did not confirm "
                            "the title update."
                        )

                    else:

                        # Verify the title after updating.
                        with client_lock:

                            updated_thread = cl.direct_thread(
                                thread_id,
                                amount=1
                            )

                        verified_name = (
                            getattr(
                                updated_thread,
                                "thread_title",
                                None
                            ) or ""
                        )

                        with state_lock:

                            state["current_name"] = (
                                verified_name or "Unnamed group"
                            )

                        if verified_name == locked_name:

                            log(
                                f"SUCCESS: Group name restored "
                                f"to {locked_name}"
                            )

                        else:

                            log(
                                f"WARNING: Update was not verified. "
                                f"Current name: {verified_name}"
                            )

            except ValueError:

                log(
                    "ERROR: Group Thread ID must be numeric."
                )

                break

            except Exception as exc:

                log(
                    f"GROUP MONITOR ERROR: "
                    f"{type(exc).__name__}: {exc}"
                )

            # Wait without blocking the Stop button.
            monitor_stop.wait(interval)

    finally:

        with state_lock:
            state["monitor_running"] = False

        log("Group name monitor stopped.")


# ==========================================
# CONFIRMED MESSAGE BATCH WORKER
# ==========================================

def sender_worker(
    messages,
    mode,
    min_delay,
    max_delay,
    thread_id
):

    log(
        f"Confirmed batch started: "
        f"{len(messages)} message(s)."
    )

    sent = 0

    try:

        cl = get_client()

        if not cl:

            log("Sender stopped: Instagram disconnected.")
            return

        queue = list(messages)

        if mode == "random":

            random.shuffle(queue)

        for index, message in enumerate(queue):

            if sender_stop.is_set():

                log("Sender stopped by user.")
                break

            try:

                with client_lock:

                    cl.direct_send(
                        message,
                        thread_ids=[thread_id]
                    )

                sent += 1

                log(
                    f"Sent {sent}/{len(queue)}: "
                    f"{message[:70]}"
                )

            except Exception as exc:

                log(f"Message sending error: {exc}")
                break

            if index < len(queue) - 1:

                delay = random.randint(
                    min_delay,
                    max_delay
                )

                log(
                    f"Waiting {delay} seconds "
                    f"before the next message."
                )

                if sender_stop.wait(delay):

                    log("Sender stopped by user.")
                    break

    finally:

        with state_lock:
            state["sender_running"] = False

        log(
            f"Batch finished. "
            f"Sent {sent}/{len(messages)}."
        )


# ==========================================
# HOME PAGE
# ==========================================

@app.route("/")
def index():

    return render_template("index.html")


# ==========================================
# HEALTH CHECK
# ==========================================

@app.route("/health")
def health():

    return jsonify({
        "ok": True,
        "status": "running"
    })


# ==========================================
# INSTAGRAM LOGIN
# ==========================================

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
    stop_sender()

    try:

        new_client = Client()

        new_client.login_by_sessionid(session_id)

        username = new_client.username or "Connected"

        with client_lock:
            client = new_client

        with state_lock:
            state["account"] = username

        log(f"Instagram connected as @{username}.")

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


# ==========================================
# LOGOUT
# ==========================================

@app.post("/api/logout")
def api_logout():

    global client

    stop_monitor()
    stop_sender()

    with client_lock:
        client = None

    with state_lock:
        state["account"] = None

    log("Instagram logged out.")

    return jsonify({
        "ok": True
    })


# ==========================================
# GET GROUP CONFIGURATION
# ==========================================

@app.get("/api/config")
def api_get_config():

    with state_lock:

        return jsonify({
            "ok": True,

            "thread_id": state["thread_id"],

            "locked_name": state["locked_name"],

            "interval": state["interval"],

            "planner": state["planner"]
        })


# ==========================================
# SAVE GROUP CONFIGURATION
# ==========================================

@app.post("/api/config")
def api_save_config():

    data = request.get_json(silent=True) or {}

    try:

        interval = int(
            data.get("interval", 15)
        )

        if not 1 <= interval <= 300:

            raise ValueError(
                "Interval must be between 1 and 300 seconds."
            )

        thread_id = str(
            data.get("thread_id", "")
        ).strip()

        locked_name = str(
            data.get("locked_name", "")
        ).strip()

        with state_lock:

            state["thread_id"] = thread_id

            state["locked_name"] = locked_name

            state["interval"] = interval

        save_config()

        log("Group settings saved.")

        return jsonify({
            "ok": True
        })

    except Exception as exc:

        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# ==========================================
# SAVE MESSAGE PLANNER
# ==========================================

@app.post("/api/planner")
def api_save_planner():

    data = request.get_json(silent=True) or {}

    messages = [
        line.strip()
        for line in str(
            data.get("messages", "")
        ).splitlines()
        if line.strip()
    ]

    mode = data.get(
        "message_type",
        "sequential"
    )

    if mode not in ("random", "sequential"):

        return jsonify({
            "ok": False,
            "error": "Invalid message order."
        }), 400

    try:

        min_delay = int(
            data.get("min_delay", 6)
        )

        max_delay = int(
            data.get("max_delay", 7)
        )

        if not (
            1 <= min_delay <= max_delay <= 3600
        ):

            raise ValueError(
                "Delays must be between 1 and 3600 seconds."
            )

        with state_lock:

            state["planner"] = {

                "messages": messages,

                "message_type": mode,

                "min_delay": min_delay,

                "max_delay": max_delay

            }

        save_config()

        log(
            f"Planner saved: {len(messages)} message(s)."
        )

        return jsonify({
            "ok": True,
            "count": len(messages)
        })

    except Exception as exc:

        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# ==========================================
# START CONFIRMED MESSAGE BATCH
# ==========================================

@app.post("/api/send/start")
def api_send_start():

    global sender_thread

    data = request.get_json(silent=True) or {}

    messages = [
        str(item).strip()
        for item in data.get("messages", [])
        if str(item).strip()
    ]

    with state_lock:

        thread_id = state["thread_id"].strip()

        planner = dict(state["planner"])

    if not get_client():

        return jsonify({
            "ok": False,
            "error": "Log in first."
        }), 400

    if not thread_id:

        return jsonify({
            "ok": False,
            "error": "Save the group Thread ID first."
        }), 400

    if not messages:

        return jsonify({
            "ok": False,
            "error": "No messages provided."
        }), 400

    if len(messages) > MAX_BATCH_SIZE:

        return jsonify({
            "ok": False,
            "error": (
                f"Maximum {MAX_BATCH_SIZE} messages "
                "per confirmed batch."
            )
        }), 400

    try:

        numeric_thread_id = int(thread_id)

    except ValueError:

        return jsonify({
            "ok": False,
            "error": "Group Thread ID must be numeric."
        }), 400

    mode = planner.get(
        "message_type",
        "sequential"
    )

    min_delay = int(
        planner.get("min_delay", 6)
    )

    max_delay = int(
        planner.get("max_delay", 7)
    )

    with sender_lock:

        if sender_thread and sender_thread.is_alive():

            return jsonify({
                "ok": False,
                "error": "A batch is already running."
            }), 409

        sender_stop.clear()

        with state_lock:
            state["sender_running"] = True

        sender_thread = threading.Thread(

            target=sender_worker,

            args=(
                messages,
                mode,
                min_delay,
                max_delay,
                numeric_thread_id
            ),

            daemon=True,

            name="InstagramBatchSender"
        )

        sender_thread.start()

    return jsonify({
        "ok": True,
        "count": len(messages)
    })


# ==========================================
# STOP MESSAGE SENDER
# ==========================================

@app.post("/api/send/stop")
def api_send_stop():

    stop_sender()

    log("Sender stop requested.")

    return jsonify({
        "ok": True
    })


# ==========================================
# START GROUP MONITOR
# ==========================================

@app.post("/api/start")
def api_start():

    global monitor_thread

    if not get_client():

        return jsonify({
            "ok": False,
            "error": "Please log in first."
        }), 400

    with state_lock:

        thread_id = state["thread_id"].strip()

        locked_name = state["locked_name"].strip()

    if not thread_id or not locked_name:

        return jsonify({
            "ok": False,
            "error": "Save the group Thread ID and locked name first."
        }), 400

    try:

        int(thread_id)

    except ValueError:

        return jsonify({
            "ok": False,
            "error": "Group Thread ID must be numeric."
        }), 400

    with monitor_lock:

        if monitor_thread and monitor_thread.is_alive():

            return jsonify({
                "ok": False,
                "error": "Group monitor is already running."
            }), 409

        monitor_stop.clear()

        with state_lock:
            state["monitor_running"] = True

        monitor_thread = threading.Thread(

            target=monitor_worker,

            daemon=True,

            name="InstagramGroupMonitor"
        )

        monitor_thread.start()

    return jsonify({
        "ok": True
    })


# ==========================================
# STOP GROUP MONITOR
# ==========================================

@app.post("/api/stop")
def api_stop():

    stop_monitor()

    return jsonify({
        "ok": True
    })


# ==========================================
# DASHBOARD STATE
# ==========================================

@app.get("/api/state")
def api_state():

    with state_lock:

        return jsonify({

            "ok": True,

            "account": state["account"],

            "current_name": state["current_name"],

            "monitor_running": state["monitor_running"],

            "sender_running": state["sender_running"],

            "logs": list(state["logs"])

        })


# ==========================================
# CLEAR LOGS
# ==========================================

@app.post("/api/logs/clear")
def api_clear_logs():

    with state_lock:

        state["logs"] = []

    return jsonify({
        "ok": True
    })


# ==========================================
# ERROR HANDLERS
# ==========================================

@app.errorhandler(404)
def not_found(error):

    return jsonify({
        "ok": False,
        "error": "API endpoint not found."
    }), 404


@app.errorhandler(413)
def request_too_large(error):

    return jsonify({
        "ok": False,
        "error": "Request is too large."
    }), 413


# ==========================================
# LOAD SAVED CONFIGURATION
# ==========================================

load_config()


# ==========================================
# RUN APPLICATION
# ==========================================

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s"
    )

    print("=" * 45)
    print("          INSTA BOT DASHBOARD")
    print("=" * 45)
    print("Server: http://127.0.0.1:5000")
    print("Press CTRL+C to stop the server.")
    print("=" * 45)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        threaded=True
    )
