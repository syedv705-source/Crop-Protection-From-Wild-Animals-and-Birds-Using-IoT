"""Real-time YOLOv8 + OpenCV wildlife and bird detector for Raspberry Pi & PC."""

from __future__ import annotations

import argparse
import base64
import io
import logging
import time
from dataclasses import dataclass
from typing import Any, Iterable

import requests

from detection.config import DetectorConfig
from detection.hardware_controller import BaseHardwareController, create_hardware_controller

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("crop_protection.detector")


@dataclass(frozen=True)
class DetectionResult:
    label: str
    confidence: float
    bbox: tuple[int, int, int, int]


def filter_detections(
    detections: Iterable[DetectionResult],
    target_classes: frozenset[str],
    min_confidence: float,
) -> list[DetectionResult]:
    """Keep only wildlife/bird detections meeting the confidence threshold."""
    matched: list[DetectionResult] = []
    for det in detections:
        if det.label.strip().lower() in target_classes and det.confidence >= min_confidence:
            matched.append(det)
    matched.sort(key=lambda d: d.confidence, reverse=True)
    return matched


def encode_frame_jpeg_b64(frame: Any) -> str | None:
    """Encode an OpenCV BGR frame (or Pillow RGB image) as base64 JPEG."""
    try:
        import cv2  # type: ignore[import-not-found]

        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if ok:
            return base64.b64encode(buf.tobytes()).decode("ascii")
    except ImportError:
        pass

    try:
        from PIL import Image

        if isinstance(frame, Image.Image):
            out = io.BytesIO()
            frame.save(out, format="JPEG", quality=80)
            return base64.b64encode(out.getvalue()).decode("ascii")
    except Exception:
        pass
    return None


def send_alert_to_backend(
    *,
    backend_url: str,
    api_key: str,
    animal: str,
    confidence: float,
    location: str,
    image_b64: str | None = None,
    timeout: float = 5.0,
) -> dict[str, Any] | None:
    url = f"{backend_url.rstrip('/')}/animal_alert"
    headers = {"X-API-Key": api_key}
    payload: dict[str, Any] = {
        "animal": animal,
        "confidence": round(confidence, 4),
        "location": location,
        "source": "raspberry_pi_yolov8",
    }
    if image_b64:
        payload["image_b64"] = image_b64
    try:
        resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as exc:
        logger.warning("Failed to send alert to backend (%s): %s", url, exc)
        return None


def fetch_remote_commands(
    backend_url: str, api_key: str, timeout: float = 2.0
) -> dict[str, Any] | None:
    url = f"{backend_url.rstrip('/')}/api/device/commands?node=pi"
    try:
        resp = requests.get(url, headers={"X-API-Key": api_key}, timeout=timeout)
        if resp.ok:
            return resp.json()
    except requests.RequestException:
        pass
    return None


class WildlifeVisionService:
    """Runs YOLOv8 + OpenCV detection loop and orchestrates hardware & backend alerts."""

    def __init__(
        self,
        config: DetectorConfig | None = None,
        hardware: BaseHardwareController | None = None,
    ) -> None:
        self.config = config or DetectorConfig()
        self.hardware = hardware or create_hardware_controller(self.config)
        self._last_alert_ts = 0.0
        self._deterrent_until = 0.0
        self._fence_started_ts: float | None = None
        self._model = None

    def _load_yolo(self) -> Any:
        if self._model is None:
            from ultralytics import YOLO  # type: ignore[import-not-found]

            logger.info("Loading YOLOv8 model: %s", self.config.yolo_model)
            self._model = YOLO(self.config.yolo_model)

            model_names = {str(v).lower() for v in getattr(self._model, "names", {}).values()}
            supported = sorted(model_names & self.config.target_classes)
            missing_custom = sorted(self.config.custom_wildlife_classes - model_names)
            logger.info("Active YOLOv8 target classes supported by weights: %s", supported)
            if missing_custom:
                logger.info(
                    "Note: %s are not in standard COCO weights; train/load a custom .pt model to detect them.",
                    missing_custom,
                )
        return self._model

    def detect_frame(self, frame: Any) -> list[DetectionResult]:
        model = self._load_yolo()
        results = model.predict(frame, verbose=False, conf=self.config.confidence_threshold)
        parsed: list[DetectionResult] = []
        for res in results:
            names = res.names
            if res.boxes is None:
                continue
            for box in res.boxes:
                cls_id = int(box.cls[0])
                label = str(names.get(cls_id, cls_id)).lower()
                conf = float(box.conf[0])
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                parsed.append(DetectionResult(label=label, confidence=conf, bbox=(x1, y1, x2, y2)))
        return filter_detections(
            parsed, self.config.target_classes, self.config.confidence_threshold
        )

    def handle_detections(self, detections: list[DetectionResult], frame: Any | None = None) -> bool:
        now = time.monotonic()

        # Hard safety timeout on electric fence relay regardless of detection state
        if (
            self._fence_started_ts is not None
            and now - self._fence_started_ts >= self.config.max_fence_on_seconds
        ):
            self.hardware.reset_monitoring()
            self._fence_started_ts = None
            self._deterrent_until = 0.0

        if not detections:
            if self._deterrent_until and now >= self._deterrent_until:
                self.hardware.reset_monitoring()
                self._deterrent_until = 0.0
                self._fence_started_ts = None
            return False

        top = detections[0]
        is_bird = top.label in self.config.bird_classes
        self.hardware.activate_deterrents(top.label, is_bird=is_bird)
        self._deterrent_until = now + min(
            self.config.deterrent_duration_seconds, self.config.max_fence_on_seconds
        )
        if not is_bird and self._fence_started_ts is None:
            self._fence_started_ts = now

        if now - self._last_alert_ts < self.config.alert_cooldown_seconds:
            return False

        self._last_alert_ts = now
        image_b64 = encode_frame_jpeg_b64(frame) if frame is not None else None
        resp = send_alert_to_backend(
            backend_url=self.config.backend_url,
            api_key=self.config.device_api_key,
            animal=top.label,
            confidence=top.confidence,
            location=self.config.field_location,
            image_b64=image_b64,
        )
        logger.info("Alert dispatched for %s (conf=%.2f): %s", top.label, top.confidence, resp)
        return True

    def run_video_loop(self, source: str | int = 0, show_window: bool = True) -> None:
        import cv2  # type: ignore[import-not-found]

        cam_source: str | int = int(source) if str(source).isdigit() else str(source)
        cap = cv2.VideoCapture(cam_source)
        if not cap.isOpened():
            raise RuntimeError(f"Unable to open video source: {source}")

        logger.info("Camera stream started on source=%s (press 'q' to quit)", source)
        last_cmd_poll = 0.0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break

                detections = self.detect_frame(frame)
                self.handle_detections(detections, frame=frame)

                status_text = "ANIMAL DETECTED!" if detections else "Monitoring Field..."
                banner_color = (0, 0, 220) if detections else (34, 139, 34)
                cv2.rectangle(frame, (10, 10), (330, 48), banner_color, -1)
                cv2.putText(
                    frame,
                    status_text,
                    (20, 36),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.75,
                    (255, 255, 255),
                    2,
                )

                for det in detections:
                    x1, y1, x2, y2 = det.bbox
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 165, 255), 2)
                    cv2.putText(
                        frame,
                        f"{det.label} {det.confidence:.0%}",
                        (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (0, 255, 255),
                        2,
                    )

                now = time.monotonic()
                if now - last_cmd_poll > 3.0:
                    last_cmd_poll = now
                    cmd = fetch_remote_commands(
                        self.config.backend_url, self.config.device_api_key
                    )
                    if cmd and not cmd.get("system_armed", True):
                        self.hardware.set_relays(horn=False, electric_fence=False, light=False)
                        self.hardware.display_lcd("System Disarmed", "Standby Mode")
                        self._fence_started_ts = None

                if show_window:
                    cv2.imshow("CropGuard IoT - YOLOv8 Field Monitor", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
        finally:
            cap.release()
            if show_window:
                cv2.destroyAllWindows()
            self.hardware.cleanup()

    def run_synthetic_demo(self, cycles: int = 3, interval: float = 2.0) -> None:
        """Demo mode when no camera is connected: generates snapshot frames & posts alerts."""
        from PIL import Image, ImageDraw

        sample_threats = [
            ("cow", 0.94, (140, 180, 360, 320)),
            ("bird", 0.89, (220, 60, 320, 140)),
            ("elephant", 0.96, (90, 90, 420, 340)),
        ]
        logger.info("Running synthetic vision demo (%d cycles) -> %s", cycles, self.config.backend_url)
        try:
            for idx in range(cycles):
                label, conf, bbox = sample_threats[idx % len(sample_threats)]
                img = Image.new("RGB", (640, 360), color=(28, 72, 42))
                draw = ImageDraw.Draw(img)
                draw.rectangle((0, 0, 640, 110), fill=(48, 86, 128))
                draw.rectangle(bbox, outline=(255, 80, 60), width=4)
                draw.text(
                    (20, 20),
                    f"CAM 1 LIVE | SIMULATED: {label.upper()} ({conf:.0%})",
                    fill=(255, 255, 255),
                )
                draw.text((bbox[0] + 8, bbox[1] + 8), f"{label} {conf:.0%}", fill=(255, 230, 80))

                self._last_alert_ts = 0.0
                self.handle_detections(
                    [DetectionResult(label=label, confidence=conf, bbox=bbox)], frame=img
                )
                if idx < cycles - 1:
                    time.sleep(interval)
        finally:
            self.hardware.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="CropGuard IoT YOLOv8 + OpenCV Field Detector")
    parser.add_argument("--source", default="0", help="Camera index (0), video path, or image path")
    parser.add_argument("--backend", default=None, help="Backend base URL (e.g. http://127.0.0.1:5000)")
    parser.add_argument("--api-key", default=None, help="Device API Key for backend authentication")
    parser.add_argument("--model", default=None, help="YOLOv8 weights path (default: yolov8n.pt)")
    parser.add_argument("--headless", action="store_true", help="Disable OpenCV preview window")
    parser.add_argument("--demo", action="store_true", help="Run zero-camera synthetic detection demo")
    parser.add_argument("--cycles", type=int, default=3, help="Number of cycles in --demo mode")
    args = parser.parse_args()

    cfg = DetectorConfig(
        backend_url=args.backend or DetectorConfig.backend_url,
        device_api_key=args.api_key or DetectorConfig.device_api_key,
        yolo_model=args.model or DetectorConfig.yolo_model,
    )
    service = WildlifeVisionService(config=cfg)
    if args.demo:
        service.run_synthetic_demo(cycles=args.cycles)
    else:
        service.run_video_loop(source=args.source, show_window=not args.headless)


if __name__ == "__main__":
    main()
