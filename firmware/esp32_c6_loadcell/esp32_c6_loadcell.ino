/*
  ESP32-C6 + LOAD CELL (HX711) — board load cell yang TERPISAH dari ESP32-CAM.

  Board ini TIDAK mengirim apa-apa ke Mac. Tugasnya cuma satu: baca berat
  dari load cell terus-menerus, dan menyajikannya lewat HTTP server kecil
  di jaringan lokal (GET /weight), supaya board ESP32-CAM bisa "nanya"
  berat terbaru pas mau kirim foto ke Mac.

  Kenapa begini (bukan C6 yang langsung kirim ke Mac): karena kamu mau
  yang benar-benar kirim ke Mac itu ESP32-CAM (foto+berat jadi satu
  request /grade). C6 cuma jadi "sumber data berat" yang di-poll CAM.

  Library tambahan yang perlu di-install lewat Library Manager:
  - HX711 (by Bogdan Necula)

  WAJIB dilakukan SEBELUM dipakai serius:
  - Kalibrasi CALIBRATION_FACTOR di bawah. Caranya: pasang beban yang
    beratnya SUDAH DIKETAHUI (misal 100g), baca raw reading HX711 lewat
    scale.get_units(10), lalu CALIBRATION_FACTOR = raw_reading / berat_asli.
    (banyak tutorial "HX711 calibration sketch" kalau butuh contoh lengkap)
*/

#include <WiFi.h>
#include <WebServer.h>
#include <HX711.h>

const char* WIFI_SSID     = "GANTI_SSID_WIFI";
const char* WIFI_PASSWORD = "GANTI_PASSWORD_WIFI";

// --- Pin HX711 -- SESUAIKAN dengan wiring asli kamu ke ESP32-C6 ---
const int LOADCELL_DOUT_PIN = 4;
const int LOADCELL_SCK_PIN  = 5;

// --- TODO: ganti dengan hasil kalibrasi load cell kamu sendiri ---
float CALIBRATION_FACTOR = 420.0;

HX711 scale;
WebServer server(80);

void handleGetWeight() {
  float grams = scale.get_units(5);  // rata-rata 5 pembacaan, lebih stabil
  if (grams < 0) grams = 0;

  String json = "{\"weight_grams\":" + String(grams, 1) + "}";
  server.send(200, "application/json", json);

  Serial.print("GET /weight -> ");
  Serial.println(json);
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  scale.begin(LOADCELL_DOUT_PIN, LOADCELL_SCK_PIN);
  scale.set_scale(CALIBRATION_FACTOR);
  scale.tare();  // nolkan timbangan saat kosong -- pastikan tidak ada beban saat boot
  Serial.println("Load cell siap (sudah di-tare).");

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Menghubungkan ke WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print(">>> IP ESP32-C6 (load cell): ");
  Serial.println(WiFi.localIP());
  Serial.println(">>> Catat IP ini -- dipakai di sketch ESP32-CAM (WEIGHT_SERVER_IP)");

  server.on("/weight", handleGetWeight);
  server.begin();
  Serial.println("HTTP server load cell siap di port 80, endpoint GET /weight");
}

void loop() {
  server.handleClient();
}
