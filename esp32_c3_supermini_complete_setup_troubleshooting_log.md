# ESP32-C3 SuperMini (WX-668): Complete Setup, Soldering & Web App Log

This document records the complete end-to-end process of identifying, soldering, troubleshooting, and programming a **WX-668 ESP32-C3 SuperMini** microcontroller board—culminating in a self-hosted Wi-Fi web application that verifies every GPIO pin in real time.

---

## 1. Hardware Identification & Pinout Reference

### Board Specifications
* **Model:** WX-668 ESP32-C3 SuperMini
* **Chipset:** Espressif ESP32-C3 (32-bit RISC-V single-core, 2.4 GHz Wi-Fi + Bluetooth 5 LE)
* **Onboard Controls & Indicators:**
  * **USB-C Port:** Power input, firmware flashing, and native USB CDC serial communication
  * **`B` (`BOOT`) Button:** Connected to `GPIO 9` (used to enter firmware download mode)
  * **`R` (`RST`) Button:** Hardware reset button
  * **Onboard Blue LED:** Connected to `GPIO 8` (**active-LOW**: `LOW` turns the LED on, `HIGH` turns it off)
  * **Antenna:** Compact 2.4 GHz ceramic chip antenna at the opposite end from the USB-C port

### Complete 16-Pin Layout
With the **component side facing up** (chip and buttons visible) and the **USB-C port at the top**:

| Row Position (Top to Bottom) | Left Edge Pin | Function / Notes | Right Edge Pin | Function / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **1 (Nearest USB-C)** | **`5`** | GPIO 5 (`ADC`) | **`5V`** | 5V Power (USB VBUS) |
| **2** | **`6`** | GPIO 6 | **`G`** | **GND (Ground)** |
| **3** | **`7`** | GPIO 7 | **`3.3`** | 3.3V Regulated Power Output |
| **4** | **`8`** | GPIO 8 (Onboard Blue LED) | **`4`** | GPIO 4 (`ADC`) |
| **5** | **`9`** | GPIO 9 (`BOOT` button) | **`3`** | GPIO 3 (`ADC`) |
| **6** | **`10`** | GPIO 10 | **`2`** | GPIO 2 (`ADC`) |
| **7** | **`20`** | GPIO 20 (`UART RX`) | **`1`** | GPIO 1 (`ADC`) |
| **8 (Nearest Antenna)** | **`21`** | GPIO 21 (`UART TX`) | **`0`** | GPIO 0 (`ADC`) |

> **Important Hardware Warnings:**
> * **`G` (`GND`) Placement:** `G` sits directly between `5V` and `3.3`. Always double-check alignment before inserting wires to avoid shorting power to ground.
> * **Strapping Pin (`GPIO 9`):** Because `GPIO 9` is tied to the `BOOT` button, avoid external circuits that pull `GPIO 9` low during power-on or reset, or the chip will boot into download mode instead of running your sketch.
> * **Unavailable Flash Pins (`GPIO 11`–`13`):** Unlike the ESP32-S3, pins `11`–`13` on the ESP32-C3 are connected internally to flash memory and are not exposed on the SuperMini edges. Referencing them in code will cause runtime crashes.

---

## 2. Breadboard-Aligned Soldering

To mount the board reliably onto a solderless breadboard while keeping the buttons and USB-C port accessible:

1. **Use the breadboard as an alignment jig:** Insert the long ends of the two 8-pin male header strips into parallel rows straddling the breadboard's center channel.
2. **Seat the board face-up:** Lower the ESP32-C3 SuperMini onto the short protruding ends of the pins so the silkscreen labels face down toward the breadboard and the chip, buttons, and USB-C port face upward.
3. **Tack opposite corners first:** Using standard **rosin-core electronics solder** (which already contains built-in flux; never use corrosive plumbing/acid flux), solder one corner pin on each side first and verify the board sits completely flat.
4. **Solder the remaining joints:** Heat both the gold pad and the pin simultaneously for 1–2 seconds before feeding solder until a smooth, shiny, cone-shaped fillet forms around each pin with clear separation from neighboring pins.

---

## 3. Arduino IDE Configuration & USB Troubleshooting Log

### Correct Arduino IDE Settings
* **Board Package:** `esp32` by Espressif Systems (installed via Boards Manager)
* **Board:** `ESP32C3 Dev Module` *(initially misidentified as ESP32-S3 / ESP32 Dev Module)*
* **USB CDC On Boot:** `Enabled` *(critical for `Serial.print()` output over USB-C)*
* **Serial Monitor Baud Rate:** `115200`

### Issues Encountered & How Each Was Resolved

| Symptom / Error Message | Root Cause | Solution Applied |
| :--- | :--- | :--- |
| **Repeating Windows USB connect/disconnect chime** | The board was stuck in a continuous reboot loop, dropping its virtual COM port every second. | Forced manual bootloader mode: unplugged USB, held **`B` (`BOOT`)**, plugged USB back in, waited 1 second, and released `B`. |
| **`could not open port 'COM7': OSError(22, 'The semaphore timeout period has expired.')`** | The COM port disconnected mid-upload due to the reboot loop and incorrect board target (`ESP32 Dev Module`). | Switched board to **`ESP32C3 Dev Module`**, entered bootloader mode with `B`, and re-selected the newly assigned COM port (`COM11`). |
| **`Serial port COM1: Failed to connect to ESP32-S3: No serial data received`** | Arduino IDE defaulted to the motherboard's built-in `COM1` port because the board wasn't in bootloader mode or the active USB port wasn't selected. | Verified baseline ports unplugged, entered bootloader mode via `B`, and explicitly selected the new USB COM port under **Tools → Port**. |
| **Serial Monitor completely blank after upload** | 1) Attempting to configure `GPIO 11`–`13` crashed the ESP32-C3.<br>2) `USB CDC On Boot` was disabled during compilation.<br>3) Pressing `R` resets the native USB peripheral, requiring a port re-selection. | Updated pin array to `{0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 21}`, set **`USB CDC On Boot: Enabled`**, re-uploaded, pressed `R`, and re-selected the active port before opening Serial Monitor. |
| **Wi-Fi Access Point (`ESP32C3-PinTester`) invisible on phone/PC** | On the WX-668 ESP32-C3 SuperMini, default maximum TX power (`19.5 dBm`) causes RF self-interference near the compact ceramic antenna, preventing 2.4 GHz beacons from being received cleanly. | Added `WiFi.setTxPower(WIFI_POWER_8_5dBm);` and explicitly set 2.4 GHz Channel 1 (`WiFi.softAP(AP_SSID, AP_PASS, 1)`), then refreshed Wi-Fi scanning on the client device. |

---

## 4. Continuity & Bridge Testing Methodology (`INPUT_PULLUP`)

To verify every soldered header joint without external resistors:

1. **Internal Pull-Ups:** All 13 safe edge GPIOs (`0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 21`) were initialized with `pinMode(pin, INPUT_PULLUP)`, holding each unconnected pin internally at `HIGH` ($\approx 3.3\text{ V}$).
2. **Ground Probe:** One end of a jumper wire was plugged into the breadboard row for **`G` (`GND`)**, and the free end was touched sequentially to each of the 13 GPIO breadboard rows *(strictly avoiding `5V` and `3.3` to prevent power shorts)*.
3. **Diagnostic Logic:**
   * **Pin transitions `HIGH` $\rightarrow$ `LOW`:** Confirms a solid electrical path from the breadboard row, through the soldered header pin, into the ESP32-C3 die.
   * **Pin stays `HIGH`:** Indicates a cold solder joint or poor breadboard contact.
   * **Multiple pins transition `LOW` simultaneously:** Flags an accidental solder bridge between adjacent pins.

**Final Serial Tracker Result:**
```text
Progress: 13 / 13 pins verified
PASSED : 0 1 2 3 4 5 6 7 8 9 10 20 21 
MISSING: NONE - ALL PINS PASSED!
```

---

## 5. Final Self-Hosted Web App Pin Tester (Complete Source Code)

This final Arduino sketch turns the ESP32-C3 SuperMini into a standalone 2.4 GHz Wi-Fi Access Point (`ESP32C3-PinTester`, password `12345678`) serving an interactive mobile-friendly dashboard at **`http://192.168.4.1`**. It tests the Wi-Fi radio, onboard LED (`GPIO 8`), and all 13 GPIO pins simultaneously.

```cpp
#include <WiFi.h>
#include <WebServer.h>

const char* AP_SSID = "ESP32C3-PinTester";
const char* AP_PASS = "12345678";

WebServer server(80);

// All 13 safe edge GPIOs on the WX-668 ESP32-C3 SuperMini
const int pins[] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 21};
const int numPins = sizeof(pins) / sizeof(pins[0]);

bool passed[numPins] = {false};
bool activeNow[numPins] = {false};
String bridgeWarning = "";

const char INDEX_HTML[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ESP32-C3 SuperMini Pin Tester</title>
  <style>
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body { margin: 0; padding: 20px; background: #0f172a; color: #f8fafc; display: flex; justify-content: center; }
    .app { width: 100%; max-width: 440px; }
    h1 { font-size: 1.25rem; margin: 0 0 4px; text-align: center; }
    .sub { color: #94a3b8; font-size: 0.85rem; text-align: center; margin-bottom: 16px; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 14px; padding: 16px; margin-bottom: 14px; }
    .progress-row { display: flex; justify-content: space-between; font-size: 0.9rem; font-weight: 600; margin-bottom: 8px; }
    .bar-bg { height: 10px; background: #0f172a; border-radius: 999px; overflow: hidden; }
    .bar-fill { height: 100%; width: 0%; background: #10b981; transition: width 0.2s ease; }
    .alert { display: none; background: #7f1d1d; border: 1px solid #ef4444; color: #fecaca; padding: 10px 12px; border-radius: 10px; font-size: 0.85rem; margin-bottom: 14px; }
    .board { background: #090d16; border: 2px solid #475569; border-radius: 14px; padding: 14px 10px; position: relative; }
    .usbc { width: 84px; height: 22px; background: #94a3b8; color: #0f172a; font-size: 0.7rem; font-weight: 700; border-radius: 4px; margin: -24px auto 12px; display: flex; align-items: center; justify-content: center; letter-spacing: 0.5px; }
    .view-note { text-align: center; font-size: 0.72rem; color: #64748b; margin-bottom: 10px; }
    .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 18px; }
    .pin { display: flex; align-items: center; justify-content: space-between; padding: 7px 10px; border-radius: 8px; background: #1e293b; border: 1px solid #334155; font-size: 0.85rem; font-weight: 600; transition: all 0.15s ease; }
    .pin small { font-weight: 400; color: #94a3b8; font-size: 0.72rem; }
    .pin.passed { background: #064e3b; border-color: #10b981; color: #ecfdf5; }
    .pin.passed small { color: #a7f3d0; }
    .pin.active { background: #0e7490; border-color: #22d3ee; transform: scale(1.03); }
    .pin.pwr { background: #172033; border-color: #475569; color: #cbd5e1; }
    .pin.gnd { background: #1e1b4b; border-color: #818cf8; color: #e0e7ff; }
    .btns { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    button { padding: 11px; border: none; border-radius: 10px; font-weight: 600; font-size: 0.88rem; cursor: pointer; }
    .btn-led { background: #2563eb; color: #fff; }
    .btn-led:active { background: #1d4ed8; }
    .btn-rst { background: #334155; color: #f8fafc; }
    .btn-rst:active { background: #475569; }
    .legend { display: flex; justify-content: center; gap: 14px; font-size: 0.75rem; color: #94a3b8; margin-top: 12px; }
    .dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 4px; }
  </style>
</head>
<body>
  <div class="app">
    <h1>ESP32-C3 SuperMini Tester</h1>
    <div class="sub">Touch a wire from <strong>G (GND)</strong> to each GPIO pin</div>

    <div class="card">
      <div class="progress-row">
        <span id="countText">0 / 13 Pins Verified</span>
        <span id="pctText">0%</span>
      </div>
      <div class="bar-bg"><div class="bar-fill" id="barFill"></div></div>
    </div>

    <div class="alert" id="bridgeBox"></div>

    <div class="card">
      <div class="board">
        <div class="usbc">USB-C</div>
        <div class="view-note">Top View (Chip &amp; Buttons Facing Up)</div>
        <div class="grid" id="pinGrid"></div>
      </div>
      <div class="legend">
        <span><i class="dot" style="background:#334155"></i>Untested</span>
        <span><i class="dot" style="background:#22d3ee"></i>Touching</span>
        <span><i class="dot" style="background:#10b981"></i>Verified</span>
      </div>
    </div>

    <div class="btns">
      <button class="btn-led" onclick="blinkLed()">Blink Blue LED</button>
      <button class="btn-rst" onclick="resetPins()">Reset Tracker</button>
    </div>
  </div>

  <script>
    const leftPins = [
      { id: 5, label: "GPIO 5", tag: "ADC" },
      { id: 6, label: "GPIO 6", tag: "" },
      { id: 7, label: "GPIO 7", tag: "" },
      { id: 8, label: "GPIO 8", tag: "LED" },
      { id: 9, label: "GPIO 9", tag: "BOOT" },
      { id: 10, label: "GPIO 10", tag: "" },
      { id: 20, label: "GPIO 20", tag: "RX" },
      { id: 21, label: "GPIO 21", tag: "TX" }
    ];
    const rightPins = [
      { id: "5V", label: "5V", tag: "PWR", type: "pwr" },
      { id: "G",  label: "G",  tag: "GND", type: "gnd" },
      { id: "3.3",label: "3.3",tag: "PWR", type: "pwr" },
      { id: 4, label: "GPIO 4", tag: "ADC" },
      { id: 3, label: "GPIO 3", tag: "ADC" },
      { id: 2, label: "GPIO 2", tag: "ADC" },
      { id: 1, label: "GPIO 1", tag: "ADC" },
      { id: 0, label: "GPIO 0", tag: "ADC" }
    ];

    const grid = document.getElementById("pinGrid");
    for (let i = 0; i < 8; i++) {
      [leftPins[i], rightPins[i]].forEach(p => {
        const div = document.createElement("div");
        div.className = "pin " + (p.type || "");
        div.id = "pin-" + p.id;
        div.innerHTML = `<span>${p.label}</span><small>${p.tag}</small>`;
        grid.appendChild(div);
      });
    }

    async function poll() {
      try {
        const res = await fetch("/status");
        const data = await res.json();
        const passedSet = new Set(data.passed);
        const activeSet = new Set(data.active);

        document.querySelectorAll(".pin").forEach(el => {
          const id = el.id.replace("pin-", "");
          if (isNaN(id)) return;
          const num = Number(id);
          el.classList.toggle("passed", passedSet.has(num));
          el.classList.toggle("active", activeSet.has(num));
        });

        const count = data.passed.length;
        const pct = Math.round((count / 13) * 100);
        document.getElementById("countText").textContent =
          count === 13 ? "13 / 13 — ALL PINS PASSED!" : `${count} / 13 Pins Verified`;
        document.getElementById("pctText").textContent = pct + "%";
        document.getElementById("barFill").style.width = pct + "%";

        const box = document.getElementById("bridgeBox");
        if (data.bridge) {
          box.style.display = "block";
          box.textContent = "Warning: " + data.bridge;
        } else {
          box.style.display = "none";
        }
      } catch (e) {}
    }

    function blinkLed() { fetch("/led"); }
    function resetPins() { fetch("/reset").then(poll); }

    setInterval(poll, 200);
    poll();
  </script>
</body>
</html>
)rawliteral";

void scanPins() {
  int lowCount = 0;
  String lowList = "";
  for (int i = 0; i < numPins; i++) {
    bool isLow = (digitalRead(pins[i]) == LOW);
    activeNow[i] = isLow;
    if (isLow) {
      passed[i] = true;
      lowCount++;
      if (lowList.length() > 0) lowList += " + ";
      lowList += "GPIO" + String(pins[i]);
    }
  }
  if (lowCount > 1) {
    bridgeWarning = "Multiple pins triggered together (" + lowList + ") — check for a solder bridge.";
  }
}

void handleRoot() {
  server.send_P(200, "text/html", INDEX_HTML);
}

void handleStatus() {
  String json = "{\"passed\":[";
  bool first = true;
  for (int i = 0; i < numPins; i++) {
    if (passed[i]) {
      if (!first) json += ",";
      json += String(pins[i]);
      first = false;
    }
  }
  json += "],\"active\":[";
  first = true;
  for (int i = 0; i < numPins; i++) {
    if (activeNow[i]) {
      if (!first) json += ",";
      json += String(pins[i]);
      first = false;
    }
  }
  json += "],\"bridge\":\"" + bridgeWarning + "\"}";
  server.send(200, "application/json", json);
}

void handleLed() {
  pinMode(8, OUTPUT);
  for (int i = 0; i < 3; i++) {
    digitalWrite(8, LOW);  // Onboard blue LED is active-LOW
    delay(120);
    digitalWrite(8, HIGH);
    delay(120);
  }
  pinMode(8, INPUT_PULLUP); // Return GPIO8 to pin-testing mode
  server.send(200, "text/plain", "OK");
}

void handleReset() {
  for (int i = 0; i < numPins; i++) {
    passed[i] = false;
    activeNow[i] = false;
  }
  bridgeWarning = "";
  server.send(200, "text/plain", "RESET");
}

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < numPins; i++) {
    pinMode(pins[i], INPUT_PULLUP);
  }

  WiFi.disconnect(true);
  delay(100);
  WiFi.mode(WIFI_AP);
  bool apStarted = WiFi.softAP(AP_SSID, AP_PASS, 1); // Channel 1 (2.4 GHz)
  WiFi.setTxPower(WIFI_POWER_8_5dBm); // Prevents RF self-interference on SuperMini

  server.on("/", handleRoot);
  server.on("/status", handleStatus);
  server.on("/led", handleLed);
  server.on("/reset", handleReset);
  server.begin();

  delay(1000);
  Serial.println(apStarted ? "AP Status: OK" : "AP Status: FAILED");
  Serial.println("SSID: " + String(AP_SSID) + " | IP: " + WiFi.softAPIP().toString());
}

void loop() {
  scanPins();
  server.handleClient();
}
```

---

## 6. Key Takeaways & Checklist for Future Projects

* **Always verify board variant before coding:** Confirm whether a SuperMini board is an **ESP32-C3** (16 pins, `GPIO 0–10, 20, 21`) or **ESP32-S3** (18 pins) by checking the silkscreen on the back.
* **Keep `USB CDC On Boot` enabled:** Whenever using native USB-C on an ESP32-C3, enable this option under **Tools** so `Serial` prints reliably to the Serial Monitor.
* **Remember the `8.5 dBm` Wi-Fi setting:** On compact ESP32-C3 SuperMini boards with ceramic antennas, capping TX power with `WiFi.setTxPower(WIFI_POWER_8_5dBm)` avoids self-interference and stabilizes Wi-Fi connections.
* **Power rails (`5V` and `3.3`) require multimeter verification:** Software `INPUT_PULLUP` tests confirm all 13 GPIO pins and `G` (`GND`); use a multimeter across `G`–`3.3` ($\approx 3.3\text{ V}$) and `G`–`5V` ($\approx 4.7\text{–}5.0\text{ V}$) to verify the two power pins.