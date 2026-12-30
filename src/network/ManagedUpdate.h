#pragma once
#if defined(CROSSINK_WS397) && !defined(SIMULATOR)
#include <string>

namespace managed {
bool canReport();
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
