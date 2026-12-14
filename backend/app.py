"""Flask backend API & Real-Time Farmer Monitoring Dashboard for Crop Protection IoT."""

from __future__ import annotations

import base64
import hmac
import logging
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from backend.config import Config
from backend.database import Database, parse_utc_iso, utc_now_iso
from backend.notifier import FarmerNotifier

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("crop_protection.backend")


def _determine_deterrents(animal_type: str, armed: bool) -> tuple[list[str], bool, bool, bool]:
    """Select deterrent actions (horn, light, electric fence) based on threat type."""
    if not armed:
        return ["logging_only (system disarmed)"], False, False, False

    normalized = animal_type.strip().lower()
    if normalized in Config.BIRD_CLASSES:
        return ["horn_alarm", "deterrent_light", "ultrasonic"], True, True, False
    if normalized in Config.LARGE_WILDLIFE_CLASSES:
        return ["horn_alarm", "deterrent_light", "electric_fence"], True, True, True
    return ["horn_alarm", "deterrent_light"], True, True, False


def _save_snapshot_b64(
    image_b64: Any, captures_dir: Path, animal_type: str, max_bytes: int
) -> tuple[str | None, str | None]:
    if image_b64 is None:
        return None, None
    if not isinstance(image_b64, str):
        return None, "image_b64 must be a base64-encoded string"
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    try:
        raw = base64.b64decode(image_b64, validate=True)
    except Exception:
        return None, "image_b64 is not valid base64"
    if len(raw) > max_bytes:
        return None, f"image_b64 exceeds {max_bytes} byte limit"

    captures_dir.mkdir(parents=True, exist_ok=True)
    safe_label = "".join(ch if ch.isalnum() else "_" for ch in animal_type.lower())[:20] or "animal"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    filename = f"capture_{safe_label}_{stamp}.jpg"
    (captures_dir / filename).write_bytes(raw)
    return filename, None


def _is_valid_api_key(expected_key: str) -> bool:
    provided = request.headers.get("X-API-Key", "")
    if not provided:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            provided = auth_header[7:].strip()
    return bool(provided) and hmac.compare_digest(provided, expected_key)


def create_app(
    db_path: Path | None = None,
    captures_dir: Path | None = None,
    config_override: dict[str, Any] | None = None,
) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(Path(__file__).resolve().parent / "templates"),
        static_folder=str(Path(__file__).resolve().parent / "static"),
    )

    cfg = Config()
    if config_override:
        for k, v in config_override.items():
            setattr(cfg, k, v)

    app.config["SECRET_KEY"] = cfg.SECRET_KEY

    db = Database(db_path or cfg.DATABASE_PATH)
    cap_dir = captures_dir or cfg.CAPTURES_DIR
    cap_dir.mkdir(parents=True, exist_ok=True)
    notifier = FarmerNotifier(db, cfg)

    def _enforce_fence_timeout() -> dict[str, Any]:
        """Auto-cut off the electric fence relay if it has exceeded MAX_FENCE_ON_SECONDS."""
        state = db.get_device_state()
        if state.get("electric_fence_active"):
            activated_dt = parse_utc_iso(state.get("electric_fence_activated_at"))
            if activated_dt is not None:
                elapsed = (datetime.now(timezone.utc) - activated_dt).total_seconds()
                if elapsed >= cfg.MAX_FENCE_ON_SECONDS:
                    logger.info(
                        "Safety auto-cutoff triggered for electric fence after %.1fs", elapsed
                    )
                    state = db.update_device_state(
                        electric_fence_active=0,
                        electric_fence_activated_at=None,
                        horn_active=0,
                        deterrent_light_active=0,
                        lcd_line1="System Active" if state.get("system_armed") else "System Disarmed",
                        lcd_line2="Fence Auto-Safe",
                    )
        return state

    def require_dashboard_auth(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not cfg.ENABLE_AUTH:
                return fn(*args, **kwargs)
            if session.get("authenticated_user") == cfg.DASHBOARD_USER:
                return fn(*args, **kwargs)
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Authentication required. Please log in."}), 401
            return redirect(url_for("login", next=request.path))

        return wrapper

    def require_device_or_dashboard_auth(fn: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if not cfg.ENABLE_AUTH:
                return fn(*args, **kwargs)
            if session.get("authenticated_user") == cfg.DASHBOARD_USER:
                return fn(*args, **kwargs)
            if _is_valid_api_key(cfg.DEVICE_API_KEY):
                return fn(*args, **kwargs)
            return jsonify({"error": "Unauthorized: valid session or X-API-Key required"}), 401

        return wrapper

    @app.errorhandler(404)
    def handle_404(err: Any) -> Any:
        if request.path.startswith("/api/"):
            return jsonify({"error": "Endpoint not found"}), 404
        return "Not Found", 404

    @app.route("/login", methods=["GET", "POST"])
    def login() -> Any:
        if not cfg.ENABLE_AUTH:
            session["authenticated_user"] = cfg.DASHBOARD_USER
            return redirect(url_for("index"))

        error = None
        if request.method == "POST":
            username = (request.form.get("username") or "").strip()
            password = request.form.get("password") or ""
            if hmac.compare_digest(username, cfg.DASHBOARD_USER) and hmac.compare_digest(
                password, cfg.DASHBOARD_PASSWORD
            ):
                session["authenticated_user"] = username
                return redirect(url_for("index"))
            error = "Invalid farmer username or password."
        return render_template("login.html", error=error)

    @app.route("/logout", methods=["POST", "GET"])
    def logout() -> Any:
        session.clear()
        return redirect(url_for("login"))

    @app.route("/")
    @require_dashboard_auth
    def index() -> str:
        return render_template(
            "index.html",
            farmer_name=cfg.FARMER_NAME,
            auth_enabled=cfg.ENABLE_AUTH,
        )

    @app.route("/health")
    def health() -> Any:
        return jsonify({"status": "ok", "service": "crop-protection-iot", "timestamp": utc_now_iso()})

    @app.route("/captures/<path:filename>")
    @require_dashboard_auth
    def serve_capture(filename: str) -> Any:
        return send_from_directory(cap_dir, filename)

    @app.route("/animal_alert", methods=["POST"])
    @app.route("/api/alerts", methods=["POST"])
    @require_device_or_dashboard_auth
    def receive_animal_alert() -> Any:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON object"}), 400

        raw_animal = payload.get("animal") if "animal" in payload else payload.get("animal_type")
        if not isinstance(raw_animal, str) or not raw_animal.strip():
            return jsonify({"error": "'animal' (non-empty string) is required"}), 400
        animal_type = raw_animal.strip()[:50]

        location = str(payload.get("location") or cfg.DEFAULT_LOCATION).strip()[:100]
        source = str(payload.get("source") or "raspberry_pi_yolov8").strip()[:50]
        hardware_gsm_sent = bool(payload.get("gsm_sms_sent", False))

        try:
            confidence = float(payload.get("confidence", 0.0))
        except (TypeError, ValueError):
            return jsonify({"error": "'confidence' must be a number between 0 and 1"}), 400
        if not 0.0 <= confidence <= 1.0:
            return jsonify({"error": "'confidence' must be between 0.0 and 1.0"}), 400

        distance_cm: float | None = None
        if payload.get("distance_cm") is not None:
            try:
                distance_cm = float(payload["distance_cm"])
            except (TypeError, ValueError):
                return jsonify({"error": "'distance_cm' must be numeric"}), 400
            if distance_cm < 0 or distance_cm > 2000:
                return jsonify({"error": "'distance_cm' must be between 0 and 2000"}), 400

        image_filename, img_err = _save_snapshot_b64(
            payload.get("image_b64"), cap_dir, animal_type, cfg.MAX_IMAGE_BYTES
        )
        if img_err:
            return jsonify({"error": img_err}), 400

        # Server-side deduplication (prevents duplicate alerts from overlapping triggers)
        latest = db.get_latest_alert()
        if latest and not payload.get("force"):
            latest_dt = parse_utc_iso(latest.get("timestamp"))
            if (
                latest_dt is not None
                and latest["animal_type"].lower() == animal_type.lower()
                and latest["source"].lower() == source.lower()
                and (datetime.now(timezone.utc) - latest_dt).total_seconds()
                < cfg.ALERT_DEDUP_SECONDS
            ):
                return (
                    jsonify(
                        {
                            "status": "deduplicated",
                            "message": "Duplicate alert suppressed within deduplication window",
                            "alert": latest,
                            "device_state": _enforce_fence_timeout(),
                        }
                    ),
                    200,
                )

        state = _enforce_fence_timeout()
        armed = bool(state.get("system_armed", 1))
        actions, horn_on, light_on, fence_on = _determine_deterrents(animal_type, armed)
        deterrent_str = ", ".join(actions)

        notif = notifier.notify(
            animal_type=animal_type,
            location=location,
            deterrent=deterrent_str,
            confidence=confidence,
            distance_cm=distance_cm,
            hardware_gsm_sent=hardware_gsm_sent,
        )

        alert = db.create_alert(
            source=source,
            animal_type=animal_type,
            confidence=confidence,
            location=location,
            distance_cm=distance_cm,
            deterrent_triggered=deterrent_str,
            sms_status=notif["summary"],
            image_filename=image_filename,
        )

        heartbeat_field = "last_esp32_heartbeat" if "esp32" in source.lower() else "last_pi_heartbeat"
        lcd_line1 = f"ALERT: {animal_type[:9].upper()}" if armed else "DISARMED LOG"
        lcd_line2 = "FENCE+HORN ON" if fence_on else ("HORN+LIGHT ON" if horn_on else "Monitoring Field")

        updated_state = db.update_device_state(
            horn_active=int(horn_on),
            deterrent_light_active=int(light_on),
            electric_fence_active=int(fence_on),
            electric_fence_activated_at=utc_now_iso() if fence_on else None,
            lcd_line1=lcd_line1,
            lcd_line2=lcd_line2,
            **{heartbeat_field: utc_now_iso()},
        )

        logger.info("Intrusion alert processed: %s at %s -> %s", animal_type, location, deterrent_str)
        return (
            jsonify(
                {
                    "status": "Alert received",
                    "animal": animal_type,
                    "location": location,
                    "deterrent_triggered": actions,
                    "sms_status": notif["summary"],
                    "alert": alert,
                    "device_state": updated_state,
                }
            ),
            201,
        )

    @app.route("/api/sensors", methods=["POST"])
    @require_device_or_dashboard_auth
    def receive_sensor_telemetry() -> Any:
        """Store ESP32 telemetry only (ESP32 explicitly posts intrusions to /animal_alert)."""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON object"}), 400

        node_id = str(payload.get("node_id") or "esp32-node-01").strip()[:40]
        if not isinstance(payload.get("pir_motion", False), bool):
            return jsonify({"error": "'pir_motion' must be a boolean"}), 400
        pir_motion = bool(payload.get("pir_motion", False))

        try:
            distance_cm = (
                float(payload["distance_cm"]) if payload.get("distance_cm") is not None else None
            )
            battery_voltage = (
                float(payload["battery_voltage"])
                if payload.get("battery_voltage") is not None
                else 12.4
            )
            signal_strength = (
                int(payload["signal_strength"])
                if payload.get("signal_strength") is not None
                else -62
            )
        except (TypeError, ValueError):
            return jsonify({"error": "Numeric telemetry fields contain invalid values"}), 400

        if distance_cm is not None and (distance_cm < 0 or distance_cm > 2000):
            return jsonify({"error": "'distance_cm' out of valid range (0-2000)"}), 400

        solar_charging = bool(payload.get("solar_charging", True))
        reading = db.log_sensor_reading(
            node_id=node_id,
            pir_motion=pir_motion,
            distance_cm=distance_cm,
            battery_voltage=battery_voltage,
            solar_charging=solar_charging,
            signal_strength=signal_strength,
        )
        db.update_device_state(last_esp32_heartbeat=utc_now_iso())

        return jsonify({"status": "ok", "sensor_log": reading}), 201

    @app.route("/api/dashboard", methods=["GET"])
    @require_dashboard_auth
    def get_dashboard_data() -> Any:
        state = _enforce_fence_timeout()
        return jsonify(
            {
                "device_state": state,
                "alerts": db.list_alerts(limit=25),
                "sensor_logs": db.list_sensor_logs(limit=15),
                "sms_logs": db.list_sms_logs(limit=15),
                "stats": db.get_stats(),
                "server_time": utc_now_iso(),
            }
        )

    @app.route("/api/device/commands", methods=["GET"])
    @require_device_or_dashboard_auth
    def get_device_commands() -> Any:
        node = request.args.get("node", "").lower()
        if node == "esp32":
            db.update_device_state(last_esp32_heartbeat=utc_now_iso())
        elif node == "pi":
            db.update_device_state(last_pi_heartbeat=utc_now_iso())

        state = _enforce_fence_timeout()
        return jsonify(
            {
                "system_armed": bool(state.get("system_armed", 1)),
                "horn_active": bool(state.get("horn_active", 0)),
                "electric_fence_active": bool(state.get("electric_fence_active", 0)),
                "deterrent_light_active": bool(state.get("deterrent_light_active", 0)),
                "max_fence_on_seconds": cfg.MAX_FENCE_ON_SECONDS,
                "lcd_line1": state.get("lcd_line1", "System Active"),
                "lcd_line2": state.get("lcd_line2", "Monitoring Field"),
            }
        )

    @app.route("/api/control", methods=["POST"])
    @require_device_or_dashboard_auth
    def control_devices() -> Any:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON object"}), 400

        bool_fields = (
            "system_armed",
            "horn_active",
            "electric_fence_active",
            "deterrent_light_active",
            "clear_deterrents",
            "acknowledge_all",
        )
        for bf in bool_fields:
            if bf in payload and not isinstance(payload[bf], bool):
                return jsonify({"error": f"'{bf}' must be a boolean"}), 400

        current_state = _enforce_fence_timeout()
        updates: dict[str, Any] = {}

        if "system_armed" in payload:
            armed = payload["system_armed"]
            updates["system_armed"] = int(armed)
            if not armed:
                updates["horn_active"] = 0
                updates["electric_fence_active"] = 0
                updates["electric_fence_activated_at"] = None
                updates["deterrent_light_active"] = 0
                updates["lcd_line1"] = "System Disarmed"
                updates["lcd_line2"] = "Standby Mode"
            else:
                updates["lcd_line1"] = "System Active"
                updates["lcd_line2"] = "Monitoring Field"

        armed_after = bool(updates.get("system_armed", current_state.get("system_armed", 1)))
        for field in ("horn_active", "electric_fence_active", "deterrent_light_active"):
            if field in payload:
                if payload[field] and not armed_after:
                    return (
                        jsonify({"error": "Cannot activate deterrents while system is disarmed"}),
                        400,
                    )
                updates[field] = int(payload[field])
                if field == "electric_fence_active":
                    updates["electric_fence_activated_at"] = utc_now_iso() if payload[field] else None

        if payload.get("clear_deterrents"):
            updates["horn_active"] = 0
            updates["electric_fence_active"] = 0
            updates["electric_fence_activated_at"] = None
            updates["deterrent_light_active"] = 0
            updates["lcd_line1"] = "System Active" if armed_after else "System Disarmed"
            updates["lcd_line2"] = "Monitoring Field" if armed_after else "Standby Mode"

        if payload.get("acknowledge_all"):
            db.acknowledge_all_alerts()

        state = db.update_device_state(**updates) if updates else current_state
        return jsonify({"status": "updated", "device_state": state})

    @app.route("/api/alerts/<int:alert_id>/acknowledge", methods=["POST"])
    @require_dashboard_auth
    def acknowledge_alert(alert_id: int) -> Any:
        if not db.acknowledge_alert(alert_id):
            return jsonify({"error": "Alert not found"}), 404
        return jsonify({"status": "acknowledged", "id": alert_id})

    @app.route("/api/simulate", methods=["POST"])
    @require_dashboard_auth
    def simulate_event() -> Any:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            return jsonify({"error": "Request body must be valid JSON object"}), 400

        animal = str(payload.get("animal") or "wild boar").strip()[:50]
        try:
            distance = float(payload.get("distance_cm") or 85.0)
        except (TypeError, ValueError):
            return jsonify({"error": "'distance_cm' must be numeric"}), 400

        db.log_sensor_reading(
            node_id="esp32-sim-01",
            pir_motion=True,
            distance_cm=distance,
            battery_voltage=12.6,
            solar_charging=True,
            signal_strength=-58,
        )

        # Reuse alert endpoint logic directly with bypass of dedup for manual simulation clicks
        sim_headers = {"X-API-Key": cfg.DEVICE_API_KEY}
        with app.test_request_context(
            "/api/alerts",
            method="POST",
            headers=sim_headers,
            json={
                "animal": animal,
                "confidence": 0.92,
                "location": cfg.DEFAULT_LOCATION,
                "distance_cm": distance,
                "source": "dashboard_simulation",
                "force": True,
            },
        ):
            return receive_animal_alert()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG)
