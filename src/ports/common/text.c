/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Diagnostic text for framebuffer ports whose canvas has a native 16-bit
 * layout (RGB565/BGR555). The generated glyph table is 8x8 with a 5x7 glyph. */
#include "raster.h"
#include "game_console_font.h"

void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    ConsoleCanvas canvas = console_video_canvas();
    uint16_t white;
    (void)color;
    if (!s || !canvas.pixels) return;
    /* BGR555 bitmap pixels use bit 15 as opacity; without it the glyph is
     * transparent on Nintendo DS. */
    white = 0xffffu;
    while (*s && x < (int16_t)canvas.width) {
        const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
        int start = x < 0 ? -x : 0;
        if (start < 8) {
            for (unsigned row = 0; row < 8; row++) {
                int16_t py = (int16_t)(y + (int16_t)row);
                uint8_t bits = glyph[row];
                uint16_t* dst;
                if (!bits || py < 0 || py >= (int16_t)canvas.height) continue;
                dst = canvas.pixels + (uint32_t)py * canvas.stride + x + start;
                for (int bit = start; bit < 8; bit++) {
                    int16_t px = (int16_t)(x + bit);
                    if (px < 0 || px >= (int16_t)canvas.width) continue;
                    if (bits & (0x80u >> bit)) dst[bit - start] = white;
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}
