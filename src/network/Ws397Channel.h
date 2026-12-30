#pragma once

#include <string>
#include <string_view>

#include "HttpRedirectPolicy.h"

namespace ws397 {
constexpr char manifest[] = "https://raw.githubusercontent.com/prateek/crosspoint-reader/ws397-ota/stable.json";
constexpr char assets[] = "https://github.com/prateek/crosspoint-reader/releases/download/ws397-v";

inline std::string firmwareUrl(const std::string& version) {
  return assets + version + "/crossink-ws397-v" + version + ".bin";
}

// GitHub redirects a release asset to a time-limited CDN URL. No BookOrbit headers belong on either request.
inline bool allowAsset(std::string_view url, void*) {
  return url.substr(0, sizeof(assets) - 1) == assets ||
         url.rfind("https://release-assets.githubusercontent.com/", 0) == 0 ||
         url.rfind("https://objects.githubusercontent.com/", 0) == 0;
}

// Opt-in diagnostics stay on the HTTPS server selected by the owner. Only bare origins run the gateway.
inline std::string reportUrl(const std::string& base) {
  HttpRedirectPolicy::Url parsed;
  if (base.rfind("https://", 0) != 0 || !HttpRedirectPolicy::parseUrl(base, parsed) ||
      parsed.path != "/api/v1/koreader" ||
      parsed.host.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-") !=
          std::string::npos) {
    return {};
  }
  return base.substr(0, base.size() - parsed.path.size()) + "/reader/ws397/support";
}
}  // namespace ws397
