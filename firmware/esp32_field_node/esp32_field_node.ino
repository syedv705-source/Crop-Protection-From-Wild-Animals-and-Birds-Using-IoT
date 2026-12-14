/*
 * CropGuard IoT - ESP32 Field Perimeter Node Firmware
 * Hardware:
 *   - ESP32 DevKit v1
 *   - PIR Motion Sensor (HC-SR501)
 *   - Ultrasonic Distance Sensor (HC-SR04)
 *   - SIM800L GSM Module (UART2) for offline SMS alerts
 *   - 3-Channel Opto-Isolated Relay Module:
 *       CH1 -> Horn / Siren
 *       CH2 -> Certified Low-Joule Solar Electric Fence Energizer Trigger (pulsed + safety cutoff)
 *       CH3 -> Deterrent Strobe Light
 *   - Battery / Solar Voltage Divider on ADC1
 *
 * SAFETY NOTICE:
 *   Relay CH2 must ONLY switch the low-voltage control/trigger side of a certified
 *   agricultural solar fence energizer with hardware opto-isolation and a physical
 *   master kill switch. Never connect unregulated high voltage or mains AC directly.
 */

#include <WiFi.h>
#include <HTTPClient.h>

// ---------------- USER CONFIGURATION ----------------
const char* WIFI_SSID      = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD  = "YOUR_WIFI_PASSWORD";
const char* BACKEND_BASE   = "http://192.168.1.100:5000";
const char* DEVICE_API_KEY = "cropguard-device-key-change-me";
const char* FARMER_PHONE   = "+919876543210";
const char* NODE_ID        = "esp32-field-01";
const char* FIELD_LOC      = "Field 1 - North Boundary";

// Set true if your relay module is Active-LOW (most optocoupler boards are)
const bool RELAY_ACTIVE_LOW = true;

// ---------------- PIN DEFINITIONS ----------------
constexpr int PIN_PIR          = 13;
constexpr int PIN_TRIG         = 5;
constexpr int PIN_ECHO         = 18;
constexpr int PIN_RELAY_HORN   = 25;
constexpr int PIN_RELAY_FENCE  = 26;
constexpr int PIN_RELAY_LIGHT  = 27;
constexpr int PIN_BAT_ADC      = 34;

// SIM800L UART2 pins
constexpr int PIN_GSM_RX       = 16;  // Connect to SIM800L TX
constexpr int PIN_GSM_TX       = 17;  // Connect to SIM800L RX (via voltage divider)

// ---------------- TIMING, PULSING & SAFETY LIMITS ----------------
constexpr float INTRUSION_DIST_CM          = 150.0f;
constexpr unsigned long TELEMETRY_MS       = 5000;
constexpr unsigned long CMD_POLL_MS        = 2500;
constexpr unsigned long ALERT_COOLDOWN_MS  = 15000;
constexpr unsigned long DETERRENT_HOLD_MS  = 5000;
constexpr unsigned long MAX_FENCE_ON_MS    = 3000;   // Max continuous fence energizer trigger
constexpr unsigned long FENCE_COOLDOWN_MS  = 10000;  // Mandatory rest window after fence cutoff

HardwareSerial gsmSerial(2);

bool systemArmed         = true;
bool remoteHorn          = false;
bool remoteFence         = false;
bool remoteLight         = false;
bool fenceRelayCurrentlyOn = false;
unsigned long fenceOnStartedAt  = 0;
unsigned long fenceCooldownUntil = 0;
unsigned long lastTelemetryTs   = 0;
unsigned long lastCmdPollTs     = 0;
unsigned long lastAlertTs       = 0;
unsigned long deterrentUntil    = 0;

void writeRelay(int pin, bool active) {
  int level = RELAY_ACTIVE_LOW ? (active ? LOW : HIGH) : (active ? HIGH : LOW);
  digitalWrite(pin, level);
}

void writeFenceRelayWithSafety(bool requestedOn, unsigned long now) {
  if (!systemArmed || now < fenceCooldownUntil) {
    if (fenceRelayCurrentlyOn) {
      fenceRelayCurrentlyOn = false;
      writeRelay(PIN_RELAY_FENCE, false);
    }
    return;
  }

  if (requestedOn) {
    if (!fenceRelayCurrentlyOn) {
      fenceRelayCurrentlyOn = true;
      fenceOnStartedAt = now;
      writeRelay(PIN_RELAY_FENCE, true);
    } else if (now - fenceOnStartedAt >= MAX_FENCE_ON_MS) {
      // Hard safety cutoff + mandatory cooldown
      fenceRelayCurrentlyOn = false;
      fenceCooldownUntil = now + FENCE_COOLDOWN_MS;
      writeRelay(PIN_RELAY_FENCE, false);
      Serial.println("[SAFETY] Electric fence relay auto-cutoff reached; entering cooldown.");
    }
  } else if (fenceRelayCurrentlyOn) {
    fenceRelayCurrentlyOn = false;
    writeRelay(PIN_RELAY_FENCE, false);
  }
}

float readUltrasonicCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  long duration = pulseIn(PIN_ECHO, HIGH, 30000);
  if (duration == 0) {
    return 400.0f;
  }
  return (duration * 0.0343f) / 2.0f;
}

float readBatteryVoltage() {
  int raw = analogRead(PIN_BAT_ADC);
  return (raw / 4095.0f) * 3.3f * 4.5f;
}

bool initGSM() {
  gsmSerial.begin(9600, SERIAL_8N1, PIN_GSM_RX, PIN_GSM_TX);
  delay(1000);
  gsmSerial.println("AT");
  delay(400);
  bool ok = gsmSerial.find("OK");
  gsmSerial.println("AT+CMGF=1");
  delay(300);
  return ok;
}

bool sendGsmSms(const String& message) {
  Serial.println("[GSM] Sending SMS: " + message);
  gsmSerial.println("AT+CMGF=1");
  delay(250);
  gsmSerial.print("AT+CMGS=\"");
  gsmSerial.print(FARMER_PHONE);
  gsmSerial.println("\"");
  delay(350);
  gsmSerial.print(message);
  delay(150);
  gsmSerial.write(26);
  delay(1500);
  return gsmSerial.find("+CMGS:") || gsmSerial.find("OK");
}

void postJson(const String& path, const String& jsonBody) {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }
  HTTPClient http;
  http.begin(String(BACKEND_BASE) + path);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", DEVICE_API_KEY);
  int code = http.POST(jsonBody);
  Serial.printf("[HTTP] POST %s -> %d\n", path.c_str(), code);
  http.end();
}

void pollRemoteCommands() {
  if (WiFi.status() != WL_CONNECTED) {
    return;
  }
  HTTPClient http;
  http.begin(String(BACKEND_BASE) + "/api/device/commands?node=esp32");
  http.addHeader("X-API-Key", DEVICE_API_KEY);
  int code = http.GET();
  if (code == 200) {
    String body = http.getString();
    systemArmed = body.indexOf("\"system_armed\":true") >= 0;
    remoteHorn  = body.indexOf("\"horn_active\":true") >= 0;
    remoteFence = body.indexOf("\"electric_fence_active\":true") >= 0;
    remoteLight = body.indexOf("\"deterrent_light_active\":true") >= 0;
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);

  pinMode(PIN_RELAY_HORN, OUTPUT);
  pinMode(PIN_RELAY_FENCE, OUTPUT);
  pinMode(PIN_RELAY_LIGHT, OUTPUT);
  writeRelay(PIN_RELAY_HORN, false);
  writeRelay(PIN_RELAY_FENCE, false);
  writeRelay(PIN_RELAY_LIGHT, false);

  initGSM();

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting to WiFi");
  unsigned long startWait = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startWait < 12000) {
    delay(400);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("WiFi connected! IP: " + WiFi.localIP().toString());
  } else {
    Serial.println("WiFi unavailable — operating in GSM SMS fallback mode.");
  }
}

void loop() {
  unsigned long now = millis();
  bool pirDetected = digitalRead(PIN_PIR) == HIGH;
  float distCm = readUltrasonicCm();
  float batV = readBatteryVoltage();

  bool intrusion = systemArmed && pirDetected && (distCm <= INTRUSION_DIST_CM);

  if (intrusion) {
    deterrentUntil = now + DETERRENT_HOLD_MS;
    if (now - lastAlertTs >= ALERT_COOLDOWN_MS) {
      lastAlertTs = now;
      bool smsOk = sendGsmSms("ALERT: Wildlife intrusion at " + String(FIELD_LOC) +
                              " (dist=" + String(distCm, 0) + "cm). Fence pulse & Horn ON.");
      String alertJson = String("{\"animal\":\"intruder\",\"source\":\"esp32_pir_ultrasonic\",") +
                         "\"location\":\"" + FIELD_LOC + "\"," +
                         "\"distance_cm\":" + String(distCm, 1) + "," +
                         "\"gsm_sms_sent\":" + (smsOk ? "true" : "false") + "," +
                         "\"confidence\":0.90}";
      postJson("/animal_alert", alertJson);
    }
  }

  bool localDeterrentActive = systemArmed && (now < deterrentUntil);
  writeRelay(PIN_RELAY_HORN, systemArmed && (localDeterrentActive || remoteHorn));
  writeRelay(PIN_RELAY_LIGHT, systemArmed && (localDeterrentActive || remoteLight));
  writeFenceRelayWithSafety(localDeterrentActive || remoteFence, now);

  if (now - lastTelemetryTs >= TELEMETRY_MS) {
    lastTelemetryTs = now;
    String sensorJson = String("{\"node_id\":\"") + NODE_ID + "\"," +
                        "\"pir_motion\":" + (pirDetected ? "true" : "false") + "," +
                        "\"distance_cm\":" + String(distCm, 1) + "," +
                        "\"battery_voltage\":" + String(batV, 2) + "," +
                        "\"solar_charging\":true," +
                        "\"signal_strength\":" + String(WiFi.RSSI()) + "}";
    postJson("/api/sensors", sensorJson);
  }

  if (now - lastCmdPollTs >= CMD_POLL_MS) {
    lastCmdPollTs = now;
    pollRemoteCommands();
  }

  delay(100);
}
