# System Architecture & Execution Flow

This document explains how **CropGuard IoT (Crop Protection from Wild Animals and Birds Using IoT)** executes at runtime—unifying the Raspberry Pi AI camera, ESP32 perimeter sensors, GSM SMS fallback, relay-driven deterrents, and the authenticated Flask Farmer Dashboard.

> **Note on Project Scope vs. Academic Report:** The academic report emphasizes a Raspberry Pi 4 + USB camera + YOLOv5 + Relay + Horn + 16x2 LCD prototype while referencing ESP32/PIR/Ultrasonic/GSM in the system requirements. This repository unifies both into one working architecture using **YOLOv8 (`ultralytics`) + OpenCV** (replacing YOLOv5), an **ESP32 + SIM800L** perimeter node, and an authenticated **Flask** dashboard.

## 1. End-to-End Flow

```
+-------------------------------------------------------------------+
|                      AGRICULTURAL FIELD                           |
|                                                                   |
|  [USB Camera] ---> [Raspberry Pi 4B]                              |
|                    - OpenCV frame capture                         |
|                    - YOLOv8 (ultralytics) animal & bird detection |
|                    - GPIO Relays -> Horn, Fence Pulse, Light      |
|                    - 16x2 I2C LCD Status Display                  |
|                          |                                        |
|                          | HTTP POST /animal_alert (X-API-Key)    |
|                          v                                        |
|  [PIR + Ultrasonic] -> [ESP32 Node] ---> [SIM800L GSM] -> SMS     |
|                    - Distance check (<150 cm)                     |
|                    - Pulsed fence safety cutoff (3s max/10s rest) |
|                    - Polls /api/device/commands (X-API-Key)     |
|                          |                                        |
+--------------------------|----------------------------------------+
                           | HTTP POST /api/sensors & /animal_alert
                           v
+-------------------------------------------------------------------+
|                   FLASK BACKEND & DASHBOARD                       |
|  - Session Login (/login) + Device API Key (X-API-Key)            |
|  - Input Validation + Alert Deduplication (ALERT_DEDUP_SECONDS)   |
|  - Electric Fence Safety Auto-Cutoff (MAX_FENCE_ON_SECONDS)       |
|  - SQLite Persistence (alerts, sensor_logs, sms_logs, state)      |
|  - Notification Engine (Honest SIMULATED_GSM vs Real Twilio/SMTP) |
+-------------------------------------------------------------------+
```

## 2. YOLOv8 Weights & Supported Species
- **Standard COCO Weights (`yolov8n.pt`)**: Auto-downloaded by `ultralytics` on first run (not committed to Git). Out-of-the-box COCO classes supported: `bird`, `cat`, `dog`, `horse`, `sheep`, `cow`, `elephant`, `bear`, `zebra`, `giraffe`.
- **Custom Regional Wildlife (`wild boar`, `deer`, `monkey`, `crow`, etc.)**: Standard COCO weights do **not** contain these labels. Train or supply a custom YOLOv8 `.pt` file and set `YOLO_MODEL=path/to/best.pt` in `.env`.

## 3. Alert Deduplication & Honest Notification Reporting
- **No Sensor-to-Alert Duplication**: `/api/sensors` records telemetry only; intrusions are explicitly reported via `/animal_alert`.
- **Server-Side Deduplication**: Identical `(source, animal_type)` alerts within `ALERT_DEDUP_SECONDS` (default `10s`) are suppressed so overlapping detections do not spam alerts.
- **Honest SMS Status**: When real Twilio, SMTP Email, or ESP32 SIM800L hardware confirmation (`gsm_sms_sent: true`) is absent, the backend logs `channel="SIMULATED_GSM"` and `status="SIMULATED (Not Sent)"` so simulated tests are never mistaken for delivered SMS messages.
