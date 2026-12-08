import os
import json
import time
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
    "current_name": "Demo Group",
    "monitor_running": False,
    "sender_running": False,
    "planner": {
        "messages": [],
        "message_type": "sequential",
        "min_delay": 3,
        "max_delay": 10,
        "cycles": 5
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
        DATA_FILE.write_text(
            json.dumps(data, indent=2),
            encoding="utf-8"
        )
    except Exception as exc:
        log(f"Could not save config: {exc}")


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


# LOCAL SIMULATION ONLY
def sender_worker(messages, mode, min_delay,
                  max_delay, cycles, locked_name):

    simulated_count = 0

    try:
        log("Simulation started.")

        for cycle in range(1, cycles + 1):

            if sender_stop.is_set():
                break

            queue = list(messages)

            if mode == "random":
                random.shuffle(queue)

            # Simulate a batch of 5 or 6 message events.
            batch_size = min(
                len(queue),
                random.randint(5, 6)
            )

            queue = queue[:batch_size]

            log(f"Starting cycle {cycle}/{cycles}.")

            for index, message in enumerate(queue, 1):

                if sender_stop.is_set():
                    break

                simulated_count += 1

                log(
                    f"[DEMO] Cycle {cycle}: "
                    f"message event {index}/{batch_size}: "
                    f"{message[:70]}"
                )

                if index < batch_size:
                    delay = random.randint(
                        min_delay,
                        max_delay
                    )

                    log(
                        f"Next simulated event in {delay} seconds."
                    )

                    if sender_stop.wait(delay):
                        break

            if sender_stop.is_set():
                break

            # Simulate the group-title step.
            log(
                f"[DEMO] Cycle {cycle}: "
                f"group title would be checked/restored to "
                f"'{locked_name}'."
            )

            with state_lock:
                state["current_name"] = locked_name

            log(f"Cycle {cycle}/{cycles} completed.")

        log(
            f"Simulation finished. "
            f"{simulated_count} message events simulated."
        )

    finally:
        with state_lock:
            state["sender_running"] = False


@app.route("/")
def index():
    return render_template("index.html")


@app.get("/health")
def health():
    return jsonify({"ok": True})


@app.post("/api/login")
def api_login():
    # Demo login only; does not authenticate with Instagram.
    data = request.get_json(silent=True) or {}

    if not str(data.get("sessionid", "")).strip():
        return jsonify({
            "ok": False,
            "error": "Enter a demo session value."
        }), 400

    with state_lock:
        state["account"] = "Demo Account"

    log("Demo mode connected. No Instagram account is connected.")

    return jsonify({
        "ok": True,
        "account": "Demo Account"
    })


@app.post("/api/logout")
def api_logout():
    stop_monitor()
    stop_sender()

    with state_lock:
        state["account"] = None

    log("Demo mode disconnected.")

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
            raise ValueError(
                "Interval must be between 1 and 300 seconds."
            )

        with state_lock:
            state["thread_id"] = str(
                data.get("thread_id", "")
            ).strip()

            state["locked_name"] = str(
                data.get("locked_name", "")
            ).strip()

            state["interval"] = interval

        save_config()
        log("Demo group settings saved.")

        return jsonify({"ok": True})

    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


@app.post("/api/planner")
def api_save_planner():
    data = request.get_json(silent=True) or {}

    messages = [
        line.strip()
        for line in str(data.get("messages", "")).splitlines()
        if line.strip()
    ]

    mode = data.get("message_type", "sequential")

    if mode not in ("random", "sequential"):
        return jsonify({
            "ok": False,
            "error": "Invalid message order."
        }), 400

    try:
        min_delay = int(data.get("min_delay", 3))
        max_delay = int(data.get("max_delay", 10))
        cycles = int(data.get("cycles", 5))

        if not (1 <= min_delay <= max_delay <= 3600):
            raise ValueError("Invalid delay range.")

        if not 1 <= cycles <= 20:
            raise ValueError(
                "Demo cycles must be between 1 and 20."
            )

        if not messages:
            raise ValueError("Add at least one demo message.")

        with state_lock:
            state["planner"] = {
                "messages": messages,
                "message_type": mode,
                "min_delay": min_delay,
                "max_delay": max_delay,
                "cycles": cycles
            }

        save_config()
        log(f"Demo planner saved. Cycles: {cycles}")

        return jsonify({
            "ok": True,
            "count": len(messages),
            "cycles": cycles
        })

    except Exception as exc:
        return jsonify({
            "ok": False,
            "error": str(exc)
        }), 400


@app.post("/api/send/start")
def api_send_start():
    global sender_thread

    data = request.get_json(silent=True) or {}
    supplied_messages = data.get("messages")

    if isinstance(supplied_messages, list):
        messages = [
            str(item).strip()
            for item in supplied_messages
            if str(item).strip()
        ]
    else:
        with state_lock:
            messages = list(state["planner"]["messages"])

    with state_lock:
        planner = dict(state["planner"])
        locked_name = state["locked_name"]

    if not messages:
        return jsonify({
            "ok": False,
            "error": "There are no demo messages."
        }), 400

    if len(messages) < 5:
        return jsonify({
            "ok": False,
            "error": "Add at least 5 messages for a complete cycle."
        }), 400

    with sender_lock:
        if sender_thread and sender_thread.is_alive():
            return jsonify({
                "ok": False,
                "error": "Simulation is already running."
            }), 409

        sender_stop.clear()

        with state_lock:
            state["sender_running"] = True

        sender_thread = threading.Thread(
            target=sender_worker,
            args=(
                messages,
                planner["message_type"],
                int(planner["min_delay"]),
                int(planner["max_delay"]),
                int(planner["cycles"]),
                locked_name or "Demo Group"
            ),
            daemon=True
        )

        sender_thread.start()

    return jsonify({
        "ok": True,
        "mode": "simulation",
        "cycles": planner["cycles"]
    })


@app.post("/api/send/stop")
def api_send_stop():
    stop_sender()
    log("Simulation stop requested.")

    return jsonify({"ok": True})


@app.post("/api/start")
def api_start():
    global monitor_thread

    with state_lock:
        if not state["locked_name"]:
            return jsonify({
                "ok": False,
                "error": "Save a demo group name first."
            }), 400

    with monitor_lock:
        if monitor_thread and monitor_thread.is_alive():
            return jsonify({
                "ok": False,
                "error": "Demo monitor is already running."
            }), 409

        monitor_stop.clear()

        with state_lock:
            state["monitor_running"] = True

        def demo_monitor():
            log("Demo group monitor started.")

            try:
                while not monitor_stop.is_set():
                    with state_lock:
                        name = state["locked_name"]
                        interval = state["interval"]

                    log(
                        f"[DEMO] Group title check: {name}"
                    )

                    monitor_stop.wait(interval)

            finally:
                with state_lock:
                    state["monitor_running"] = False

                log("Demo group monitor stopped.")

        monitor_thread = threading.Thread(
            target=demo_monitor,
            daemon=True
        )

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
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )
