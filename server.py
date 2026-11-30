import os
import secrets
import string
from datetime import datetime, timedelta, timezone
from flask import Flask, request, jsonify

app = Flask(__name__)

ADMIN_SECRET = os.environ.get("ADMIN_SECRET", "EnzoSuperSecretAdminKey2026")
DATABASE_URL = os.environ.get("DATABASE_URL")

# --- DATABASE ADAPTER (Supports both PostgreSQL and SQLite) ---
if DATABASE_URL and (DATABASE_URL.startswith("postgres://") or DATABASE_URL.startswith("postgresql://")):
    import psycopg2
    import psycopg2.extras

    # Normalize url scheme for psycopg2
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

    def get_db():
        conn = psycopg2.connect(DATABASE_URL)
        return conn

    def init_db():
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS licenses (
                        id SERIAL PRIMARY KEY,
                        license_key TEXT UNIQUE NOT NULL,
                        duration_days INTEGER NOT NULL,
                        created_at TEXT NOT NULL,
                        activated_at TEXT,
                        expires_at TEXT,
                        hwid TEXT,
                        status TEXT NOT NULL DEFAULT 'unredeemed',
                        note TEXT
                    );
                    CREATE TABLE IF NOT EXISTS app_config (
                        config_key TEXT PRIMARY KEY,
                        config_value TEXT
                    );
                """)
            conn.commit()

    def query_one(sql, params=()):
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
                cur.execute(sql.replace("?", "%s"), params)
                row = cur.fetchone()
                return dict(row) if row else None

    def query_all(sql, params=()):
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.DictCursor) as cur:
                cur.execute(sql.replace("?", "%s"), params)
                return [dict(r) for r in cur.fetchall()]

    def execute_sql(sql, params=()):
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(sql.replace("?", "%s"), params)
            conn.commit()

else:
    import sqlite3
    DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "licenses.db"))

    def get_db():
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db():
        with get_db() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS licenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    license_key TEXT UNIQUE NOT NULL,
                    duration_days INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    activated_at TEXT,
                    expires_at TEXT,
                    hwid TEXT,
                    status TEXT NOT NULL DEFAULT 'unredeemed',
                    note TEXT
                );
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS app_config (
                    config_key TEXT PRIMARY KEY,
                    config_value TEXT
                );
            """)
            conn.commit()

    def query_one(sql, params=()):
        with get_db() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def query_all(sql, params=()):
        with get_db() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def execute_sql(sql, params=()):
        with get_db() as conn:
            conn.execute(sql, params)
            conn.commit()

init_db()

# Helper config functions
def get_config_val(key, default=""):
    row = query_one("SELECT config_value FROM app_config WHERE config_key = ?", (key,))
    return row["config_value"] if row and row["config_value"] is not None else default

def set_config_val(key, val):
    row = query_one("SELECT config_key FROM app_config WHERE config_key = ?", (key,))
    if row:
        execute_sql("UPDATE app_config SET config_value = ? WHERE config_key = ?", (str(val), key))
    else:
        execute_sql("INSERT INTO app_config (config_key, config_value) VALUES (?, ?)", (key, str(val)))

def generate_key_string(prefix="ENZO"):
    chars = string.ascii_uppercase + string.digits
    part1 = "".join(secrets.choice(chars) for _ in range(4))
    part2 = "".join(secrets.choice(chars) for _ in range(4))
    part3 = "".join(secrets.choice(chars) for _ in range(4))
    return f"{prefix}-{part1}-{part2}-{part3}"

@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "online",
        "service": "Enzo License Server",
        "database": "postgresql" if DATABASE_URL else "sqlite",
        "announcement": get_config_val("announcement", ""),
        "latest_version": get_config_val("latest_version", "2.5")
    }), 200

# ----------------- CLIENT ENDPOINTS -----------------

@app.route("/api/verify", methods=["POST"])
def verify_license():
    data = request.get_json(silent=True) or {}
    license_key = data.get("license_key", "").strip()
    hwid = data.get("hwid", "").strip()

    if not license_key or not hwid:
        return jsonify({"success": False, "message": "Missing license key or HWID."}), 400

    now_utc = datetime.now(timezone.utc)
    row = query_one("SELECT * FROM licenses WHERE license_key = ?", (license_key,))

    if not row:
        return jsonify({"success": False, "message": "Invalid license key. Contact @whitemanenzo on Discord to purchase."}), 404

    # Pack broadcast and version info with every response
    broadcast_data = {
        "announcement": get_config_val("announcement", ""),
        "latest_version": get_config_val("latest_version", "2.5"),
        "update_download_url": get_config_val("update_download_url", "Contact @whitemanenzo on Discord"),
        "update_changelog": get_config_val("update_changelog", ""),
        "force_update": get_config_val("force_update", "false").lower() == "true"
    }

    # Case 1: First-time redemption (bind HWID and start clock)
    if row["status"] == "unredeemed" or not row["hwid"]:
        activated_at = now_utc.isoformat()
        expires_at = (now_utc + timedelta(days=row["duration_days"])).isoformat()
        execute_sql(
            "UPDATE licenses SET hwid = ?, activated_at = ?, expires_at = ?, status = 'active' WHERE license_key = ?",
            (hwid, activated_at, expires_at, license_key)
        )

        resp = {
            "success": True,
            "status": "activated",
            "message": f"License successfully activated for {row['duration_days']} days!",
            "expires_at": expires_at,
            "days_left": row["duration_days"]
        }
        resp.update(broadcast_data)
        return jsonify(resp), 200

    # Case 2: Already redeemed - Verify HWID
    if row["hwid"] != hwid:
        return jsonify({
            "success": False,
            "message": "HWID mismatch. This license key is locked to another computer. Contact @whitemanenzo for reset."
        }), 403

    # Case 3: Check Expiration
    expires_at = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
    if now_utc > expires_at:
        execute_sql("UPDATE licenses SET status = 'expired' WHERE license_key = ?", (license_key,))
        return jsonify({
            "success": False,
            "message": f"License expired on {expires_at.strftime('%Y-%m-%d %H:%M UTC')}. Contact @whitemanenzo on Discord to renew."
        }), 403

    # Case 4: Valid & Active
    time_left = expires_at - now_utc
    days_left = max(0.0, round(time_left.total_seconds() / 86400, 1))

    resp = {
        "success": True,
        "status": "active",
        "message": "License is active and valid.",
        "expires_at": row["expires_at"],
        "days_left": days_left
    }
    resp.update(broadcast_data)
    return jsonify(resp), 200


# ----------------- ADMIN ENDPOINTS -----------------

def verify_admin_auth():
    secret = request.headers.get("X-Admin-Secret") or request.args.get("secret")
    return secret == ADMIN_SECRET

@app.route("/api/admin/create", methods=["POST"])
def admin_create_key():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    duration_days = int(data.get("duration_days", 30))
    note = data.get("note", "Standard customer")
    prefix = data.get("prefix", "ENZO")

    license_key = data.get("license_key") or generate_key_string(prefix)
    created_at = datetime.now(timezone.utc).isoformat()

    execute_sql(
        "INSERT INTO licenses (license_key, duration_days, created_at, status, note) VALUES (?, ?, ?, 'unredeemed', ?)",
        (license_key, duration_days, created_at, note)
    )

    return jsonify({
        "success": True,
        "license_key": license_key,
        "duration_days": duration_days,
        "note": note
    }), 201

@app.route("/api/admin/list", methods=["GET"])
def admin_list_keys():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    keys = query_all("SELECT * FROM licenses ORDER BY id DESC")
    return jsonify({"keys": keys, "total": len(keys)}), 200

@app.route("/api/admin/reset_hwid", methods=["POST"])
def admin_reset_hwid():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    license_key = data.get("license_key", "").strip()

    row = query_one("SELECT * FROM licenses WHERE license_key = ?", (license_key,))
    if not row:
        return jsonify({"error": "License not found"}), 404

    execute_sql("UPDATE licenses SET hwid = NULL WHERE license_key = ?", (license_key,))
    return jsonify({"success": True, "message": f"HWID reset for key {license_key}"}), 200

# Broadcast & Announcement Admin Endpoints
@app.route("/api/admin/announcement", methods=["POST"])
def admin_set_announcement():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    message = data.get("message", "").strip()
    set_config_val("announcement", message)
    return jsonify({"success": True, "message": "Announcement updated!", "announcement": message}), 200

@app.route("/api/admin/clear_announcement", methods=["POST"])
def admin_clear_announcement():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    set_config_val("announcement", "")
    return jsonify({"success": True, "message": "Announcement cleared!"}), 200

# Version Management Admin Endpoints
@app.route("/api/admin/set_version", methods=["POST"])
def admin_set_version():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    version = data.get("version", "").strip()
    download_url = data.get("download_url", "").strip()
    changelog = data.get("changelog", "").strip()
    force_update = "true" if data.get("force_update") else "false"

    if version:
        set_config_val("latest_version", version)
    if download_url:
        set_config_val("update_download_url", download_url)
    if changelog:
        set_config_val("update_changelog", changelog)
    set_config_val("force_update", force_update)

    return jsonify({
        "success": True,
        "latest_version": get_config_val("latest_version"),
        "update_download_url": get_config_val("update_download_url"),
        "update_changelog": get_config_val("update_changelog"),
        "force_update": force_update == "true"
    }), 200

@app.route("/api/admin/get_config", methods=["GET"])
def admin_get_config():
    if not verify_admin_auth():
        return jsonify({"error": "Unauthorized"}), 401

    return jsonify({
        "announcement": get_config_val("announcement", ""),
        "latest_version": get_config_val("latest_version", "2.5"),
        "update_download_url": get_config_val("update_download_url", ""),
        "update_changelog": get_config_val("update_changelog", ""),
        "force_update": get_config_val("force_update", "false").lower() == "true"
    }), 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"🚀 Enzo License Server running on port {port}")
    print(f"🔑 Admin Secret: {ADMIN_SECRET}")
    app.run(host="0.0.0.0", port=port)
