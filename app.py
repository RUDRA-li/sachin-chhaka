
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

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

DATA_FILE = Path(os.environ.get("CONFIG_FILE", "config.json"))
MAX_BATCH_SIZE = 5

state_lock = threading.RLock()
client_lock = threading.RLock()
monitor_lock = threading.Lock()
sender_lock = threading.Lock()

client = None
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
    "planner": {
        "messages": [],
        "message_type": "sequential",
        "min_delay": 6,
        "max_delay": 7
    },
    "logs": []
}


def log(message):
    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "message": str(message)
    }
    with state_lock:
        state["logs"].append(entry)
        state["logs"] = state["logs"][-150:]


def save_config():
    with state_lock:
        data = {
            "thread_id": state["thread_id"],
            "locked_name": state["locked_name"],
            "interval": state["interval"],
            "planner": state["planner"]
        }
    try:
        DATA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as exc:
        log(f"Could not save config: {exc}")


def load_config():
    if not DATA_FILE.exists():
        return
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        with state_lock:
            state["thread_id"] = str(data.get("thread_id", ""))
            state["locked_name"] = str(data.get("locked_name", ""))
            state["interval"] = int(data.get("interval", 15))
            state["planner"].update(data.get("planner", {}))
    except Exception as exc:
        logging.exception("Config load failed: %s", exc)


def get_client():
    with client_lock:
        return client


def stop_monitor():
    global monitor_thread
    monitor_stop.set()
    thread = monitor_thread
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=3)
    with state_lock:
        state["monitor_running"] = False


def stop_sender():
    global sender_thread
    sender_stop.set()
    thread = sender_thread
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=3)
    with state_lock:
        state["sender_running"] = False


def monitor_worker():
    log("Group monitor started.")
    try:
        while not monitor_stop.is_set():
            cl = get_client()
            with state_lock:
                thread_id = state["thread_id"].strip()
                locked_name = state["locked_name"]
                interval = max(5, min(300, int(state["interval"])))

            if not cl:
                log("Monitor stopped: Instagram is disconnected.")
                break
            if not thread_id or not locked_name:
                log("Monitor stopped: configure the group ID and locked name.")
                break

            try:
                with client_lock:
                    thread_info = cl.direct_thread(thread_id)

                current = getattr(thread_info, "thread_title", None) or ""
                with state_lock:
                    state["current_name"] = current or "—"

                if current and current != locked_name:
                    log(f"Group title changed to: {current}")
                    with client_lock:
                        cl.direct_thread_update_title(thread_id, locked_name)
                    log(f"Restored group title: {locked_name}")
                else:
                    log(f"Group title checked: {current or 'unnamed'}")

            except Exception as exc:
                log(f"Monitor error: {exc}")

            monitor_stop.wait(interval)
    finally:
        with state_lock:
            state["monitor_running"] = False
        log("Group monitor stopped.")


def sender_worker(messages, mode, min_delay, max_delay, thread_id):
    log(f"Confirmed batch started ({len(messages)} message(s)).")
    sent = 0
    try:
        cl = get_client()
        if not cl:
            log("Sender stopped: Instagram is disconnected.")
            return

        queue = list(messages)
        if mode == "random":
            random.shuffle(queue)

        for index, message in enumerate(queue):
            if sender_stop.is_set():
                log("Batch stopped by user.")
                break

            try:
                # Use the selected Instagram group thread.
                with client_lock:
                    cl.direct_send(message, thread_ids=[thread_id])
                sent += 1
                log(f"Sent {sent}/{len(queue)}: {message[:70]}")
            except Exception as exc:
                log(f"Send failed: {exc}")
                break

            if index < len(queue) - 1:
                delay = random.randint(min_delay, max_delay)
                log(f"Waiting {delay} seconds before the next message.")
                if sender_stop.wait(delay):
                    log("Batch stopped by user.")
                    break
    finally:
        with state_lock:
            state["sender_running"] = False
        log(f"Batch finished. Sent {sent}/{len(messages)}.")


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/health")
def health():
    return jsonify({"ok": True})


@app.post("/api/login")
def api_login():
    global client
    data = request.get_json(silent=True) or {}
    session_id = str(data.get("sessionid", "")).strip()
    if not session_id:
        return jsonify({"ok": False, "error": "Enter your session ID."}), 400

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

        log(f"Logged in as @{username}.")
        return jsonify({"ok": True, "account": username})
    except Exception as exc:
        with client_lock:
            client = None
        with state_lock:
            state["account"] = None
        log(f"Login failed: {exc}")
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/api/logout")
def api_logout():
    global client
    stop_monitor()
    stop_sender()
    with client_lock:
        client = None
    with state_lock:
        state["account"] = None
    log("Logged out.")
    return jsonify({"ok": True})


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
            raise ValueError("Interval must be between 1 and 300 seconds.")

        with state_lock:
            state["thread_id"] = str(data.get("thread_id", "")).strip()
            state["locked_name"] = str(data.get("locked_name", "")).strip()
            state["interval"] = interval
        save_config()
        log("Group settings saved.")
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/api/planner")
def api_save_planner():
    data = request.get_json(silent=True) or {}
    messages = [
        line.strip() for line in str(data.get("messages", "")).splitlines()
        if line.strip()
    ]
    mode = data.get("message_type", "sequential")
    if mode not in ("random", "sequential"):
        return jsonify({"ok": False, "error": "Invalid message order."}), 400

    try:
        min_delay = int(data.get("min_delay", 6))
        max_delay = int(data.get("max_delay", 7))
        if not (1 <= min_delay <= max_delay <= 3600):
            raise ValueError("Delays must be 1–3600 seconds, with minimum <= maximum.")

        with state_lock:
            state["planner"] = {
                "messages": messages,
                "message_type": mode,
                "min_delay": min_delay,
                "max_delay": max_delay
            }
        save_config()
        log(f"Planner saved ({len(messages)} message(s)).")
        return jsonify({"ok": True, "count": len(messages)})
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


@app.post("/api/send/start")
def api_send_start():
    global sender_thread

    data = request.get_json(silent=True) or {}
    messages = [
        str(item).strip() for item in data.get("messages", [])
        if str(item).strip()
    ]

    with state_lock:
        thread_id = state["thread_id"].strip()
        planner = dict(state["planner"])

    if not get_client():
        return jsonify({"ok": False, "error": "Log in first."}), 400
    if not thread_id:
        return jsonify({"ok": False, "error": "Save a group thread ID first."}), 400
    if not messages:
        return jsonify({"ok": False, "error": "There are no messages to send."}), 400
    if len(messages) > MAX_BATCH_SIZE:
        return jsonify({
            "ok": False,
            "error": f"A confirmed batch can contain at most {MAX_BATCH_SIZE} messages."
        }), 400

    mode = planner.get("message_type", "sequential")
    min_delay = int(planner.get("min_delay", 6))
    max_delay = int(planner.get("max_delay", 7))

    with sender_lock:
        if sender_thread and sender_thread.is_alive():
            return jsonify({"ok": False, "error": "A batch is already running."}), 409

        sender_stop.clear()
        with state_lock:
            state["sender_running"] = True

        sender_thread = threading.Thread(
            target=sender_worker,
            args=(messages, mode, min_delay, max_delay, thread_id),
            daemon=True
        )
        sender_thread.start()

    return jsonify({"ok": True, "count": len(messages)})


@app.post("/api/send/stop")
def api_send_stop():
    stop_sender()
    log("Sender stop requested.")
    return jsonify({"ok": True})


@app.post("/api/start")
def api_start():
    global monitor_thread
    if not get_client():
        return jsonify({"ok": False, "error": "Log in first."}), 400

    with state_lock:
        if not state["thread_id"] or not state["locked_name"]:
            return jsonify({"ok": False, "error": "Save the group settings first."}), 400

    with monitor_lock:
        if monitor_thread and monitor_thread.is_alive():
            return jsonify({"ok": False, "error": "Monitor is already running."}), 409
        monitor_stop.clear()
        with state_lock:
            state["monitor_running"] = True
        monitor_thread = threading.Thread(target=monitor_worker, daemon=True)
        monitor_thread.start()

    return jsonify({"ok": True})


@app.post("/api/stop")
def api_stop():
    stop_monitor()
    return jsonify({"ok": True})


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


@app.post("/api/logs/clear")
def api_clear_logs():
    with state_lock:
        state["logs"] = []
    return jsonify({"ok": True})


load_config()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
