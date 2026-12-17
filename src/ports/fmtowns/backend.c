/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native FM Towns backend: 640x480 display of a 320x240 two-page 32K-color
 * GRB555 surface enlarged 2x by the CRTC, game-port input and VSYNC pacing.
 * The engine renders into a 320x240 RAM canvas. Each drawing primitive records
 * a dirty rectangle; console_video_present waits for VSYNC, clears the
 * previously shown rectangles in VRAM and flushes the new rectangles, giving
 * an atomic update without a full-screen VRAM rewrite. GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "game_console_font.h"

#define FMTOWNS_VRAM32 ((volatile uint32_t*)0x80000000u)
#define FMTOWNS_VRAM ((volatile uint16_t*)0x80000000u)
#define CANVAS_W 320u
#define CANVAS_H 240u
#define MAX_DIRTY 32

typedef struct {
    int16_t x0, y0, x1, y1;
} DirtyRect;

static uint16_t canvas[CANVAS_W * CANVAS_H] __attribute__((aligned(16)));
static DirtyRect dirty_prev[MAX_DIRTY], dirty_cur[MAX_DIRTY], dirty_shown[MAX_DIRTY];
static uint8_t prev_count, cur_count, shown_count;
static volatile uint16_t vblank_count;

static inline void out8(uint16_t port, uint8_t value) {
    __asm__ volatile("outb %0,%1" : : "a"(value), "Nd"(port) : "memory");
}

static inline uint8_t in8(uint16_t port) {
    uint8_t value;
    __asm__ volatile("inb %1,%0" : "=a"(value) : "Nd"(port) : "memory");
    return value;
}

static void crtc_write(uint8_t index, uint16_t value) {
    out8(0x0440, index);
    out8(0x0442, (uint8_t)(value & 0xFF));
    out8(0x0443, (uint8_t)(value >> 8));
}

static inline void copy_dwords(void* dst, const void* src, unsigned count) {
    uint32_t* d = (uint32_t*)dst;
    const uint32_t* s = (const uint32_t*)src;
    __asm__ volatile("cld; rep movsl" : "+D"(d), "+S"(s), "+c"(count) : : "memory");
}

static inline void zero_dwords(void* dst, unsigned count) {
    uint32_t* d = (uint32_t*)dst;
    __asm__ volatile("cld; rep stosl" : "+D"(d), "+c"(count) : "a"(0u) : "memory");
}

static void video_init(void) {
    unsigned i;
    crtc_write(0x1C, 0x0000);

    /* VGA 31 kHz timing with a 640x480 display window.  Layer 0 is a
       320x240 two-page 32K-color GRB555 surface with 640-byte lines,
       enlarged 2x in both axes by the CRTC. */
    crtc_write(0x00, 0x0000); /* HSW1 */
    crtc_write(0x04, 0x031F); /* HST  = 799 -> 800 clocks */
    crtc_write(0x05, 0x0006); /* VST1 */
    crtc_write(0x06, 0x000E); /* VST2 */
    crtc_write(0x08, 0x0419); /* VST  = 1049 -> 1050 half-lines (60 Hz) */
    crtc_write(0x09, 0x008A); /* HDS0 */
    crtc_write(0x0A, 0x030A); /* HDE0 = 778 (640 dots) */
    crtc_write(0x0D, 0x004C); /* VDS0 = VST1 + 70 */
    crtc_write(0x0E, 0x040C); /* VDE0 = VST1 + 1030 (480 lines) */
    crtc_write(0x11, 0x0000); /* FA0 */
    crtc_write(0x12, 0x008A); /* HAJ0 */
    crtc_write(0x13, 0x0000); /* FO0 */
    crtc_write(0x14, 0x00A0); /* LO0 = 160 * 4 = 640 bytes/line */
    crtc_write(0x1B, 0x0011); /* ZOOM = 2x horizontal, 2x vertical */
    crtc_write(0x1C, 0x0000); /* CR0 stopped */
    crtc_write(0x1D, 0x0002); /* CR1 = 25.175 MHz */

    /* Output controller: two page, layer 0 32K direct color.  Layer 1 is
       the selected front layer so layer 0 is drawn opaque and ignores the
       canvas opacity marker in bit 15. */
    out8(0x0448, 0);
    out8(0x044A, 0x13);
    out8(0x0448, 1);
    out8(0x044A, 0x01);
    out8(0xFDA0, 0x04);

    /* Enable both game ports with the trigger lines high (normal read). */
    out8(0x04D6, 0x0F);

    for (i = 0; i < (CANVAS_W * CANVAS_H) / 2u; i++) FMTOWNS_VRAM32[i] = 0;
    memset(canvas, 0, sizeof(canvas));
    prev_count = cur_count = shown_count = 0;

    /* Start the CRTC: START | CEN0 | two-page 32K colors. */
    crtc_write(0x1C, 0x8011);
}

void console_video_init(void) {
    vblank_count = 0;
    video_init();
}

void console_video_shutdown(void) {
    crtc_write(0x1C, 0x0000);
}

void console_video_dirty(int16_t x, int16_t y, uint16_t w, uint16_t h) {
    int x0 = x, y0 = y, x1 = (int)x + (int)w, y1 = (int)y + (int)h;
    unsigned i;
    if (x1 <= 0 || y1 <= 0 || x0 >= (int)CANVAS_W || y0 >= (int)CANVAS_H) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > (int)CANVAS_W) x1 = (int)CANVAS_W;
    if (y1 > (int)CANVAS_H) y1 = (int)CANVAS_H;
    if (x1 <= x0 || y1 <= y0) return;
    for (i = 0; i < cur_count; i++) {
        DirtyRect* r = &dirty_cur[i];
        if (x0 <= r->x1 && x1 >= r->x0 && y0 <= r->y1 && y1 >= r->y0) {
            if (x0 < r->x0) r->x0 = (int16_t)x0;
            if (y0 < r->y0) r->y0 = (int16_t)y0;
            if (x1 > r->x1) r->x1 = (int16_t)x1;
            if (y1 > r->y1) r->y1 = (int16_t)y1;
            return;
        }
    }
    if (cur_count >= MAX_DIRTY) {
        dirty_cur[0].x0 = 0;
        dirty_cur[0].y0 = 0;
        dirty_cur[0].x1 = (int16_t)CANVAS_W;
        dirty_cur[0].y1 = (int16_t)CANVAS_H;
        cur_count = 1;
        return;
    }
    {
        DirtyRect* r = &dirty_cur[cur_count++];
        r->x0 = (int16_t)x0;
        r->y0 = (int16_t)y0;
        r->x1 = (int16_t)x1;
        r->y1 = (int16_t)y1;
    }
}

static void clear_span_vram(unsigned y, unsigned x0, unsigned x1) {
    if (((x0 | x1) & 1u) == 0u) {
        volatile uint32_t* dst32 = (volatile uint32_t*)(FMTOWNS_VRAM + y * CANVAS_W + x0);
        unsigned i, count = (x1 - x0) >> 1;
        for (i = 0; i < count; i++) dst32[i] = 0;
    } else {
        volatile uint16_t* dst = FMTOWNS_VRAM + y * CANVAS_W + x0;
        unsigned i, count = x1 - x0;
        for (i = 0; i < count; i++) dst[i] = 0;
    }
}

void console_video_begin(void) {
    unsigned i, y;
    for (i = 0; i < prev_count; i++) {
        DirtyRect* r = &dirty_prev[i];
        if (r->x0 == 0 && r->y0 == 0 && r->x1 == (int16_t)CANVAS_W && r->y1 == (int16_t)CANVAS_H) {
            zero_dwords(canvas, (CANVAS_W * CANVAS_H) / 2u);
            break;
        }
        for (y = (unsigned)r->y0; y < (unsigned)r->y1; y++) {
            memset(canvas + y * CANVAS_W + (unsigned)r->x0, 0,
                   (size_t)(r->x1 - r->x0) * sizeof(uint16_t));
        }
    }
    prev_count = 0;
    cur_count = 0;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas c;
    c.pixels = canvas;
    c.width = CANVAS_W;
    c.height = CANVAS_H;
    c.stride = CANVAS_W;
    c.format = CONSOLE_GRB555;
    return c;
}

void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    console_video_dirty(x, y, width, height);
    console_raster_image(console_video_canvas(), image, sx, sy, width, height, x, y, flip);
}

void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    ConsoleCanvas c = console_video_canvas();
    size_t length = 0;
    uint16_t white = 0xFFFFu;
    (void)color;
    if (!s || !c.pixels) return;
    while (s[length]) length++;
    console_video_dirty(x, y, (uint16_t)(length * 8u), 8);
    while (*s && x < (int16_t)CANVAS_W) {
        const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
        int row;
        for (row = 0; row < 8; row++) {
            int16_t py = (int16_t)(y + row);
            uint8_t bits = glyph[row];
            int bit;
            if (!bits || py < 0 || py >= (int16_t)CANVAS_H) continue;
            for (bit = 0; bit < 8; bit++) {
                int16_t px = (int16_t)(x + bit);
                if (px < 0 || px >= (int16_t)CANVAS_W) continue;
                if (bits & (0x80u >> bit))
                    canvas[(unsigned)py * CANVAS_W + (unsigned)px] = white;
            }
        }
        x = (int16_t)(x + 8);
    }
}

static void clear_rect_vram(const DirtyRect* r) {
    unsigned y;
    for (y = (unsigned)r->y0; y < (unsigned)r->y1; y++) {
        unsigned x0 = (unsigned)r->x0, x1 = (unsigned)r->x1;
        if (((x0 | x1) & 1u) == 0u) {
            uint32_t* dst32 = (uint32_t*)(uintptr_t)(FMTOWNS_VRAM + y * CANVAS_W + x0);
            zero_dwords(dst32, (x1 - x0) >> 1);
        } else {
            volatile uint16_t* dst = FMTOWNS_VRAM + y * CANVAS_W + x0;
            unsigned i, count = x1 - x0;
            for (i = 0; i < count; i++) dst[i] = 0;
        }
    }
}

static void flush_rect(const DirtyRect* r) {
    unsigned y;
    for (y = (unsigned)r->y0; y < (unsigned)r->y1; y++) {
        unsigned x0 = (unsigned)r->x0, x1 = (unsigned)r->x1;
        const uint16_t* src = canvas + y * CANVAS_W + x0;
        if (((x0 | x1) & 1u) == 0u) {
            copy_dwords((void*)(uintptr_t)(FMTOWNS_VRAM + y * CANVAS_W + x0), src, (x1 - x0) >> 1);
        } else {
            volatile uint16_t* dst = FMTOWNS_VRAM + y * CANVAS_W + x0;
            unsigned i, count = x1 - x0;
            for (i = 0; i < count; i++) dst[i] = src[i];
        }
    }
}

static void wait_for_vsync(void) {
    /* FDA0 bit 0 is VSYNC active high.  Wait for its end and then its start. */
    while (in8(0xFDA0) & 1u) { }
    while (!(in8(0xFDA0) & 1u)) { }
}

void console_video_present(void) {
    unsigned i;
    wait_for_vsync();
    for (i = 0; i < shown_count; i++) clear_rect_vram(&dirty_shown[i]);
    for (i = 0; i < cur_count; i++) flush_rect(&dirty_cur[i]);
    for (i = 0; i < cur_count; i++) {
        dirty_shown[i] = dirty_cur[i];
        dirty_prev[i] = dirty_cur[i];
    }
    shown_count = cur_count;
    prev_count = cur_count;
    cur_count = 0;
    vblank_count++;
}

uint8_t console_input_poll(void) {
    uint8_t raw = in8(0x04D0);
    uint8_t keys = 0;
    /* RUN (libretro START) pulls both horizontal direction lines; SELECT
       pulls both vertical lines.  Detect those combinations before treating
       them as opposing directions. */
    if ((raw & 0x0C) == 0) {
        keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    } else {
        if (!(raw & 0x04)) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
        if (!(raw & 0x08)) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    }
    if ((raw & 0x03) == 0) {
        keys |= (uint8_t)(1u << HAL_KEY_ESC);
    } else {
        if (!(raw & 0x01)) keys |= (uint8_t)(1u << HAL_KEY_UP);
        if (!(raw & 0x02)) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    }
    if (!(raw & 0x10)) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (!(raw & 0x20)) keys |= (uint8_t)(1u << HAL_KEY_ESC);
    return keys;
}

uint16_t console_clock(void) { return vblank_count; }
uint16_t console_clock_hz(void) { return 60; }
void console_hal_poll(void) { }
