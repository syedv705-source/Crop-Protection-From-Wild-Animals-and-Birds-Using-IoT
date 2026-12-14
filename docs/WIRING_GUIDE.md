# Hardware Wiring & Safety Guide

## 1. Raspberry Pi 4 Model B (Vision & Primary Control Unit)

| Component | Pin / Interface | Raspberry Pi BCM Pin | Physical Pin |
|---|---|---|---|
| USB Camera | USB 3.0 / 2.0 Port | USB | USB Port |
| 16x2 I2C LCD (SDA) | I2C1 SDA | GPIO 2 | Pin 3 |
| 16x2 I2C LCD (SCL) | I2C1 SCL | GPIO 3 | Pin 5 |
| 16x2 I2C LCD (VCC / GND) | Power | 5V / GND | Pin 2 / Pin 6 |
| Relay CH1 (Horn Alarm) | Digital Out | GPIO 18 | Pin 12 |
| Relay CH2 (Electric Fence Energizer Trigger) | Digital Out | GPIO 23 | Pin 16 |
| Relay CH3 (Deterrent Light) | Digital Out | GPIO 24 | Pin 18 |

## 2. ESP32 DevKit v1 (Perimeter Sensor & GSM Node)

| Component | Signal | ESP32 GPIO | Notes |
|---|---|---|---|
| PIR Sensor (HC-SR501) | OUT | GPIO 13 | 5V VCC, common GND |
| Ultrasonic (HC-SR04) | TRIG | GPIO 5 | 5V VCC |
| Ultrasonic (HC-SR04) | ECHO | GPIO 18 | Use 1k/2k voltage divider (5V -> 3.3V) |
| SIM800L GSM Module | TXD -> RX2 | GPIO 16 | Power SIM800L with dedicated 4.0V 2A supply |
| SIM800L GSM Module | RXD <- TX2 | GPIO 17 | Voltage-divide ESP32 TX to ~2.8V |
| Relay CH1 (Horn) | IN1 | GPIO 25 | Opto-isolated relay board |
| Relay CH2 (Electric Fence Trigger) | IN2 | GPIO 26 | Low-voltage control trigger ONLY |
| Relay CH3 (Strobe Light) | IN3 | GPIO 27 | Opto-isolated relay board |
| Solar Battery Monitor | ADC1_CH6 | GPIO 34 | 12V battery via resistor voltage divider |

---

## ⚠️ Electric Fence Safety Warning

- **Do NOT connect an actual electric fence directly to microcontroller pins, DIY transformers, or mains AC.**
- Software timers (`MAX_FENCE_ON_SECONDS` on the backend and `MAX_FENCE_ON_MS` / `FENCE_COOLDOWN_MS` in `esp32_field_node.ino`) are **supplementary controls only** and are **not** a certified safety controller.
- Any real field deployment must use a **standards-certified agricultural low-joule solar fence energizer**, opto-isolated relay switching on the low-voltage trigger side only, proper earthing, warning signage, and a physical hardware emergency kill switch.
