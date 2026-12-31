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
    /* SCSP CA (bits 10:7) counts in 4096-sample units, so bit 7 flips every
     * 4096 samples (half of our 8192-sample looping ring buffer). */
    unsigned playing_half = (SOUND_REG(0x408) >> 7) & 1u;
    if (playing_half == sound_half) return;
    unsigned refill_half = sound_half;
    sound_half = playing_half;
    console_audio_mix(mix_buffer, 4096, 32000);
    volatile int16_t* dst_l = (volatile int16_t*)(0x25a10000u + refill_half * 8192u);
    volatile int16_t* dst_r = (volatile int16_t*)(0x25a14000u + refill_half * 8192u);
    for (unsigned i = 0; i < 4096; i++) {
        dst_l[i] = mix_buffer[i * 2];
        dst_r[i] = mix_buffer[i * 2 + 1];
    }
}
static void vblank_out(void* work) {
    (void)work; vblanks++; sound_service(); smpc_peripheral_intback_issue();
}
bool console_audio_platform_init(void) {
    SOUND_REG(0x400) = 0x020f; /* full 512 KiB sound RAM and master volume */
    SOUND_REG(0x41e) = SOUND_REG(0x42a) = 0;
    SOUND_REG(0x422) = SOUND_REG(0x42e) = 0x7ff;
    for (unsigned slot = 0; slot < 32; slot++) SOUND_REG(slot*32) = 0x1000;
    volatile int16_t* dst_l = (volatile int16_t*)0x25a10000u;
    volatile int16_t* dst_r = (volatile int16_t*)0x25a14000u;
    for (unsigned i = 0; i < 8192; i++) { dst_l[i] = 0; dst_r[i] = 0; }
    /* Slot 0: Left channel (SA=0x10000, DIPAN=0x1F full left). */
    SOUND_REG(0)  = 0x0021; /* 16-bit forward loop, SA high = 0x01 */
    SOUND_REG(2)  = 0x0000; /* SA low = 0x0000 */
    SOUND_REG(4)  = 0;      /* LSA */
    SOUND_REG(6)  = 8191;   /* LEA */
    SOUND_REG(8)  = 0x001f; /* AR=31 */
    SOUND_REG(10) = 0;
    SOUND_REG(12) = 0x0100; /* SDIR=1, TL=0 */
    SOUND_REG(14) = 0;
    SOUND_REG(16) = 0x79ce; /* ~32 kHz */
    SOUND_REG(18) = 0;
    SOUND_REG(20) = 0;
    SOUND_REG(22) = 0xe01f; /* DISDL=7, DIPAN=left */
    /* Slot 1: Right channel (SA=0x14000, DIPAN=0x0F full right). */
    SOUND_REG(32 + 0)  = 0x0021; /* 16-bit forward loop, SA high = 0x01 */
    SOUND_REG(32 + 2)  = 0x4000; /* SA low = 0x4000 */
    SOUND_REG(32 + 4)  = 0;
    SOUND_REG(32 + 6)  = 8191;
    SOUND_REG(32 + 8)  = 0x001f;
    SOUND_REG(32 + 10) = 0;
    SOUND_REG(32 + 12) = 0x0100;
    SOUND_REG(32 + 14) = 0;
    SOUND_REG(32 + 16) = 0x79ce;
    SOUND_REG(32 + 18) = 0;
    SOUND_REG(32 + 20) = 0;
    SOUND_REG(32 + 22) = 0xe00f; /* DISDL=7, DIPAN=right */
    SOUND_REG(0x408) = 0;   /* monitor slot zero */
    sound_half = 0;
    sound_ready = true;
    /* Phase-locked key-on: arm slot 0, then trigger slots 0+1 with KYONEX. */
    SOUND_REG(0)  = 0x0821;
    SOUND_REG(32) = 0x1821;
    return true;
}
void console_audio_platform_shutdown(void) {
    sound_ready = false;
    SOUND_REG(0)  = 0x0021;
    SOUND_REG(32) = 0x1021;
}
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
static uint8_t sat_m7_active;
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
    if (sat_m7_active) {
        ConsoleCanvas canvas = {(uint16_t *)VDP2_VRAM_ADDR(2, 0), 320, 240, 512, CONSOLE_BGR555};
        return canvas;
    }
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
    vdp2_scrn_priority_set(VDP2_SCRN_NBG0, 4);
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
void console_video_image_ex(const ConsoleImage* image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t scale_x, int16_t scale_y, uint8_t alpha) {
    if (!image || !image->pixels || !image->width || !image->height || alpha == 0) return;
    int32_t sx_pct = scale_x == 0 ? 100 : (scale_x < 0 ? -scale_x : scale_x);
    int32_t sy_pct = scale_y == 0 ? 100 : (scale_y < 0 ? -scale_y : scale_y);
    int32_t dw = ((int32_t)image->width * sx_pct + 50) / 100;
    int32_t dh = ((int32_t)image->height * sy_pct + 50) / 100;
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    saturn_record_dirty((int16_t)(cx - (dw >> 1)), (int16_t)(cy - (dh >> 1)),
                        (int16_t)(dw > 320 ? 320 : dw), (int16_t)(dh > 240 ? 240 : dh));
    {
        ConsoleCanvas canvas = {saturn_vram_buf(drawing), 320, 240, 512, CONSOLE_BGR555};
        console_raster_image_ex(canvas, image, cx, cy, flip, scale_x, scale_y, alpha);
    }
}
/* =========================================================================
 * Hardware Sega Saturn VDP2 RBG0 Mode 7 renderer
 * VRAM layout while Mode 7 is active:
 *   Banks A0+A1 (256 KiB): RBG0 512x512 8bpp paletted floor (CRAM bank 0)
 *   Bank  B0    (128 KiB): NBG0 512x256 8bpp overlay: sky/sprites/HUD (CRAM bank 1, index 0 = transparent)
 *   Bank  B1    (128 KiB): RP_TABLE (0x0000) + KAST coeff table (0x0100)
 * ========================================================================= */
/* Integer Q12 (4096 = 1.0) sine/cosine table for SH-2 (no FPU, no libm dependency). */
static const int16_t sat_sin91[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1198, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1860, 1923, 1986,
    2048, 2110, 2171, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2741, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3741, 3770, 3797, 3823,
    3848, 3872, 3894, 3916, 3936, 3955, 3973, 3989, 4005, 4019,
    4032, 4044, 4054, 4064, 4072, 4079, 4085, 4090, 4094, 4095,
    4096
};
static int32_t sat_sin_q12(int16_t deg) {
    int d = deg % 360;
    if (d < 0) d += 360;
    if (d <= 90) return sat_sin91[d];
    if (d <= 180) return sat_sin91[180 - d];
    if (d <= 270) return -sat_sin91[d - 180];
    return -sat_sin91[360 - d];
}
static int32_t sat_cos_q12(int16_t deg) { return sat_sin_q12((int16_t)(deg + 90)); }

/* =========================================================================
 * Hardware Sega Saturn VDP1 RGB1555 sprite acceleration (2D modes)
 * 16 dedicated 64x64 texture slots = 128 KiB in VDP1 VRAM (CM_RGB_32768).
 * Supports HW scale, H/V flip, 360-degree distorted quad rotation, and
 * half-transparency color calculation.
 * ========================================================================= */
#define SAT_VDP1_SPR_CAP  16u
#define SAT_VDP1_SLOT_SZ  (64u * 64u * 2u) /* 8192 B per slot */
#define SAT_VDP1_CMDT_MAX (2u + SAT_VDP1_SPR_CAP + 1u)
static uint8_t sat_vdp1_ready;
static uint8_t sat_vdp1_had_sprites;
static uint8_t sat_vdp1_count;
static vdp1_vram_t sat_vdp1_tex_base;
static vdp1_cmdt_t sat_vdp1_cmdts[SAT_VDP1_CMDT_MAX] __attribute__((aligned(32)));

static void sat_vdp1_ensure(void) {
    if (sat_vdp1_ready) return;
    vdp1_env_t env;
    memset(&env, 0, sizeof(env));
    env.bpp = VDP1_ENV_BPP_16;
    env.rotation = VDP1_ENV_ROTATION_0;
    env.color_mode = VDP1_ENV_COLOR_MODE_RGB_PALETTE;
    env.sprite_type = 0;
    env.erase_color = RGB1555(0, 0, 0, 0);
    env.erase_points[0].x = 0;   env.erase_points[0].y = 0;
    env.erase_points[1].x = 320; env.erase_points[1].y = 240;
    vdp1_env_set(&env);
    vdp1_vram_partitions_set(36u, SAT_VDP1_SPR_CAP * SAT_VDP1_SLOT_SZ, 0u, 0u);
    vdp1_vram_partitions_t parts;
    vdp1_vram_partitions_get(&parts);
    sat_vdp1_tex_base = (vdp1_vram_t)parts.texture_base;
    vdp2_sprite_priority_set(0, 7);
    vdp1_sync_mode_set(VDP1_SYNC_MODE_ERASE_CHANGE);
    vdp1_sync_interval_set(0);
    sat_vdp1_ready = 1;
}

void console_hw_begin_sprites(void) {
    sat_vdp1_count = 0;
}

int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (sat_m7_active || !image || !image->pixels) return 0;
    uint16_t w = image->width, h = image->height;
    if (!w || !h || w > 64u || h > 64u) return 0;
    if (sat_vdp1_count >= SAT_VDP1_SPR_CAP) return 0;
    if (!alpha) return 1;
    sat_vdp1_ensure();
    uint8_t idx = sat_vdp1_count;
    uint16_t tw = (uint16_t)((w + 7u) & ~7u);
    vdp1_vram_t slot_addr = sat_vdp1_tex_base + (vdp1_vram_t)idx * SAT_VDP1_SLOT_SZ;
    volatile uint16_t *dst = (volatile uint16_t *)slot_addr;
    const uint16_t *src = image->pixels;
    for (uint16_t y = 0; y < h; y++) {
        const uint16_t *srow = src + (uint32_t)y * w;
        volatile uint16_t *drow = dst + (uint32_t)y * tw;
        for (uint16_t x = 0; x < w; x++) {
            uint16_t p = srow[x];
            if (p & 1u) {
                unsigned r = p >> 11, g = (p >> 6) & 31u, b = (p >> 1) & 31u;
                drow[x] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
            } else {
                drow[x] = 0u;
            }
        }
        for (uint16_t x = w; x < tw; x++) drow[x] = 0u;
    }

    int32_t sxp = sx ? (int32_t)sx : 100;
    int32_t syp = sy ? (int32_t)sy : 100;
    if (sxp < 0) { flip ^= 1u; sxp = -sxp; }
    if (syp < 0) { flip ^= 2u; syp = -syp; }
    int32_t dw = ((int32_t)w * sxp + 50) / 100;
    int32_t dh = ((int32_t)h * syp + 50) / 100;
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;

    vdp1_cmdt_t *cmd = &sat_vdp1_cmdts[2u + idx];
    memset(cmd, 0, sizeof(*cmd));
    vdp1_cmdt_draw_mode_t dm;
    dm.raw = 0;
    dm.end_code_disable = 1;
    dm.color_mode = VDP1_CMDT_CM_RGB_32768;
    dm.cc_mode = (alpha < 200u) ? VDP1_CMDT_CC_HALF_TRANSPARENT : VDP1_CMDT_CC_REPLACE;

    if (angle == 0) {
        int16_vec2_t ul = { (int16_t)(cx - (dw >> 1)), (int16_t)(cy - (dh >> 1)) };
        int16_vec2_t lr = { (int16_t)(ul.x + dw - 1), (int16_t)(ul.y + dh - 1) };
        vdp1_cmdt_scaled_sprite_set(cmd);
        vdp1_cmdt_vtx_scale_set(cmd, ul, lr);
    } else {
        int32_t cs = sat_cos_q12(angle);
        int32_t sn = sat_sin_q12(angle);
        int32_t hw = dw >> 1, hh = dh >> 1;
        int32_t x_c = (hw * cs) >> 12, x_s = (hw * sn) >> 12;
        int32_t y_c = (hh * cs) >> 12, y_s = (hh * sn) >> 12;
        int16_vec2_t vtx[4] = {
            { (int16_t)(cx - x_c + y_s), (int16_t)(cy - x_s - y_c) },
            { (int16_t)(cx + x_c + y_s), (int16_t)(cy + x_s - y_c) },
            { (int16_t)(cx + x_c - y_s), (int16_t)(cy + x_s + y_c) },
            { (int16_t)(cx - x_c - y_s), (int16_t)(cy - x_s + y_c) }
        };
        vdp1_cmdt_distorted_sprite_set(cmd);
        vdp1_cmdt_vtx_set(cmd, vtx);
    }
    vdp1_cmdt_draw_mode_set(cmd, dm);
    vdp1_cmdt_char_base_set(cmd, slot_addr);
    vdp1_cmdt_char_size_set(cmd, tw, h);
    vdp1_cmdt_char_flip_t cf = VDP1_CMDT_CHAR_FLIP_NONE;
    if (flip & 1u) cf = (vdp1_cmdt_char_flip_t)(cf | VDP1_CMDT_CHAR_FLIP_H);
    if (flip & 2u) cf = (vdp1_cmdt_char_flip_t)(cf | VDP1_CMDT_CHAR_FLIP_V);
    vdp1_cmdt_char_flip_set(cmd, cf);
    vdp1_cmdt_jump_next(cmd);
    sat_vdp1_count++;
    return 1;
}

void console_hw_end_sprites(void) {
    if (!sat_vdp1_ready || sat_m7_active) return;
    if (sat_vdp1_count == 0 && !sat_vdp1_had_sprites) return;
    vdp1_cmdt_t *c0 = &sat_vdp1_cmdts[0];
    vdp1_cmdt_t *c1 = &sat_vdp1_cmdts[1];
    memset(c0, 0, sizeof(*c0));
    memset(c1, 0, sizeof(*c1));
    vdp1_cmdt_system_clip_coord_set(c0);
    vdp1_cmdt_vtx_system_clip_coord_set(c0, (int16_vec2_t){ 320, 240 });
    vdp1_cmdt_jump_next(c0);
    vdp1_cmdt_local_coord_set(c1);
    vdp1_cmdt_vtx_local_coord_set(c1, (int16_vec2_t){ 0, 0 });
    vdp1_cmdt_jump_next(c1);
    uint16_t end_idx = (uint16_t)(2u + sat_vdp1_count);
    memset(&sat_vdp1_cmdts[end_idx], 0, sizeof(vdp1_cmdt_t));
    vdp1_cmdt_end_set(&sat_vdp1_cmdts[end_idx]);
    vdp1_sync_cmdt_put(sat_vdp1_cmdts, (uint16_t)(end_idx + 1u), 0u);
    vdp1_sync_render();
    vdp1_sync();
    sat_vdp1_had_sprites = (sat_vdp1_count > 0);
}

static uint8_t sat_m7_hw_ready;
static const void *sat_m7_floor_ptr;
static const void *sat_m7_sky_ptr;
static int16_t sat_m7_last_sky_scroll = -32767;
static int16_t sat_m7_last_horizon = -1;
static uint16_t sat_m7_nbg_pal[256];
static uint16_t sat_m7_nbg_pal_count = 1;
static uint16_t sat_m7_rbg_pal[256];
static uint16_t sat_m7_rbg_pal_count = 1;
/* Fast direct 15-bit->8-bit index cache for NBG0 overlay (32 KiB? Too big; small hash table!). */
#define SAT_PAL_HASH_SZ 1024u
static uint16_t sat_nbg_hash_key[SAT_PAL_HASH_SZ];
static uint8_t  sat_nbg_hash_val[SAT_PAL_HASH_SZ];
static uint16_t sat_rbg_hash_key[SAT_PAL_HASH_SZ];
static uint8_t  sat_rbg_hash_val[SAT_PAL_HASH_SZ];

static inline uint16_t sat_rgba5551_to_rgb1555(uint16_t p) {
    unsigned r = p >> 11, g = (p >> 6) & 31u, b = (p >> 1) & 31u;
    return (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
}

static uint8_t sat_pal_lookup(uint16_t rgb1555, uint16_t *pal, uint16_t *count,
                              uint16_t *hkey, uint8_t *hval, uint16_t max_entries) {
    uint32_t h = ((uint32_t)(rgb1555 * 2654435761u)) >> 22;
    for (uint32_t probe = 0; probe < 8; probe++) {
        uint32_t slot = (h + probe) & (SAT_PAL_HASH_SZ - 1u);
        if (hval[slot] && hkey[slot] == rgb1555) return hval[slot];
        if (!hval[slot]) {
            if (*count < max_entries) {
                uint8_t idx = (uint8_t)(*count)++;
                pal[idx] = rgb1555;
                hkey[slot] = rgb1555;
                hval[slot] = idx;
                return idx;
            }
            break;
        }
    }
    /* Nearest-color fallback when > max_entries unique colors. */
    uint8_t best = 1;
    int best_d = 0x7fffffff;
    int r0 = rgb1555 & 31, g0 = (rgb1555 >> 5) & 31, b0 = (rgb1555 >> 10) & 31;
    for (uint16_t i = 1; i < *count; i++) {
        uint16_t c = pal[i];
        int dr = (c & 31) - r0, dg = ((c >> 5) & 31) - g0, db = ((c >> 10) & 31) - b0;
        int d = dr * dr + dg * dg + db * db;
        if (d < best_d) { best_d = d; best = (uint8_t)i; if (d == 0) break; }
    }
    return best;
}

static void sat_m7_hw_setup(void) {
    if (sat_m7_hw_ready) return;
    sat_m7_hw_ready = 1;
    sat_m7_floor_ptr = NULL;
    sat_m7_sky_ptr = NULL;
    sat_m7_last_sky_scroll = -32767;
    sat_m7_last_horizon = -1;

    vdp2_cram_mode_set(1); /* 2048 RGB1555 colors: bank 0 = RBG0, bank 1 = NBG0 */
    vdp2_scrn_back_color_set(VDP2_VRAM_ADDR(3, 0x1FFFE), RGB1555(1, 3, 19, 6));

    vdp2_vram_ctl_t vctl = {
        .coeff_table = VDP2_VRAM_CTL_COEFF_TABLE_VRAM,
        .vram_mode   = VDP2_VRAM_CTL_MODE_NO_PART_BANK_A | VDP2_VRAM_CTL_MODE_PART_BANK_B
    };
    vdp2_vram_control_set(&vctl);

    vdp2_vram_usage_t usage = {
        .a0 = VDP2_VRAM_USAGE_TYPE_CPD_BPD,
        .a1 = VDP2_VRAM_USAGE_TYPE_CPD_BPD,
        .b0 = VDP2_VRAM_USAGE_TYPE_NONE,
        .b1 = VDP2_VRAM_USAGE_TYPE_COEFF_TBL
    };
    vdp2_vram_usage_set(&usage);

    vdp2_vram_cycp_t cycles = {0};
    cycles.pt[0].raw = 0xFFFFFFFFu;
    cycles.pt[1].raw = 0xFFFFFFFFu;
    cycles.pt[2].t0 = VDP2_VRAM_CYCP_CHPNDR_NBG0;
    cycles.pt[2].t1 = VDP2_VRAM_CYCP_CHPNDR_NBG0;
    cycles.pt[2].t2 = VDP2_VRAM_CYCP_NO_ACCESS;
    cycles.pt[2].t3 = VDP2_VRAM_CYCP_NO_ACCESS;
    cycles.pt[2].t4 = VDP2_VRAM_CYCP_NO_ACCESS;
    cycles.pt[2].t5 = VDP2_VRAM_CYCP_NO_ACCESS;
    cycles.pt[2].t6 = VDP2_VRAM_CYCP_NO_ACCESS;
    cycles.pt[2].t7 = VDP2_VRAM_CYCP_NO_ACCESS;
    cycles.pt[3].raw = 0xFFFFFFFFu;
    vdp2_vram_cycp_set(&cycles);

    /* NBG0: 512x256 8bpp paletted overlay in Bank B0, CRAM bank 1 */
    vdp2_scrn_bitmap_format_t nbg_fmt = {
        .scroll_screen = VDP2_SCRN_NBG0,
        .ccc           = VDP2_SCRN_CCC_PALETTE_256,
        .bitmap_size   = VDP2_SCRN_BITMAP_SIZE_512X256,
        .palette_base  = VDP2_CRAM_MODE_1_OFFSET(1, 0, 0),
        .bitmap_base   = VDP2_VRAM_ADDR(2, 0)
    };
    vdp2_scrn_bitmap_format_set(&nbg_fmt);

    /* RBG0: 512x512 8bpp paletted Mode 7 floor in Banks A0+A1, CRAM bank 0 */
    vdp2_scrn_bitmap_format_t rbg_fmt = {
        .scroll_screen = VDP2_SCRN_RBG0_PA,
        .ccc           = VDP2_SCRN_CCC_PALETTE_256,
        .bitmap_size   = VDP2_SCRN_BITMAP_SIZE_512X512,
        .palette_base  = VDP2_CRAM_MODE_1_OFFSET(0, 0, 0),
        .bitmap_base   = VDP2_VRAM_ADDR(0, 0)
    };
    vdp2_scrn_bitmap_format_set(&rbg_fmt);

    /* Reset NBG0 palette: 0=transparent, 255=white HUD text */
    memset(sat_m7_nbg_pal, 0, sizeof(sat_m7_nbg_pal));
    memset(sat_nbg_hash_key, 0, sizeof(sat_nbg_hash_key));
    memset(sat_nbg_hash_val, 0, sizeof(sat_nbg_hash_val));
    sat_m7_nbg_pal[255] = 0xFFFFu;
    sat_m7_nbg_pal_count = 1;
    volatile uint16_t *ncram = (volatile uint16_t *)VDP2_CRAM_MODE_1_OFFSET(1, 0, 0);
    for (unsigned i = 0; i < 256; i++) ncram[i] = sat_m7_nbg_pal[i];

    /* Clear NBG0 overlay VRAM (Bank B0) */
    volatile uint32_t *nbg32 = (volatile uint32_t *)VDP2_VRAM_ADDR(2, 0);
    for (unsigned i = 0; i < 240u * 128u; i++) nbg32[i] = 0;

    vdp2_scrn_priority_set(VDP2_SCRN_RBG0, 4);
    vdp2_scrn_priority_set(VDP2_SCRN_NBG0, 7);
    /* Use DISPTP bits (0x0011) so palette index 0 is transparent instead of opaque CRAM[0]. */
    vdp2_scrn_display_set(VDP2_SCRN_DISPTP_NBG0 | VDP2_SCRN_DISPTP_RBG0);
    vdp2_sync(); vdp2_sync_wait();
    /* Work around libyaul _vdp2_scrn_bitmap_size_set bug (shifts 0x04 by 10
     * instead of 8 into CHCTLB bit 12 instead of bit 10 R0BMSZ). CHCTLB is
     * write-only, so write 0x1600 directly: R0CHCN=001 (256-col) | R0BMSZ=1
     * (512x512) | R0BMEN=1 (bitmap). */
    *(volatile uint16_t *)0x25F8002Au = 0x1600u;
}

static void sat_m7_upload_floor(const ConsoleImage *floor_img) {
    if (!floor_img || !floor_img->pixels || sat_m7_floor_ptr == floor_img->pixels) return;
    sat_m7_floor_ptr = floor_img->pixels;
    memset(sat_m7_rbg_pal, 0, sizeof(sat_m7_rbg_pal));
    memset(sat_rbg_hash_key, 0, sizeof(sat_rbg_hash_key));
    memset(sat_rbg_hash_val, 0, sizeof(sat_rbg_hash_val));
    sat_m7_rbg_pal[0] = (uint16_t)(0x8000u | (6u << 10) | (19u << 5) | 3u); /* grass out-of-bounds */
    sat_m7_rbg_pal_count = 1;

    uint8_t *vram = (uint8_t *)VDP2_VRAM_ADDR(0, 0);
    unsigned fw = floor_img->width;
    unsigned fh = floor_img->height;
    int scale_down = (fw > 512u || fh > 512u);
    for (unsigned y = 0; y < 512; y++) {
        uint32_t *dst32 = (uint32_t *)(vram + y * 512u);
        if (!scale_down && y >= fh) {
            for (unsigned x = 0; x < 128; x++) dst32[x] = 0;
            continue;
        }
        unsigned sy = scale_down ? (y * fh) / 512u : y;
        const uint16_t *src = floor_img->pixels + sy * fw;
        for (unsigned x = 0; x < 512; x += 4) {
            uint32_t pack = 0;
            for (unsigned k = 0; k < 4; k++) {
                uint8_t idx = 0;
                unsigned dx = x + k;
                if (scale_down || dx < fw) {
                    unsigned sx = scale_down ? (dx * fw) / 512u : dx;
                    uint16_t sp = src[sx];
                    if (sp & 1u) {
                        uint16_t rgb = sat_rgba5551_to_rgb1555(sp);
                        idx = sat_pal_lookup(rgb, sat_m7_rbg_pal, &sat_m7_rbg_pal_count,
                                             sat_rbg_hash_key, sat_rbg_hash_val, 255);
                    }
                }
                pack = (pack << 8) | idx;
            }
            dst32[x >> 2] = pack;
        }
    }
    volatile uint16_t *rcram = (volatile uint16_t *)VDP2_CRAM_MODE_1_OFFSET(0, 0, 0);
    for (unsigned i = 0; i < 256; i++) rcram[i] = sat_m7_rbg_pal[i];
}

static void sat_m7_sync_nbg_pal(void) {
    volatile uint16_t *ncram = (volatile uint16_t *)VDP2_CRAM_MODE_1_OFFSET(1, 0, 0);
    for (uint16_t i = 0; i < 256; i++) ncram[i] = sat_m7_nbg_pal[i];
}

/* Cached 320x240 8bpp overlay buffer in High Work RAM so sky/sprites/text never
 * stall on uncached VDP2 VRAM and burst-copy cleanly to Bank B0 during VBlank (zero tearing). */
static uint8_t sat_m7_fb[320u * 240u] __attribute__((aligned(4)));

static void sat_m7_draw_sky(const ConsoleImage *sky_img, int horizon, int sky_scroll) {
    uint16_t prev_count = sat_m7_nbg_pal_count;
    if (sky_img && sky_img->pixels && sky_img->width > 0 && sky_img->height > 0) {
        int sw = (int)sky_img->width;
        int sh = (int)sky_img->height;
        int base_tx = sky_scroll % sw;
        if (base_tx < 0) base_tx += sw;
        uint16_t last_sp = 0;
        uint8_t last_idx = 0;
        for (int sy = 0; sy < horizon; sy++) {
            int ry = (sy * sh) / horizon;
            if (ry >= sh) ry = sh - 1;
            const uint16_t *srow = sky_img->pixels + (uint32_t)ry * (uint32_t)sw;
            uint8_t *drow = sat_m7_fb + (uint32_t)sy * 320u;
            for (int sx = 0; sx < 320; sx++) {
                int tx = base_tx + sx;
                if (tx >= sw) tx -= sw;
                uint16_t sp = srow[tx];
                if (sp != last_sp) {
                    last_sp = sp;
                    last_idx = sat_pal_lookup(sat_rgba5551_to_rgb1555(sp),
                                              sat_m7_nbg_pal, &sat_m7_nbg_pal_count,
                                              sat_nbg_hash_key, sat_nbg_hash_val, 254);
                }
                drow[sx] = last_idx;
            }
        }
    } else {
        uint8_t sky_idx = sat_pal_lookup((uint16_t)(0x8000u | (31u << 10) | (24u << 5) | 16u),
                                         sat_m7_nbg_pal, &sat_m7_nbg_pal_count,
                                         sat_nbg_hash_key, sat_nbg_hash_val, 254);
        memset(sat_m7_fb, sky_idx, (size_t)horizon * 320u);
    }
    if (sat_m7_nbg_pal_count != prev_count) sat_m7_sync_nbg_pal();
    sat_m7_sky_ptr = sky_img ? sky_img->pixels : NULL;
    sat_m7_last_sky_scroll = (int16_t)sky_scroll;
    sat_m7_last_horizon = (int16_t)horizon;
}

void maco_saturn_set_video_mode(int16_t mode) {
    if (mode == 7) {
        sat_m7_active = 1;
        sat_m7_hw_setup();
    } else if (sat_m7_active) {
        sat_m7_active = 0;
        sat_m7_hw_ready = 0;
        console_video_init();
    }
}

uint8_t maco_saturn_mode7_is_active(void) { return sat_m7_active; }

/* Update VDP2 RBG0 hardware rotation parameters + KAST coefficient table for this frame,
 * and prepare NBG0 overlay (sky + transparent ground) with minimal SH-2 writes. */
void maco_saturn_mode7_render(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                              int16_t cam_x, int16_t cam_y, int16_t cam_a,
                              int16_t zoom, int16_t sky_scroll, int16_t horizon_y) {
    if (!sat_m7_active) return;
    sat_m7_hw_setup();
    sat_m7_upload_floor(floor_img);

    int horizon = horizon_y > 0 ? (int)horizon_y : 84;
    if (horizon < 16) horizon = 16;
    if (horizon > 224) horizon = 224;

    /* Clear cached NBG0 ground area (0x00 = transparent so hardware RBG0 shows through). */
    memset(sat_m7_fb + (size_t)horizon * 320u, 0, (size_t)(240 - horizon) * 320u);
    sat_m7_draw_sky(sky_img, horizon, (int)sky_scroll);

    /* Write per-scanline KAST coefficient table in Bank B1 (0x25E60100) using Q16.16 integer math.
     * Downscaled floor bitmaps (e.g. 1024x1024 -> 512x512) store their power-of-2
     * shift in floor_img->native_tile so cam_x, cam_y and proj stay in world units. */
    uint8_t world_shift = (floor_img && floor_img->native_tile <= 3u)
        ? (uint8_t)floor_img->native_tile : 0u;
    int32_t scale_pct = zoom > 0 ? (int32_t)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    /* proj / 64 in Q16.16 = (4200 * 100 * 1024) / scale_pct, scaled to bitmap size */
    int32_t proj_k_q16 = ((4200 * 100 * 1024) / scale_pct) >> world_shift;
    volatile uint32_t *kast = (volatile uint32_t *)VDP2_VRAM_ADDR(3, 0x0100);
    for (int y = 0; y < 240; y++) {
        if (y < horizon) {
            kast[y] = 0x80000000u; /* transparent above horizon */
        } else {
            int32_t dy = y - (horizon - 1);
            int32_t k = proj_k_q16 / dy;
            if (k > 0x007F0000) k = 0x007F0000;
            kast[y] = (uint32_t)k & 0x00FFFFFFu;
        }
    }

    /* Populate VDP2 RBG0 Rotation Parameter Table A in Bank B1 (0x25E60000).
     * m_scale = 64 / 160 = 2 / 5; cs, sn in Q12 -> Q16.16 = (val * 2 * 16) / 5. */
    int32_t cs_q12 = sat_cos_q12(cam_a);
    int32_t sn_q12 = sat_sin_q12(cam_a);
    vdp2_scrn_rp_table_t *rp = (vdp2_scrn_rp_table_t *)VDP2_VRAM_ADDR(3, 0x0000);
    memset(rp, 0, sizeof(*rp));
    rp->xst = 0;
    rp->yst = (uint32_t)(160u << 16);
    rp->zst = 0;
    rp->delta_xst = 0;
    rp->delta_yst = 0;
    rp->delta_x = (uint32_t)(1u << 16);
    rp->delta_y = 0;
    rp->matrix.param.a = (uint32_t)((-sn_q12 * 32) / 5);
    rp->matrix.param.b = (uint32_t)(( cs_q12 * 32) / 5);
    rp->matrix.param.c = 0;
    rp->matrix.param.d = (uint32_t)(( cs_q12 * 32) / 5);
    rp->matrix.param.e = (uint32_t)(( sn_q12 * 32) / 5);
    rp->matrix.param.f = 0;
    /* VDP2 computes: X = kx*(A*(Xs-Px)+B*(Ys-Py)+Px-Cx) + Cx + Mx.
     * With Px=Cx=160 and Py=Cy=0, subtract Cx/Cy from Mx/My so screen
     * center (sx=160) samples exactly (cam_x + kx*64*cos, cam_y + kx*64*sin). */
    rp->px = 160;
    rp->py = 0;
    rp->pz = 0;
    rp->cx = 160;
    rp->cy = 0;
    rp->cz = 0;
    int32_t cam_x_q16 = ((int32_t)cam_x << 16) >> world_shift;
    int32_t cam_y_q16 = ((int32_t)cam_y << 16) >> world_shift;
    rp->mx = (uint32_t)(cam_x_q16 - ((int32_t)rp->cx << 16));
    rp->my = (uint32_t)(cam_y_q16 - ((int32_t)rp->cy << 16));
    rp->kx = (uint32_t)(1u << 16);
    rp->ky = (uint32_t)(1u << 16);
    /* First pass raw VRAM address so Yaul sets KTAOF = (0x25E60100 >> 18) & 7 = 1 (VRAM B). */
    rp->kast = VDP2_VRAM_ADDR(3, 0x0100);
    rp->delta_kast = 1u << 16; /* 1 coefficient entry (2 words / 4 bytes) per scanline */
    rp->delta_kax = 0;

    static const vdp2_scrn_rotation_params_t rparams = {
        .rp_mode = VDP2_SCRN_RP_MODE_0,
        .rsop_type = VDP2_SCRN_RSOP_TYPE_TRANSPARENT,
        .coeff_params = {
            .usage = VDP2_SCRN_COEFF_USAGE_KX_KY,
            .word_size = VDP2_SCRN_COEFF_WORD_SIZE_2,
            .xst_read_enable = 0,
            .yst_read_enable = 0,
            .kast_read_enable = 0,
            .lncl_enable = 0,
            .enable = 1
        },
        .rp_table = NULL,
        .rp_table_base = VDP2_VRAM_ADDR(3, 0x0000)
    };
    vdp2_scrn_rotation_params_t rp_cfg = rparams;
    rp_cfg.rp_table = rp;
    vdp2_scrn_rotation_rp_mode_set(&rp_cfg);
    vdp2_scrn_rotation_sop_set(&rp_cfg);
    vdp2_scrn_rotation_rp_table_set(&rp_cfg);
    vdp2_scrn_rotation_coeff_params_set(&rp_cfg);
    vdp2_scrn_rotation_coeff_table_set(&rp_cfg);
    vdp2_scrn_rotation_rp_read_set(&rp_cfg);
    /* Write hardware KAST entry index within VRAM B (0x20100 / 4 = 0x8040). */
    rp->kast = ((0x020100u >> 2) << 16);
}

/* Pre-quantize unrotated/scaled Mode 7 overlay sprites? Fast per-frame draw with
 * skip-zero early-out and last-pixel cache to avoid redundant hash lookups on solid runs. */
void maco_saturn_mode7_sprite(const ConsoleImage *img, int16_t cx, int16_t cy,
                              uint8_t flip, int16_t scale_x, int16_t scale_y,
                              int16_t angle_deg, uint8_t alpha) {
    if (!sat_m7_active || !img || !img->pixels || !img->width || !img->height || alpha == 0) return;
    int sxp = scale_x ? (int)scale_x : 100;
    int syp = scale_y ? (int)scale_y : 100;
    if (sxp < 0) { flip ^= 1u; sxp = -sxp; }
    if (syp < 0) { flip ^= 2u; syp = -syp; }
    int32_t dw = ((int32_t)img->width * sxp + 50) / 100;
    int32_t dh = ((int32_t)img->height * syp + 50) / 100;
    if (dw <= 0 || dh <= 0) return;

    uint8_t *nbg = sat_m7_fb;
    uint16_t prev_count = sat_m7_nbg_pal_count;
    uint8_t dither = (alpha < 200u);
    uint16_t last_sp = 0;
    uint8_t last_idx = 0;

    if (angle_deg == 0) {
        int32_t x0 = (int32_t)cx - (dw >> 1);
        int32_t y0 = (int32_t)cy - (dh >> 1);
        int32_t cx0 = x0 < 0 ? 0 : x0;
        int32_t cy0 = y0 < 0 ? 0 : y0;
        int32_t cx1 = (x0 + dw > 320) ? 320 : (x0 + dw);
        int32_t cy1 = (y0 + dh > 240) ? 240 : (y0 + dh);
        if (cx0 >= cx1 || cy0 >= cy1) return;
        uint32_t du = ((uint32_t)img->width << 16) / (uint32_t)dw;
        uint32_t dv = ((uint32_t)img->height << 16) / (uint32_t)dh;
        uint32_t v = (uint32_t)(cy0 - y0) * dv;
        for (int32_t y = cy0; y < cy1; y++, v += dv) {
            uint32_t sy = v >> 16;
            if (sy >= img->height) sy = img->height - 1;
            if (flip & 2u) sy = img->height - 1 - sy;
            const uint16_t *srow = img->pixels + sy * img->width;
            uint8_t *drow = nbg + (uint32_t)y * 320u;
            uint32_t u = (uint32_t)(cx0 - x0) * du;
            for (int32_t x = cx0; x < cx1; x++, u += du) {
                if (dither && ((x ^ y) & 1)) continue;
                uint32_t sx = u >> 16;
                if (sx >= img->width) sx = img->width - 1;
                if (flip & 1u) sx = img->width - 1 - sx;
                uint16_t sp = srow[sx];
                if (sp & 1u) {
                    if (sp != last_sp) {
                        last_sp = sp;
                        last_idx = sat_pal_lookup(sat_rgba5551_to_rgb1555(sp),
                                                  sat_m7_nbg_pal, &sat_m7_nbg_pal_count,
                                                  sat_nbg_hash_key, sat_nbg_hash_val, 254);
                    }
                    drow[x] = last_idx;
                }
            }
        }
    } else {
        int32_t cs = sat_cos_q12(angle_deg);
        int32_t sn = sat_sin_q12(angle_deg);
        int32_t half_ext = (dw > dh ? dw : dh);
        int32_t x0 = (int32_t)cx - half_ext; if (x0 < 0) x0 = 0;
        int32_t y0 = (int32_t)cy - half_ext; if (y0 < 0) y0 = 0;
        int32_t x1 = (int32_t)cx + half_ext; if (x1 > 320) x1 = 320;
        int32_t y1 = (int32_t)cy + half_ext; if (y1 > 240) y1 = 240;
        /* Fixed-point Q16.16 inverse step: (img_dim * 100 / scale_pct) * cs / 4096. */
        int32_t inv_x_q4 = ((int32_t)img->width << 16) / dw;
        int32_t inv_y_q4 = ((int32_t)img->height << 16) / dh;
        int32_t dux = (cs * inv_x_q4) >> 12;
        int32_t dvx = (-sn * inv_y_q4) >> 12;
        int32_t duy = (sn * inv_x_q4) >> 12;
        int32_t dvy = (cs * inv_y_q4) >> 12;
        int32_t dx0 = x0 - cx, dy0 = y0 - cy;
        int32_t u_row = (int32_t)(img->width << 15) + dx0 * dux + dy0 * duy;
        int32_t v_row = (int32_t)(img->height << 15) + dx0 * dvx + dy0 * dvy;
        for (int32_t y = y0; y < y1; y++, u_row += duy, v_row += dvy) {
            int32_t u = u_row, v = v_row;
            uint8_t *drow = nbg + (uint32_t)y * 320u;
            for (int32_t x = x0; x < x1; x++, u += dux, v += dvx) {
                if (dither && ((x ^ y) & 1)) continue;
                uint32_t sx = (uint32_t)(u >> 16);
                uint32_t sy = (uint32_t)(v >> 16);
                if (sx < img->width && sy < img->height) {
                    uint16_t sp = img->pixels[sy * img->width + sx];
                    if (sp & 1u) {
                        if (sp != last_sp) {
                            last_sp = sp;
                            last_idx = sat_pal_lookup(sat_rgba5551_to_rgb1555(sp),
                                                      sat_m7_nbg_pal, &sat_m7_nbg_pal_count,
                                                      sat_nbg_hash_key, sat_nbg_hash_val, 254);
                        }
                        drow[x] = last_idx;
                    }
                }
            }
        }
    }
    if (sat_m7_nbg_pal_count != prev_count) sat_m7_sync_nbg_pal();
}

void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!s || y <= -8 || y >= 240) return;
    if (sat_m7_active) {
        while (*s && x + 8 <= 320) {
            const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
            if (x >= 0) {
                uint8_t *dst = sat_m7_fb + (uint32_t)y * 320u + (uint16_t)x;
                for (unsigned row = 0; row < 8; row++, dst += 320) {
                    uint8_t bits = glyph[row];
                    if (!bits || y + (int)row < 0 || y + (int)row >= 240) continue;
                    if (bits & 0x80u) dst[0] = 255;
                    if (bits & 0x40u) dst[1] = 255;
                    if (bits & 0x20u) dst[2] = 255;
                    if (bits & 0x10u) dst[3] = 255;
                    if (bits & 0x08u) dst[4] = 255;
                    if (bits & 0x04u) dst[5] = 255;
                    if (bits & 0x02u) dst[6] = 255;
                    if (bits & 0x01u) dst[7] = 255;
                }
            }
            x += 8;
        }
        return;
    }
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
    if (sat_m7_active) {
        vdp2_sync(); vdp2_sync_wait();
    /* Work around libyaul _vdp2_scrn_bitmap_size_set bug (shifts 0x04 by 10
     * instead of 8 into CHCTLB bit 12 instead of bit 10 R0BMSZ). CHCTLB is
     * write-only, so write 0x1600 directly: R0CHCN=001 (256-col) | R0BMSZ=1
     * (512x512) | R0BMEN=1 (bitmap). */
    *(volatile uint16_t *)0x25F8002Au = 0x1600u;
        /* Burst-copy cached 320x240 8bpp overlay into NBG0 Bank B0 right at VBlank (zero tear). */
        uint8_t *vram = (uint8_t *)VDP2_VRAM_ADDR(2, 0);
        const uint32_t *src = (const uint32_t *)sat_m7_fb;
        for (unsigned y = 0; y < 240u; y++) {
            uint32_t *dst = (uint32_t *)(vram + y * 512u);
            for (unsigned x = 0; x < 80u; x += 4u) {
                dst[x + 0] = src[0];
                dst[x + 1] = src[1];
                dst[x + 2] = src[2];
                dst[x + 3] = src[3];
                src += 4u;
            }
        }
        return;
    }
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    format.bitmap_base = VDP2_VRAM_ADDR(drawing ? 2 : 0, 0);
    vdp2_scrn_bitmap_format_set(&format);
    vdp2_sync(); vdp2_sync_wait();
}
uint16_t console_input_poll_player(uint8_t player) {
    smpc_peripheral_digital_t pad;
    uint16_t keys = 0;
    if (player >= 2u) return 0;
    if (player == 0u) smpc_peripheral_process();
    const smpc_peripheral_port_t* port = smpc_peripheral_raw_port((uint8_t)(player + 1u));
    if (!port->peripheral) return 0;
    smpc_peripheral_digital_port((uint8_t)(player + 1u), &pad);
    if (!pad.connected) return 0;
    if (pad.pressed.button.left) keys |= 1u << HAL_KEY_LEFT;
    if (pad.pressed.button.right) keys |= 1u << HAL_KEY_RIGHT;
    if (pad.pressed.button.up) keys |= 1u << HAL_KEY_UP;
    if (pad.pressed.button.down) keys |= 1u << HAL_KEY_DOWN;
    if (pad.pressed.button.a) keys |= 1u << HAL_KEY_FIRE;
    if (pad.pressed.button.b) keys |= 1u << HAL_KEY_ESC;
    if (pad.pressed.button.start) keys |= 1u << HAL_KEY_ENTER;
    if (pad.pressed.button.z || pad.pressed.button.c) keys |= 1u << HAL_KEY_SELECT;
    if (pad.pressed.button.x) keys |= 1u << HAL_KEY_X;
    if (pad.pressed.button.y) keys |= 1u << HAL_KEY_Y;
    if (pad.pressed.button.l) keys |= 1u << HAL_KEY_L;
    if (pad.pressed.button.r) keys |= 1u << HAL_KEY_R;
    return keys;
}
uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }
uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }
uint16_t console_clock(void) { return vblanks; }
uint16_t console_clock_hz(void) { return vdp2_tvmd_tv_standard_get() == VDP2_TVMD_TV_STANDARD_PAL ? 50 : 60; }

/* Two 16 KiB (8-sector) read-ahead CD caches in uncached Low Work RAM
 * (past bg_cache at 0x20200000..0x20225800) so sequential video reads and
 * audio window reads do not thrash/re-seek each other on the CD drive.
 * Called strictly from the main thread (never from VBlank sound_service ISR). */
#include <string.h>
#define SAT_CD_CACHE_SECTORS 16u
#define SAT_CD_CACHE_BYTES   (SAT_CD_CACHE_SECTORS * CDFS_SECTOR_SIZE)
static bool sat_cd_ready;
static char sat_cd_name[48];
static fad_t sat_cd_fad;
static uint32_t sat_cd_size;
typedef struct {
    uint32_t base_lba;
    uint32_t valid_bytes;
    uint8_t* data;
} SatCdCache;
/* Placed at 0x2028C000 / 0x20294000 in uncached Low Work RAM (past
 * bg_cache at 0x20200000..0x202257FF and map cache 0x20240000..0x2028AFFF). */
static SatCdCache sat_cd_caches[2] = {
    { 0xFFFFFFFFu, 0u, (uint8_t*)0x2028C000u },
    { 0xFFFFFFFFu, 0u, (uint8_t*)0x20294000u },
};

#define SAT_CD_HIRQ 0x0008UL
#define SAT_CD_CSCT 0x0004u
#define SAT_CD_PEND 0x0010u
/* Wait on HIRQ CSCT/PEND instead of spamming sector_number_get (0x5100),
 * which starves Mednafen Saturn's SH-1 CD-Block CPU during seeks. */
static int sat_cd_start_play(fad_t fad, uint32_t bytes) {
    uint32_t sectors = (bytes + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
    int ret;
    if ((ret = cd_block_cmd_selector_reset(0, 0)) != 0) return ret;
    if ((ret = cd_block_cmd_cd_dev_connection_set(0)) != 0) return ret;
    if ((ret = cd_block_cmd_disk_play(0, fad, (int32_t)sectors)) != 0) return ret;
    return 0;
}

static int sat_cd_finish_read(uint8_t* dst, uint32_t bytes) {
    uint32_t missing = bytes;
    uint32_t spins = 0;
    int ret;
    while (missing > 0) {
        uint16_t hirq = MEMORY_READ(16, CD_BLOCK(SAT_CD_HIRQ));
        if (!(hirq & (SAT_CD_CSCT | SAT_CD_PEND))) {
            if (++spins > 0x200000u) return -1;
            continue;
        }
        MEMORY_WRITE_AND(16, CD_BLOCK(SAT_CD_HIRQ), ~SAT_CD_CSCT);
        uint32_t ready = cd_block_cmd_sector_number_get(0);
        if (ready == 0) {
            if (++spins > 0x200000u) return -1;
            continue;
        }
        spins = 0;
        uint32_t chunk = ready * CDFS_SECTOR_SIZE;
        if (chunk > missing) chunk = missing;
        if ((ret = cd_block_transfer_data(0, 0, dst, chunk)) != 0) return ret;
        dst += chunk;
        missing -= chunk;
    }
    return 0;
}

static int sat_cd_read_sectors(fad_t fad, uint8_t* dst, uint32_t bytes) {
    int ret = sat_cd_start_play(fad, bytes);
    if (ret != 0) return ret;
    return sat_cd_finish_read(dst, bytes);
}

/* One asynchronously prefetched aligned cache block.  Kicking the CD
 * read after serving the current block lets the drive fill its hardware
 * buffer while the CPU renders/decodes the current cache window. */
static uint8_t sat_pf_valid;
static uint32_t sat_pf_lba, sat_pf_bytes;

static int sat_cd_read_direct(uint32_t offset, uint8_t* dst, uint32_t size) {
    static uint8_t scratch[32u * 1024u];
    sat_pf_valid = 0;
    while (size > 0u) {
        uint32_t lba = offset / CDFS_SECTOR_SIZE;
        uint32_t inner = offset - lba * CDFS_SECTOR_SIZE;
        uint32_t sectors = (inner + size + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
        uint32_t take;
        if (sectors > SAT_CD_CACHE_SECTORS) sectors = SAT_CD_CACHE_SECTORS;
        if (sat_cd_read_sectors(sat_cd_fad + lba, scratch, sectors * CDFS_SECTOR_SIZE) != 0)
            return 0;
        take = sectors * CDFS_SECTOR_SIZE - inner;
        if (take > size) take = size;
        memcpy(dst, scratch + inner, take);
        dst += take;
        offset += take;
        size -= take;
    }
    return 1;
}

static uint32_t sat_rd32_le(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static bool sat_cd_dir_lookup(uint32_t dir_lba, uint32_t dir_bytes,
                              const char* name, size_t name_len, bool want_dir,
                              uint32_t* out_lba, uint32_t* out_size) {
    static uint8_t sec[CDFS_SECTOR_SIZE] __attribute__((aligned(4)));
    uint32_t dir_sectors = (dir_bytes + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
    if (!dir_sectors || dir_sectors > 64u) return false;
    for (uint32_t ds = 0; ds < dir_sectors; ds++) {
        if (cd_block_sector_read(LBA2FAD(dir_lba + ds), sec) != 0) return false;
        uint32_t pos = 0;
        while (pos < CDFS_SECTOR_SIZE) {
            uint8_t rec_len = sec[pos];
            if (!rec_len) break;
            if (pos + rec_len > CDFS_SECTOR_SIZE || rec_len < 34) break;
            uint8_t flags = sec[pos + 25];
            uint8_t id_len = sec[pos + 32];
            if (id_len > 0 && pos + 33 + id_len <= CDFS_SECTOR_SIZE) {
                char fname[32];
                uint8_t copy = id_len < 31 ? id_len : 31;
                memcpy(fname, sec + pos + 33, copy);
                fname[copy] = '\0';
                /* Strip ISO9660 version suffix ";1". */
                char *semi = strchr(fname, ';');
                if (semi) *semi = '\0';
                size_t flen = strlen(fname);
                if (flen > 0 && fname[flen - 1] == '.') fname[flen - 1] = '\0';
                if (((flags & 2u) != 0) == want_dir &&
                    flen == name_len && memcmp(fname, name, name_len) == 0) {
                    *out_lba = sat_rd32_le(sec + pos + 2);
                    *out_size = sat_rd32_le(sec + pos + 10);
                    return true;
                }
            }
            pos += rec_len;
        }
    }
    return false;
}

static bool sat_cd_open(const char* name) {
    if (!name || !*name) return false;
    if (sat_cd_ready && strcmp(sat_cd_name, name) == 0) return true;
    static bool cdfs_started;
    if (!cdfs_started) {
        cd_block_init();
        (void)cd_block_cmd_sector_length_set(SECTOR_LENGTH_2048);
        cdfs_init();
        cdfs_started = true;
    }
    sat_cd_ready = false;
    sat_pf_valid = 0;
    sat_cd_caches[0].base_lba = sat_cd_caches[1].base_lba = 0xFFFFFFFFu;
    sat_cd_caches[0].valid_bytes = sat_cd_caches[1].valid_bytes = 0u;
    /* Read ISO9660 PVD + directories directly via cd_block_sector_read
     * (avoids Yaul cdfs_filelist_root_read assertions/hangs in YabaSanshiro). */
    static uint8_t pvd[CDFS_SECTOR_SIZE] __attribute__((aligned(4)));
    if (cd_block_sector_read(LBA2FAD(16), pvd) != 0) return false;
    if (pvd[0] != 1 || memcmp(pvd + 1, "CD001", 5) != 0) return false;
    uint32_t dir_lba = sat_rd32_le(pvd + 156 + 2);
    uint32_t dir_size = sat_rd32_le(pvd + 156 + 10);
    const char* part = name;
    while (*part == '/' || *part == '\\') part++;
    while (*part) {
        const char* slash = part;
        while (*slash && *slash != '/' && *slash != '\\') slash++;
        size_t part_len = (size_t)(slash - part);
        if (!part_len) {
            part = slash + 1;
            continue;
        }
        const char* rest = slash;
        while (*rest == '/' || *rest == '\\') rest++;
        bool want_dir = *rest != '\0';
        uint32_t entry_lba, entry_size;
        if (!sat_cd_dir_lookup(dir_lba, dir_size, part, part_len, want_dir,
                               &entry_lba, &entry_size))
            return false;
        if (want_dir) {
            dir_lba = entry_lba;
            dir_size = entry_size;
            part = rest;
            continue;
        }
        size_t len = strlen(name);
        if (len >= sizeof(sat_cd_name)) len = sizeof(sat_cd_name) - 1;
        memcpy(sat_cd_name, name, len);
        sat_cd_name[len] = '\0';
        sat_cd_fad = LBA2FAD(entry_lba);
        sat_cd_size = entry_size;
        sat_cd_ready = true;
        return true;
    }
    return false;
}

unsigned macondo_saturn_file_size(const char* name) {
    return sat_cd_open(name) ? sat_cd_size : 0u;
}

int macondo_saturn_read_range(const char* name, unsigned offset, void* buffer, unsigned size) {
    uint8_t* dst = (uint8_t*)buffer;
    if (!dst || !sat_cd_open(name)) return 0;
    if (offset > sat_cd_size || size > sat_cd_size - offset) return 0;
    /* Route audio region (< ~1 MiB) and video region (>= ~1 MiB) into separate
     * 16 KiB read-ahead caches so alternating reads never evict each other. */
    uint32_t total_sectors = (sat_cd_size + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
    /* Large ADPCM window reads would overwrite both cache slots of the
     * sequential video stream; stream them straight into the caller. */
    if (size >= 65536u) return sat_cd_read_direct(offset, dst, size);
    while (size > 0) {
        uint32_t lba = offset / CDFS_SECTOR_SIZE;
        SatCdCache* cache = NULL;
        for (unsigned k = 0; k < 2u; k++) {
            uint32_t end = sat_cd_caches[k].base_lba + (sat_cd_caches[k].valid_bytes / CDFS_SECTOR_SIZE);
            if (sat_cd_caches[k].base_lba != 0xFFFFFFFFu && lba >= sat_cd_caches[k].base_lba && lba < end) {
                cache = &sat_cd_caches[k];
                break;
            }
        }
        if (!cache) {
            /* Align refills to SAT_CD_CACHE_SECTORS so backwards keyframe scans
             * stay inside the cached block instead of missing on every frame. */
            uint32_t aligned = lba & ~(SAT_CD_CACHE_SECTORS - 1u);
            /* Evict whichever cache is farthest from aligned (keeps audio & video separate). */
            uint32_t d0 = (sat_cd_caches[0].base_lba == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > sat_cd_caches[0].base_lba ? aligned - sat_cd_caches[0].base_lba : sat_cd_caches[0].base_lba - aligned);
            uint32_t d1 = (sat_cd_caches[1].base_lba == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > sat_cd_caches[1].base_lba ? aligned - sat_cd_caches[1].base_lba : sat_cd_caches[1].base_lba - aligned);
            cache = (d0 >= d1) ? &sat_cd_caches[0] : &sat_cd_caches[1];
            uint32_t rem = total_sectors - aligned;
            uint32_t want = rem < SAT_CD_CACHE_SECTORS ? rem : SAT_CD_CACHE_SECTORS;
            uint32_t bytes = want * CDFS_SECTOR_SIZE;
            if (sat_pf_valid && sat_pf_lba == aligned && sat_pf_bytes == bytes) {
                sat_pf_valid = 0;
                if (sat_cd_finish_read(cache->data, bytes) != 0) return 0;
            } else {
                    sat_pf_valid = 0;
                if (sat_cd_read_sectors(sat_cd_fad + aligned, cache->data, bytes) != 0)
                    return 0;
            }
            cache->base_lba = aligned;
            cache->valid_bytes = bytes;
            {
                uint32_t next = aligned + SAT_CD_CACHE_SECTORS;
                if (next < total_sectors) {
                    uint32_t nrem = total_sectors - next;
                    uint32_t nwant = nrem < SAT_CD_CACHE_SECTORS ? nrem : SAT_CD_CACHE_SECTORS;
                    uint32_t nbytes = nwant * CDFS_SECTOR_SIZE;
                    if (sat_cd_start_play(sat_cd_fad + next, nbytes) == 0) {
                        sat_pf_valid = 1;
                        sat_pf_lba = next;
                        sat_pf_bytes = nbytes;
                    }
                }
            }
        }
        uint32_t inner = offset - cache->base_lba * CDFS_SECTOR_SIZE;
        uint32_t take = cache->valid_bytes - inner;
        if (take > size) take = size;
        memcpy(dst, cache->data + inner, take);
        dst += take;
        offset += take;
        size -= take;
    }
    return 1;
}
