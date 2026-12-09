
import os
import json
import random
import threading
import logging

from pathlib import Path
from datetime import datetime
from flask import Flask, render_template, request, jsonify

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

DATA_FILE = Path(os.environ.get("CONFIG_FILE", "config.json"))

state_lock = threading.RLock()
monitor_lock = threading.Lock()
sender_lock = threading.Lock()

monitor_thread = None
sender_thread = None

monitor_stop = threading.Event()
sender_stop = threading.Event()

state = {
    "account": None,
    "thread_id": "",
    "locked_name": "",
    "interval": 15,
    "current_name": "—",
    "monitor_running": False,
    "sender_running": False,
    "cycle": 0,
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
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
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
            state["interval"] = int(
                data.get("interval", 15)
            )
            state["planner"].update(
                data.get("planner", {})
            )

    except Exception as exc:
        logging.exception("Config load failed: %s", exc)


# -------------------------------
# STOP FUNCTIONS
# -------------------------------

def stop_monitor():
    global monitor_thread

    monitor_stop.set()
    thread = monitor_thread

    if (
        thread
        and thread.is_alive()
        and thread is not threading.current_thread()
    ):
        thread.join(timeout=3)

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
        thread.join(timeout=3)

    with state_lock:
        state["sender_running"] = False


# -------------------------------
# CONTINUOUS CYCLE PREVIEW
# -------------------------------

def sender_worker(messages, mode, min_delay, max_delay):
    cycle = 0

    log("Continuous cycle preview started.")

    try:
        while not sender_stop.is_set():

            cycle += 1

            with state_lock:
                state["cycle"] = cycle

            queue = list(messages)

            if mode == "random":
                random.shuffle(queue)

            log(f"Starting cycle #{cycle}")

            for index, message in enumerate(queue, start=1):

                if sender_stop.is_set():
                    break

                log(
                    f"Cycle {cycle}: "
                    f"Message {index}/{len(queue)} "
                    f"preview: {message[:80]}"
                )

                delay = random.randint(
                    min_delay,
                    max_delay
                )

                log(f"Next preview in {delay} seconds.")

                if sender_stop.wait(delay):
                    break

            if sender_stop.is_set():
                break

            log(f"Cycle #{cycle} completed.")

    finally:
        with state_lock:
            state["sender_running"] = False

        log(f"Continuous preview stopped at cycle #{cycle}.")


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
# CONFIG
# -------------------------------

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


@app.post("/api/config")
def api_save_config():
    data = request.get_json(silent=True) or {}

    try:
        interval = int(data.get("interval", 15))

        if not 1 <= interval <= 300:
            raise ValueError("Interval must be 1–300.")

        with state_lock:
            state["thread_id"] = str(
                data.get("thread_id", "")
            ).strip()

            state["locked_name"] = str(
                data.get("locked_name", "")
            ).strip()

            state["interval"] = interval

        save_config()
        log("Settings saved.")

        return jsonify({"ok": True})

    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# -------------------------------
# MESSAGE PLANNER
# -------------------------------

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

    mode = data.get("message_type", "sequential")

    if mode not in ("random", "sequential"):
        return jsonify({
            "ok": False,
            "error": "Invalid message order."
        }), 400

    try:
        min_delay = int(data.get("min_delay", 6))
        max_delay = int(data.get("max_delay", 7))

        if not 1 <= min_delay <= max_delay <= 3600:
            raise ValueError("Invalid delay range.")

        with state_lock:
            state["planner"] = {
                "messages": messages,
                "message_type": mode,
                "min_delay": min_delay,
                "max_delay": max_delay
            }

        save_config()
        log(f"Planner saved: {len(messages)} messages.")

        return jsonify({
            "ok": True,
            "count": len(messages)
        })

    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


# -------------------------------
# START CONTINUOUS CYCLES
# -------------------------------

@app.post("/api/send/start")
def api_send_start():
    global sender_thread

    with state_lock:
        planner = dict(state["planner"])
        messages = list(planner["messages"])

    if not messages:
        return jsonify({
            "ok": False,
            "error": "Add messages first."
        }), 400

    with sender_lock:

        if sender_thread and sender_thread.is_alive():
            return jsonify({
                "ok": False,
                "error": "Cycles are already running."
            }), 409

        sender_stop.clear()

        with state_lock:
            state["sender_running"] = True
            state["cycle"] = 0

        sender_thread = threading.Thread(
            target=sender_worker,
            args=(
                messages,
                planner["message_type"],
                int(planner["min_delay"]),
                int(planner["max_delay"])
            ),
            daemon=True
        )

        sender_thread.start()

    return jsonify({
        "ok": True,
        "message": "Continuous cycles started."
    })


# -------------------------------
# STOP CONTINUOUS CYCLES
# -------------------------------

@app.post("/api/send/stop")
def api_send_stop():
    stop_sender()
    log("Stop button pressed.")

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
            "sender_running": state["sender_running"],
            "cycle": state["cycle"],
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
# START APPLICATION
# -------------------------------

load_config()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
