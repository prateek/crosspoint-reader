#pragma once
#if defined(CROSSINK_WS397) && !defined(SIMULATOR)
#include <string>
#include <vector>

#include "HttpDownloader.h"

// A local profile binds the update key to exactly one HTTPS BookOrbit origin.
// Builds without one must never transmit credentials to a default service.
#if __has_include("Ws397Local.h")
#include "Ws397Local.h"
#else
#define WS397_ORIGIN ""
#define WS397_USER ""
constexpr char updatePublicKey[] = "";
#endif

namespace managed {
constexpr char origin[] = WS397_ORIGIN;
constexpr char user[] = WS397_USER;
constexpr char feed[] = WS397_ORIGIN "/reader/ws397/";
constexpr bool configured = sizeof(origin) > 1 && sizeof(updatePublicKey) > 1;
std::vector<HttpDownloader::Header> credentials();
bool verify(const std::string& document, std::string& version, size_t& size, std::string& sha);
void beginBoot();
void checkConnection();
bool pending();
void finishBoot(bool healthy);
bool canInstall();
void onSleep(bool (*waking)());
bool shareDiagnostics();
bool recordAttempt(const std::string& version);
}  // namespace managed
#endif
