"""Configuration management for the Crop Protection IoT backend."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_if_available() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path)
    except ImportError:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv_if_available()


def _as_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    HOST: str = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT: int = int(os.getenv("FLASK_PORT", "5000"))
    DEBUG: bool = _as_bool("FLASK_DEBUG", False)
    SECRET_KEY: str = os.getenv("SECRET_KEY", "crop-protection-iot-dev-key")

    # Authentication
    ENABLE_AUTH: bool = _as_bool("ENABLE_AUTH", True)
    DASHBOARD_USER: str = os.getenv("DASHBOARD_USER", "farmer")
    DASHBOARD_PASSWORD: str = os.getenv("DASHBOARD_PASSWORD", "changeme123")
    DEVICE_API_KEY: str = os.getenv("DEVICE_API_KEY", "cropguard-device-key-change-me")

    DATABASE_PATH: Path = BASE_DIR / os.getenv("DATABASE_PATH", "backend/crop_protection.db")
    CAPTURES_DIR: Path = BASE_DIR / "backend" / "captures"

    FARMER_NAME: str = os.getenv("FARMER_NAME", "Srikanth Reddy")
    FARMER_PHONE: str = os.getenv("FARMER_PHONE", "+919876543210")
    FARMER_EMAIL: str = os.getenv("FARMER_EMAIL", "farmer@example.com")
    DEFAULT_LOCATION: str = os.getenv("FIELD_LOCATION", "Field 1 - North Boundary")

    # Safety & deduplication
    ALERT_DEDUP_SECONDS: float = float(os.getenv("ALERT_DEDUP_SECONDS", "10"))
    MAX_FENCE_ON_SECONDS: float = float(os.getenv("MAX_FENCE_ON_SECONDS", "10"))
    MAX_IMAGE_BYTES: int = 2 * 1024 * 1024  # 2 MB cap for uploaded snapshot frames

    ENABLE_SIMULATED_GSM: bool = _as_bool("ENABLE_SIMULATED_GSM", True)
    ENABLE_EMAIL_ALERTS: bool = _as_bool("ENABLE_EMAIL_ALERTS", False)
    SMTP_SERVER: str = os.getenv("SMTP_SERVER", "smtp.gmail.com")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")

    ENABLE_TWILIO_SMS: bool = _as_bool("ENABLE_TWILIO_SMS", False)
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_FROM_NUMBER: str = os.getenv("TWILIO_FROM_NUMBER", "")

    # Animals that trigger electric fence pulse + horn; birds trigger horn/ultrasonic + strobe light
    LARGE_WILDLIFE_CLASSES = {
        "elephant",
        "wild boar",
        "boar",
        "bear",
        "cow",
        "deer",
        "horse",
        "sheep",
        "monkey",
        "dog",
        "cat",
        "zebra",
        "giraffe",
        "intruder",
    }
    BIRD_CLASSES = {"bird", "crow", "pigeon", "sparrow", "peacock"}
