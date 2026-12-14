"""Unit and integration tests for Flask auth, validation, dedup, safety cutoff, and API."""

from __future__ import annotations

import base64
import tempfile
import time
import unittest
from pathlib import Path

from backend.app import create_app


class BackendApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        root = Path(self.tmp_dir.name)
        self.api_key = "test-device-key-123"
        self.app = create_app(
            db_path=root / "test.db",
            captures_dir=root / "captures",
            config_override={
                "ENABLE_AUTH": True,
                "DASHBOARD_USER": "farmer",
                "DASHBOARD_PASSWORD": "secret",
                "DEVICE_API_KEY": self.api_key,
                "ALERT_DEDUP_SECONDS": 10.0,
                "MAX_FENCE_ON_SECONDS": 0.2,
            },
        )
        self.client = self.app.test_client()
        self.device_headers = {"X-API-Key": self.api_key}

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _login(self) -> None:
        resp = self.client.post(
            "/login",
            data={"username": "farmer", "password": "secret"},
            follow_redirects=False,
        )
        self.assertEqual(resp.status_code, 302)

    def test_auth_protects_dashboard_and_device_endpoints(self) -> None:
        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(self.client.get("/api/dashboard").status_code, 401)
        self.assertEqual(
            self.client.post("/api/control", json={"system_armed": False}).status_code, 401
        )
        self.assertEqual(
            self.client.post(
                "/animal_alert",
                json={"animal": "cow"},
                headers={"X-API-Key": "wrong-key"},
            ).status_code,
            401,
        )

        self._login()
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"CropGuard IoT", page.data)

    def test_input_validation_rejects_bad_payloads(self) -> None:
        self._login()
        self.assertEqual(
            self.client.post("/animal_alert", json={}, headers=self.device_headers).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/animal_alert",
                json={"animal": "cow", "confidence": 1.8},
                headers=self.device_headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/animal_alert",
                json={"animal": "cow", "image_b64": "!!!not-base64!!!"},
                headers=self.device_headers,
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/control", json={"system_armed": "yes"}
            ).status_code,
            400,
        )

    def test_animal_alert_triggers_fence_horn_and_honest_simulated_sms(self) -> None:
        fake_jpeg = base64.b64encode(b"\xff\xd8\xff\xe0test-jpeg").decode("ascii")
        resp = self.client.post(
            "/animal_alert",
            headers=self.device_headers,
            json={
                "animal": "cow",
                "confidence": 0.91,
                "location": "North Gate",
                "image_b64": fake_jpeg,
            },
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.get_json()
        self.assertIn("electric_fence", data["deterrent_triggered"])
        self.assertIn("SIMULATED_GSM:NOT_SENT", data["sms_status"])
        self.assertTrue(data["alert"]["image_filename"].startswith("capture_cow_"))

        self._login()
        dash = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dash["stats"]["total_alerts"], 1)
        self.assertEqual(dash["stats"]["sms_sent"], 0)
        self.assertEqual(dash["stats"]["sms_simulated"], 1)
        self.assertEqual(dash["sms_logs"][0]["status"], "SIMULATED (Not Sent)")

    def test_hardware_gsm_sent_reports_real_sent_status(self) -> None:
        resp = self.client.post(
            "/animal_alert",
            headers=self.device_headers,
            json={
                "animal": "intruder",
                "source": "esp32_pir_ultrasonic",
                "distance_cm": 90.0,
                "gsm_sms_sent": True,
            },
        )
        self.assertEqual(resp.status_code, 201)
        self.assertIn("ESP32_SIM800L:SENT", resp.get_json()["sms_status"])

        self._login()
        dash = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dash["stats"]["sms_sent"], 1)
        self.assertEqual(dash["stats"]["sms_simulated"], 0)

    def test_deduplication_prevents_duplicate_alerts_and_sensors_dont_duplicate(self) -> None:
        # Telemetry alone does not create duplicate alerts
        t_resp = self.client.post(
            "/api/sensors",
            headers=self.device_headers,
            json={"node_id": "esp32-1", "pir_motion": True, "distance_cm": 95.0},
        )
        self.assertEqual(t_resp.status_code, 201)

        first = self.client.post(
            "/animal_alert",
            headers=self.device_headers,
            json={"animal": "bird", "source": "raspberry_pi_yolov8", "confidence": 0.85},
        )
        self.assertEqual(first.status_code, 201)

        second = self.client.post(
            "/animal_alert",
            headers=self.device_headers,
            json={"animal": "bird", "source": "raspberry_pi_yolov8", "confidence": 0.87},
        )
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.get_json()["status"], "deduplicated")

        self._login()
        dash = self.client.get("/api/dashboard").get_json()
        self.assertEqual(dash["stats"]["total_alerts"], 1)

    def test_disarm_blocks_deterrents_and_fence_safety_cutoff_works(self) -> None:
        self._login()
        # Trigger fence on
        self.client.post("/api/control", json={"electric_fence_active": True})
        time.sleep(0.3)  # Exceeds MAX_FENCE_ON_SECONDS=0.2 in test config
        cmds = self.client.get("/api/device/commands?node=esp32", headers=self.device_headers).get_json()
        self.assertFalse(cmds["electric_fence_active"])

        # Disarm and verify energizing while disarmed is rejected
        self.client.post("/api/control", json={"system_armed": False})
        bad_ctrl = self.client.post("/api/control", json={"electric_fence_active": True})
        self.assertEqual(bad_ctrl.status_code, 400)


if __name__ == "__main__":
    unittest.main()
