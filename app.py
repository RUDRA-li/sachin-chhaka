
import os
import secrets
import logging
import threading
import time

from flask import (
    Flask, render_template, request,
    jsonify, session
)
from instagrapi import Client

# ==========================================
# CONFIGURATION
# ==========================================

app = Flask(__name__)

secret_key = os.environ.get("SECRET_KEY")

if not secret_key and os.environ.get("RENDER") == "true":
    raise RuntimeError("SECRET_KEY must be configured on Render.")

app.secret_key = secret_key or secrets.token_hex(32)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("RENDER") == "true",
    PERMANENT_SESSION_LIFETIME=3600 * 24,
    MAX_CONTENT_LENGTH=16 * 1024
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("insta_bot")

# ==========================================
# CLIENT STORAGE
# ==========================================

clients = {}
clients_lock = threading.RLock()

# Basic in-memory login rate limiting
login_attempts = {}
attempts_lock = threading.Lock()

MAX_ATTEMPTS = 5
ATTEMPT_WINDOW = 300


# ==========================================
# HELPERS
# ==========================================

def get_client():
    client_id = session.get("client_id")

    if not client_id:
        return None

    with clients_lock:
        return clients.get(client_id)


def json_error(message, status=400):
    return jsonify({
        "success": False,
        "message": message
    }), status


def login_allowed():
    key = request.remote_addr or "unknown"
    now = time.time()

    with attempts_lock:
        attempts = [
            timestamp
            for timestamp in login_attempts.get(key, [])
            if now - timestamp < ATTEMPT_WINDOW
        ]

        if len(attempts) >= MAX_ATTEMPTS:
            login_attempts[key] = attempts
            return False

        attempts.append(now)
        login_attempts[key] = attempts

    return True


def remove_client():
    client_id = session.get("client_id")

    if client_id:
        with clients_lock:
            clients.pop(client_id, None)


# ==========================================
# DASHBOARD
# ==========================================

@app.route("/")
def home():
    return render_template("index.html")


# ==========================================
# LOGIN
# ==========================================

@app.route("/api/login", methods=["POST"])
def instagram_login():

    if not login_allowed():
        return json_error(
            "Too many login attempts. Try again later.",
            429
        )

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return json_error("Invalid request data.")

    session_id = data.get("sessionid", "")

    if not isinstance(session_id, str):
        return json_error("Invalid session value.")

    session_id = session_id.strip()

    if not session_id or len(session_id) > 4096:
        return json_error("Please enter a valid session value.")

    # Do not log or expose session credentials.
    # Session-based authentication uses a third-party
    # library and is not an official Meta integration.

    return json_error(
        "Direct Instagram session-cookie authentication "
        "is not enabled in this secure backend. "
        "Use an officially supported authentication flow.",
        501
    )


# ==========================================
# ACCOUNT STATUS
# ==========================================

@app.route("/api/status", methods=["GET"])
def instagram_status():

    active_client = get_client()

    if not active_client:
        return jsonify({
            "success": True,
            "logged_in": False,
            "username": None
        })

    return jsonify({
        "success": True,
        "logged_in": True,
        "username": active_client["username"]
    })


# ==========================================
# LOGOUT
# ==========================================

@app.route("/api/logout", methods=["POST"])
def instagram_logout():

    remove_client()
    session.clear()

    return jsonify({
        "success": True,
        "message": "Account disconnected."
    })


# ==========================================
# PLANNER VALIDATION
# ==========================================

@app.route("/api/planner/validate", methods=["POST"])
def validate_planner():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return json_error("Invalid planner data.")

    try:
        min_delay = float(data.get("minDelay", 0))
        max_delay = float(data.get("maxDelay", 0))
    except (TypeError, ValueError):
        return json_error("Delay values must be numbers.")

    if min_delay < 1 or max_delay < min_delay:
        return json_error("Invalid minimum or maximum delay.")

    if max_delay > 86400:
        return json_error("Maximum delay cannot exceed 24 hours.")

    return jsonify({
        "success": True,
        "message": "Planner settings are valid.",
        "minDelay": min_delay,
        "maxDelay": max_delay
    })


# ==========================================
# HEALTH CHECK
# ==========================================

@app.route("/health", methods=["GET"])
def health():

    return jsonify({
        "success": True,
        "status": "online",
        "app": "INSTA BOT"
    })


# ==========================================
# ERROR HANDLERS
# ==========================================

@app.errorhandler(404)
def not_found(error):
    return json_error("Endpoint not found.", 404)


@app.errorhandler(413)
def request_too_large(error):
    return json_error("Request is too large.", 413)


@app.errorhandler(500)
def server_error(error):

    logger.exception("Internal server error")

    return json_error(
        "Internal server error.",
        500
    )


# ==========================================
# LOCAL DEVELOPMENT
# ==========================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
        threaded=True
    )
