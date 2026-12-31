/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Diagnostic text for framebuffer ports whose canvas has a native 16-bit
 * layout (RGB565/BGR555). The generated glyph table is 8x8 with a 5x7 glyph. */
#include "raster.h"
#include "game_console_font.h"
#if defined(MACONDO_NATIVE_NDS) && defined(MACONDO_HAS_VIDEO)
#include "video.h"
#endif

void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    ConsoleCanvas canvas = console_video_canvas();
    uint16_t white;
    (void)color;
    if (!s || !canvas.pixels) return;
    /* BGR555 bitmap pixels use bit 15 as opacity; without it the glyph is
     * transparent on Nintendo DS. */
    white = 0xffffu;
#ifdef MACONDO_NATIVE_NDS
    /* The NDS backend lets the 2D engine scale the 320x240 canvas to 256x192
     * with a 5:4 affine transform.  Output pixel (ox,oy) samples source pixel
     * (ox + ox/4, oy + oy/4), so drawing the 8x8 diagnostic glyph straight
     * into the canvas loses strokes (for example "SPRITE LAB" becomes
     * unreadable).  Render the 5x7 glyphs on the native 256x192 output grid
     * instead and map every glyph pixel back to the source pixel the 2D
     * engine will actually sample.  The 8-pixel source advance is preserved,
     * so existing text layouts keep their width.  During direct 1:1 video
     * mode, fall through to the unscaled 1:1 renderer below. */
#ifdef MACONDO_HAS_VIDEO
    if (!macondo_video_is_active())
#endif
    {
        int out_width = (int)(canvas.width * 4u / 5u);
        int out_height = (int)(canvas.height * 4u / 5u);
        while (*s && x < (int16_t)canvas.width) {
            const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
            int scaled = (int)x * 4;
            int ox = (scaled + (scaled >= 0 ? 4 : 0)) / 5;
            scaled = (int)y * 4;
            int oy = (scaled + (scaled >= 0 ? 4 : 0)) / 5;
            if (ox < out_width) {
                for (unsigned row = 0; row < 7; row++) {
                    int py = oy + (int)row;
                    unsigned pattern = (unsigned)glyph[row] >> 2;
                    if (py < 0 || py >= out_height) continue;
                    for (unsigned col = 0; col < 5; col++) {
                        int px;
                        if (!(pattern & (0x10u >> col))) continue;
                        px = ox + (int)col;
                        if (px < 0 || px >= out_width) continue;
                        if (px + 1 < out_width && py + 1 < out_height) {
                            int sy = py + 1;
                            int sx = px + 1;
                            canvas.pixels[(uint32_t)(sy + sy / 4) * canvas.stride +
                                          (uint32_t)(sx + sx / 4)] = 0x8000u;
                        }
                    }
                    for (unsigned col = 0; col < 5; col++) {
                        int px;
                        if (!(pattern & (0x10u >> col))) continue;
                        px = ox + (int)col;
                        if (px < 0 || px >= out_width) continue;
                        canvas.pixels[(uint32_t)(py + py / 4) * canvas.stride +
                                      (uint32_t)(px + px / 4)] = white;
                    }
                }
            }
            x = (int16_t)(x + 8);
        }
        return;
    }
#endif
    /* Crisp 1px opaque black shadow behind white glyph for readability over bright skies. */
    uint16_t shadow = (canvas.format == CONSOLE_BGR555) ? 0x8000u
                    : (canvas.format == CONSOLE_RGBA5551) ? 0x0001u
                    : 0x0000u;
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
                if (py + 1 < (int16_t)canvas.height) {
                    uint16_t* sd = canvas.pixels + (uint32_t)(py + 1) * canvas.stride + x + start;
                    for (int bit = start; bit < 8; bit++) {
                        int16_t px = (int16_t)(x + bit + 1);
                        if (px < 0 || px >= (int16_t)canvas.width) continue;
                        if (bits & (0x80u >> bit)) sd[bit - start + 1] = shadow;
                    }
                }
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
