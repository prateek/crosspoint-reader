#include <ButtonInputBuffer.h>
#include <ReaderKeys.h>

#include <cassert>
#include <cstdint>

int main() {
  constexpr uint8_t up = 16, down = 32, boot = 65, ok = 2;
  for (uint8_t key : {up, down, boot}) {
    ReaderKeys keys;
    ButtonInputBuffer buffer;
    buffer.reset(0, 0);
    keys.update(key, 0);
    const auto press = keys.update(key, 30);
    assert(press.tap == 0 && press.held == (key == boot ? 64 : 0));
    keys.update(0, 110);
    const auto release = keys.update(0, 140);
    const int tap = key == boot ? 1 : key;
    assert(release.tap == tap && release.held == 0);
    buffer.pulse(release.tap, ButtonInputBuffer::PRESS_MS, 140);
    assert(buffer.take(150).pressed == tap);
    assert(buffer.take(150).released == tap);
    assert(!buffer.pending());
    assert(!keys.update(0, 190).tap);
    keys.update(key, 200);
    keys.update(key, 230);
    const auto hold = keys.update(key, 720);
    assert(hold.held == (key == up ? 4 : key == down ? 8 : 64));
    keys.update(0, 820);
    const auto end = keys.update(0, 850);
    assert(!end.tap && !end.held);
  }
  ReaderKeys keys;
  keys.update(up, 1);
  keys.update(0, 10);
  assert(!keys.update(0, 55).tap);
  keys.update(ok, 90);
  assert(keys.update(ok, 120).held == ok);
  keys.update(0, 190);
  assert(!keys.update(0, 225).held);
  keys.update(up, UINT32_MAX - 101);
  keys.update(up, UINT32_MAX - 71);
  assert(keys.update(up, 450).held == 4);
}
