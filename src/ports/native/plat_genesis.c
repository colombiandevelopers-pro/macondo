/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SGDK native event backend: selected Maco game, not the fixed platform demo.
 * GPL-2.0. Assets are preconverted; no P-code/VM is linked. */
#include <genesis.h>
#include "maco_rt.h"
#include "maco_assets.h"
#define TILE_BASE 16
#ifdef MACO_GEN_MODE7
#define M7_TILES_W 40
#define M7_HORIZON_Y 88
#define M7_FLOOR_H (224 - M7_HORIZON_Y)
#ifndef MACO_GEN_SKY_TILE_W
#define MACO_GEN_SKY_TILE_W 40
#endif
#ifdef MACO_SCD_ASIC
#define M7_TILES_H 17
#define M7_LINES (M7_TILES_H * 4)
#define M7_TILE_COUNT (M7_TILES_W * M7_TILES_H)
/* Leave 1 dummy guard tile before M7_TILE_BASE for Sega CD Word RAM DMA's 1-word pipeline lag. */
#define M7_TILE_BASE (TILE_BASE + 65)
#define SKY_TILE_BASE (M7_TILE_BASE + M7_TILE_COUNT)
#else
/* Stock Mega Drive fast Mode 7: 32 unique lines (160x32 = 160 tiles = 5120 B!),
 * fits inside ONE NTSC VBlank DMA with >10 scanlines to spare (zero HUD/VBlank
 * tearing), stretched across scanlines 88..223 (24x4px + 8x5px) via raw 68k asm
 * H-Int VSRAM with double-buffered VRAM. */
#define M7_TILES_H 4
#define M7_LINES (M7_TILES_H * 8)
#define M7_TILE_COUNT (M7_TILES_W * M7_TILES_H)
#define M7_BUF0_BASE (TILE_BASE + 64)
#define M7_BUF1_BASE (M7_BUF0_BASE + M7_TILE_COUNT)
#define M7_TILE_BASE M7_BUF0_BASE
#define SKY_TILE_BASE (M7_BUF1_BASE + M7_TILE_COUNT)
#endif
#define SPR_BASE (SKY_TILE_BASE + MACO_GEN_SKY_TILE_COUNT)
#ifdef MACO_SCD_ASIC
/* Mega-CD ASIC Word RAM buffers (must match payload_asic.ld & sp_loader_asic.asm). */
#define SCD_ASIC_IMG_BASE   ((const u32 *)0x208400u)
#define SCD_ASIC_TRACE_BASE ((int16_t *)0x20DA00u)
/* Precomputed round(2100 * 4096 / ((y + 4) * 160)) = round(53760 / (y + 4)). */
static const uint16_t scd_m7_inv_dy[136] = {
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
/* Tiny trampoline copied to Mega Drive Work RAM (0xFF2000) so Main-CPU can hand
 * Word RAM to Sub-CPU (DMNA=1), wait until Sub-CPU finishes ASIC rendering
 * (COMM_SUB_FLAG=='D' && RET==1), clear COMM_MAIN_FLAG, and return to 0x20E000. */
static const uint16_t scd_asic_stub_code[] = {
    /* 0: */ 0x13FC, 0x0037, 0x00A1, 0x200E, /* move.b #0x37, 0xA1200E (main='7') */
    /* 8: */ 0x0039, 0x0002, 0x00A1, 0x2003, /* ori.b  #0x02, 0xA12003 (DMNA=1)   */
    /* 16: */ 0x0C39, 0x0044, 0x00A1, 0x200F,/* .wait: cmpi.b #'D', 0xA1200F      */
    /* 24: */ 0x66F6,                        /* bne.s  .wait (-10)                */
    /* 26: */ 0x0839, 0x0000, 0x00A1, 0x2003,/* .ret:  btst   #0, 0xA12003 (RET)  */
    /* 34: */ 0x67F6,                        /* beq.s  .ret (-10)                 */
    /* 36: */ 0x4239, 0x00A1, 0x200E,        /* clr.b  0xA1200E (main=0)          */
    /* 42: */ 0x4E75                         /* rts                               */
};
static void scd_asic_kick_and_wait(void) {
    /* Wait for Sub-CPU ready (flag == 0). */
    while (*(volatile uint8_t *)0xA1200Fu != 0) {}
    void (*stub)(void) = (void (*)(void))0xFF2000u;
    stub();
}
#else
static uint32_t gen_m7_tiles[M7_TILE_COUNT * 8];
__attribute__((used)) static volatile int16_t gen_m7_vs_cur;
__attribute__((used)) static volatile uint8_t gen_m7_hint_armed;
__attribute__((used)) static volatile uint8_t gen_m7_sub;
__attribute__((used)) static volatile uint8_t gen_m7_shown_buf;
static uint8_t gen_m7_back_buf = 1;
#endif
static uint8_t gen_m7_wt[80], gen_m7_ht[80];
static int16_t gen_m7_mode = 7;
static int16_t gen_m7_sky_sx, gen_m7_sky_sy = 84;
static int16_t gen_m7_cam_x = 128, gen_m7_cam_y = 128, gen_m7_cam_a = 0, gen_m7_zoom = 100;
static uint8_t gen_m7_frame;
static const int16_t gen_sin91[91] = {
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
static int16_t gen_sin_q8(int16_t deg) {
    int d = deg % 360;
    if (d < 0) d += 360;
    if (d <= 90) return (int16_t)(gen_sin91[d] >> 4);
    if (d <= 180) return (int16_t)(gen_sin91[180 - d] >> 4);
    if (d <= 270) return (int16_t)(-(gen_sin91[d - 180] >> 4));
    return (int16_t)(-(gen_sin91[360 - d] >> 4));
}
static int16_t gen_cos_q8(int16_t deg) { return gen_sin_q8((int16_t)(deg + 90)); }
#ifndef MACO_SCD_ASIC
/* Precomputed round(2100 * 4096 / (dy * 80)) = round(107520 / dy) for 32 lines
 * spanning y=88..223 (24x4px at y=88..183, 8x5px at y=184..223; HORIZON_Y=84). */
static const uint16_t gen_m7_inv_dy[M7_LINES] = {
    17920, 10752,  7680,  5973,  4887,  4135,  3584,  3162,
     2829,  2560,  2337,  2150,  1991,  1854,  1734,  1629,
     1536,  1453,  1378,  1311,  1250,  1195,  1144,  1097,
     1054,  1005,   960,   919,   881,   847,   815,   785
};

/* Minimal raw 68000 H-Int: uses the hardware V-counter (0xC00008) so line
 * alignment is 100% immune to VBlank H-Int firing differences across emulators
 * and real hardware. Saves only d0 (no moveml). During y=0..86 reg10=42 skips
 * almost all sky scanlines (only 2 H-Ints instead of 87), switching to reg10=0
 * before the horizon; lines 88..183 repeat 4x (24 lines) and 184..223 repeat
 * 5x (8 lines) for exact 32-line coverage across all 136 floor scanlines. */
void gen_m7_hint(void);
__asm__(
    ".text\n\t"
    ".align 2\n\t"
    ".globl gen_m7_hint\n\t"
    "gen_m7_hint:\n\t"
    "move.l %d0, -(%sp)\n\t"
    "move.b 0xC00008, %d0\n\t"   /* hardware V-counter (0..223 active, 224+ vblank) */
    "cmpi.b #87, %d0\n\t"
    "bcc.s  .gh_floor\n\t"
    "cmpi.b #35, %d0\n\t"
    "bcs    .gh_done\n\t"
    "move.w #0x8A00, 0xC00004\n\t" /* arm reg10=0 so reload near y=85 hits every line */
    "move.l (%sp)+, %d0\n\t"
    "rte\n\t"
    ".gh_floor:\n\t"
    "cmpi.b #223, %d0\n\t"
    "bcc    .gh_done\n\t"
    "cmpi.b #222, %d0\n\t"
    "bne.s  .gh_no_dis\n\t"
    "move.w #0x8A2A, 0xC00004\n\t" /* restore reg10=42 for next frame's sky */
    ".gh_no_dis:\n\t"
    "tst.b  gen_m7_hint_armed\n\t"
    "bne.s  .gh_run\n\t"
    "move.b #1, gen_m7_hint_armed\n\t"
    "move.l #0x40000010, 0xC00004\n\t"
    "move.w gen_m7_vs_cur, 0xC00000\n\t"
    "move.l (%sp)+, %d0\n\t"
    "rte\n\t"
    ".gh_run:\n\t"
    "cmpi.b #184, %d0\n\t"
    "bcc.s  .gh_5x\n\t"
    "subi.b #88, %d0\n\t"        /* 0..95: 4x bands */
    "andi.b #3, %d0\n\t"
    "cmpi.b #3, %d0\n\t"
    "beq.s  .gh_done\n\t"
    "subq.w #1, gen_m7_vs_cur\n\t"
    "move.l #0x40000010, 0xC00004\n\t"
    "move.w gen_m7_vs_cur, 0xC00000\n\t"
    "move.l (%sp)+, %d0\n\t"
    "rte\n\t"
    ".gh_5x:\n\t"
    "move.b gen_m7_sub, %d0\n\t" /* 0..4 counter for bottom 5x bands */
    "addq.b #1, %d0\n\t"
    "cmpi.b #5, %d0\n\t"
    "bcs.s  .gh_5x_rep\n\t"
    "clr.b  gen_m7_sub\n\t"
    "move.l (%sp)+, %d0\n\t"
    "rte\n\t"
    ".gh_5x_rep:\n\t"
    "move.b %d0, gen_m7_sub\n\t"
    "subq.w #1, gen_m7_vs_cur\n\t"
    "move.l #0x40000010, 0xC00004\n\t"
    "move.w gen_m7_vs_cur, 0xC00000\n\t"
    ".gh_done:\n\t"
    "move.l (%sp)+, %d0\n\t"
    "rte\n\t"
);

static void gen_m7_vint(void) {
    if (gen_m7_mode == 7) {
        gen_m7_hint_armed = 0;
        gen_m7_sub = 0;
        gen_m7_vs_cur = gen_m7_shown_buf ? 32 : 0;
        *(volatile u32 *)0xC00004 = 0x40000010u; /* reset BG_A VSRAM = 0 for HUD/sky */
        *(volatile u16 *)0xC00000 = 0;
        *(volatile u16 *)0xC00004 = 0x8A2A; /* reg 10 = 42 (skip sky H-Ints) */
    } else {
        *(volatile u16 *)0xC00004 = 0x8AFF;
    }
}
#endif
#else
#define SPR_BASE (TILE_BASE + MACO_BG_TILE_COUNT)
#endif
#define GENESIS_SPRITE_CAP 80
static uint16_t keys, previous, pressed;
static uint8_t sprite_count, shown_sprites;
#ifndef MACO_PICO
static uint16_t keys_p2, previous_p2, pressed_p2;
#endif
static uint16_t gen_tile[GENESIS_SPRITE_CAP];
static int16_t gen_sx[GENESIS_SPRITE_CAP], gen_sy[GENESIS_SPRITE_CAP];
static uint8_t gen_flip[GENESIS_SPRITE_CAP];
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t loaded_level = 255;
#ifndef MACO_GEN_MODE7
static uint8_t loaded_tiled;
static int16_t loaded_col = -999;
#endif
#if MACO_SCRIPT_MAP
static uint8_t script_drawn;
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    if (!maco_script_map_active || tx >= maco_script_map_w || ty >= maco_script_map_h) return;
    if (loaded_col < -900) return;
    /* Only repaint cells inside the streamed plane window. */
    if (tx * 2 < loaded_col || tx * 2 >= loaded_col + 44) return;
    meta = maco_script_map_cells[ty * maco_script_map_w + tx];
    for (r = 0; r < 2; r++) for (c = 0; c < 2; c++) {
        uint8_t q = (uint8_t)(meta * 4 + r * 2 + c);
        uint16_t pc = (uint16_t)(tx * 2 + c) & 127;
        VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_BASE + maco_meta_tile[q]),
                         pc, ty * 2 + r);
    }
}
void plat_map_dirty_all(void) { script_drawn = 0; loaded_level = 255; loaded_col = -999; }
#endif
static uint16_t texts[28][40], shown[28][40];
static uint8_t fade_level = 8, fade_target = 8, fade_delay, fade_left, pal_dirty = 1;
#ifndef MACO_PICO
/* Real YM2612 FM lead voice on channel 0 (paired with SN76489 PSG). */
static uint8_t gen_fm_lr = 0xC0; /* YM2612 reg 0xB4: bit7=L, bit6=R */
static void gen_fm_init(void) {
    YM2612_reset();
    YM2612_writeReg(0, 0x22, 0x00); /* LFO off */
    YM2612_writeReg(0, 0x27, 0x00); /* Normal ch3 mode */
    YM2612_writeReg(0, 0xB0, 0x04); /* FB=0, ALG=4 (2-carrier FM) */
    YM2612_writeReg(0, 0xB4, gen_fm_lr); /* L/R stereo output */
    /* Operator 1 (modulator) + 2 (modulator) + 3/4 (carriers) */
    YM2612_writeReg(0, 0x30, 0x01); YM2612_writeReg(0, 0x38, 0x01);
    YM2612_writeReg(0, 0x34, 0x02); YM2612_writeReg(0, 0x3C, 0x01);
    YM2612_writeReg(0, 0x40, 0x28); YM2612_writeReg(0, 0x48, 0x1A);
    YM2612_writeReg(0, 0x44, 0x24); YM2612_writeReg(0, 0x4C, 0x16);
    YM2612_writeReg(0, 0x50, 0x1F); YM2612_writeReg(0, 0x58, 0x1F);
    YM2612_writeReg(0, 0x54, 0x1F); YM2612_writeReg(0, 0x5C, 0x1F);
    YM2612_writeReg(0, 0x60, 0x08); YM2612_writeReg(0, 0x68, 0x05);
    YM2612_writeReg(0, 0x64, 0x08); YM2612_writeReg(0, 0x6C, 0x06);
    YM2612_writeReg(0, 0x70, 0x00); YM2612_writeReg(0, 0x78, 0x00);
    YM2612_writeReg(0, 0x74, 0x00); YM2612_writeReg(0, 0x7C, 0x00);
    YM2612_writeReg(0, 0x80, 0x2F); YM2612_writeReg(0, 0x88, 0x28);
    YM2612_writeReg(0, 0x84, 0x2F); YM2612_writeReg(0, 0x8C, 0x28);
}
static void gen_fm_note(uint16_t psg_period) {
    if (!psg_period) {
        YM2612_writeReg(0, 0x28, 0x00); /* Key off ch0 */
        return;
    }
    uint32_t hz = 111861u / psg_period;
    uint8_t block = 4u;
    uint32_t fnum = (hz * 123u) / 100u;
    while (fnum < 512u && block > 0u) { fnum <<= 1; block--; }
    while (fnum > 1023u && block < 7u) { fnum >>= 1; block++; }
    if (fnum > 2047u) fnum = 2047u;
    YM2612_writeReg(0, 0x28, 0x00);
    YM2612_writeReg(0, 0xA4, (uint8_t)((block << 3) | ((fnum >> 8) & 0x07u)));
    YM2612_writeReg(0, 0xA0, (uint8_t)(fnum & 0xFFu));
    YM2612_writeReg(0, 0x28, 0xF0); /* Key on ch0 all operators */
}
void maco_genesis_set_audio_pan(int16_t handle, int16_t pan) {
    (void)handle;
    if (pan < -33) gen_fm_lr = 0x80;      /* Left only  */
    else if (pan > 33) gen_fm_lr = 0x40;  /* Right only */
    else gen_fm_lr = 0xC0;                /* Center L+R */
    YM2612_writeReg(0, 0xB4, gen_fm_lr);
}
#endif
static void tone(uint8_t ch, uint16_t period) {
    PSG_setEnvelope(ch, period ? (ch ? 0 : 3) : 15);
    if (period) PSG_setTone(ch, period);
#ifndef MACO_PICO
    if (ch == 0) gen_fm_note(period);
#endif
}
void maco_play_music(uint8_t id) { if (!id || id != MACO_MUSIC_ID || music_on) return; music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; tone(0, maco_music_period[0]); }
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) { if (!id || id != MACO_SFX_ID) return; sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]); }
static void audio_tick(void) {
    if (music_on && !--music_left) { if (++music_pos >= MACO_MUSIC_LEN) music_pos = 0; music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]); }
    if (sfx_on && !--sfx_left) { if (++sfx_pos >= MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); } else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); } }
}
static uint16_t gen_pack_buttons(uint16_t b) {
    uint16_t out = 0;
    if (b & BUTTON_LEFT)  out |= 1u << 0;
    if (b & BUTTON_RIGHT) out |= 1u << 1;
    if (b & BUTTON_UP)    out |= 1u << 2;
    if (b & BUTTON_DOWN)  out |= 1u << 3;
    if (b & BUTTON_A)     out |= 1u << 4;
    if (b & (BUTTON_B | BUTTON_C)) out |= 1u << 5;
    if (b & BUTTON_START) out |= 1u << 6;
    if (b & BUTTON_MODE)  out |= 1u << 7;
    if (b & BUTTON_X)     out |= 1u << 8;
    if (b & BUTTON_Y)     out |= 1u << 9;
    if (b & BUTTON_Z)     out |= 1u << 10;
    if (b & BUTTON_C)     out |= 1u << 11;
    return out;
}
uint8_t maco_key_down(uint8_t k) {
    if (k < 12) return (keys & (1u << k)) != 0;
#ifndef MACO_PICO
    if (k < 24) return (keys_p2 & (1u << (k - 12))) != 0;
#endif
    return 0;
}
uint8_t maco_key_pressed(uint8_t k) {
    if (k < 12) return (pressed & (1u << k)) != 0;
#ifndef MACO_PICO
    if (k < 24) return (pressed_p2 & (1u << (k - 12))) != 0;
#endif
    return 0;
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    uint8_t col, row; char ch;
    if (x < 0 || y < 0 || x >= 320 || y >= 240) return;
    col = (uint8_t)(x >> 3); row = (uint8_t)(y >> 3);
    if (row >= 28) row = 27; /* clamp 224..239 script Y to the last row */
    while (*text && col < 40) {
        ch = *text++; if (ch >= 'a' && ch <= 'z') ch -= 32; if (ch < 32 || ch > 95) ch = '?';
#ifdef MACO_GEN_MODE7
        texts[row][col++] = TILE_ATTR_FULL(PAL3, 1, 0, 0, TILE_BASE + MACO_FONT_BASE + ch - 32);
#else
        texts[row][col++] = TILE_ATTR_FULL(PAL0, 1, 0, 0, TILE_BASE + MACO_FONT_BASE + ch - 32);
#endif
    }
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    char buffer[7]; uint8_t n = 6; uint16_t magnitude;
    buffer[n] = 0; magnitude = value < 0 ? (uint16_t)(-(int32_t)value) : (uint16_t)value;
    do { buffer[--n] = '0' + magnitude % 10; magnitude /= 10; } while (magnitude);
    if (value < 0) buffer[--n] = '-';
    maco_draw_text(buffer + n, x, y);
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
void maco_fade(uint8_t in, uint16_t frames) { fade_target = in ? 8 : 0; if (in) fade_level = 0; fade_delay = frames > 2040 ? 255 : (frames + 7) / 8; fade_left = 1; if (!frames) fade_level = fade_target; pal_dirty = 1; }
/* Standard Mega Drive odd-byte battery SRAM at $200001 (readback-safe). */
#define GEN_SRAM_ENABLE  (*(volatile uint8_t *)0xA130F1u)
#define GEN_SRAM_BYTE(i) (*(volatile uint8_t *)(0x200001u + ((uint32_t)(i) << 1)))
void maco_save_var(uint8_t id, int16_t *value) {
    uint16_t off;
    if (!value || id >= 32u) return;
    GEN_SRAM_ENABLE = 1;
    if (GEN_SRAM_BYTE(0) != 'M' || GEN_SRAM_BYTE(1) != 'C' ||
        GEN_SRAM_BYTE(2) != 0x68u || GEN_SRAM_BYTE(3) != 0xA5u) {
        uint8_t i;
        GEN_SRAM_BYTE(0) = 'M'; GEN_SRAM_BYTE(1) = 'C';
        GEN_SRAM_BYTE(2) = 0x68u; GEN_SRAM_BYTE(3) = 0xA5u;
        if (GEN_SRAM_BYTE(0) != 'M' || GEN_SRAM_BYTE(3) != 0xA5u) { GEN_SRAM_ENABLE = 0; return; }
        for (i = 0; i < 32u; i++) GEN_SRAM_BYTE(4u + (uint16_t)i * 3u + 2u) = 0;
    }
    off = 4u + (uint16_t)id * 3u;
    GEN_SRAM_BYTE(off) = (uint8_t)((uint16_t)*value & 0xFFu);
    GEN_SRAM_BYTE(off + 1u) = (uint8_t)((uint16_t)*value >> 8);
    GEN_SRAM_BYTE(off + 2u) = 0xA5u;
    GEN_SRAM_ENABLE = 0;
}
void maco_restore_var(uint8_t id, int16_t *value) {
    uint16_t off;
    if (!value || id >= 32u) return;
    GEN_SRAM_ENABLE = 1;
    if (GEN_SRAM_BYTE(0) == 'M' && GEN_SRAM_BYTE(1) == 'C' &&
        GEN_SRAM_BYTE(2) == 0x68u && GEN_SRAM_BYTE(3) == 0xA5u) {
        off = 4u + (uint16_t)id * 3u;
        if (GEN_SRAM_BYTE(off + 2u) == 0xA5u)
            *value = (int16_t)((uint16_t)GEN_SRAM_BYTE(off) | ((uint16_t)GEN_SRAM_BYTE(off + 1u) << 8));
    }
    GEN_SRAM_ENABLE = 0;
}
static inline uint16_t gen_map_w(uint8_t level) {
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) return maco_script_map_w;
#endif
#ifdef MACO_WIDE_MAPS
    return maco_map_widths[level < MACO_MAP_COUNT ? level : 0];
#else
    (void)level;
    return 40;
#endif
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    const uint8_t *cells;
    uint16_t w;
    if (level >= MACO_MAP_COUNT) level = 0;
    cells = maco_maps[level];
    w = gen_map_w(level);
    if (x < 0 || x >= (int16_t)(w << 4) || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        int cell = ((uint16_t)y >> 4) * (int)maco_script_map_w + ((uint16_t)x >> 4);
        if (maco_script_map_solid[cell] != 0xFF) return maco_script_map_solid[cell];
        return maco_meta_solid[maco_script_map_cells[cell]];
    }
#endif
    return maco_meta_solid[cells[((uint16_t)y >> 4) * w + ((uint16_t)x >> 4)]];
}
void plat_init(void) {
#if MACO_SCRIPT_MAP
    script_drawn = 0;
#endif
#ifdef MACO_GEN_MODE7
    VDP_setScreenWidth320();
    VDP_setPlaneSize(64, 32, TRUE);
    VDP_clearPlane(BG_A, TRUE);
    VDP_clearPlane(BG_B, TRUE);
    VDP_loadTileData((const u32 *)maco_bg_tiles, TILE_BASE, MACO_BG_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_gen_sky_tiles, SKY_TILE_BASE, MACO_GEN_SKY_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_sprite_tiles, SPR_BASE, MACO_SPRITE_TILE_COUNT, CPU);
    PAL_setColors(0, maco_gen_m7_pal, 16, CPU);
    PAL_setColors(16, maco_spr_palette, 16, CPU);
    PAL_setColors(32, maco_gen_sky_pal, 16, CPU);
    PAL_setColors(48, maco_gen_text_pal, 16, CPU);
    /* Paint wrapping sky across all 64 columns of BG_B (rows 0..10) and Mode 7 grid on BG_A. */
    for (uint16_t ty = 0; ty < 11; ty++) {
        for (uint16_t tx = 0; tx < 64; tx++) {
            uint16_t sx = (uint16_t)(tx % MACO_GEN_SKY_TILE_W);
            uint16_t tile = (uint16_t)(SKY_TILE_BASE + maco_gen_sky_map[ty * MACO_GEN_SKY_TILE_W + sx]);
            VDP_setTileMapXY(BG_B, TILE_ATTR_FULL(PAL2, 0, 0, 0, tile), tx, ty);
        }
    }
#ifdef MACO_SCD_ASIC
    for (uint16_t ty = 0; ty < M7_TILES_H; ty++) {
        for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
            /* Mega-CD ASIC image buffer stores tiles in column-major order. */
            uint16_t tile = (uint16_t)(M7_TILE_BASE + tx * M7_TILES_H + ty);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, tile), tx, (uint16_t)(ty + 11));
        }
    }
    {
        uint16_t *dst = (uint16_t *)0xFF2000u;
        for (uint16_t i = 0; i < (uint16_t)(sizeof(scd_asic_stub_code) / 2u); i++)
            dst[i] = scd_asic_stub_code[i];
        *(volatile uint8_t *)0xA1200Eu = 0; /* acknowledge boot 'M' so Sub-CPU clears flag */
    }
#else
    /* Double-buffered Mode 7 strips: buf 0 on BG_A rows 11..14 (plane y=88..119),
     * buf 1 on BG_A rows 15..18 (plane y=120..151). H-Int VSRAM selects the active
     * buffer and stretches 32 unique lines (24x4px + 8x5px) across y=88..223. */
    for (uint16_t ty = 0; ty < M7_TILES_H; ty++) {
        for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
            uint16_t off = (uint16_t)(ty * M7_TILES_W + tx);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, M7_BUF0_BASE + off), tx, (uint16_t)(ty + 11));
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, M7_BUF1_BASE + off), tx, (uint16_t)(ty + 15));
        }
    }
    memset(gen_m7_tiles, 0, sizeof(gen_m7_tiles));
    VDP_loadTileData(gen_m7_tiles, M7_BUF0_BASE, M7_TILE_COUNT, CPU);
    VDP_loadTileData(gen_m7_tiles, M7_BUF1_BASE, M7_TILE_COUNT, CPU);
    gen_m7_shown_buf = 0;
    gen_m7_back_buf = 1;
    gen_m7_hint_armed = 0;
    gen_m7_sub = 0;
    gen_m7_vs_cur = 0;
    SYS_setVIntCallback(gen_m7_vint);
    SYS_setHIntCallback(gen_m7_hint);
    VDP_setHIntCounter(42);
    VDP_setHInterrupt(TRUE);
#endif
    memset(shown, 0, sizeof(shown));
    keys = previous = pressed = sprite_count = shown_sprites = 0;
    music_on = sfx_on = 0; PSG_reset(); JOY_init();
#ifndef MACO_PICO
    gen_fm_init();
#endif
#else
    VDP_setScreenWidth320(); VDP_setPlaneSize(128, 32, TRUE);
    VDP_clearPlane(BG_A, TRUE); VDP_clearPlane(BG_B, TRUE);
    VDP_loadTileData((const u32 *)maco_bg_tiles, TILE_BASE, MACO_BG_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_sprite_tiles, SPR_BASE, MACO_SPRITE_TILE_COUNT, CPU);
    PAL_setColors(0, maco_bg_palette, 16, CPU); PAL_setColors(16, maco_spr_palette, 16, CPU);
    memset(shown, 0, sizeof(shown)); keys = previous = pressed = sprite_count = shown_sprites = 0;
#ifdef MACO_PICO
    music_on = sfx_on = 0; PSG_reset();
#else
    music_on = sfx_on = 0; PSG_reset(); JOY_init(); gen_fm_init();
#endif
#endif
}
void plat_begin_frame(void) {
#ifdef MACO_PICO
    /* Sega Pico: no MD I/O ports. $800003 holds the pad, active low:
       bit0 up, bit1 down, bit2 left, bit3 right, bit4 red button,
       bit7 pen button. The red button acts as A, the pen as B and Start. */
    uint8_t p = (uint8_t)~*(volatile uint8_t *)0x800003;
    uint16_t b = 0;
    if (p & 0x01) b |= BUTTON_UP;
    if (p & 0x02) b |= BUTTON_DOWN;
    if (p & 0x04) b |= BUTTON_LEFT;
    if (p & 0x08) b |= BUTTON_RIGHT;
    if (p & 0x10) b |= BUTTON_A;
    if (p & 0x80) b |= BUTTON_B | BUTTON_START;
#else
    uint16_t b = JOY_readJoypad(JOY_1);
    uint16_t b2 = JOY_readJoypad(JOY_2);
#endif
    previous = keys; keys = gen_pack_buttons(b);
    pressed = (uint16_t)(keys & (uint16_t)~previous);
#ifndef MACO_PICO
    previous_p2 = keys_p2; keys_p2 = gen_pack_buttons(b2);
    pressed_p2 = (uint16_t)(keys_p2 & (uint16_t)~previous_p2);
#endif
    sprite_count = 0;
#ifdef MACO_GEN_MODE7
    memset(texts, 0, sizeof(texts[0]) * 11);
#else
    memset(texts, 0, sizeof(texts));
#endif
}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot;
    if (sprite_count >= GENESIS_SPRITE_CAP || graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 255) return;
#ifdef MACO_GEN_MODE7
    uint8_t wt = maco_sprite_wt[slot];
    uint8_t ht = maco_sprite_ht[slot];
    gen_tile[sprite_count] = (uint16_t)(SPR_BASE + maco_sprite_base[slot]);
    gen_sx[sprite_count] = (int16_t)(x - (int16_t)(wt << 2));
    gen_sy[sprite_count] = (int16_t)(y - (int16_t)(ht << 2));
    gen_flip[sprite_count] = flip;
    gen_m7_wt[sprite_count] = wt;
    gen_m7_ht[sprite_count] = ht;
    ++sprite_count;
#else
    /* Syntax/data are queued and emitted in reverse SAT order at end of frame:
       on Mega Drive the lower sprite index wins, while Macondo callers draw
       back-to-front (later sprites, such as the cursor, must stay on top). */
    gen_tile[sprite_count] = (uint16_t)(SPR_BASE + maco_sprite_base[slot]);
    gen_sx[sprite_count] = (int16_t)(x - 8);
    gen_sy[sprite_count] = (int16_t)(y - 8);
    gen_flip[sprite_count] = flip;
    ++sprite_count;
#endif
}
void plat_clear_scene(void) {
    loaded_level = 255;
#if MACO_SCRIPT_MAP
    script_drawn = 0;
#endif
}
void plat_end_frame(uint8_t tiled, int16_t sx) {
#ifdef MACO_GEN_MODE7
    (void)tiled; (void)sx;
    gen_m7_frame++;
    /* Render high-definition Mode 7 perspective ground (160x68 unique samples -> 2x2
     * chunky 4bpp tiles = 320x136, 4x more detail than 4x4) in hand-written 68000 ASM
     * with muls.w scanline setup, zero shifts, zero branches, zero per-scanline divs,
     * pre-doubled 0xCC texels, and signed (floor+32768, d5.w) wraparound indexing. */
    if (gen_m7_mode == 7) {
#ifdef MACO_SCD_ASIC
        /* Fill 136 hardware ASIC trace vectors (Q13.3 start, Q5.11 delta/px),
         * hand Word RAM to Sub-CPU so the Mega-CD ASIC renders 320x136 full-res
         * Mode 7 in hardware, then burst-copy the column-major 4bpp tiles to VRAM. */
        int16_t fx_q8 = gen_cos_q8(gen_m7_cam_a);
        int16_t fy_q8 = gen_sin_q8(gen_m7_cam_a);
        int16_t rx_q8 = (int16_t)(-fy_q8);
        int16_t ry_q8 = fx_q8;
        int16_t zoom = gen_m7_zoom > 0 ? gen_m7_zoom : 100;
        if (zoom < 30) zoom = 30;
        if (zoom > 400) zoom = 400;
        uint16_t inv_zoom_q8 = (uint16_t)(25600u / (uint16_t)zoom);
        int32_t cx_q11 = (int32_t)gen_m7_cam_x << 10; /* 256x256 = half world */
        int32_t cy_q11 = (int32_t)gen_m7_cam_y << 10;
        int16_t *tv = SCD_ASIC_TRACE_BASE;
        for (uint16_t y = 0; y < 136u; y++) {
            /* Use 16x16->32 hardware mulu.w/muls.w (zero __mulsi3 software libcalls). */
            uint32_t dp;
            __asm__("mulu.w %1, %0" : "=d"(dp) : "d"(inv_zoom_q8), "0"((uint32_t)scd_m7_inv_dy[y]));
            int16_t d11 = (int16_t)(dp >> 9); /* Q11, fits cleanly in signed 16-bit */
            int32_t fx_step, fy_step, dx_q11, dy_q11;
            __asm__("muls.w %1, %0" : "=d"(fx_step) : "d"(d11), "0"((int32_t)fx_q8));
            __asm__("muls.w %1, %0" : "=d"(fy_step) : "d"(d11), "0"((int32_t)fy_q8));
            __asm__("muls.w %1, %0" : "=d"(dx_q11)  : "d"(d11), "0"((int32_t)rx_q8));
            __asm__("muls.w %1, %0" : "=d"(dy_q11)  : "d"(d11), "0"((int32_t)ry_q8));
            fx_step >>= 8;
            fy_step >>= 8;
            dx_q11  >>= 8;
            dy_q11  >>= 8;
            int32_t sx_d = fx_step - dx_q11;
            int32_t sy_d = fy_step - dy_q11;
            int32_t x0_q11 = cx_q11 + ((sx_d << 7) + (sx_d << 5)); /* * 160 */
            int32_t y0_q11 = cy_q11 + ((sy_d << 7) + (sy_d << 5));
            tv[0] = (int16_t)((x0_q11 >> 8) & 0x7FF);
            tv[1] = (int16_t)((y0_q11 >> 8) & 0x7FF);
            tv[2] = (int16_t)dx_q11;
            tv[3] = (int16_t)dy_q11;
            tv += 4;
        }
        scd_asic_kick_and_wait();
        VDP_loadTileData(SCD_ASIC_IMG_BASE, M7_TILE_BASE, M7_TILE_COUNT, DMA);
#else
        int16_t fx_q8 = gen_cos_q8(gen_m7_cam_a);
        int16_t fy_q8 = gen_sin_q8(gen_m7_cam_a);
        int16_t rx_q8 = (int16_t)(-fy_q8);
        int16_t ry_q8 = fx_q8;
        int16_t zoom = gen_m7_zoom > 0 ? gen_m7_zoom : 100;
        if (zoom < 30) zoom = 30;
        if (zoom > 400) zoom = 400;
        uint16_t inv_zoom_q8 = (uint16_t)(25600u / (uint16_t)zoom);
        int32_t cx_q16 = (int32_t)gen_m7_cam_x << 15; /* 256x256 floor = half of 512x512 world */
        int32_t cy_q16 = (int32_t)gen_m7_cam_y << 15;
        uint8_t *tile_base = (uint8_t *)gen_m7_tiles;
        const uint8_t *floor_mid = maco_gen_m7_floor + 32768;

        for (uint16_t ly = 0; ly < M7_LINES; ly++) {
            uint16_t ty = (uint16_t)(ly >> 3);
            uint16_t row_in_tile = (uint16_t)((ly & 7u) << 2); /* 1 pixel row = 4 bytes */
            uint32_t dp;
            __asm__("mulu.w %1, %0" : "=d"(dp) : "d"(inv_zoom_q8), "0"((uint32_t)gen_m7_inv_dy[ly]));
            dp >>= 9;
            if (dp > 32767u) dp = 32767u;
            int16_t dist_q11 = (int16_t)dp;
            int32_t fx_step, fy_step, dux_q16, dvx_q16;
            __asm__("muls.w %1, %0" : "=d"(fx_step) : "d"(dist_q11), "0"((int32_t)fx_q8));
            __asm__("muls.w %1, %0" : "=d"(fy_step) : "d"(dist_q11), "0"((int32_t)fy_q8));
            __asm__("muls.w %1, %0" : "=d"(dux_q16) : "d"(dist_q11), "0"((int32_t)rx_q8));
            __asm__("muls.w %1, %0" : "=d"(dvx_q16) : "d"(dist_q11), "0"((int32_t)ry_q8));
            fx_step >>= 3;
            fy_step >>= 3;
            dux_q16 >>= 3;
            dvx_q16 >>= 3;
            int32_t sx_diff = fx_step - dux_q16;
            int32_t sy_diff = fy_step - dvx_q16;
            int32_t u_q16 = cx_q16 + ((sx_diff << 6) + (sx_diff << 4));
            int32_t v_q16 = cy_q16 + ((sy_diff << 6) + (sy_diff << 4));

            uint8_t u_int = (uint8_t)(u_q16 >> 16);
            uint16_t u_frac = (uint16_t)(u_q16 & 0xFFFFu);
            uint8_t du_int = (uint8_t)(dux_q16 >> 16);
            uint16_t du_frac = (uint16_t)(dux_q16 & 0xFFFFu);
            uint16_t v_q8 = (uint16_t)((uint32_t)(v_q16 >> 8) + 0x8000u);
            uint16_t dv_q8 = (uint16_t)(dvx_q16 >> 8);
            uint8_t *row_tile = tile_base + (uint32_t)ty * (M7_TILES_W * 32u) + row_in_tile;
            uint16_t tiles_rem = M7_TILES_W - 1;

            /* 38 cycles/sample + dbra loop: writes 1 byte (2px) per sample directly
             * into the 40-tile row; H-Int VSRAM duplicates each row in hardware. */
            __asm__ volatile (
                "1:\n\t"
                /* Sample 0 (x = 0..1) */
                "move.w %2, %%d5\n\t"
                "move.b %1, %%d5\n\t"
                "move.b (%5, %%d5.w), (%0)+\n\t"
                "add.w  %7, %3\n\t"
                "addx.b %6, %1\n\t"
                "add.w  %8, %2\n\t"
                /* Sample 1 (x = 2..3) */
                "move.w %2, %%d5\n\t"
                "move.b %1, %%d5\n\t"
                "move.b (%5, %%d5.w), (%0)+\n\t"
                "add.w  %7, %3\n\t"
                "addx.b %6, %1\n\t"
                "add.w  %8, %2\n\t"
                /* Sample 2 (x = 4..5) */
                "move.w %2, %%d5\n\t"
                "move.b %1, %%d5\n\t"
                "move.b (%5, %%d5.w), (%0)+\n\t"
                "add.w  %7, %3\n\t"
                "addx.b %6, %1\n\t"
                "add.w  %8, %2\n\t"
                /* Sample 3 (x = 6..7) */
                "move.w %2, %%d5\n\t"
                "move.b %1, %%d5\n\t"
                "move.b (%5, %%d5.w), (%0)+\n\t"
                "add.w  %7, %3\n\t"
                "addx.b %6, %1\n\t"
                "add.w  %8, %2\n\t"
                /* Advance to next 8x8 tile (+28 bytes past the 4 written bytes) */
                "lea    28(%0), %0\n\t"
                "dbra   %4, 1b\n\t"
                : "+a"(row_tile), "+d"(u_int), "+d"(v_q8), "+d"(u_frac), "+d"(tiles_rem)
                : "a"(floor_mid), "d"(du_int), "d"(du_frac), "d"(dv_q8)
                : "d5", "cc", "memory"
            );
        }
        DMA_queueDma(DMA_VRAM, gen_m7_tiles,
                     (uint16_t)((gen_m7_back_buf ? M7_BUF1_BASE : M7_BUF0_BASE) * 32u),
                     (uint16_t)(M7_TILE_COUNT * 16u), 2);
#endif
    }
    if (sprite_count) {
        for (uint8_t i = 0; i < sprite_count; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1 - i);
            VDP_setSpriteFull(i, gen_sx[s], gen_sy[s],
                              SPRITE_SIZE(gen_m7_wt[s], gen_m7_ht[s]),
                              TILE_ATTR_FULL(PAL1, 1, (gen_flip[s] >> 1) & 1, gen_flip[s] & 1, gen_tile[s]),
                              (uint8_t)(i + 1));
        }
        VDP_setSpriteLink((uint8_t)(sprite_count - 1), 0);
    } else {
        VDP_setSpriteFull(0, 0, 0, SPRITE_SIZE(1, 1), 0, 0);
    }
    for (uint8_t i = sprite_count; i < shown_sprites; ++i) VDP_setSpritePosition(i, -64, -64);
    shown_sprites = sprite_count;
#ifdef MACO_SCD_ASIC
    VDP_setHorizontalScroll(BG_A, 0);
    VDP_setVerticalScroll(BG_A, 0);
    VDP_setHorizontalScroll(BG_B, -gen_m7_sky_sx);
    VDP_setVerticalScroll(BG_B, 0);
    for (uint8_t row = 0; row < 11; ++row) {
        for (uint8_t col = 0; col < 40; ++col) {
            if (shown[row][col] != texts[row][col]) {
                shown[row][col] = texts[row][col];
                VDP_setTileMapXY(BG_A, shown[row][col], col, row);
            }
        }
    }
    VDP_updateSprites(sprite_count ? sprite_count : 1, CPU);
    audio_tick();
    SYS_doVBlankProcess();
#else
    VDP_updateSprites(sprite_count ? sprite_count : 1, DMA_QUEUE);
    audio_tick();
    /* Wait for VBlank and flush both the 6400B Mode 7 back-buffer and SAT via DMA. */
    SYS_doVBlankProcess();
    /* Flip double buffer and update scroll/HUD safely while still inside VBlank. */
    SYS_disableInts();
    if (gen_m7_mode == 7) {
        gen_m7_shown_buf = gen_m7_back_buf;
        gen_m7_back_buf ^= 1;
        gen_m7_vs_cur = gen_m7_shown_buf ? 32 : 0;
    }
    VDP_setHorizontalScroll(BG_A, 0);
    VDP_setVerticalScroll(BG_A, 0);
    VDP_setHorizontalScroll(BG_B, -gen_m7_sky_sx);
    VDP_setVerticalScroll(BG_B, 0);
    for (uint8_t row = 0; row < 11; ++row) {
        for (uint8_t col = 0; col < 40; ++col) {
            if (shown[row][col] != texts[row][col]) {
                shown[row][col] = texts[row][col];
                VDP_setTileMapXY(BG_A, shown[row][col], col, row);
            }
        }
    }
    SYS_enableInts();
#endif
    return;
#else
    uint8_t row, col, meta, q, i;
    const uint8_t *cells = maco_maps[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0];
    int16_t first = sx >> 3;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active && tiled) {
        uint16_t w = maco_script_map_w;
        int16_t max_wc = (int16_t)(w << 1);
        maco_world_width = (int16_t)(w << 4);
        if (!script_drawn || tiled != loaded_tiled || loaded_level != maco_platform_level ||
            first > loaded_col + 2 || first < loaded_col - 2) {
            VDP_clearPlane(BG_A, TRUE);
            for (int16_t c = first; c < first + 44 && c < max_wc; ++c) {
                if (c < 0) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = maco_script_map_cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            script_drawn = 1;
            loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = first;
        } else if (first != loaded_col) {
            int16_t c_start = first > loaded_col ? loaded_col + 44 : first;
            int16_t c_end = first > loaded_col ? first + 44 : loaded_col;
            for (int16_t c = c_start; c < c_end; ++c) {
                if (c < 0 || c >= max_wc) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = maco_script_map_cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_col = first;
        }
    } else
#endif
#ifdef MACO_WIDE_MAPS
    if (tiled) {
        uint16_t w = gen_map_w(maco_platform_level);
        int16_t max_wc = (int16_t)(w << 1);
        maco_world_width = (int16_t)(w << 4);
        if (tiled != loaded_tiled || loaded_level != maco_platform_level ||
            first > loaded_col + 2 || first < loaded_col - 2) {
            VDP_clearPlane(BG_A, TRUE);
            for (int16_t c = first; c < first + 44 && c < max_wc; ++c) {
                if (c < 0) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = first;
        } else if (first != loaded_col) {
            int16_t c_start = first > loaded_col ? loaded_col + 44 : first;
            int16_t c_end = first > loaded_col ? first + 44 : loaded_col;
            for (int16_t c = c_start; c < c_end; ++c) {
                if (c < 0 || c >= max_wc) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_col = first;
        }
    } else if (tiled != loaded_tiled) {
        VDP_clearPlane(BG_A, TRUE);
        loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = -999;
    }
#else
    if (tiled != loaded_tiled || loaded_level != maco_platform_level) {
        VDP_clearPlane(BG_A, TRUE);
        if (tiled) for (row = 0; row < 30; ++row) for (col = 0; col < 80; ++col) {
            meta = cells[(uint16_t)(row / 2) * 40 + col / 2]; q = meta * 4 + (row & 1) * 2 + (col & 1);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), col, row);
        }
        loaded_level = maco_platform_level; loaded_tiled = tiled;
    }
#endif
    VDP_setHorizontalScroll(BG_A, tiled ? -sx : 0); VDP_setVerticalScroll(BG_A, tiled ? MACO_CAM_Y : 0);
    for (row = 0; row < 28; ++row) for (col = 0; col < 40; ++col) if (shown[row][col] != texts[row][col]) {
        shown[row][col] = texts[row][col]; VDP_setTileMapXY(BG_B, shown[row][col], col, row);
    }
    if (sprite_count) {
        for (i = 0; i < sprite_count; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1 - i);
            VDP_setSpriteFull(i, gen_sx[s], gen_sy[s], SPRITE_SIZE(2,2),
                              TILE_ATTR_FULL(PAL1, 1, 0, gen_flip[s] & 1, gen_tile[s]),
                              (uint8_t)(i + 1));
        }
        VDP_setSpriteLink(sprite_count - 1, 0);
    } else VDP_setSpriteFull(0, 0, 0, SPRITE_SIZE(1,1), 0, 0);
    for (i = sprite_count; i < shown_sprites; ++i) VDP_setSpritePosition(i, 0, 0);
    shown_sprites = sprite_count; VDP_updateSprites(sprite_count ? sprite_count : 1, CPU);
    if (fade_level != fade_target && (!fade_left || !--fade_left)) {
        fade_left = fade_delay;
        fade_level += fade_level < fade_target ? 1 : -1;
        pal_dirty = 1;
    }
    if (pal_dirty) {
        PAL_setColors(0, maco_bg_fade + fade_level * MACO_BG_FADE_STRIDE, 16, CPU);
        PAL_setColors(16, maco_spr_fade + fade_level * MACO_SPR_FADE_STRIDE, 16, CPU);
        pal_dirty = 0;
    }
    audio_tick(); SYS_doVBlankProcess();
#endif
}
/* Hardware capability hooks (Genesis VDP: scroll, window, shadow/highlight) */
void maco_gen_set_video_mode(int16_t mode) {
#ifdef MACO_GEN_MODE7
    gen_m7_mode = mode;
#endif
    if (mode == 3) VDP_setScreenWidth320();
    else VDP_setScreenWidth320();
}
void maco_gen_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
#ifdef MACO_GEN_MODE7
    if (layer == 1) {
        gen_m7_sky_sx = sx;
        gen_m7_sky_sy = sy;
        return;
    }
#endif
    if (layer == 0) {
        VDP_setHorizontalScroll(BG_A, -sx);
        VDP_setVerticalScroll(BG_A, sy);
    } else if (layer == 1) {
        VDP_setHorizontalScroll(BG_B, -sx);
        VDP_setVerticalScroll(BG_B, sy);
    }
}
#ifdef MACO_GEN_MODE7
void maco_gen_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                               int16_t angle, int16_t px, int16_t py) {
    (void)sy;
    if (layer == 0) {
        gen_m7_zoom = sx ? sx : 100;
        gen_m7_cam_a = angle;
        gen_m7_cam_x = px;
        gen_m7_cam_y = py;
    }
}
void maco_gen_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                             int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    (void)sy; (void)angle;
    if (alpha < 180) return; /* Skip translucent blobs (no alpha blending on VDP). */
    /* Cull tiny distant large sprites (wt >= 4) when a game doesn't supply 16x16 LODs. */
    if (y >= M7_HORIZON_Y && sx > 0 && sx < 55 && id <= MACO_SPRITE_ID_MAX) {
        uint8_t slot = maco_sprite_slot[id];
        if (slot != 255 && maco_sprite_wt[slot] >= 4) return;
    }
    plat_draw_sprite((uint8_t)id, x, y, flip);
}
#endif
void maco_gen_set_blend(uint8_t mode, uint8_t alpha) {
    (void)alpha;
    VDP_setHilightShadow(mode == 4 ? TRUE : FALSE);
}
void maco_gen_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    if (x2 > x1 && y2 > y1) {
        VDP_setWindowHPos(FALSE, (uint16_t)(x1 >> 3));
        VDP_setWindowVPos(FALSE, (uint16_t)(y1 >> 3));
    } else {
        VDP_setWindowHPos(FALSE, 0);
        VDP_setWindowVPos(FALSE, 0);
    }
}

static int16_t gen_hscroll_line[224];

void maco_gen_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    static const int8_t wave[8] = {0, 2, 4, 2, 0, -2, -4, -2};
#ifdef MACO_GEN_MODE7
    if (gen_m7_mode == 7) return;
#endif
    if (type == 0) {
        VDP_setScrollingMode(HSCROLL_PLANE, VSCROLL_PLANE);
        return;
    }
    VDP_setScrollingMode(HSCROLL_LINE, VSCROLL_PLANE);
    if (type == 1) {
        /* FX_RASTER_WAVE: sine-like per-scanline horizontal scroll */
        int16_t amp = p2 > 0 ? p2 : 1;
        for (uint16_t y = 0; y < 224; y++) {
            gen_hscroll_line[y] = (int16_t)(-(p1 + (wave[((y >> 3) + (uint16_t)(p1 >> 2)) & 7] * amp) / 4));
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    } else if (type == 2) {
        /* FX_MODE7_ROAD: perspective-weighted per-scanline H-scroll table (OutRun style).
         * Keeps the sky/HUD band fixed above the horizon and scales horizontal shift
         * toward the bottom of the screen for a pseudo-3D road feel on stock VDP. */
        uint16_t horizon = (uint16_t)(p2 > 32 && p2 < 180 ? p2 : 84);
        int16_t span = (int16_t)(224 - horizon);
        for (uint16_t y = 0; y < horizon; y++) {
            gen_hscroll_line[y] = 0;
        }
        for (uint16_t y = horizon; y < 224; y++) {
            int32_t d = (int32_t)(y - horizon + 1);
            int32_t persp = (d * d) / (int32_t)span;
            gen_hscroll_line[y] = (int16_t)(-((int32_t)p1 * persp) / (int32_t)span);
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    } else if (type == 4) {
        /* FX_SPLIT_SCROLL: fixed top HUD band, scrolled playfield below */
        uint16_t split = (uint16_t)(p2 > 0 && p2 < 200 ? p2 : 32);
        for (uint16_t y = 0; y < 224; y++) {
            gen_hscroll_line[y] = y < split ? 0 : (int16_t)(-p1);
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    }
}

int main(bool hardReset) { (void)hardReset; maco_run(); return 0; }
