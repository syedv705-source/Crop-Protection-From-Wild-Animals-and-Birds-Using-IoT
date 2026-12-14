# Project Audit & Verification Status

This file tracks verification across software, simulation, security, and physical hardware.

| # | Area | Status | Notes |
|---|---|---|---|
| 1 | Backend API & Database | Verified (Local) | Flask startup, SQLite schema/persistence, `/animal_alert`, `/api/sensors`, `/api/control`, `/api/dashboard`, input validation, and 400/401/404 error handling verified via automated tests. |
| 2 | Dashboard Functionality | Verified (Local) | Login/logout flow, live status polling, LCD mirror, relay toggles, acknowledgements, snapshot rendering, and responsive layout verified. |
| 3 | Animal Detection (YOLOv8) | Unit Verified; Live Weights Optional | Detection filtering, cooldowns, and hardware abstraction tested. Live inference requires installing `ultralytics` + `opencv-python` (and custom `.pt` weights for non-COCO species like `wild boar`, `deer`, `monkey`). |
| 4 | Alert Pipeline | Verified (Local) | Detection/Simulation → Backend → Deduplication → SQLite → Honest `SIMULATED (Not Sent)` or real Twilio/SMTP/Hardware SMS log verified end-to-end. |
| 5 | ESP32 Simulation | Verified (Local) | `scripts/simulate_esp32_node.py` verified against authenticated `/api/sensors` and `/animal_alert`. |
| 6 | Raspberry Pi Hardware | Hardware Pending | `RPi.GPIO` + `RPLCD` controller implemented; requires physical Raspberry Pi 4B + camera + relay board + I2C LCD to verify on-device. |
| 7 | ESP32 Physical Hardware | Hardware Pending | Arduino sketch (`esp32_field_node.ino`) implemented with `X-API-Key`, SIM800L AT commands, and pulsed fence safety cutoff; requires physical ESP32 + SIM800L + sensors to verify. |
| 8 | Security & Reliability | Verified (Local) | Session auth (`/login`), `X-API-Key` device auth, payload validation, alert deduplication, disarmed-state relay lock, and `MAX_FENCE_ON_SECONDS` auto-cutoff verified. |
| 9 | GitHub Readiness | Ready | `README.md`, `LICENSE` (MIT), `.gitignore`, `.env.example`, `requirements.txt`, `docs/`, and unit tests included. |
