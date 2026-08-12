/*
  ESP32-CAM — board YANG MENGIRIM DATA KE MAC.

  Alur tiap sesi grading:
  1. Ambil foto dari kamera
  2. GET berat terbaru dari ESP32-C6 (board load cell, lihat
     firmware/esp32_c6_loadcell/)
  3. Gabungkan foto + berat jadi SATU request POST multipart/form-data
     ke backend Python di Mac (endpoint /grade)
  4. Baca response JSON dari Mac (hasil grading) langsung dari HTTP
     response yang sama -- tidak perlu koneksi terpisah untuk "kirim hasil
     balik ke ESP", karena itu memang cara kerja request-response HTTP:
     yang minta (ESP32-CAM) otomatis dapat balasannya.

  PENTING -- pin kamera di bawah ini pakai preset board AI-Thinker
  ESP32-CAM (paling umum dijual). Kalau board kamu modelnya beda, cek
  contoh resmi: Arduino IDE > File > Examples > ESP32 > Camera >
  CameraWebServer > camera_pins.h, cari preset yang sesuai board kamu.

  Library tambahan yang perlu di-install lewat Library Manager:
  - ArduinoJson (by Benoit Blanchon)
  (esp_camera.h sudah termasuk di board package ESP32 Espressif, tidak
  perlu install manual)
*/

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "esp_camera.h"

// --- WiFi & alamat tujuan -- SESUAIKAN ---
const char* WIFI_SSID       = "GANTI_SSID_WIFI";
const char* WIFI_PASSWORD   = "GANTI_PASSWORD_WIFI";
const char* MAC_IP_ADDRESS  = "192.168.1.23";   // IP Mac (backend Python)
const int   BACKEND_PORT    = 8000;
const char* WEIGHT_SERVER_IP = "192.168.1.45";  // IP ESP32-C6 (load cell), dari Serial monitor sketch C6
const int   WEIGHT_SERVER_PORT = 80;
const char* DEVICE_ID        = "esp32cam-01";

// Jeda antar sesi grading (ms) -- ganti jadi trigger fisik (tombol/sensor)
// nanti kalau sudah tidak mau mode "otomatis tiap interval"
const unsigned long CAPTURE_INTERVAL_MS = 15000;

const char* BOUNDARY = "----ESP32CamBoundary7MA4YWxkTrZu0gW";

// --- Pin kamera, preset AI-Thinker ESP32-CAM ---
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

unsigned long lastCaptureTime = 0;

bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  // CATATAN KOMPATIBILITAS: nama field ini pernah berubah antar versi
  // board package ESP32 (Espressif). Kalau compile error bilang
  // "no member named 'pin_sccb_sda'", ganti dua baris di bawah jadi
  // config.pin_sscb_sda / config.pin_sscb_scl (ejaan lama, "sscb").
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;

  if (psramFound()) {
    config.frame_size = FRAMESIZE_VGA;   // 640x480 -- cukup buat grading, hemat memori/waktu kirim
    config.jpeg_quality = 12;            // makin kecil = makin bagus (10-63)
    config.fb_count = 2;
    config.fb_location = CAMERA_FB_IN_PSRAM;
  } else {
    config.frame_size = FRAMESIZE_QVGA;  // 320x240, board tanpa PSRAM lebih terbatas
    config.jpeg_quality = 15;
    config.fb_count = 1;
    config.fb_location = CAMERA_FB_IN_DRAM;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Gagal init kamera, error 0x%x\n", err);
    return false;
  }
  return true;
}

// Ambil berat terbaru dari ESP32-C6. Return -1 kalau gagal (misal C6 mati/tidak reachable).
float getWeightFromLoadCellBoard() {
  HTTPClient http;
  String url = "http://" + String(WEIGHT_SERVER_IP) + ":" + String(WEIGHT_SERVER_PORT) + "/weight";
  http.begin(url);
  int code = http.GET();

  float weight = -1;
  if (code == 200) {
    String body = http.getString();
    StaticJsonDocument<128> doc;
    if (!deserializeJson(doc, body)) {
      weight = doc["weight_grams"];
    }
  } else {
    Serial.print("Gagal ambil berat dari ESP32-C6, HTTP code: ");
    Serial.println(code);
  }
  http.end();
  return weight;
}

String getIsoTimestamp() {
  struct tm timeinfo;
  if (!getLocalTime(&timeinfo)) {
    return "1970-01-01T00:00:00Z";
  }
  char buf[25];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &timeinfo);
  return String(buf);
}

void captureAndSend() {
  float weightGrams = getWeightFromLoadCellBoard();
  if (weightGrams < 0) {
    Serial.println("Lewati sesi ini -- gagal dapat berat dari ESP32-C6.");
    return;
  }

  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("Gagal ambil foto dari kamera.");
    return;
  }

  StaticJsonDocument<256> metaDoc;
  metaDoc["device_id"] = DEVICE_ID;
  metaDoc["timestamp"] = getIsoTimestamp();
  metaDoc["weight_grams"] = weightGrams;
  String metadataJson;
  serializeJson(metaDoc, metadataJson);

  String bodyStart;
  bodyStart += "--" + String(BOUNDARY) + "\r\n";
  bodyStart += "Content-Disposition: form-data; name=\"metadata\"\r\n\r\n";
  bodyStart += metadataJson + "\r\n";
  bodyStart += "--" + String(BOUNDARY) + "\r\n";
  bodyStart += "Content-Disposition: form-data; name=\"photo\"; filename=\"capture.jpg\"\r\n";
  bodyStart += "Content-Type: image/jpeg\r\n\r\n";

  String bodyEnd = "\r\n--" + String(BOUNDARY) + "--\r\n";

  size_t totalLen = bodyStart.length() + fb->len + bodyEnd.length();
  uint8_t* payload = (uint8_t*) malloc(totalLen);
  if (!payload) {
    Serial.println("GAGAL alokasi memori payload -- foto mungkin terlalu besar, coba turunkan frame_size/jpeg_quality.");
    esp_camera_fb_return(fb);
    return;
  }

  size_t offset = 0;
  memcpy(payload + offset, bodyStart.c_str(), bodyStart.length());
  offset += bodyStart.length();
  memcpy(payload + offset, fb->buf, fb->len);
  offset += fb->len;
  memcpy(payload + offset, bodyEnd.c_str(), bodyEnd.length());
  offset += bodyEnd.length();

  esp_camera_fb_return(fb);  // frame buffer sudah disalin ke payload, boleh dilepas sekarang

  HTTPClient http;
  String url = "http://" + String(MAC_IP_ADDRESS) + ":" + String(BACKEND_PORT) + "/grade";
  Serial.print("POST ");
  Serial.print(url);
  Serial.print("  metadata=");
  Serial.println(metadataJson);

  http.begin(url);
  http.addHeader("Content-Type", "multipart/form-data; boundary=" + String(BOUNDARY));
  int httpCode = http.POST(payload, totalLen);
  free(payload);

  if (httpCode == 200) {
    String response = http.getString();
    StaticJsonDocument<1024> respDoc;
    if (!deserializeJson(respDoc, response)) {
      Serial.println("--- HASIL GRADING DARI MAC ---");
      Serial.print("Grade       : ");
      Serial.println((int) respDoc["grade"]);
      Serial.print("Final score : ");
      Serial.println((float) respDoc["final_score"]);
      Serial.print("Diameter    : ");
      Serial.print((float) respDoc["diameter_cm"]);
      Serial.println(" cm");
      Serial.print("Warna       : ");
      Serial.print((float) respDoc["orange_percentage"]);
      Serial.println(" %");

      // TODO: di sinilah tempatnya kalau mau trigger aktuator sortir
      // fisik berdasarkan respDoc["grade"], misal gerakkan servo ke bin
      // yang sesuai.
    }
  } else {
    Serial.print("GAGAL POST ke Mac. HTTP code: ");
    Serial.println(httpCode);
    if (httpCode > 0) Serial.println(http.getString());
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Menghubungkan ke WiFi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("WiFi terhubung, IP ESP32-CAM: ");
  Serial.println(WiFi.localIP());

  configTime(0, 0, "pool.ntp.org");
  struct tm timeinfo;
  Serial.print("Sinkronisasi waktu (NTP)");
  while (!getLocalTime(&timeinfo)) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();

  if (!initCamera()) {
    Serial.println("FATAL: kamera gagal init, cek wiring/pin di atas.");
    return;
  }
  Serial.println("Kamera siap.");

  lastCaptureTime = millis() - CAPTURE_INTERVAL_MS;  // biar langsung capture pertama kali
}

void loop() {
  if (millis() - lastCaptureTime >= CAPTURE_INTERVAL_MS) {
    lastCaptureTime = millis();
    Serial.println("\n=== Sesi grading baru ===");
    captureAndSend();
  }
}
