/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Saturn 15-bit bitmap backend with double-buffered VDP2 VRAM. GPL-2.0. */
#include <yaul.h>
#include "../common/raster.h"
#include "../common/audio.h"
#include "game_console_font.h"
static unsigned drawing;
static volatile uint16_t vblanks;
static vdp2_scrn_bitmap_format_t format;
#define SOUND_REG(offset) (*(volatile uint16_t*)(0x25b00000u+(offset)))
static volatile bool sound_ready;
static unsigned sound_half;
static int16_t mix_buffer[8192];
static void sound_service(void) {
    if (!sound_ready) return;
    unsigned playing_half = ((SOUND_REG(0x408) >> 7) & 15) & 1;
    if (playing_half == sound_half) return;
    unsigned refill_half = sound_half;
    sound_half = playing_half;
    console_audio_mix(mix_buffer, 4096, 32000);
    volatile int16_t* destination = (volatile int16_t*)(0x25a10000u+refill_half*8192);
    for (unsigned i = 0; i < 4096; i++) destination[i] = mix_buffer[i*2];
}
static void vblank_out(void* work) {
    (void)work; vblanks++; sound_service(); smpc_peripheral_intback_issue();
}
bool console_audio_platform_init(void) {
    SOUND_REG(0x400) = 0x020f; /* full 512 KiB sound RAM and master volume */
    SOUND_REG(0x41e) = SOUND_REG(0x42a) = 0;
    SOUND_REG(0x422) = SOUND_REG(0x42e) = 0x7ff;
    for (unsigned slot = 0; slot < 32; slot++) SOUND_REG(slot*32) = 0x1000;
    volatile int16_t* destination = (volatile int16_t*)0x25a10000;
    for (unsigned i = 0; i < 8192; i++) destination[i] = 0;
    SOUND_REG(0) = 0x21; /* 16-bit forward loop, SA=0x10000 */
    SOUND_REG(2) = 0;
    SOUND_REG(4) = 0;      /* start address (sample 0) */
    SOUND_REG(6) = 0;      /* loop start */
    SOUND_REG(8) = 8191;   /* loop end */
    SOUND_REG(10) = 0;
    SOUND_REG(12) = 0x100; /* attack rate */
    SOUND_REG(14) = 0;     /* decay 1 */
    SOUND_REG(16) = 0;     /* decay 2 */
    SOUND_REG(18) = 0x1f;  /* sustain level */
    SOUND_REG(20) = 0;     /* release rate */
    SOUND_REG(22) = 0xe000; /* direct output, center pan, full level */
    /* Pitch is a global slot register, not an envelope register. The old write
       to 0x10 loaded a decay value and left the slot at pitch zero (silent). */
    SOUND_REG(0x100) = 0x79ce; /* OCT=-1, FNS=462: approximately 32 kHz */
    SOUND_REG(0x408) = 0; /* monitor slot zero */
    sound_half = 0;
    sound_ready = true;
    SOUND_REG(0) = 0x1821;
    return true;
}
void console_audio_platform_shutdown(void) { sound_ready = false; SOUND_REG(0) = 0x1021; }
void console_audio_platform_pump(void) {} /* VBlank refills the inactive SCSP ring half. */
void user_init(void) {
    /* Stop the BIOS 68EC000 driver before installing INTBACK's callback;
     * simultaneous SMPC commands would otherwise race/deadlock. */
    smpc_smc_sndoff_call();
    for (volatile unsigned delay = 0; delay < 100000; delay++) __asm__ volatile("nop");
    smpc_peripheral_init();
    vdp2_tvmd_display_res_set(VDP2_TVMD_INTERLACE_NONE, VDP2_TVMD_HORZ_NORMAL_A, VDP2_TVMD_VERT_240);
    vdp2_scrn_back_color_set(VDP2_VRAM_ADDR(3, 0x1FFFE), RGB1555(1, 0, 0, 0));
    vdp_sync_vblank_out_set(vblank_out, NULL);
}
#define SATURN_MAX_DIRTY 48
typedef struct { uint16_t x0, y0, x1, y1; } SaturnRect;
/* Stage the converted 320x240 background in uncached Low Work RAM so High RAM
   has enough room for large native AOT assets and runtime buffers. */
static uint16_t *const bg_cache = (uint16_t *)0x20200000u;
static const ConsoleImage *bg_cached_img;
static const ConsoleImage *buf_bg[2];
static SaturnRect buf_dirty[2][SATURN_MAX_DIRTY];
static uint8_t buf_dirty_count[2];
static uint8_t buf_prepared;
static const ConsoleImage *const BUF_UNKNOWN = (const ConsoleImage *)1;

static uint16_t *saturn_vram_buf(unsigned idx) {
    return (uint16_t *)VDP2_VRAM_ADDR(idx ? 2 : 0, 0);
}

static void saturn_fill_rect(uint16_t *vram, uint16_t x0, uint16_t y0, uint16_t x1, uint16_t y1,
                             const ConsoleImage *bg) {
    uint16_t y, x;
    x0 &= ~1u;
    x1 = (x1 + 1u) & ~1u;
    if (x1 > 320) x1 = 320;
    if (y1 > 240) y1 = 240;
    if (x0 >= x1 || y0 >= y1) return;
    if (bg && bg == bg_cached_img) {
        for (y = y0; y < y1; y++) {
            uint32_t *dst = (uint32_t *)(vram + (uint32_t)y * 512u + x0);
            const uint32_t *src = (const uint32_t *)(bg_cache + (uint32_t)y * 320u + x0);
            uint16_t pairs = (x1 - x0) >> 1;
            for (x = 0; x < pairs; x++) dst[x] = src[x];
        }
    } else {
        for (y = y0; y < y1; y++) {
            uint32_t *dst = (uint32_t *)(vram + (uint32_t)y * 512u + x0);
            uint16_t pairs = (x1 - x0) >> 1;
            for (x = 0; x < pairs; x++) dst[x] = 0x80008000u;
        }
    }
}

static void saturn_record_dirty(int16_t x, int16_t y, int16_t w, int16_t h) {
    int16_t x0 = x, y0 = y, x1 = x + w, y1 = y + h;
    if (x1 <= 0 || y1 <= 0 || x0 >= 320 || y0 >= 240) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > 320) x1 = 320;
    if (y1 > 240) y1 = 240;
    if (buf_dirty_count[drawing] < SATURN_MAX_DIRTY) {
        SaturnRect *r = &buf_dirty[drawing][buf_dirty_count[drawing]++];
        r->x0 = (uint16_t)x0; r->y0 = (uint16_t)y0;
        r->x1 = (uint16_t)x1; r->y1 = (uint16_t)y1;
    } else {
        buf_bg[drawing] = BUF_UNKNOWN;
    }
}

static void saturn_prepare_buffer(const ConsoleImage *target_bg) {
    uint16_t *vram = saturn_vram_buf(drawing);
    if (buf_prepared) return;
    buf_prepared = 1;
    if (target_bg && target_bg != bg_cached_img) {
        const uint16_t *src = target_bg->pixels;
        for (unsigned i = 0; i < 320u * 240u; i++) {
            uint16_t p = src[i];
            if (p & 1) {
                unsigned r = p >> 11, g = (p >> 6) & 31, b = (p >> 1) & 31;
                bg_cache[i] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
            } else {
                bg_cache[i] = 0x8000u;
            }
        }
        bg_cached_img = target_bg;
        buf_bg[0] = buf_bg[1] = BUF_UNKNOWN;
    }
    if (buf_bg[drawing] == target_bg) {
        uint8_t n = buf_dirty_count[drawing];
        for (uint8_t i = 0; i < n; i++) {
            SaturnRect *r = &buf_dirty[drawing][i];
            saturn_fill_rect(vram, r->x0, r->y0, r->x1, r->y1, target_bg);
        }
    } else {
        saturn_fill_rect(vram, 0, 0, 320, 240, target_bg);
        buf_bg[drawing] = target_bg;
    }
    buf_dirty_count[drawing] = 0;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {saturn_vram_buf(drawing), 320, 240, 512, CONSOLE_BGR555};
    /* Direct canvas writes (tiled maps / fades) invalidate the dirty-rect cache. */
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    buf_bg[drawing] = BUF_UNKNOWN;
    return canvas;
}
void console_video_init(void) {
    drawing = 0;
    bg_cached_img = NULL;
    buf_bg[0] = buf_bg[1] = BUF_UNKNOWN;
    buf_dirty_count[0] = buf_dirty_count[1] = 0;
    buf_prepared = 0;
    format.scroll_screen = VDP2_SCRN_NBG0;
    format.ccc = VDP2_SCRN_CCC_RGB_32768;
    format.bitmap_size = VDP2_SCRN_BITMAP_SIZE_512X256;
    format.palette_base = 0;
    format.bitmap_base = VDP2_VRAM_ADDR(0, 0);
    vdp2_scrn_bitmap_format_set(&format);
    vdp2_scrn_priority_set(VDP2_SCRN_NBG0, 7);
    vdp2_scrn_display_set(VDP2_SCRN_DISP_NBG0);
    vdp2_vram_cycp_t cycles = {0};
    for (unsigned bank = 0; bank < 4; bank++) {
        cycles.pt[bank].t0 = cycles.pt[bank].t1 = cycles.pt[bank].t2 = cycles.pt[bank].t3 = VDP2_VRAM_CYCP_CHPNDR_NBG0;
        cycles.pt[bank].t4 = cycles.pt[bank].t5 = cycles.pt[bank].t6 = cycles.pt[bank].t7 = VDP2_VRAM_CYCP_NO_ACCESS;
    }
    vdp2_vram_cycp_set(&cycles);
    vdp2_tvmd_display_set();
    vdp2_sync(); vdp2_sync_wait();
}
void console_video_shutdown(void) {}
void console_video_begin(void) {
    drawing ^= 1;
    buf_prepared = 0;
}
void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if (!buf_prepared && !flip && sx == 0 && sy == 0 && x == 0 && y == 0 &&
        width == 320 && height == 240 && image->width == 320 && image->height == 240) {
        saturn_prepare_buffer(image);
        return;
    }
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    saturn_record_dirty(x, y, (int16_t)width, (int16_t)height);
    {
        ConsoleCanvas canvas = {saturn_vram_buf(drawing), 320, 240, 512, CONSOLE_BGR555};
        console_raster_image(canvas, image, sx, sy, width, height, x, y, flip);
    }
}
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!s || y <= -8 || y >= 240) return;
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    {
        uint16_t *vram = saturn_vram_buf(drawing);
        int16_t start_x = x;
        int16_t drawn = 0;
        while (*s && x + 8 <= 320) {
            const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
            if (x >= 0) {
                uint16_t *dst = vram + (uint32_t)y * 512u + (uint16_t)x;
                for (unsigned row = 0; row < 8; row++, dst += 512) {
                    uint8_t bits = glyph[row];
                    if (!bits) continue;
                    if (y + (int)row < 0 || y + (int)row >= 240) continue;
                    if (bits & 0x80u) dst[0] = 0xffff;
                    if (bits & 0x40u) dst[1] = 0xffff;
                    if (bits & 0x20u) dst[2] = 0xffff;
                    if (bits & 0x10u) dst[3] = 0xffff;
                    if (bits & 0x08u) dst[4] = 0xffff;
                    if (bits & 0x04u) dst[5] = 0xffff;
                    if (bits & 0x02u) dst[6] = 0xffff;
                    if (bits & 0x01u) dst[7] = 0xffff;
                }
            }
            x += 8;
            drawn += 8;
        }
        if (drawn) saturn_record_dirty(start_x, y, drawn, 8);
    }
}
void console_video_present(void) {
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    format.bitmap_base = VDP2_VRAM_ADDR(drawing ? 2 : 0, 0);
    vdp2_scrn_bitmap_format_set(&format);
    vdp2_sync(); vdp2_sync_wait();
}
uint8_t console_input_poll(void) {
    smpc_peripheral_digital_t pad;
    uint8_t keys = 0;
    smpc_peripheral_process();
    const smpc_peripheral_port_t* port = smpc_peripheral_raw_port(1);
    if (!port->peripheral) return 0;
    smpc_peripheral_digital_port(1, &pad);
    if (!pad.connected) return 0;
    if (pad.pressed.button.left) keys |= 1u << HAL_KEY_LEFT;
    if (pad.pressed.button.right) keys |= 1u << HAL_KEY_RIGHT;
    if (pad.pressed.button.up) keys |= 1u << HAL_KEY_UP;
    if (pad.pressed.button.down) keys |= 1u << HAL_KEY_DOWN;
    if (pad.pressed.button.a) keys |= 1u << HAL_KEY_FIRE;
    if (pad.pressed.button.b) keys |= 1u << HAL_KEY_ESC;
    if (pad.pressed.button.start) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}
uint16_t console_clock(void) { return vblanks; }
uint16_t console_clock_hz(void) { return vdp2_tvmd_tv_standard_get() == VDP2_TVMD_TV_STANDARD_PAL ? 50 : 60; }
