#pragma once
#if defined(CROSSINK_WS397)
#include "activities/Activity.h"
#include "network/PhoneWifiPortal.h"

class PhoneWifiActivity final : public Activity {
 public:
  PhoneWifiActivity(GfxRenderer& renderer, MappedInputManager& input) : Activity("PhoneWifi", renderer, input) {}
  void onEnter() override;
  void onExit() override;
  void prepareForSleep() override;
  void loop() override;
  void render(RenderLock&&) override;
  bool preventAutoSleep() override;

 private:
  enum class Step { Scanning, Pair, Review, Join, Done, Expired, StartError, JoinError, CardError, Full };
  Step step = Step::Scanning;
  uint32_t since = 0;
  bool showAddress = false;
  std::unique_ptr<PhoneWifiPortal> portal;
  WifiCredential network;
  void beginScan();
  void openPortal(int count);
  void connect();
  void closeRadio();
  void complete(Step result);
};
#endif
