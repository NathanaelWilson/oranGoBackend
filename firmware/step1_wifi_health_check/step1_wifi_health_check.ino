/*
  STEP 1 — Tes paling dasar: ESP32 konek WiFi, lalu GET /health ke backend
  Python di Mac. Belum ada kamera/loadcell sama sekali di step ini.

  Tujuannya cuma memastikan:
  1. ESP32 bisa konek ke WiFi yang sama dengan Mac
  2. ESP32 bisa reach Mac lewat HTTP (bukan masalah firewall/network)

  SEBELUM UPLOAD, isi dulu:
  - WIFI_SSID / WIFI_PASSWORD di bawah
  - MAC_IP_ADDRESS -> IP Mac kamu di jaringan WiFi yang sama
    (cari lewat Terminal di Mac: ipconfig getifaddr en0)

  Backend Python HARUS sudah jalan sebelum upload+run sketch ini:
      uvicorn app.main:app --host 0.0.0.0 --port 8000
*/

#include <WiFi.h>
#include <HTTPClient.h>

const char* WIFI_SSID     = "GANTI_SSID_WIFI";
const char* WIFI_PASSWORD = "GANTI_PASSWORD_WIFI";
const char* MAC_IP_ADDRESS = "192.168.1.23";  // <-- ganti sesuai IP Mac kamu
const int   BACKEND_PORT   = 8000;

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.println();
  Serial.print("Menghubungkan ke WiFi: ");
  Serial.println(WIFI_SSID);

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.print("WiFi terhubung. IP ESP32: ");
  Serial.println(WiFi.localIP());

  testHealthEndpoint();
}

void testHealthEndpoint() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi belum konek, skip test.");
    return;
  }

  HTTPClient http;
  String url = "http://" + String(MAC_IP_ADDRESS) + ":" + String(BACKEND_PORT) + "/health";

  Serial.print("GET ");
  Serial.println(url);

  http.begin(url);
  int httpCode = http.GET();

  if (httpCode > 0) {
    Serial.print("HTTP status: ");
    Serial.println(httpCode);
    Serial.print("Response body: ");
    Serial.println(http.getString());
    if (httpCode == 200) {
      Serial.println("BERHASIL -- ESP32 bisa reach backend Python di Mac.");
    }
  } else {
    Serial.print("GAGAL connect. Error: ");
    Serial.println(http.errorToString(httpCode));
    Serial.println("Cek: IP Mac benar? Mac & ESP32 di WiFi yang SAMA? Backend jalan? Firewall Mac blokir?");
  }

  http.end();
}

void loop() {
  // Kosong -- step 1 cuma jalan sekali di setup()
}
