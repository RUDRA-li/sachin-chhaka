
import os
import secrets
import logging
import threading

from flask import Flask, render_template, request, jsonify, session
from instagrapi import Client

# --------------------------------------------------
# APP CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)

app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("RENDER") == "true",
    MAX_CONTENT_LENGTH=16 * 1024
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("insta_bot")

# In-memory client storage.
# Use one Gunicorn worker with this configuration.
clients = {}
clients_lock = threading.Lock()


# --------------------------------------------------
# HELPERS
# --------------------------------------------------

def get_client():
    client_id = session.get("client_id")

    if not client_id:
        return None

    with clients_lock:
        return clients.get(client_id)


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")


# --------------------------------------------------
# INSTAGRAM SESSION ID LOGIN
# --------------------------------------------------

@app.route("/api/login", methods=["POST"])
def instagram_login():
    data = request.get_json(silent=True) or {}

    session_id = data.get("sessionid", "")

    if not isinstance(session_id, str):
        return jsonify({
            "success": False,
            "message": "Invalid Session ID."
        }), 400

    session_id = session_id.strip()

    if not session_id or len(session_id) > 4096:
        return jsonify({
            "success": False,
            "message": "Please enter a valid Session ID."
        }), 400

    try:
        ig = Client()

        # Authenticate using the supplied session ID.
        ig.login_by_sessionid(session_id)

        account = ig.account_info()

        if not account:
            raise ValueError("Account verification failed")

        username = account.username

        old_client_id = session.get("client_id")

        with clients_lock:
            if old_client_id:
                clients.pop(old_client_id, None)

            client_id = secrets.token_urlsafe(24)

            clients[client_id] = {
                "client": ig,
                "username": username
            }

        session.clear()
        session["client_id"] = client_id

        logger.info("Instagram account connected: %s", username)

        return jsonify({
            "success": True,
            "message": "Instagram login successful.",
            "username": username
        })

    except Exception:
        logger.warning("Instagram authentication failed")

        return jsonify({
            "success": False,
            "message": (
                "Login failed. Check your Session ID "
                "or Instagram session validity."
            )
        }), 401


# --------------------------------------------------
# ACCOUNT STATUS
# --------------------------------------------------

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


# --------------------------------------------------
# INSTAGRAM LOGOUT
# --------------------------------------------------

@app.route("/api/logout", methods=["POST"])
def instagram_logout():
    client_id = session.get("client_id")

    if client_id:
        with clients_lock:
            clients.pop(client_id, None)

    session.clear()

    return jsonify({
        "success": True,
        "message": "Instagram disconnected."
    })


# --------------------------------------------------
# HEALTH CHECK (RENDER)
# --------------------------------------------------

@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "success": True,
        "status": "online",
        "app": "INSTA BOT"
    })


# --------------------------------------------------
# ERROR HANDLERS
# --------------------------------------------------

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        "success": False,
        "message": "Endpoint not found."
    }), 404


@app.errorhandler(413)
def request_too_large(error):
    return jsonify({
        "success": False,
        "message": "Request is too large."
    }), 413


@app.errorhandler(500)
def server_error(error):
    logger.exception("Internal server error")

    return jsonify({
        "success": False,
        "message": "Internal server error."
    }), 500


# --------------------------------------------------
# LOCAL DEVELOPMENT
# --------------------------------------------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
