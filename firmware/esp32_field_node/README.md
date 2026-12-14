# ESP32 Field Perimeter Node Firmware

This sketch turns an **ESP32 DevKit v1** into a solar-powered perimeter intrusion node with offline GSM SMS backup.

## Components Used
- ESP32 DevKit v1 (Wi-Fi + Dual-Core MCU)
- HC-SR501 PIR Motion Sensor
- HC-SR04 Ultrasonic Distance Sensor
- SIM800L GSM/GPRS Module (2G active SIM card, external 3.7V–4.2V LiPo/buck supply)
- 3-Channel 5V Relay Module (Horn Alarm, Electric Fence Energizer, Strobe Deterrent Light)
- 12V Solar Panel + Charge Controller + Battery Pack

## Uploading via Arduino IDE
1. Install **ESP32 Board Support** in Arduino IDE (`Boards Manager` → `esp32 by Espressif Systems`).
2. Open `esp32_field_node.ino`.
3. Update `WIFI_SSID`, `WIFI_PASSWORD`, `BACKEND_BASE` (your laptop/server IP), and `FARMER_PHONE`.
4. Select **DOIT ESP32 DEVKIT V1**, choose the COM port, and click **Upload**.
