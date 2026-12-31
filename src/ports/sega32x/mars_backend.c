/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Sega 32X (MARS) Dual Hitachi SH-2 @ 23 MHz Mode 7 backend.
 *
 * Hardware used:
 *   - 256-color 8bpp packed-pixel linear framebuffer at 0x24000200 (320x224)
 *   - Hardware double-buffering via MARS Frame Buffer Control (0x2000410A)
 *   - Dual SH-2 parallel Mode 7 rasterization:
 *       * Master SH-2 renders sky, top Mode 7 scanlines (0..67), sprites, shadows, HUD
 *       * Slave SH-2 renders bottom Mode 7 scanlines (68..135) in parallel!
 *   - 68000 polls Genesis joypad into COMM0 (0x20004020) from Work RAM
 */
#include <stdint.h>
#include <string.h>
#include "maco_rt.h"
#include "mars_assets.h"

#define MARS_COMM0   (*(volatile uint16_t *)0x20004020u) /* 68k -> Master joypad */
#define MARS_COMM2   (*(volatile uint16_t *)0x20004022u) /* Master -> Slave job flag */
#define MARS_COMM4   (*(volatile uint16_t *)0x20004024u) /* Boot sync 'SL' */
#define MARS_COMM6   (*(volatile uint16_t *)0x20004026u) /* Debug/frame counter */
#define MARS_COMM8   (*(volatile uint16_t *)0x20004028u) /* 68k -> Master 6-btn pad (MODE/X/Y/Z) */
#define MARS_COMM_PSG (*(volatile uint16_t *)0x2000402Cu) /* Master -> 68k PSG byte mailbox (0x8000 | byte) */
#define MARS_PWM_CTRL  (*(volatile uint16_t *)0x20004030u)
#define MARS_PWM_CYCLE (*(volatile uint16_t *)0x20004032u)
#define MARS_PWM_LCH   (*(volatile uint16_t *)0x20004034u)
#define MARS_PWM_RCH   (*(volatile uint16_t *)0x20004036u)
#define MARS_PWM_MID   520u

/* Hand-written SH-2 ASM 2x1 scanline rasterizer (src/ports/sega32x/mars_m7_asm.S). */
extern void mars_m7_row_asm(volatile uint32_t *dst32, const uint8_t *floor,
                            int32_t u, int32_t v, int32_t dux2, int32_t dvx2);

/* Hot texture copies in fast 32X SDRAM (0x0600xxxx) to avoid slow ROM wait states. */
static uint8_t mars_floor_sdram[65536] __attribute__((aligned(4)));
static uint8_t mars_sky_sdram[320 * 88] __attribute__((aligned(4)));
static int mars_sky_cut1 = -1;
static int mars_sky_ocean = -1;

#define MARS_VDP_MODE  (*(volatile uint16_t *)0x20004100u)
#define MARS_VDP_SHIFT (*(volatile uint16_t *)0x20004102u)
#define MARS_VDP_FBCTL (*(volatile uint16_t *)0x2000410Au)
#define MARS_CRAM      ((volatile uint16_t *)0x20004200u)
#define MARS_FB_WORDS  ((volatile uint16_t *)0x24000000u)
#define MARS_FB_PIX    ((volatile uint8_t  *)0x24000200u)

#define M7_W 320
#define M7_H 224
#define M7_HORIZON_Y 88
#define M7_GROUND_H (M7_H - M7_HORIZON_Y) /* 136 */
#ifndef MARS_M7_WORLD_SHIFT
#define MARS_M7_WORLD_SHIFT 1
#endif

/* Shared Master <-> Slave job struct (cache-through SDRAM via | 0x20000000). */
typedef struct {
    int32_t cx_q16, cy_q16;
    int32_t fx_q12, fy_q12;
    int32_t rx_q12, ry_q12;
    int32_t proj;
    volatile uint8_t *fb_base;
} MarsM7Job;

static MarsM7Job g_m7_job;
#define M7_JOB_UC ((volatile MarsM7Job *)((uintptr_t)&g_m7_job | 0x20000000u))

/* Q12 sine table (0..90 deg). */
static const int16_t m7_sin91[91] = {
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
static int32_t m7_sin_q12(int16_t deg) {
    int d = deg % 360;
    if (d < 0) d += 360;
    if (d <= 90)  return m7_sin91[d];
    if (d <= 180) return m7_sin91[180 - d];
    if (d <= 270) return -m7_sin91[d - 180];
    return -m7_sin91[360 - d];
}
static int32_t m7_cos_q12(int16_t deg) { return m7_sin_q12((int16_t)(deg + 90)); }

/* Precomputed round((2100 * 65536) / ((y + 4) * 160)) -> 0 divisions per frame! */
static const uint16_t m7_inv_dy_q12[M7_GROUND_H] = {
    13440, 10752,  8960,  7680,  6720,  5973,  5376,  4887,  4480,  4135,
     3840,  3584,  3360,  3162,  2987,  2829,  2688,  2560,  2444,  2337,
     2240,  2150,  2068,  1991,  1920,  1854,  1792,  1734,  1680,  1629,
     1581,  1536,  1493,  1453,  1415,  1378,  1344,  1311,  1280,  1250,
     1222,  1195,  1169,  1144,  1120,  1097,  1075,  1054,  1034,  1014,
      996,   977,   960,   943,   927,   911,   896,   881,   867,   853,
      840,   827,   815,   802,   791,   779,   768,   757,   747,   736,
      726,   717,   707,   698,   689,   681,   672,   664,   656,   648,
      640,   632,   625,   618,   611,   604,   597,   591,   584,   578,
      572,   566,   560,   554,   549,   543,   538,   532,   527,   522,
      517,   512,   507,   502,   498,   493,   489,   484,   480,   476,
      472,   467,   463,   459,   456,   452,   448,   444,   441,   437,
      434,   430,   427,   423,   420,   417,   414,   410,   407,   404,
      401,   398,   395,   392,   390,   387
};

/* Render a range of Mode 7 scanlines [y0, y1) directly into the 8bpp MARS framebuffer.
 * Uses 32-bit aligned burst writes (4 pixels per write) for peak SH-2 DRAM bandwidth! */
static void mars_render_m7_slice(volatile uint8_t *fb_base, const MarsM7Job *j, int y0, int y1) {
    const uint8_t *floor = mars_floor_sdram;
    int32_t cx_q16 = j->cx_q16;
    int32_t cy_q16 = j->cy_q16;
    int32_t fx_q12 = j->fx_q12;
    int32_t fy_q12 = j->fy_q12;
    int32_t rx_q12 = j->rx_q12;
    int32_t ry_q12 = j->ry_q12;
    int32_t inv_zoom_q8 = j->proj;

    for (int y = y0; y < y1; y++) {
        uint32_t dist_q10 = ((uint32_t)m7_inv_dy_q12[y] * (uint32_t)inv_zoom_q8) >> 10;
        int32_t fx_step = (fx_q12 * (int32_t)dist_q10) >> 6;
        int32_t fy_step = (fy_q12 * (int32_t)dist_q10) >> 6;
        int32_t dux = (rx_q12 * (int32_t)dist_q10) >> 6;
        int32_t dvx = (ry_q12 * (int32_t)dist_q10) >> 6;
        int32_t u = cx_q16 + ((fx_step - dux) * 160);
        int32_t v = cy_q16 + ((fy_step - dvx) * 160);
        volatile uint32_t *dst32 = (volatile uint32_t *)(fb_base + (uint32_t)(M7_HORIZON_Y + y) * M7_W);
        mars_m7_row_asm(dst32, floor, u, v, dux << 1, dvx << 1);
    }
}

#define M7_SPLIT_Y 52
/* Slave SH-2 entry: waits for Master boot sync, then renders Mode 7 rows 48..135 in parallel! */
void mars_slave_main(void) {
    while (MARS_COMM4 != 0x534Cu) {}
    for (;;) {
        while (MARS_COMM2 != 1u) {}
        MarsM7Job local;
        local.cx_q16  = M7_JOB_UC->cx_q16;
        local.cy_q16  = M7_JOB_UC->cy_q16;
        local.fx_q12  = M7_JOB_UC->fx_q12;
        local.fy_q12  = M7_JOB_UC->fy_q12;
        local.rx_q12  = M7_JOB_UC->rx_q12;
        local.ry_q12  = M7_JOB_UC->ry_q12;
        local.proj    = M7_JOB_UC->proj;
        local.fb_base = M7_JOB_UC->fb_base;
        mars_render_m7_slice(local.fb_base, &local, M7_SPLIT_Y, M7_GROUND_H);
        MARS_COMM2 = 0u;
    }
}

/* ---- Macondo Runtime State ---- */
static uint16_t keys, prev_keys, pressed;
static uint8_t mars_blend_mode, mars_blend_alpha = 255;
static int16_t mars_win_x1, mars_win_y1, mars_win_x2, mars_win_y2;
static uint8_t mars_hdma_type;
static int16_t mars_hdma_p1, mars_hdma_p2;
static int16_t m7_mode = 7;
static int16_t m7_sky_sx = 0, m7_sky_sy = 84;
static int16_t m7_cam_x = 128, m7_cam_y = 128, m7_cam_a = 0, m7_zoom = 100;
static uint8_t m7_frame = 0;

typedef struct {
    int16_t id, x, y, sx, sy;
    uint8_t flip, alpha;
} MarsSpr;
#define SPR_CAP 80
static MarsSpr spr_q[SPR_CAP];
static uint8_t spr_n;

typedef struct {
    char s[40];
    int16_t x, y;
} MarsTxt;
#define TXT_CAP 16
static MarsTxt txt_q[TXT_CAP];
static uint8_t txt_n;

static uint16_t fb_shown = 0;

static void init_line_table(void) {
    for (int y = 0; y < M7_H; y++) {
        MARS_FB_WORDS[y] = (uint16_t)(0x0100u + (uint16_t)y * 160u);
    }
}

static void mars_hw_init(void) {
    MARS_VDP_MODE = 0x0001u; /* 8bpp packed pixel mode, 256 colors */
    MARS_VDP_SHIFT = 0u;
    /* Init line tables on BOTH double buffers. */
    MARS_VDP_FBCTL = 0u;
    init_line_table();
    MARS_VDP_FBCTL = 1u;
    while ((MARS_VDP_FBCTL & 1u) != 1u) {}
    init_line_table();
    MARS_VDP_FBCTL = 0u;
    while ((MARS_VDP_FBCTL & 1u) != 0u) {}
    fb_shown = 0;
    /* Copy floor (64 KiB) and sky (28 KiB) from ROM into fast 32X SDRAM (byte-safe). */
    memcpy(mars_floor_sdram, mars_m7_floor, sizeof(mars_floor_sdram));
    memcpy(mars_sky_sdram, mars_sky, sizeof(mars_sky_sdram));
    /* Detect flat sky/mountain split and bottom ocean horizon strip once at boot. */
    mars_sky_cut1 = -1;
    mars_sky_ocean = -1;
    for (int y = 22; y <= 48; y++) {
        const uint8_t *row = mars_sky_sdram + (uint32_t)y * 320u;
        uint8_t ref = row[0], flat = 1;
        for (int x = 1; x < 320; x++) {
            if (row[x] != ref) { flat = 0; break; }
        }
        if (flat) { mars_sky_cut1 = y; break; }
    }
    {
        int best_diff = 0, best_y = -1;
        for (int y = 66; y <= 82; y++) {
            const uint8_t *prev = mars_sky_sdram + (uint32_t)(y - 1) * 320u;
            const uint8_t *curr = mars_sky_sdram + (uint32_t)y * 320u;
            int diff = 0;
            for (int x = 0; x < 320; x += 4) {
                if (curr[x] != prev[x]) diff++;
            }
            if (diff > best_diff) { best_diff = diff; best_y = y; }
        }
        if (best_y > 0 && best_diff > 56) mars_sky_ocean = best_y;
    }
    /* Load 256-color BGR555 CRAM palette. */
    for (int i = 0; i < 256; i++) {
        MARS_CRAM[i] = mars_palette[i];
    }
    /* Init 22.1 kHz dual-channel stereo PWM audio (L->Left, R->Right). */
    MARS_PWM_CTRL = 0x0005u;
    MARS_PWM_CYCLE = 1040u;
    MARS_PWM_LCH = MARS_PWM_MID;
    MARS_PWM_RCH = MARS_PWM_MID;
    /* Clear PSG mailbox & wake Slave SH-2! */
    MARS_COMM_PSG = 0u;
    MARS_COMM2 = 0u;
    MARS_COMM4 = 0x534Cu;
}

static void psg_write(uint8_t b) {
    /* Handshake single PSG byte to 68000 (SN76489 at 0xC00011). */
    while (MARS_COMM_PSG & 0x8000u) {}
    MARS_COMM_PSG = (uint16_t)(0x8000u | b);
}

static int16_t pwm_pan; /* -100 (left) .. 0 (center) .. +100 (right) */
static uint8_t mus_on, mus_pos, mus_left, sfx_on, sfx_pos, sfx_left;
static void pwm_write_stereo(int16_t sample) {
    int32_t l = sample, r = sample;
    if (pwm_pan < 0) {
        int p = -pwm_pan > 100 ? 100 : -pwm_pan;
        r = (sample * (100 - p)) / 100;
    } else if (pwm_pan > 0) {
        int p = pwm_pan > 100 ? 100 : pwm_pan;
        l = (sample * (100 - p)) / 100;
    }
    int32_t dl = (int32_t)MARS_PWM_MID + l;
    int32_t dr = (int32_t)MARS_PWM_MID + r;
    if (dl < 1) dl = 1; else if (dl > 1039) dl = 1039;
    if (dr < 1) dr = 1; else if (dr > 1039) dr = 1039;
    MARS_PWM_LCH = (uint16_t)dl;
    MARS_PWM_RCH = (uint16_t)dr;
}
void maco_32x_set_audio_pan(int16_t handle, int16_t pan) {
    (void)handle;
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    pwm_pan = pan;
}
static void psg_tone(uint8_t ch, uint16_t period) {
    if (!period) {
        psg_write((uint8_t)(0x90u | (ch << 5) | 0x0Fu)); /* silence */
        if (ch == 0) pwm_write_stereo(0);
        return;
    }
    psg_write((uint8_t)(0x80u | (ch << 5) | (period & 0x0Fu)));
    psg_write((uint8_t)((period >> 4) & 0x3Fu));
    psg_write((uint8_t)(0x90u | (ch << 5) | (ch ? 1u : 4u)));
}
static void psg_tick(void) {
    if (mus_on && !--mus_left) {
        if (++mus_pos >= MARS_MUSIC_LEN) mus_pos = 0;
        mus_left = mars_music_frames[mus_pos];
        psg_tone(0, mars_music_period[mus_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos >= MARS_SFX_LEN) { sfx_on = 0; psg_tone(1, 0); }
        else { sfx_left = mars_sfx_frames[sfx_pos]; psg_tone(1, mars_sfx_period[sfx_pos]); }
    }
}
void maco_32x_pwm_sample(int16_t sample) { pwm_write_stereo(sample); }

static void draw_sky(volatile uint8_t *fb) {
    int base_sx = (m7_sky_sx != 0) ? (int)m7_sky_sx : (((int)m7_cam_a * 10) / 7);
    for (int y = 0; y < M7_HORIZON_Y; y++) {
        int band_sx = base_sx;
        if (mars_sky_ocean >= 0 && y >= mars_sky_ocean) {
            band_sx = base_sx;
        } else if (mars_sky_cut1 >= 0) {
            band_sx = (y < mars_sky_cut1) ? (base_sx >> 3) : (base_sx >> 2);
        } else {
            band_sx = base_sx >> 1;
        }
        if (mars_hdma_type == 1) { /* FX_RASTER_WAVE */
            int32_t amp = mars_hdma_p1 ? mars_hdma_p1 : 4;
            int32_t phase = (y * 8 + (int)m7_frame * (mars_hdma_p2 ? mars_hdma_p2 : 4)) % 360;
            band_sx += (int)((m7_sin_q12((int16_t)phase) * amp) >> 12);
        } else if (mars_hdma_type == 4 && y >= mars_hdma_p1) { /* FX_SPLIT_SCROLL */
            band_sx += mars_hdma_p2;
        }
        int row_sx = band_sx % 320;
        if (row_sx < 0) row_sx += 320;
        const uint8_t *src = mars_sky_sdram + (uint32_t)y * 320u;
        volatile uint32_t *dst32 = (volatile uint32_t *)(fb + (uint32_t)y * M7_W);
        int i = 0;
        for (int x = 0; x < 80; x++) {
            int o = row_sx + i;
            uint32_t p0 = src[o >= 320 ? o - 320 : o]; o++;
            uint32_t p1 = src[o >= 320 ? o - 320 : o]; o++;
            uint32_t p2 = src[o >= 320 ? o - 320 : o]; o++;
            uint32_t p3 = src[o >= 320 ? o - 320 : o];
            dst32[x] = (p0 << 24) | (p1 << 16) | (p2 << 8) | p3;
            i += 4;
        }
    }
}

static void draw_sprite_ex(volatile uint8_t *fb, const MarsSpr *sp) {
    if (sp->alpha == 0) return;
    if (sp->id < 0 || sp->id > MARS_SPR_ID_MAX) return;
    uint8_t slot = mars_spr_slot[sp->id];
    if (slot == 255) return;
    uint16_t sw = mars_spr_w[slot];
    uint16_t sh = mars_spr_h[slot];
    const uint8_t *pix = mars_spr_data + mars_spr_off[slot];
    int32_t dw = (sp->sx > 0 && sp->sx != 100) ? ((int32_t)sw * sp->sx) / 100 : sw;
    int32_t dh = (sp->sy > 0 && sp->sy != 100) ? ((int32_t)sh * sp->sy) / 100 : sh;
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;
    if (dw > 320) dw = 320;
    if (dh > 224) dh = 224;
    int x0 = sp->x - (dw >> 1);
    int y0 = sp->y - (dh >> 1);
    int x_start = x0 < 0 ? -x0 : 0;
    int y_start = y0 < 0 ? -y0 : 0;
    int x_end = (x0 + dw > M7_W) ? (M7_W - x0) : dw;
    int y_end = (y0 + dh > M7_H) ? (M7_H - y0) : dh;
    if (x_start >= x_end || y_start >= y_end) return;
    uint32_t u_step = ((uint32_t)sw << 16) / (uint32_t)dw;
    uint32_t v_step = ((uint32_t)sh << 16) / (uint32_t)dh;
    int hflip = sp->flip & 1;
    int vflip = (sp->flip >> 1) & 1;
    int flicker = (sp->alpha < 200);
    for (int dy = y_start; dy < y_end; dy++) {
        if (flicker && ((dy + m7_frame) & 1)) continue;
        uint32_t sy_i = (uint32_t)(((uint32_t)dy * v_step) >> 16);
        if (vflip) sy_i = (uint32_t)(sh - 1 - sy_i);
        const uint8_t *srow = pix + sy_i * sw;
        volatile uint8_t *drow = fb + (uint32_t)(y0 + dy) * M7_W + x0;
        uint32_t u = (uint32_t)x_start * u_step;
        for (int dx = x_start; dx < x_end; dx++) {
            uint32_t sx_i = u >> 16;
            if (hflip) sx_i = (uint32_t)(sw - 1 - sx_i);
            uint8_t c = srow[sx_i];
            if (c) drow[dx] = c;
            u += u_step;
        }
    }
}

static void draw_text(volatile uint8_t *fb, const char *s, int16_t x, int16_t y) {
    if (y < 0 || y + 8 > M7_H) return;
    while (*s && x + 8 <= M7_W) {
        char ch = *s++;
        if (ch >= 'a' && ch <= 'z') ch = (char)(ch - 32);
        if (ch < 32 || ch > 95) ch = '?';
        const uint8_t *glyph = mars_font + (uint32_t)(ch - 32) * 8u;
        for (int r = 0; r < 8; r++) {
            uint8_t bits = glyph[r];
            if (!bits) continue;
            volatile uint8_t *dst = fb + (uint32_t)(y + r) * M7_W + x;
            for (int b = 0; b < 8; b++) {
                if (bits & (0x80u >> b)) dst[b] = 255u;
            }
        }
        x += 8;
    }
}

/* ---- Macondo Platform Hooks ---- */
void plat_init(void) {
    mars_hw_init();
    keys = prev_keys = pressed = 0;
    spr_n = txt_n = 0;
}

void plat_begin_frame(void) {
    /* 68k packs TH=0 bits (0x33 << 8) | TH=1 bits (0x3F), active-high. */
    uint16_t p = MARS_COMM0;
    uint16_t p6 = MARS_COMM8; /* 6-button: bit3=MODE, bit2=X, bit1=Y, bit0=Z */
    prev_keys = keys;
    keys = 0;
    if (p & 0x0004u) keys |= 1u;  /* LEFT  */
    if (p & 0x0008u) keys |= 2u;  /* RIGHT */
    if (p & 0x0001u) keys |= 4u;  /* UP    */
    if (p & 0x0002u) keys |= 8u;  /* DOWN  */
    if (p & 0x1000u) keys |= 16u; /* A     */
    if (p & 0x0030u) keys |= 1u << 5;  /* B/C   */
    if (p & 0x0020u) keys |= 1u << 11; /* C -> R */
    if (p & 0x2000u) keys |= 1u << 6;  /* START */
    if (p6 & 0x0008u) keys |= 1u << 7;  /* MODE -> SELECT */
    if (p6 & 0x0004u) keys |= 1u << 8;  /* X */
    if (p6 & 0x0002u) keys |= 1u << 9;  /* Y */
    if (p6 & 0x0001u) keys |= 1u << 10; /* Z -> L */
    pressed = (uint16_t)(keys & (uint16_t)~prev_keys);
    spr_n = 0;
    txt_n = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (spr_n >= SPR_CAP) return;
    spr_q[spr_n++] = (MarsSpr){ (int16_t)graph, x, y, 100, 100, flip, 255 };
}

void maco_32x_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                             int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    (void)angle;
    if (mars_blend_mode == 1 && mars_blend_alpha < alpha) alpha = mars_blend_alpha;
    else if (mars_blend_mode == 4 && alpha > 128) alpha = 128;
    if (spr_n >= SPR_CAP || alpha == 0) return;
    spr_q[spr_n++] = (MarsSpr){ (int16_t)id, x, y, sx, sy, flip, alpha };
}

void maco_32x_set_video_mode(int16_t mode) { m7_mode = mode; }
void maco_32x_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer == 1) { m7_sky_sx = sx; m7_sky_sy = sy; }
}
void maco_32x_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                               int16_t angle, int16_t px, int16_t py) {
    (void)sy;
    if (layer == 0) {
        m7_zoom = sx ? sx : 100;
        m7_cam_a = angle;
        m7_cam_x = px;
        m7_cam_y = py;
    }
}
void maco_32x_set_blend(uint8_t mode, uint8_t alpha) {
    mars_blend_mode = mode;
    mars_blend_alpha = alpha;
}
void maco_32x_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    mars_win_x1 = x1; mars_win_y1 = y1; mars_win_x2 = x2; mars_win_y2 = y2;
}
void maco_32x_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    mars_hdma_type = type; mars_hdma_p1 = p1; mars_hdma_p2 = p2;
}

void plat_clear_scene(void) {}

void plat_end_frame(uint8_t tiled, int16_t sx) {
    (void)tiled; (void)sx;
    m7_frame++;
    volatile uint8_t *fb = MARS_FB_PIX;

    /* 1. Kick Slave SH-2 on bottom half of Mode 7 floor (rows 68..135) while
     *    Master SH-2 draws sky + top half of Mode 7 floor (rows 0..67)! */
    if (m7_mode == 7) {
        int32_t c12 = m7_cos_q12(m7_cam_a);
        int32_t s12 = m7_sin_q12(m7_cam_a);
        int32_t zoom = m7_zoom > 0 ? m7_zoom : 100;
        if (zoom < 30) zoom = 30;
        if (zoom > 400) zoom = 400;
        int32_t inv_zoom_q8;
        if (MARS_M7_WORLD_SHIFT == 0) inv_zoom_q8 = (25600 * 2) / zoom;
        else inv_zoom_q8 = (25600 / zoom) >> (MARS_M7_WORLD_SHIFT - 1);
        M7_JOB_UC->cx_q16 = ((int32_t)m7_cam_x << 16) >> MARS_M7_WORLD_SHIFT;
        M7_JOB_UC->cy_q16 = ((int32_t)m7_cam_y << 16) >> MARS_M7_WORLD_SHIFT;
        M7_JOB_UC->fx_q12 = c12;
        M7_JOB_UC->fy_q12 = s12;
        M7_JOB_UC->rx_q12 = -s12;
        M7_JOB_UC->ry_q12 = c12;
        M7_JOB_UC->proj   = inv_zoom_q8;
        M7_JOB_UC->fb_base = fb;
        MARS_COMM2 = 1u; /* START SLAVE SH-2! */

        draw_sky(fb);
        MarsM7Job local = {
            M7_JOB_UC->cx_q16, M7_JOB_UC->cy_q16,
            c12, s12, -s12, c12, inv_zoom_q8, fb
        };
        mars_render_m7_slice(fb, &local, 0, M7_SPLIT_Y);
        while (MARS_COMM2 != 0u) {} /* Sync with Slave SH-2 */
    } else {
        draw_sky(fb);
    }

    /* 2. Draw sprites back-to-front (with scaling + alpha-flicker shadows). */
    for (uint8_t i = 0; i < spr_n; i++) draw_sprite_ex(fb, &spr_q[i]);

    /* 3. Draw HUD text. */
    for (uint8_t i = 0; i < txt_n; i++) draw_text(fb, txt_q[i].s, txt_q[i].x, txt_q[i].y);

    /* 3b. Apply hardware-capability window clip mask on 320x224 8bpp MARS FB. */
    if (mars_win_x2 > mars_win_x1 && mars_win_y2 > mars_win_y1) {
        int x1 = mars_win_x1 < 0 ? 0 : mars_win_x1;
        int y1 = mars_win_y1 < 0 ? 0 : mars_win_y1;
        int x2 = mars_win_x2 > 320 ? 320 : mars_win_x2;
        int y2 = mars_win_y2 > 224 ? 224 : mars_win_y2;
        for (int y = 0; y < 224; y++) {
            volatile uint8_t *row = fb + (uint32_t)y * 320u;
            if (y < y1 || y >= y2) {
                for (int x = 0; x < 320; x++) row[x] = 0;
            } else {
                for (int x = 0; x < x1; x++) row[x] = 0;
                for (int x = x2; x < 320; x++) row[x] = 0;
            }
        }
    }

    /* 4. Tick SN76489 PSG audio + hardware double-buffer flip (waits for VBlank). */
    psg_tick();
    fb_shown ^= 1u;
    MARS_VDP_FBCTL = fb_shown;
    while ((MARS_VDP_FBCTL & 1u) != fb_shown) {}
    MARS_COMM6 = (uint16_t)m7_frame;
}

uint8_t maco_key_down(uint8_t k)    { return k < 12 && (keys & (1u << k)) != 0; }
uint8_t maco_key_pressed(uint8_t k) { return k < 12 && (pressed & (1u << k)) != 0; }
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (txt_n >= TXT_CAP || !text) return;
    uint8_t i = 0;
    while (*text && i < 39) txt_q[txt_n].s[i++] = *text++;
    txt_q[txt_n].s[i] = 0;
    txt_q[txt_n].x = x;
    txt_q[txt_n].y = y;
    txt_n++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    char buf[8]; uint8_t n = 7; uint16_t mag;
    buf[n] = 0;
    mag = value < 0 ? (uint16_t)(-(int32_t)value) : (uint16_t)value;
    do { buf[--n] = (char)('0' + (mag % 10u)); mag /= 10u; } while (mag);
    if (value < 0) buf[--n] = '-';
    maco_draw_text(buf + n, x, y);
}
void maco_play_music(uint8_t id) {
    if (!id || id != MARS_MUSIC_ID || mus_on) return;
    mus_on = 1; mus_pos = 0; mus_left = mars_music_frames[0];
    psg_tone(0, mars_music_period[0]);
}
void maco_stop_music(void) { mus_on = 0; psg_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; psg_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MARS_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (!id || id != MARS_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = mars_sfx_frames[0];
    psg_tone(1, mars_sfx_period[0]);
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t w, int16_t h) { (void)w; (void)h; }
void maco_fade(uint8_t in, uint16_t frames) { (void)in; (void)frames; }
void maco_save_var(uint8_t id, int16_t *v) { (void)id; (void)v; }
void maco_restore_var(uint8_t id, int16_t *v) { (void)id; (void)v; }
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) { (void)level; (void)x; (void)y; return 0; }

void mars_master_main(void) {
    maco_run();
}
