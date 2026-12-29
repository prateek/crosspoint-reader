#pragma once

#include <GfxRenderer.h>
#include <I18n.h>

#include "fontIds.h"

// Monochrome bookplate for the 3.97-inch panel when a book has no cover.
// Rasterize into the active display buffer so rotation needs no extra bitmap.
inline void drawReadingNight(GfxRenderer& canvas, const char* owner) {
  const int cx = canvas.getScreenWidth() / 2;
  const int cy = canvas.getScreenHeight() / 2 - 32;
  canvas.clearScreen();
  auto disc = [&](int x, int y, int radius, bool black) {
    int width = radius;
    for (int h = 0; h <= radius; ++h) {
      while (width * width + h * h > radius * radius) --width;
      canvas.drawLine(cx + x - width, cy + y - h, cx + x + width, cy + y - h, black);
      if (h) canvas.drawLine(cx + x - width, cy + y + h, cx + x + width, cy + y + h, black);
    }
  };
  auto star = [&](int x, int y, int size) {
    for (int i = -size; i <= size; ++i) {
      int r = (size - abs(i)) * (size - abs(i)) / (2 * size);
      canvas.drawLine(cx + x - r, cy + y + i, cx + x + r, cy + y + i);
    }
  };
  disc(-14, -77, 57, true);
  disc(8, -94, 51, false);
  star(29, -78, 21);
  star(62, -124, 11);
  star(111, -43, 16);
  star(-124, -62, 10);
  star(-84, -146, 14);
  star(-55, -6, 7);
  star(69, 5, 7);
  for (int side : {-1, 1}) {
    disc(side * 85, -81, 3, true);
    disc(side * 128, -11, 2, true);
    disc(side * 20, -165, 2, true);
    disc(side * 104, -112, 2, true);
    // Each leaf follows the same quadratic spine, separated by a fine gap.
    for (int x = 0; x <= 138; ++x) {
      const int top = cy + 63 - x * (210 - x) / 320;
      const int px = cx + side * x;
      canvas.fillRect(px, top, 1, 4);
      if (x < 4 || x > 134) canvas.fillRect(px, top, 1, 80);
      canvas.fillRect(px, top + 78, 1, 4);
      canvas.fillRect(px, top + 87, 1, 2);
      canvas.fillRect(px, top + 94, 1, 5);
      if (side > 0 && x > 86 && x < 106) canvas.fillRect(px, top, 1, 46 - abs(x - 96));
    }
  }
  const auto label = owner[0] ? owner : tr(STR_LIBRARY);
  canvas.drawCenteredText(UI_12_FONT_ID, cy + 184, label, true, EpdFontFamily::BOLD);
  canvas.drawCenteredText(SMALL_FONT_ID, canvas.getScreenHeight() - 62, tr(STR_WS_WAKE));
}
