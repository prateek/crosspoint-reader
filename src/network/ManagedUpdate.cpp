#if defined(CROSSINK_WS397) && !defined(SIMULATOR)
#include "ManagedUpdate.h"

#include <AppVersion.h>
#include <Arduino.h>
#include <ArduinoJson.h>
#include <BookOrbitCredentialStore.h>
#include <BookOrbitSyncClient.h>
#include <HalClock.h>
#include <HalGPIO.h>
#include <HalPowerManager.h>
#include <HalStorage.h>
#include <Logging.h>
#include <Preferences.h>
#include <SecureHttpClient.h>
#include <WiFi.h>
#include <esp_ota_ops.h>
#include <esp_timer.h>
#include <mbedtls/pk.h>
#include <mbedtls/sha256.h>

#include "FirmwareVersion.h"
#include "OtaUpdater.h"
#include "SavedWifiConnect.h"
#include "WifiCredentialStore.h"

#if !CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
#error "WS397 requires a rollback-enabled bootloader"
#endif
// Arduino must leave PENDING_VERIFY intact until the first full render.
extern "C" bool verifyRollbackLater() { return true; }

namespace managed {
namespace {
esp_timer_handle_t deadline = nullptr;
bool (*abortCheck)() = nullptr;
bool isHex(const std::string& s) { return s.find_first_not_of("0123456789abcdef") == std::string::npos; }
void retryBoot(void*) { esp_restart(); }
}  // namespace
bool pending() {
  esp_ota_img_states_t state;
  return esp_ota_get_state_partition(esp_ota_get_running_partition(), &state) == ESP_OK &&
         state == ESP_OTA_IMG_PENDING_VERIFY;
}
void beginBoot() {
  if (!pending()) return;
  esp_timer_create_args_t args = {};
  args.callback = retryBoot;
  args.name = "boot-check";
  if (esp_timer_create(&args, &deadline) != ESP_OK || esp_timer_start_once(deadline, 90000000) != ESP_OK) esp_restart();
}
void finishBoot(bool healthy) {
  if (!pending()) return;
  if (!healthy || esp_ota_mark_app_valid_cancel_rollback() != ESP_OK) {
    esp_ota_mark_app_invalid_rollback_and_reboot();
    esp_restart();
  }
  if (deadline) {
    esp_timer_stop(deadline);
    esp_timer_delete(deadline);
    deadline = nullptr;
  }
}
std::vector<HttpDownloader::Header> credentials() {
  if (!configured || !BOOKORBIT_STORE.hasCredentials() ||
      (user[0] && BOOKORBIT_STORE.getUsername() != user) ||
      BOOKORBIT_STORE.getBaseUrl() != std::string(origin) + "/api/v1/koreader")
    return {};
  return {{"x-auth-user", BOOKORBIT_STORE.getUsername()},
          {"x-auth-key", BOOKORBIT_STORE.getMd5Password()},
          {"Accept-Encoding", "identity"}};
}
void checkConnection() {
  if (WiFi.status() == WL_CONNECTED) return;
  const bool joined = SavedWifiConnect::connect([]() { return false; });
  int login = -1, update = -1;
  if (joined) {
    halClock.syncSystemTimeFromNTP();
    login = static_cast<int>(BookOrbitSyncClient::authenticate());
    OtaUpdater updater;
    update = configured ? static_cast<int>(updater.checkForUpdate()) : -1;
  }
  SavedWifiConnect::disconnect();
  logSerial.printf("CHECK:version=%s wifi=%d login=%d feed=%d battery=%u pending=%d\n", AppVersion::version(), joined,
                   login, update, powerManager.getBatteryPercentage(), pending());
}
bool shareDiagnostics() {
  const auto auth = credentials();
  if (auth.empty() || WiFi.status() == WL_CONNECTED) return false;
  bool sent = false;
  if (SavedWifiConnect::connect([]() { return false; })) {
    halClock.syncSystemTimeFromNTP();
    freeink::SecureHttpClient http;
    http.setFollowRedirects(0);
    if (http.begin(std::string(feed) + "support")) {
      for (const auto& header : auth) http.addHeader(header.first, header.second);
      http.addHeader("Content-Type", "application/json");
      JsonDocument doc;
      doc["version"] = AppVersion::version();
      doc["battery"] = powerManager.getBatteryPercentage();
      doc["heap"] = ESP.getFreeHeap();
      doc["uptime"] = millis() / 1000;
      doc["reset"] = static_cast<int>(esp_reset_reason());
      std::string report;
      serializeJson(doc, report);
      sent = http.POST(report) == 204;
      http.end();
    }
  }
  SavedWifiConnect::disconnect();
  return sent;
}
bool recordAttempt(const std::string& version) {
  Preferences p;
  return p.begin("ws397", false) && p.putString("tried", version.c_str()) == version.size();
}
bool verify(const std::string& document, std::string& version, size_t& size, std::string& sha) {
  JsonDocument doc;
  if (document.size() > 768 || deserializeJson(doc, document) || doc["board"] != "ws397" ||
      doc["channel"] != "stable" || !doc["size"].is<unsigned>())
    return false;
  version = doc["version"] | "";
  size = doc["size"].as<unsigned>();
  sha = doc["sha256"] | "";
  std::string signature = doc["signature"] | "";
  if (version.empty() || version.size() > 17 || version.find_first_not_of("0123456789.") != std::string::npos ||
      !size || size > 0x640000 || sha.size() != 64 || !isHex(sha) || signature.empty() || signature.size() > 144 ||
      signature.size() % 2 || !isHex(signature))
    return false;
  unsigned char sig[72], digest[32];
  for (size_t i = 0; i < signature.size() / 2; ++i)
    sig[i] = static_cast<unsigned char>(strtoul(signature.substr(2 * i, 2).c_str(), nullptr, 16));
  const std::string msg = "ws397\nstable\n" + version + "\n" + std::to_string(size) + "\n" + sha + "\n";
  mbedtls_pk_context key;
  mbedtls_pk_init(&key);
  const bool ok = mbedtls_sha256(reinterpret_cast<const unsigned char*>(msg.data()), msg.size(), digest, 0) == 0 &&
                  mbedtls_pk_parse_public_key(&key, reinterpret_cast<const unsigned char*>(updatePublicKey),
                                              sizeof(updatePublicKey)) == 0 &&
                  mbedtls_pk_verify(&key, MBEDTLS_MD_SHA256, digest, sizeof(digest), sig, signature.size() / 2) == 0;
  mbedtls_pk_free(&key);
  return ok && firmware_version::isComparable(version.c_str());
}
bool canInstall() {
  return (!abortCheck || !abortCheck()) && !pending() && gpio.isUsbConnected() &&
         powerManager.getBatteryPercentage() >= 30;
}
void onSleep(bool (*waking)()) {
  if (!configured || waking() || WiFi.status() != WL_CONNECTED || WIFI_STORE.roleFor(WiFi.SSID().c_str()) != WifiRole::Home ||
      !canInstall())
    return;
  const time_t now = time(nullptr);
  if (now < 1704067200) return;
  Preferences p;
  if (!p.begin("ws397", false)) return;
  const int64_t last = p.getLong64("check");
  if ((now >= last && now - last < 86400) || !p.putLong64("check", now)) return;
  const String tried = p.getString("tried", "");
  p.end();
  OtaUpdater updater;
  if (updater.checkForUpdate() != OtaUpdater::OK || !updater.isUpdateNewer() || waking() ||
      tried == updater.getLatestVersion().c_str())
    return;
  abortCheck = waking;
  if (updater.installUpdate() == OtaUpdater::OK) {
    Storage.syncFilesystem();
    esp_restart();
  }
  abortCheck = nullptr;
}
}  // namespace managed
#endif
