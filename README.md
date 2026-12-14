# 🌾 Crop Protection from Wild Animals Using IoT

An IoT and AI-powered crop protection system designed to detect wild animals entering agricultural fields and help farmers prevent crop damage through automated alerts and deterrent mechanisms.

## 📌 Project Overview

Agricultural fields are frequently affected by wild animals and birds, resulting in crop damage and financial losses for farmers. Traditional protection methods often require continuous human monitoring.

This project proposes an intelligent crop protection system that combines **Internet of Things (IoT), Computer Vision, and Deep Learning** to monitor agricultural fields, identify potential animal intrusion, and trigger alert mechanisms.

The system uses camera-based animal detection, image processing, a backend notification service, and embedded IoT components to support automated field monitoring.

## 🎯 Objectives

- Detect potential wild animal intrusion in agricultural fields.
- Use computer vision and deep learning for object detection.
- Process camera frames using OpenCV.
- Identify supported animal classes using YOLO.
- Trigger deterrent alerts when qualifying detections occur.
- Provide a web-based dashboard for monitoring system activity.
- Support communication between embedded devices and the backend.

## 🛠️ Technologies Used

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Computer Vision | OpenCV |
| Deep Learning | YOLOv8 |
| Backend | Flask |
| Database | SQLite |
| Frontend | HTML, CSS, JavaScript |
| IoT Microcontroller | ESP32 |
| Embedded Programming | Arduino |
| Testing | Python, Pytest |
| Development Tools | Visual Studio Code |

## 🏗️ System Architecture

The project combines AI-based animal detection with IoT-based monitoring and alert functionality.

### Working Process

1. **Image Capture:** The camera captures images or video frames from the agricultural field.
2. **Image Processing:** OpenCV processes the captured frames.
3. **Animal Detection:** The YOLO object detection model identifies supported objects in the camera feed.
4. **Detection Filtering:** The detection logic evaluates the identified classes and determines whether an alert should be triggered.
5. **Alert Mechanism:** The system processes qualifying detections and activates the configured deterrent logic.
6. **Backend Communication:** Flask handles application requests, detection events, and notification-related operations.
7. **Data Storage:** SQLite stores application records and relevant monitoring information.
8. **Farmer Monitoring:** A web-based dashboard provides an interface to view system information and alerts.

## ⚙️ Key Features

- AI-based wildlife detection using YOLOv8.
- Real-time camera-frame processing using OpenCV.
- Automated detection filtering and alert decision logic.
- Alert cooldown mechanism to reduce repeated notifications.
- Flask-based backend services.
- SQLite database integration.
- Web-based monitoring dashboard.
- ESP32 firmware for embedded IoT functionality.
- Modular architecture separating detection, backend, and frontend components.

## 📂 Project Structure

The project is organized into separate components for better maintainability.

```text
Crop-Protection-from-Wild-Animals-Using-IoT/
│
├── backend/
│   ├── Flask application
│   ├── Database integration
│   └── Notification services
│
├── detector/
│   ├── YOLOv8 detection
│   ├── OpenCV processing
│   └── Detection logic
│
├── frontend/
│   ├── HTML files
│   ├── CSS files
│   └── JavaScript files
│
├── esp32/
│   └── Arduino firmware
│
├── tests/
│   ├── Backend tests
│   └── Detection tests
│
├── docs/
│   └── Architecture and wiring documentation
│
├── requirements.txt
├── README.md
└── .gitignore
```

*Note: This is a logical overview. Refer to the actual repository folders for the exact file locations.*

## 🚀 Installation and Setup

### Prerequisites

- Python 3.10 or a compatible version.
- Visual Studio Code.
- Git.
- Required Python dependencies.
- ESP32 development environment for firmware-related work.

### 1. Clone the Repository

```bash
git clone YOUR_GITHUB_REPOSITORY_URL
```

```bash
cd Crop-Protection-from-Wild-Animals-Using-IoT
```

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the Application

Configure the camera, model weights, database, and device settings according to the project configuration.

The YOLO model weights are not included in the repository and must be obtained separately if required by the detector.

### 5. Run the Application

Start the backend and detection components using their respective application entry points.

Refer to the source files and project documentation for the exact startup commands and hardware configuration.

## 🧪 Testing and Validation

Testing was performed on the available software components to validate important detection and alert-handling logic.

The following detection tests passed:

| Test Scenario | Result |
|---|---|
| Detection filtering | Passed |
| Bird-versus-animal deterrent logic | Passed |
| Alert cooldown mechanism | Passed |

**Test execution:** 3 detection tests passed.

Python static compilation checks also completed successfully.

The backend API tests were not executed during the audit because the required Flask dependencies were unavailable in that environment.

Physical Raspberry Pi and ESP32 hardware integration has not been independently verified.

## ⚠️ Current Limitations

- The YOLOv8n COCO model does not recognize every wildlife species, including deer, wild boar, and monkeys.
- YOLO model weights are not bundled with the repository.
- SMS notification functionality is simulated rather than connected to a live SMS gateway.
- Backend API authentication is not currently implemented.
- Duplicate alerts may occur in certain scenarios.
- Physical hardware integration requires additional validation.

These limitations identify areas for future development and improvement.

## 🔮 Future Enhancements

- Train or fine-tune a wildlife-specific object detection model.
- Improve detection accuracy for region-specific wild animal species.
- Integrate a live SMS or mobile notification service.
- Implement secure authentication and authorization.
- Improve duplicate alert prevention.
- Validate the complete system using physical IoT hardware.
- Introduce solar-powered operation for remote agricultural fields.
- Add historical detection analytics and monitoring reports.

## 🎓 Project Information

**Project Title:** Crop Protection from Wild Animals Using IoT

**Domain:** Internet of Things (IoT), Artificial Intelligence, Computer Vision

**Core Technologies:** Python, OpenCV, YOLOv8, Flask, SQLite, ESP32

**Project Purpose:** Intelligent agricultural monitoring and wildlife intrusion detection.

---

*Developed as an academic project to explore the integration of Artificial Intelligence, Computer Vision, and IoT technologies for agricultural protection.*