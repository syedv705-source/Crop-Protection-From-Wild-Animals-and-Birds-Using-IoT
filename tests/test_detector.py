"""Unit tests for detection filtering, hardware simulation, safety cutoff, and API auth dispatch."""

from __future__ import annotations

import unittest
from unittest.mock import patch

from detection.config import DetectorConfig
from detection.detector import DetectionResult, WildlifeVisionService, filter_detections
from detection.hardware_controller import SimulatedHardwareController


class DetectorTestCase(unittest.TestCase):
    def test_filter_detections_keeps_only_targets_above_threshold(self) -> None:
        cfg = DetectorConfig(confidence_threshold=0.5)
        raw = [
            DetectionResult(label="person", confidence=0.95, bbox=(0, 0, 10, 10)),
            DetectionResult(label="cow", confidence=0.40, bbox=(0, 0, 10, 10)),
            DetectionResult(label="bird", confidence=0.72, bbox=(1, 1, 20, 20)),
            DetectionResult(label="elephant", confidence=0.88, bbox=(2, 2, 50, 50)),
        ]
        filtered = filter_detections(raw, cfg.target_classes, cfg.confidence_threshold)
        self.assertEqual([d.label for d in filtered], ["elephant", "bird"])

    def test_simulated_hardware_controller_differentiates_bird_and_animal(self) -> None:
        cfg = DetectorConfig(hardware_mode="sim")
        hw = SimulatedHardwareController(cfg)

        hw.activate_deterrents("bird", is_bird=True)
        self.assertTrue(hw.relay_state["horn"])
        self.assertFalse(hw.relay_state["electric_fence"])
        self.assertTrue(hw.relay_state["light"])

        hw.activate_deterrents("cow", is_bird=False)
        self.assertTrue(hw.relay_state["horn"])
        self.assertTrue(hw.relay_state["electric_fence"])
        self.assertEqual(hw.lcd_lines[0], "ALERT:COW")

        hw.reset_monitoring()
        self.assertFalse(hw.relay_state["horn"])
        self.assertFalse(hw.relay_state["electric_fence"])

    @patch("detection.detector.send_alert_to_backend", return_value={"status": "Alert received"})
    def test_handle_detections_respects_cooldown_and_passes_api_key(self, mock_send) -> None:
        cfg = DetectorConfig(
            hardware_mode="sim",
            device_api_key="my-secret-key",
            alert_cooldown_seconds=60.0,
        )
        hw = SimulatedHardwareController(cfg)
        svc = WildlifeVisionService(config=cfg, hardware=hw)

        det = [DetectionResult(label="cow", confidence=0.91, bbox=(10, 10, 100, 100))]
        sent_first = svc.handle_detections(det)
        sent_second = svc.handle_detections(det)

        self.assertTrue(sent_first)
        self.assertFalse(sent_second)
        self.assertEqual(mock_send.call_count, 1)
        self.assertEqual(mock_send.call_args.kwargs["api_key"], "my-secret-key")


if __name__ == "__main__":
    unittest.main()
