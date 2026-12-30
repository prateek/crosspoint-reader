#if defined(CROSSINK_WS397)
#include "PhoneWifiPortal.h"

#include <ArduinoJson.h>
#include <Logging.h>
#include <WiFi.h>
#ifdef SIMULATOR
#include <SimulatorNetworkPorts.h>

#include <random>
#else
#include <esp_random.h>
#endif

#include "html/PhoneWifi.generated.h"

namespace {
std::string randomText(size_t length) {
  constexpr char alphabet[] = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
  static_assert(sizeof(alphabet) == 33);
  std::string value(length, ' ');
#ifdef SIMULATOR
  std::random_device random;
  for (char& c : value) c = static_cast<char>(random());
#else
  // The radio is running before we draw the per-session AP secret.
  esp_fill_random(&value[0], length);
#endif
  for (char& c : value) c = alphabet[static_cast<unsigned char>(c) & 31];
  return value;
}

bool validField(JsonString value, size_t min, size_t max) {
  if (!value || value.size() < min || value.size() > max) return false;
  for (size_t i = 0; i < value.size(); ++i) {
    if (static_cast<unsigned char>(value.c_str()[i]) < 32) return false;
  }
  return true;
}
}  // namespace

bool PhoneWifiPortal::start(const std::vector<std::string>& networks) {
  const std::string name = "Reader-" + randomText(6);
  const std::string password = randomText(20);
  if (!WiFi.softAP(name.c_str(), password.c_str(), 1, false, 1)) {
    LOG_ERR("SETUP", "Could not start setup access point");
    return false;
  }
  running = true;
  qr = "WIFI:T:WPA;S:" + name + ";P:" + password + ";;";
  const auto ip = WiFi.softAPIP();
  url = std::string("http://") + ip.toString().c_str();
#ifdef SIMULATOR
  url += ":" + std::to_string(crosspoint_simulator::httpPort());
#endif
  token = randomText(24);
  JsonDocument doc;
  doc["token"] = token;
  auto list = doc["networks"].to<JsonArray>();
  for (const auto& ssid : networks) list.add(ssid);
  if (doc.overflowed() || !serializeJson(doc, options)) {
    LOG_ERR("SETUP", "Could not prepare network list");
    return false;
  }

  dns.setErrorReplyCode(DNSReplyCode::NoError);
  dns.start(53, "*", ip);
  const char* headers[] = {"Host", "X-Reader-Setup"};
  server.collectHeaders(headers, 2);
  server.on("/", HTTP_GET, [this]() {
    if (!localRequest()) return redirect();
    server.sendHeader("Cache-Control", "no-store");
    server.sendHeader("Content-Security-Policy",
                      "default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; "
                      "script-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'none'");
    server.send_P(200, "text/html; charset=utf-8", PhoneWifiPage, PhoneWifiPageSize);
  });
  server.on("/networks", HTTP_GET, [this]() {
    if (!localRequest()) return server.send(403);
    server.sendHeader("Cache-Control", "no-store");
    server.send(200, "application/json", options.c_str());
  });
  server.on("/join", HTTP_POST, [this]() { submit(); });
  server.onNotFound([this]() {
    if (server.method() == HTTP_GET) return redirect();
    server.send(404);
  });
  server.begin();
  return true;
}

bool PhoneWifiPortal::localRequest() { return url == std::string("http://") + server.header("Host").c_str(); }

void PhoneWifiPortal::redirect() {
  // Captive network probes must land on the local IP, never on a third-party origin.
  server.sendHeader("Cache-Control", "no-store");
  server.sendHeader("Location", (url + "/").c_str());
  server.send(302, "text/plain", "");
}

void PhoneWifiPortal::submit() {
  server.sendHeader("Cache-Control", "no-store");
  if (!localRequest() || token != server.header("X-Reader-Setup").c_str()) return server.send(403);
  if (received.load()) return server.send(409);
  const auto body = server.arg("plain");
  JsonDocument doc;
  if (body.length() > 640 ||
      deserializeJson(doc, body.c_str(), body.length(), DeserializationOption::NestingLimit(2))) {
    return server.send(400);
  }
  const auto ssid = doc["ssid"].as<JsonString>();
  const auto password = doc["password"].as<JsonString>();
  const auto role = doc["role"].as<JsonString>();
  if (!validField(ssid, 1, 32) || !validField(password, 8, 63) || !validField(role, 1, 7)) return server.send(400);
  if (role == "home") {
    pending.role = WifiRole::Home;
  } else if (role == "hotspot") {
    pending.role = WifiRole::Hotspot;
  } else if (role != "regular") {
    return server.send(400);
  }
  pending.ssid = ssid.c_str();
  pending.password = password.c_str();
  server.send(202, "text/plain", "Received");
  sentAt = millis();
  received.store(true);
}

bool PhoneWifiPortal::submitted() const {
  // Give the phone time to receive the final response before tearing down the AP.
  return received.load() && millis() - sentAt >= 1000;
}

WifiCredential PhoneWifiPortal::takeNetwork() {
  stop();
  return std::move(pending);
}

void PhoneWifiPortal::poll() {
  dns.processNextRequest();
  server.handleClient();
}

void PhoneWifiPortal::stop() {
  if (!running) return;
  server.stop();
  dns.stop();
  WiFi.softAPdisconnect(true);
  running = false;
}
#endif
