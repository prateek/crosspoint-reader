#pragma once
#if defined(CROSSINK_WS397)
#include <DNSServer.h>
#include <WebServer.h>

#include <atomic>
#include <string>
#include <vector>

#include "WifiCredentialStore.h"

// One private AP, one phone, one submission. No file server or saved credential endpoints.
class PhoneWifiPortal {
 public:
  bool start(const std::vector<std::string>& networks);
  void poll();
  void stop();
  ~PhoneWifiPortal() { stop(); }
  bool submitted() const;
  WifiCredential takeNetwork();
  const std::string& wifiCode() const { return qr; }
  const std::string& address() const { return url; }

 private:
  WebServer server{80};
  DNSServer dns;
  std::string qr, url, token, options;
  WifiCredential pending;
  std::atomic<bool> received{false};
  uint32_t sentAt = 0;
  bool running = false;
  bool localRequest();
  void redirect();
  void submit();
};
#endif
