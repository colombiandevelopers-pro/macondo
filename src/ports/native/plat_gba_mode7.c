/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native GBA Mode 4 (240x160 8bpp linear packed framebuffer) fast Mode 7 engine.
 * Features:
 *   - Hardware double-buffering (0x06000000 <-> 0x0600A000 via DCNT_PAGE)
 *   - 4-level power-of-2 ROM mipmap pyramid (256/128/64/32) selected per scanline
 *   - Q16.16 fixed-point scanline rasterizer placed in fast 32-bit IWRAM
 *   - Automatic seam-free multi-band parallax skyline
 *   - 16-bit aligned VRAM writes (GBA VRAM ignores 8-bit writes)
 *   - Scaled sprites with transparency & 8x8 HUD text overlay */
#include <tonc.h>
#include <stdint.h>
#include <string.h>
#include "maco_rt.h"
#include "maco_assets.h"

#define GBA_M7_W        240
#define GBA_M7_H        160
#define GBA_M7_HORIZON  56
#define GBA_M7_HALF_W   120

static uint16_t keys, pressed, previous;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static int16_t m7_mode = 7;
static int16_t m7_sky_sx = 0, m7_sky_sy = GBA_M7_HORIZON;
static int16_t m7_cam_x = 128, m7_cam_y = 128, m7_cam_a = 0, m7_zoom = 100;
static uint8_t m7_page = 0;
static int m7_sky_cut1 = -1;
static int m7_sky_ocean = -1;

typedef struct {
    int16_t id, x, y, sx, sy;
    uint8_t flip, alpha;
} GbaM7Spr;
#define GBA_M7_SPR_CAP 64
static GbaM7Spr spr_q[GBA_M7_SPR_CAP];
static uint8_t spr_n;

typedef struct {
    char s[32];
    int16_t x, y;
} GbaM7Txt;
#define GBA_M7_TXT_CAP 12
static GbaM7Txt txt_q[GBA_M7_TXT_CAP];
static uint8_t txt_n;

static const int16_t m7_sin91[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
    2048, 2110, 2171, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3823,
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

static inline void vram_put_px(uint16_t *fb16, int x, int y, uint8_t c) {
    if ((unsigned)x >= GBA_M7_W || (unsigned)y >= GBA_M7_H) return;
    int idx = (y * GBA_M7_W + x) >> 1;
    uint16_t w = fb16[idx];
    if (x & 1) fb16[idx] = (uint16_t)((w & 0x00FFu) | ((uint16_t)c << 8));
    else       fb16[idx] = (uint16_t)((w & 0xFF00u) | c);
}

static void tone(uint8_t channel, uint16_t period) {
    volatile uint16_t *reg = (volatile uint16_t *)(channel ? 0x04000068 : 0x04000060);
    if (channel) {
        reg[0] = period ? 0xA080 : 0;
        reg[2] = (uint16_t)(0x8000 | period);
    } else {
        reg[0] = 0;
        reg[1] = period ? 0x7080 : 0;
        reg[2] = (uint16_t)(0x8000 | period);
    }
}
void maco_play_music(uint8_t id) {
    if (id != GBA_M7_MUSIC_ID || !GBA_M7_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = gba_m7_music_frames[0];
    tone(0, gba_m7_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == GBA_M7_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != GBA_M7_SFX_ID || !GBA_M7_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = gba_m7_sfx_frames[0];
    tone(1, gba_m7_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos >= GBA_M7_MUSIC_LEN) music_pos = 0;
        music_left = gba_m7_music_frames[music_pos];
        tone(0, gba_m7_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos >= GBA_M7_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = gba_m7_sfx_frames[sfx_pos]; tone(1, gba_m7_sfx_period[sfx_pos]); }
    }
}

static void analyze_sky_bands(void) {
    m7_sky_cut1 = -1;
    m7_sky_ocean = -1;
    for (int y = 14; y <= 32; y++) {
        const uint8_t *row = gba_m7_sky + y * GBA_M7_W;
        uint8_t ref = row[0], flat = 1;
        for (int x = 1; x < GBA_M7_W; x++) {
            if (row[x] != ref) { flat = 0; break; }
        }
        if (flat) { m7_sky_cut1 = y; break; }
    }
    int best_diff = 0, best_y = -1;
    for (int y = 42; y <= 52; y++) {
        const uint8_t *prev = gba_m7_sky + (y - 1) * GBA_M7_W;
        const uint8_t *curr = gba_m7_sky + y * GBA_M7_W;
        int diff = 0;
        for (int x = 0; x < GBA_M7_W; x += 4) {
            if (curr[x] != prev[x]) diff++;
        }
        if (diff > best_diff) { best_diff = diff; best_y = y; }
    }
    if (best_y > 0 && best_diff > 42) m7_sky_ocean = best_y;
}

__attribute__((section(".iwram"), long_call, noinline))
static void gba_m7_render_floor_iwram(uint16_t *fb16, int32_t cx_q16, int32_t cy_q16,
                                      int32_t fx, int32_t fy, int32_t rx, int32_t ry,
                                      int32_t proj) {
    static const uint8_t *const mips[4] = {
        gba_m7_floor0, gba_m7_floor1, gba_m7_floor2, gba_m7_floor3
    };
    static const uint8_t shifts[4] = { 8, 7, 6, 5 };
    static const uint32_t masks[4] = { 255u, 127u, 63u, 31u };

    for (int sy = GBA_M7_HORIZON; sy < GBA_M7_H; sy++) {
        int32_t dz = sy - GBA_M7_HORIZON + 1;
        int32_t dist_q4 = (proj << 4) / dz;
        int32_t step_q16 = (dist_q4 << 12) / GBA_M7_HALF_W;
        int32_t step_x = (rx * dist_q4) / GBA_M7_HALF_W;
        int32_t step_y = (ry * dist_q4) / GBA_M7_HALF_W;
        int32_t wx = cx_q16 + fx * dist_q4 - step_x * GBA_M7_HALF_W;
        int32_t wy = cy_q16 + fy * dist_q4 - step_y * GBA_M7_HALF_W;

        int lvl = 0;
        int32_t ms = step_q16;
        while (lvl < 3 && ms > 98304) { lvl++; ms >>= 1; }
        const uint8_t *tex = mips[lvl];
        uint8_t sh = shifts[lvl];
        uint32_t mask = masks[lvl];
        wx >>= lvl;
        wy >>= lvl;
        step_x >>= lvl;
        step_y >>= lvl;

        uint16_t *dst16 = fb16 + sy * GBA_M7_HALF_W;
        for (int hx = 0; hx < GBA_M7_HALF_W; hx++) {
            uint8_t p0 = tex[(((uint32_t)(wy >> 16) & mask) << sh) | ((uint32_t)(wx >> 16) & mask)];
            wx += step_x; wy += step_y;
            uint8_t p1 = tex[(((uint32_t)(wy >> 16) & mask) << sh) | ((uint32_t)(wx >> 16) & mask)];
            wx += step_x; wy += step_y;
            dst16[hx] = (uint16_t)((uint16_t)p0 | ((uint16_t)p1 << 8));
        }
    }
}

static void draw_sky(uint16_t *fb16) {
    int base_sx = (m7_sky_sx != 0) ? (int)m7_sky_sx : (((int)m7_cam_a * 10) / 7);
    for (int y = 0; y < GBA_M7_HORIZON; y++) {
        int band_sx = base_sx;
        if (m7_sky_ocean >= 0 && y >= m7_sky_ocean) band_sx = base_sx;
        else if (m7_sky_cut1 >= 0) band_sx = (y < m7_sky_cut1) ? (base_sx >> 3) : (base_sx >> 2);
        else band_sx = base_sx >> 1;
        int tx = band_sx % GBA_M7_W;
        if (tx < 0) tx += GBA_M7_W;
        const uint8_t *src = gba_m7_sky + y * GBA_M7_W;
        uint16_t *dst16 = fb16 + y * GBA_M7_HALF_W;
        for (int hx = 0; hx < GBA_M7_HALF_W; hx++) {
            uint8_t p0 = src[tx];
            if (++tx >= GBA_M7_W) tx = 0;
            uint8_t p1 = src[tx];
            if (++tx >= GBA_M7_W) tx = 0;
            dst16[hx] = (uint16_t)((uint16_t)p0 | ((uint16_t)p1 << 8));
        }
    }
}

static void draw_sprite_fb(uint16_t *fb16, const GbaM7Spr *sp) {
    if (sp->alpha == 0 || sp->id < 0 || sp->id > GBA_M7_SPR_ID_MAX) return;
    uint8_t slot = gba_m7_spr_slot[sp->id];
    if (slot == 255) return;
    int sw = gba_m7_spr_w[slot];
    int sh = gba_m7_spr_h[slot];
    const uint8_t *data = gba_m7_spr_data + gba_m7_spr_off[slot];
    int dw = (sw * (sp->sx ? sp->sx : 100)) / 100;
    int dh = (sh * (sp->sy ? sp->sy : 100)) / 100;
    if (dw <= 0 || dh <= 0) return;
    int x0 = sp->x - (dw >> 1);
    int y0 = sp->y - (dh >> 1);
    for (int dy = 0; dy < dh; dy++) {
        int py = y0 + dy;
        if ((unsigned)py >= GBA_M7_H) continue;
        int sy = (dy * sh) / dh;
        if (sp->flip & 2) sy = sh - 1 - sy;
        const uint8_t *row = data + sy * sw;
        for (int dx = 0; dx < dw; dx++) {
            int px = x0 + dx;
            if ((unsigned)px >= GBA_M7_W) continue;
            int sx = (dx * sw) / dw;
            if (sp->flip & 1) sx = sw - 1 - sx;
            uint8_t c = row[sx];
            if (c) vram_put_px(fb16, px, py, c);
        }
    }
}

static void draw_text_fb(uint16_t *fb16, const char *s, int16_t x, int16_t y) {
    while (*s) {
        unsigned char ch = (unsigned char)*s++;
        if (ch >= 'a' && ch <= 'z') ch -= 32;
        if (ch < 32 || ch > 95) ch = '?';
        const uint8_t *glyph = gba_m7_font + (ch - 32) * 8;
        for (int r = 0; r < 8; r++) {
            uint8_t bits = glyph[r];
            for (int c = 0; c < 8; c++) {
                if (bits & (0x80u >> c)) vram_put_px(fb16, x + c, y + r, 255);
            }
        }
        x += 8;
    }
}

void plat_init(void) {
    REG_DISPCNT = DCNT_BLANK;
    dma_cpy(pal_bg_mem, gba_m7_palette, 256, 3, DMA_CPY16);
    analyze_sky_bands();
    m7_page = 0;
    REG_SOUNDCNT_X = 0x80;
    REG_SOUNDCNT_L = 0x3377;
    REG_SOUNDCNT_H = 2;
    REG_DISPCNT = DCNT_MODE4 | DCNT_BG2;
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    (void)level; (void)x; (void)y;
    return 0;
}
void plat_begin_frame(void) {
    spr_n = 0;
    txt_n = 0;
}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (spr_n >= GBA_M7_SPR_CAP) return;
    spr_q[spr_n++] = (GbaM7Spr){ (int16_t)graph, x, y, 100, 100, flip, 255 };
}
void maco_gba_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                             int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    (void)angle;
    if (spr_n >= GBA_M7_SPR_CAP || alpha == 0) return;
    spr_q[spr_n++] = (GbaM7Spr){ (int16_t)id, x, y, sx, sy, flip, alpha };
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || txt_n >= GBA_M7_TXT_CAP) return;
    size_t n = 0;
    while (text[n] && n < 31) { txt_q[txt_n].s[n] = text[n]; n++; }
    txt_q[txt_n].s[n] = 0;
    txt_q[txt_n].x = x;
    txt_q[txt_n].y = y;
    txt_n++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    char buf[7]; unsigned n = 6; uint16_t v = value < 0 ? (uint16_t)(-(int)value) : (uint16_t)value;
    buf[n] = 0;
    do { buf[--n] = (char)('0' + v % 10); v /= 10; } while (v);
    if (value < 0) buf[--n] = '-';
    maco_draw_text(buf + n, x, y);
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t w, int16_t h) { (void)w; (void)h; }
void maco_fade(uint8_t in, uint16_t frames) { (void)in; (void)frames; }
void maco_gba_set_video_mode(int16_t mode) { m7_mode = mode; }
void maco_gba_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer == 1) { m7_sky_sx = sx; m7_sky_sy = sy; }
}
void maco_gba_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                               int16_t angle, int16_t px, int16_t py) {
    (void)sy;
    if (layer == 0) {
        m7_zoom = sx ? sx : 100;
        m7_cam_a = angle;
        m7_cam_x = px;
        m7_cam_y = py;
    }
}
void maco_gba_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) { (void)type; (void)p1; (void)p2; }
void maco_gba_set_blend(uint8_t mode, uint8_t alpha) { (void)mode; (void)alpha; }
void maco_gba_set_mosaic(uint8_t level) { (void)level; }
void maco_gba_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    (void)x1; (void)y1; (void)x2; (void)y2;
}
void maco_gba_set_audio_pan(int16_t handle, int16_t pan) { (void)handle; (void)pan; }

uint8_t maco_key_down(uint8_t key) { return (uint8_t)(key < 12 && (keys & (1u << key)) != 0); }
uint8_t maco_key_pressed(uint8_t key) { return (uint8_t)(key < 12 && (pressed & (1u << key)) != 0); }
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    (void)tiled; (void)scroll_x;
    unsigned input = ~REG_KEYINPUT;
    previous = keys; keys = 0;
    if (input & KEY_LEFT)   keys |= 1u;
    if (input & KEY_RIGHT)  keys |= 2u;
    if (input & KEY_UP)     keys |= 4u;
    if (input & KEY_DOWN)   keys |= 8u;
    if (input & KEY_A)      keys |= 1u << 4;
    if (input & KEY_B)      keys |= 1u << 5;
    if (input & KEY_START)  keys |= 1u << 6;
    if (input & KEY_SELECT) keys |= (uint16_t)((1u << 7) | (1u << 5));
    if (input & KEY_L)      keys |= 1u << 10;
    if (input & KEY_R)      keys |= 1u << 11;
    pressed = (uint16_t)(keys & (uint16_t)~previous);

    uint16_t *fb16 = (uint16_t *)(m7_page ? 0x0600A000u : 0x06000000u);
    draw_sky(fb16);
    if (m7_mode == 7) {
        int32_t c12 = m7_cos_q12(m7_cam_a);
        int32_t s12 = m7_sin_q12(m7_cam_a);
        int32_t z = m7_zoom > 0 ? m7_zoom : 100;
        if (z < 30) z = 30;
        if (z > 400) z = 400;
        int32_t proj = ((4200 * 100) / z) >> GBA_M7_WORLD_SHIFT;
        int32_t cx_q16 = ((int32_t)m7_cam_x << 16) >> GBA_M7_WORLD_SHIFT;
        int32_t cy_q16 = ((int32_t)m7_cam_y << 16) >> GBA_M7_WORLD_SHIFT;
        gba_m7_render_floor_iwram(fb16, cx_q16, cy_q16, c12, s12, -s12, c12, proj);
    }
    for (uint8_t i = 0; i < spr_n; i++) draw_sprite_fb(fb16, &spr_q[i]);
    for (uint8_t i = 0; i < txt_n; i++) draw_text_fb(fb16, txt_q[i].s, txt_q[i].x, txt_q[i].y);
    audio_tick();
    while (REG_VCOUNT >= 160) {}
    while (REG_VCOUNT < 160) {}
    REG_DISPCNT = (uint16_t)(DCNT_MODE4 | DCNT_BG2 | (m7_page ? DCNT_PAGE : 0u));
    m7_page ^= 1u;
}
void plat_clear_scene(void) {}
const char maco_sram_type[] __attribute__((used)) = "SRAM_V113";
int main(void) { maco_run(); return 0; }
