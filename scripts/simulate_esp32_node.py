"""Simulates an ESP32 PIR + Ultrasonic + Solar node streaming telemetry & alerts to the backend."""

from __future__ import annotations

import argparse
import os
import random
import time

import requests


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate ESP32 field sensor node telemetry")
    parser.add_argument("--backend", default="http://127.0.0.1:5000", help="Backend URL")
    parser.add_argument(
        "--api-key",
        default=os.getenv("DEVICE_API_KEY", "cropguard-device-key-change-me"),
        help="Device API key",
    )
    parser.add_argument("--cycles", type=int, default=5, help="Number of telemetry messages")
    parser.add_argument("--interval", type=float, default=1.5, help="Seconds between packets")
    args = parser.parse_args()

    base = args.backend.rstrip("/")
    headers = {"X-API-Key": args.api_key}

    for i in range(args.cycles):
        pir = i == args.cycles - 1
        dist = 82.5 if pir else round(random.uniform(220.0, 380.0), 1)
        payload = {
            "node_id": "esp32-field-01",
            "pir_motion": pir,
            "distance_cm": dist,
            "battery_voltage": round(12.3 + random.uniform(0.0, 0.4), 2),
            "solar_charging": True,
            "signal_strength": random.randint(-68, -52),
        }
        resp = requests.post(f"{base}/api/sensors", json=payload, headers=headers, timeout=5)
        print(f"[{i + 1}/{args.cycles}] Telemetry PIR={pir} Dist={dist}cm -> HTTP {resp.status_code}")

        if pir:
            alert_resp = requests.post(
                f"{base}/animal_alert",
                json={
                    "animal": "intruder",
                    "source": "esp32_pir_ultrasonic",
                    "location": "Field 1 - North Boundary",
                    "distance_cm": dist,
                    "confidence": 0.90,
                    "gsm_sms_sent": False,
                },
                headers=headers,
                timeout=5,
            )
            print(f"[ESP32 ALERT] Intrusion posted -> HTTP {alert_resp.status_code}")

        if i < args.cycles - 1:
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
