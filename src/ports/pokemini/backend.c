/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Pokemon Mini 96x64 monochrome LCD backend. GPL-2.0.
 *
 * The PRC LCD controller runs in frame-copy-only mode (map and sprites
 * disabled), turning the 768-byte PRC frame buffer at $1000-$12FF into a CPU
 * drawable display. It consists of eight 8-pixel row bands of 96 bytes; within
 * a band, byte x holds the eight vertical pixels at column x (bit 0 top, bit 7
 * bottom). CPU clearing, map block copies, pre-shifted 16x16 sprites and
 * aligned 5x7 text are performed by the S1C88 assembly blitters in
 * pm_helpers.asm to stay within the 36 Hz frame budget.
 *
 * Maps are pre-expanded by the asset compiler into eight 640-byte horizontal
 * bands for the fixed MACO_CAM_Y crop. The visible 96-byte band slice starts
 * at horizontal scroll quantized to 8 pixels, so the map blitter copies
 * contiguous 16-bit words into the frame buffer. */
#include <stdint.h>
#include <stddef.h>
#include "maco_config.h"
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"
#include "registers.h"

#define PM_ROW_BYTES 96u

extern void pm_fb_clear(void);
extern void pm_blit_map(const uint8_t *map_ids);
extern void pm_blit_text(const char *text, uint16_t fb_offset);
extern void pm_blit_sprite16(const uint8_t *src, uint16_t fb_offset,
                             uint16_t flags);

uint16_t frame_clock;
static uint8_t lcd_ready;

static void fb_clear(void)
{
    pm_fb_clear();
}

static void wait_prc_frame(void)
{
    PM_IRQ_ACT1 = PM_IRQ1_PRC_DONE;
    while (!(PM_IRQ_ACT1 & PM_IRQ1_PRC_DONE)) {
    }
}

void console_video_init(void)
{
    lcd_ready = 1u;
    PM_PRC_MODE = PM_PRC_COPY_ON;
    PM_PRC_RATE = PM_PRC_RATE_36FPS;
    PM_AUD_CTRL = 0u;
    PM_AUD_VOL = 0u;
    PM_IRQ_ACT1 = 0xFFu;
    fb_clear();
    frame_clock = 0u;
}

void console_video_shutdown(void)
{
    PM_AUD_VOL = 0u;
    PM_PRC_MODE = 0u;
    lcd_ready = 0u;
}

void console_video_begin(void)
{
    fb_clear();
}

void console_video_present(void)
{
    if (!lcd_ready) {
        lcd_ready = 1u;
        PM_PRC_MODE = PM_PRC_COPY_ON;
        PM_PRC_RATE = PM_PRC_RATE_36FPS;
    }
    wait_prc_frame();
    frame_clock++;
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha)
{
    (void)red; (void)green; (void)blue; (void)alpha;
}

void console_video_map(const ConsoleImage *image, int16_t scroll)
{
    const uint8_t *map_ids;
    uint16_t offset;

    if (!image || !image->pixels || image->width < 640u || image->height < 240u)
        return;
    if (scroll < 0) scroll = 0;
    if (scroll > 544) scroll = 544;
    offset = (uint16_t)((uint16_t)scroll & 0xfff8u);
    map_ids = image->pixels + offset;
    pm_blit_map(map_ids);
}

void console_video_sprite_pm(const ConsoleImage *image, int16_t cx, int16_t cy,
                             uint8_t flip)
{
    int16_t x, y;
    uint16_t phase, flags, band, offset;

    if (!image || !image->pixels) return;
    x = (int16_t)(cx - 8);
    y = (int16_t)(cy - 8);
    if (x < 0 || y < 0 || x > 80 || y > 48) return;
    phase = (uint16_t)y & 7u;
    flags = (uint16_t)(phase | ((flip & 1u) ? 256u : 0u));
    band = (uint16_t)y >> 3;
    offset = (uint16_t)((band << 6) + (band << 5) + (uint16_t)x);
    pm_blit_sprite16(image->pixels, offset, flags);
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip)
{
    uint16_t phase, flags, band, offset;

    if (!image || !image->pixels || !width || !height) return;
    if (sx != 0u || sy != 0u || width != 16u || height != 16u ||
        image->width != 16u || image->height != 16u)
        return;
    if (x < 0 || y < 0 || x > 80 || y > 48) return;
    phase = (uint16_t)y & 7u;
    flags = (uint16_t)(phase | ((flip & 1u) ? 256u : 0u));
    band = (uint16_t)y >> 3;
    offset = (uint16_t)((band << 6) + (band << 5) + (uint16_t)x);
    pm_blit_sprite16(image->pixels, offset, flags);
}

static void text_slow(const char *text, int16_t x, int16_t y)
{
    uint8_t *fb = (uint8_t *)(uint16_t)PM_FB_ADDR;
    while (*text) {
        unsigned char ch = (unsigned char)*text++;
        uint16_t idx = (ch >= 32u && ch <= 126u) ? (uint16_t)(ch - 32u) : 0u;
        const uint8_t *glyph = console_pokemini_font + (uint16_t)(idx << 3);
        uint16_t col, row;
        if (x >= (int16_t)PM_SCREEN_W) break;
        for (col = 0; col < 5u; col++) {
            uint8_t bits = glyph[col];
            int16_t px = (int16_t)(x + (int16_t)col);
            if (!bits || px < 0 || px >= (int16_t)PM_SCREEN_W) continue;
            for (row = 0; row < 8u; row++) {
                int16_t py;
                uint16_t rowbase;
                if (!(bits & (uint8_t)(1u << row))) continue;
                py = (int16_t)(y + (int16_t)row);
                if (py < 0 || py >= (int16_t)PM_SCREEN_H) continue;
                rowbase = (uint16_t)((uint16_t)(py >> 3) * PM_ROW_BYTES);
                fb[rowbase + (uint16_t)px] |= (uint8_t)(1u << (py & 7));
            }
        }
        x = (int16_t)(x + 6);
    }
}

void console_video_text_pm(const char *text, int16_t x, int16_t y)
{
    uint16_t band, offset;
    if (!text) return;
    if (x >= 0 && y >= 0 && y <= (int16_t)(PM_SCREEN_H - 8u) &&
        (y & 7) == 0 && x <= (int16_t)(PM_SCREEN_W - 5u)) {
        band = (uint16_t)y >> 3;
        offset = (uint16_t)((band << 6) + (band << 5) + (uint16_t)x);
        pm_blit_text(text, offset);
        return;
    }
    text_slow(text, x, y);
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color)
{
    (void)color;
    console_video_text_pm(text, x, y);
}

/* Decimal conversion without 16-bit division (the C88 runtime division
 * helper is far too slow to run twice per HUD number on every frame). */
static uint8_t format_unsigned(uint16_t v, char *out)
{
    uint8_t n = 0u;
    uint8_t d;
    if (v >= 1000u) {
        d = 0u;
        while (v >= 10000u) { v = (uint16_t)(v - 10000u); d++; }
        if (d) out[n++] = (char)('0' + d);
        d = 0u;
        while (v >= 1000u) { v = (uint16_t)(v - 1000u); d++; }
        out[n++] = (char)('0' + d);
    }
    if (n || v >= 100u) {
        d = 0u;
        while (v >= 100u) { v = (uint16_t)(v - 100u); d++; }
        out[n++] = (char)('0' + d);
    }
    if (n || v >= 10u) {
        d = 0u;
        while (v >= 10u) { v = (uint16_t)(v - 10u); d++; }
        out[n++] = (char)('0' + d);
    }
    out[n++] = (char)('0' + (uint8_t)v);
    out[n] = '\0';
    return n;
}

void console_video_number(int16_t value, int16_t x, int16_t y)
{
    char buf[8];
    uint8_t n = 0u;
    uint16_t magnitude;
    if (value < 0) {
        buf[n++] = '-';
        magnitude = (uint16_t)(-(value + 1)) + 1u;
    } else {
        magnitude = (uint16_t)value;
    }
    format_unsigned(magnitude, buf + n);
    console_video_text_pm(buf, x, y);
}

uint8_t console_input_poll(void)
{
    uint8_t keys = 0u;
    uint8_t raw = (uint8_t)(~PM_KEY_PAD);
    if (raw & PM_KEY_LEFT)  keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (raw & PM_KEY_RIGHT) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (raw & PM_KEY_UP)    keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (raw & PM_KEY_DOWN)  keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (raw & PM_KEY_B)     keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (raw & PM_KEY_A)     keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    if (raw & PM_KEY_C)     keys |= (uint8_t)(1u << HAL_KEY_ESC);
    return keys;
}

void console_hal_poll(void)
{
}

uint16_t console_clock(void)
{
    return frame_clock;
}

uint16_t console_clock_hz(void)
{
    return 36u;
}

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = 0;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}
