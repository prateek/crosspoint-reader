#include <cassert>
#include "Ws397Channel.h"

int main() {
  const auto url = ws397::firmwareUrl("1.12.3");
  assert(url == "https://github.com/prateek/crosspoint-reader/releases/download/ws397-v1.12.3/crossink-ws397-v1.12.3.bin");
  assert(ws397::allowAsset(url, nullptr));
  assert(ws397::allowAsset("https://release-assets.githubusercontent.com/assets/example?download=1", nullptr));
  assert(!ws397::allowAsset("https://release-assets.githubusercontent.com.invalid/file", nullptr));
  assert(!ws397::allowAsset("http://github.com/prateek/crosspoint-reader/releases/download/ws397-v1/a.bin", nullptr));
  assert(!ws397::allowAsset("https://github.com/another/project/releases/download/a/file", nullptr));
  assert(ws397::reportUrl("https://reader.example:8443/api/v1/koreader") ==
         "https://reader.example:8443/reader/ws397/support");
  for (const auto base : {"", "http://reader.example/api/v1/koreader", "https://user@reader.example/api/v1/koreader",
                          "https://reader.example/sub/api/v1/koreader", "https://reader.example/api/v1/koreader#test"}) {
    assert(ws397::reportUrl(base).empty());
  }
}
