"""Configuration for the YOLOv8 + OpenCV animal & bird detection service."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DetectorConfig:
    backend_url: str = os.getenv("BACKEND_URL", "http://127.0.0.1:5000")
    device_api_key: str = os.getenv("DEVICE_API_KEY", "cropguard-device-key-change-me")
    yolo_model: str = os.getenv("YOLO_MODEL", "yolov8n.pt")
    confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.45"))
    alert_cooldown_seconds: float = float(os.getenv("ALERT_COOLDOWN_SECONDS", "10.0"))
    deterrent_duration_seconds: float = float(os.getenv("DETERRENT_DURATION_SECONDS", "5.0"))
    max_fence_on_seconds: float = float(os.getenv("MAX_FENCE_ON_SECONDS", "10.0"))
    field_location: str = os.getenv("FIELD_LOCATION", "Field 1 - North Boundary")
    hardware_mode: str = os.getenv("HARDWARE_MODE", "auto")

    # Raspberry Pi BCM GPIO pins (matching relay board + 16x2 I2C LCD)
    horn_relay_pin: int = int(os.getenv("HORN_RELAY_PIN", "18"))
    fence_relay_pin: int = int(os.getenv("FENCE_RELAY_PIN", "23"))
    light_relay_pin: int = int(os.getenv("LIGHT_RELAY_PIN", "24"))
    lcd_i2c_address: int = int(os.getenv("LCD_I2C_ADDRESS", "0x27"), 16)

    # Standard COCO classes supported out-of-the-box by yolov8n.pt
    coco_animal_classes: frozenset[str] = frozenset(
        {"bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe"}
    )
    # Additional regional wildlife classes requiring custom-trained YOLOv8 weights (best.pt)
    custom_wildlife_classes: frozenset[str] = frozenset(
        {"wild boar", "boar", "deer", "monkey", "crow", "pigeon", "sparrow", "peacock"}
    )

    bird_classes: frozenset[str] = frozenset({"bird", "crow", "pigeon", "sparrow", "peacock"})
    wildlife_classes: frozenset[str] = field(init=False)
    target_classes: frozenset[str] = field(init=False)

    def __post_init__(self) -> None:
        all_wildlife = self.coco_animal_classes | self.custom_wildlife_classes
        object.__setattr__(self, "wildlife_classes", all_wildlife)
        object.__setattr__(self, "target_classes", self.bird_classes | all_wildlife)
