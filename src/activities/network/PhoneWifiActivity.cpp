#if defined(CROSSINK_WS397)
#include "PhoneWifiActivity.h"

#include <I18n.h>
#include <Memory.h>
#include <WiFi.h>

#include <algorithm>

#include "SdCardFontSystem.h"
#include "components/UITheme.h"
#include "fontIds.h"
#include "util/QrUtils.h"

namespace {
constexpr uint32_t setupMs = 5 * 60 * 1000;
constexpr uint32_t joinMs = 20000;
constexpr uint32_t scanMs = 10000;
}  // namespace

void PhoneWifiActivity::onEnter() {
  Activity::onEnter();
  sdFontSystem.releaseForNetwork(renderer);
  beginScan();
}

void PhoneWifiActivity::beginScan() {
  {
    RenderLock lock(*this);
    step = Step::Scanning;
    showAddress = false;
    network = {};
  }
  since = millis();
  requestUpdate();
  WiFi.persistent(false);
  if (ESP.getFreeHeap() < 60 * 1024 || ESP.getMaxAllocHeap() < 24 * 1024 || !WiFi.mode(WIFI_STA)) {
    LOG_ERR("SETUP", "Insufficient memory or Wi-Fi unavailable");
    return complete(Step::StartError);
  }
  WiFi.disconnect();
  if (WiFi.scanNetworks(true) != WIFI_SCAN_RUNNING) openPortal(0);
}

void PhoneWifiActivity::openPortal(int count) {
  std::vector<std::string> names;
  for (int i = 0; i < count && names.size() < 20; ++i) {
    if (WiFi.encryptionType(i) == WIFI_AUTH_OPEN) continue;
    const std::string ssid = WiFi.SSID(i).c_str();
    if (!ssid.empty() && std::find(names.begin(), names.end(), ssid) == names.end()) names.push_back(ssid);
  }
  WiFi.scanDelete();
  portal = makeUniqueNoThrow<PhoneWifiPortal>();
  if (!portal || !WiFi.mode(WIFI_AP) || !portal->start(names)) {
    LOG_ERR("SETUP", "Temporary network unavailable");
    return complete(Step::StartError);
  }
  since = millis();
  {
    RenderLock lock(*this);
    step = Step::Pair;
  }
  requestUpdate();
}

void PhoneWifiActivity::closeRadio() {
  portal.reset();
  WiFi.scanDelete();
  WiFi.mode(WIFI_OFF);
}

void PhoneWifiActivity::prepareForSleep() {
  RenderLock lock(*this);
  step = Step::Expired;
  network = {};
  closeRadio();
}

void PhoneWifiActivity::onExit() {
  closeRadio();
  Activity::onExit();
}

bool PhoneWifiActivity::preventAutoSleep() {
  return step == Step::Scanning || step == Step::Pair || step == Step::Review || step == Step::Join;
}

void PhoneWifiActivity::complete(Step result) {
  {
    RenderLock lock(*this);
    step = result;
    network.password.clear();
  }
  closeRadio();
  requestUpdate();
}

void PhoneWifiActivity::connect() {
  if (!WiFi.mode(WIFI_STA)) return complete(Step::StartError);
  WiFi.setScanMethod(WIFI_ALL_CHANNEL_SCAN);
  WiFi.setSortMethod(WIFI_CONNECT_AP_BY_SIGNAL);
  since = millis();
  {
    RenderLock lock(*this);
    step = Step::Join;
  }
  requestUpdate();
  WiFi.begin(network.ssid.c_str(), network.password.c_str());
}

void PhoneWifiActivity::loop() {
  if (mappedInput.wasReleased(MappedInputManager::Button::Back)) return finish();
  const bool confirm = mappedInput.wasReleased(MappedInputManager::Button::Confirm);
  const uint32_t elapsed = millis() - since;
  switch (step) {
    case Step::Scanning: {
      const int count = WiFi.scanComplete();
      if (count != WIFI_SCAN_RUNNING || elapsed >= scanMs) openPortal(count);
      break;
    }
    case Step::Pair:
      if (elapsed >= setupMs) return complete(Step::Expired);
      portal->poll();
      if (portal->submitted()) {
        // Drop the AP before asking the phone to start its own hotspot.
        {
          RenderLock lock(*this);
          network = portal->takeNetwork();
          step = Step::Review;
        }
        closeRadio();
        requestUpdate();
      } else if (confirm) {
        {
          RenderLock lock(*this);
          showAddress = !showAddress;
        }
        requestUpdate();
      }
      break;
    case Step::Review:
      if (elapsed >= setupMs) return complete(Step::Expired);
      if (confirm) connect();
      break;
    case Step::Join: {
      const auto status = WiFi.status();
      if (status == WL_CONNECTED && network.ssid == WiFi.SSID().c_str() && WiFi.localIP()[0] != 0) {
        const auto saved = WIFI_STORE.saveVerified(network);
        using Result = WifiCredentialStore::SaveResult;
        complete(saved == Result::Saved ? Step::Done : saved == Result::Full ? Step::Full : Step::CardError);
      } else if (elapsed >= joinMs || status == WL_CONNECT_FAILED) {
        complete(Step::JoinError);
      }
      break;
    }
    case Step::Done:
    case Step::Full:
      if (confirm) finish();
      break;
    default:
      if (confirm) beginScan();
  }
}

void PhoneWifiActivity::render(RenderLock&&) {
  renderer.clearScreen();
  const int w = renderer.getScreenWidth();
  const int h = renderer.getScreenHeight();
  const int line = renderer.getLineHeight(UI_10_FONT_ID) + 6;
  auto text = [&](int y, const char* value, bool bold = false) {
    const auto style = bold ? EpdFontFamily::BOLD : EpdFontFamily::REGULAR;
    const auto label = renderer.truncatedText(UI_10_FONT_ID, value, w - 24, style);
    renderer.drawCenteredText(UI_10_FONT_ID, y, label.c_str(), true, style);
  };
  text(15, tr(STR_WS_PHONE_WIFI), true);
  renderer.drawLine(24, 20 + line, w - 24, 20 + line, true);
  text(h - line - 8, tr(STR_WS_WIFI_EXIT));
  if (step == Step::Pair) {
    const int side = std::min({330, w - 80, h - 7 * line - 60});
    const int y = (h - side) / 2 - line / 2;
    text(y - line - 24, showAddress ? tr(STR_WS_WIFI_OPEN) : tr(STR_WS_WIFI_SCAN), true);
    QrUtils::drawQrCode(renderer, Rect{(w - side) / 2, y, side, side},
                        showAddress ? portal->address() : portal->wifiCode());
    text(y + side + 24, showAddress ? portal->address().c_str() : tr(STR_WS_WIFI_HINT));
    text(y + side + 24 + line, showAddress ? tr(STR_WS_WIFI_SWITCH) : tr(STR_WS_WIFI_TEMP));
  } else {
    const auto message = [this]() {
      switch (step) {
        case Step::Scanning:
          return tr(STR_WS_WIFI_START);
        case Step::Review:
          return tr(STR_WS_WIFI_READY);
        case Step::Join:
          return tr(STR_CONNECTING);
        case Step::Done:
          return tr(STR_WS_WIFI_SAVED);
        case Step::Expired:
          return tr(STR_WS_WIFI_TIMEOUT);
        case Step::JoinError:
          return tr(STR_WS_WIFI_FAIL);
        case Step::CardError:
          return tr(STR_WS_WIFI_SAVE_ERROR);
        case Step::Full:
          return tr(STR_WS_WIFI_FULL);
        default:
          return tr(STR_WS_WIFI_UNAVAILABLE);
      }
    };
    text(h / 2 - 2 * line, message(), true);
    if (!network.ssid.empty()) text(h / 2 - line, network.ssid.c_str());
    if (step == Step::Review || step == Step::Done) {
      if (network.role == WifiRole::Home) text(h / 2, tr(STR_WIFI_HOME));
      if (network.role == WifiRole::Hotspot)
        text(h / 2, step == Step::Review ? tr(STR_WS_WIFI_ENABLE) : tr(STR_WIFI_BACKUP));
      if (step == Step::Review) text(h / 2 + 2 * line, tr(STR_WS_WIFI_CONFIRM));
    } else if (step != Step::Scanning && step != Step::Join && step != Step::Full) {
      text(h / 2 + line, tr(STR_WS_WIFI_AGAIN));
    }
  }
  renderer.displayBuffer();
}
#endif
