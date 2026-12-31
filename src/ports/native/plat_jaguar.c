/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Jaguar AOT adapter: cached compressed map blocks + pre-mirrored blitter sprites.
 * Reuses the established OP/video/SSI backend, never the Macondo VM. */
#include "maco_rt.h"
#include "console_backend.h"
#include "raster.h"
#include "audio.h"
#include "maco_assets.h"

static uint8_t keys, pressed, sprite_count, text_count;
#define JAGUAR_SPRITE_CAP (MACO_MAX_ENTITIES < 128 ? 128 : MACO_MAX_ENTITIES)
static struct {
    uint8_t graph, flip;
    int16_t x, y;
    int16_t sx, sy;
} sprites[JAGUAR_SPRITE_CAP];
static struct { const char *text; int16_t value, x, y; uint8_t number; } texts[16];
static int16_t hw_console_mode;
static int16_t hw_console_sx[4], hw_console_sy[4];
static int16_t hw_console_aff_sx[4], hw_console_aff_sy[4], hw_console_aff_ang[4];
static int16_t hw_console_aff_px[4], hw_console_aff_py[4];
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint32_t phase[2], step[2];
static uint16_t fade_alpha, fade_target, fade_frames, fade_left;
static uint8_t fade_r, fade_g, fade_b;

#define JAGUAR_MAP_CACHE_BLOCKS 24
#ifndef MACO_LEVEL_BLOCK_COLS
#define MACO_LEVEL_BLOCK_COLS 10
#endif
#ifndef MACO_LEVEL_MAP_WIDTH
#define MACO_LEVEL_MAP_WIDTH 40
#endif
#define JAGUAR_MAP_BLOCK_COLS MACO_LEVEL_BLOCK_COLS
#define JAGUAR_MAP_WIDTH MACO_LEVEL_MAP_WIDTH
#define JAGUAR_MAP_BLOCK_ROWS 4
typedef struct {
    uint32_t last_use;
    uint8_t map, block, valid;
    uint16_t pixels[MACO_LEVEL_BLOCK_PIXELS] __attribute__((aligned(64)));
} JaguarMapBlock;
static JaguarMapBlock map_block_cache[JAGUAR_MAP_CACHE_BLOCKS] __attribute__((aligned(64)));
static uint32_t map_cache_clock;

static uint8_t jaguar_decode_map_block(uint16_t *pixels, const uint8_t *source,
                                       uint16_t source_size, uint8_t rle) {
    uint32_t output = 0;
    if (rle) {
        uint32_t input = 0;
        while (input < source_size) {
            if (source_size - input < 4) goto invalid;
            uint32_t run = (uint32_t)source[input] | ((uint32_t)source[input + 1] << 8);
            uint16_t value = (uint16_t)(source[input + 2] | ((uint16_t)source[input + 3] << 8));
            input += 4;
            if (!run || run > MACO_LEVEL_BLOCK_PIXELS - output) goto invalid;
            while (run--) pixels[output++] = value;
        }
        if (output == MACO_LEVEL_BLOCK_PIXELS) return 1;
    } else {
        if (source_size != MACO_LEVEL_BLOCK_PIXELS * 2u) goto invalid;
        for (output = 0; output < MACO_LEVEL_BLOCK_PIXELS; output++)
            pixels[output] = (uint16_t)(source[output * 2] | ((uint16_t)source[output * 2 + 1] << 8));
        return 1;
    }
invalid:
    for (output = 0; output < MACO_LEVEL_BLOCK_PIXELS; output++) pixels[output] = 0;
    return 0;
}

static JaguarMapBlock *jaguar_map_block(uint8_t map, uint8_t block) {
    JaguarMapBlock *entry = NULL;
    JaguarMapBlock *victim = NULL;
    for (unsigned i = 0; i < JAGUAR_MAP_CACHE_BLOCKS; i++) {
        JaguarMapBlock *candidate = &map_block_cache[i];
        if (candidate->valid && candidate->map == map && candidate->block == block) {
            entry = candidate;
            break;
        }
        if (!candidate->valid) { victim = candidate; break; }
        if (!victim || candidate->last_use < victim->last_use) victim = candidate;
    }
    if (!entry) entry = victim;
    if (!entry->valid || entry->map != map || entry->block != block) {
        const uint8_t *source = maco_level_blocks_table[map][block];
        uint16_t size = maco_level_block_sizes_table[map][block];
        uint8_t rle = maco_level_block_rle_table[map][block];
        jaguar_decode_map_block(entry->pixels, source, size, rle);
        entry->map = map;
        entry->block = block;
        entry->valid = 1;
    }
    if (++map_cache_clock == 0) {
        map_cache_clock = 1;
        for (unsigned i = 0; i < JAGUAR_MAP_CACHE_BLOCKS; i++) map_block_cache[i].last_use = 0;
    }
    entry->last_use = map_cache_clock;
    return entry;
}

static void jaguar_draw_map(uint8_t level, int16_t scroll_x) {
    int scroll = scroll_x;
    int max_scroll = JAGUAR_MAP_WIDTH * 16 - 320;
    if (max_scroll < 0) max_scroll = 0;
    if (scroll < 0) scroll = 0;
    if (scroll > max_scroll) scroll = max_scroll;
    uint8_t safe_level = level < MACO_MAP_COUNT ? level : 0;
    uint8_t map = maco_level_map_ids[safe_level];
    int first_column = scroll / 64;
    int last_column = (scroll + 319) / 64;
    for (int row = 0; row < JAGUAR_MAP_BLOCK_ROWS; row++) {
        int block_y = row * 64;
        int draw_height = block_y + 64 > 240 ? 240 - block_y : 64;
        for (int column = first_column; column <= last_column && column < JAGUAR_MAP_BLOCK_COLS; column++) {
            int block_x = column * 64;
            int left = block_x > scroll ? block_x : scroll;
            int right = block_x + 64 < scroll + 320 ? block_x + 64 : scroll + 320;
            if (right <= left) continue;
            JaguarMapBlock *block = jaguar_map_block(map, (uint8_t)(row * JAGUAR_MAP_BLOCK_COLS + column));
            ConsoleImage image = {64, 64, block->pixels, 0, 0, NULL};
            console_video_image(&image, (uint16_t)(left - block_x), 0,
                                (uint16_t)(right - left), (uint16_t)draw_height,
                                (int16_t)(left - scroll), (int16_t)block_y, 0);
        }
    }
}

static void tone(uint8_t channel, uint16_t frequency) {
    step[channel] = ((uint32_t)frequency << 16) / 7990;
}
void console_audio_mix(int16_t *stereo, unsigned frames, unsigned rate) {
    (void)rate;
    for (unsigned i = 0; i < frames; i++) {
        int sample = 0;
        for (unsigned ch = 0; ch < 2; ch++) {
            phase[ch] += step[ch];
            if (step[ch]) sample += (phase[ch] & 0x8000) ? 2500 : -2500;
        }
        stereo[i * 2] = stereo[i * 2 + 1] = sample;
    }
}
void console_audio_update(void) { console_audio_platform_pump(); }
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); }
    }
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { fade_r = r; fade_g = g; fade_b = b; }
void maco_set_mode(int16_t width, int16_t height) {
    (void)width;
    (void)height;
}
void maco_console_set_video_mode(int16_t mode) { hw_console_mode = mode; }
void maco_console_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer < 4) { hw_console_sx[layer] = sx; hw_console_sy[layer] = sy; }
}
void maco_console_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                                   int16_t angle, int16_t px, int16_t py) {
    if (layer < 4) {
        hw_console_aff_sx[layer] = sx;
        hw_console_aff_sy[layer] = sy;
        hw_console_aff_ang[layer] = angle;
        hw_console_aff_px[layer] = px;
        hw_console_aff_py[layer] = py;
    }
}
void maco_console_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    (void)type; (void)p1; (void)p2;
}
void maco_console_set_blend(uint8_t mode, uint8_t alpha) { (void)mode; (void)alpha; }
void maco_console_set_mosaic(uint8_t level) { (void)level; }
void maco_console_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    (void)x1; (void)y1; (void)x2; (void)y2;
}

static const int16_t jag_m7_sin_q12[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
    2048, 2109, 2170, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3824,
    3849, 3873, 3896, 3917, 3937, 3956, 3974, 3989, 4005, 4019,
    4032, 4044, 4054, 4064, 4072, 4079, 4085, 4090, 4094, 4095,
    4096
};
static int32_t jag_m7_sin12(int32_t deg) {
    deg %= 360;
    if (deg < 0) deg += 360;
    if (deg <= 90)  return jag_m7_sin_q12[deg];
    if (deg <= 180) return jag_m7_sin_q12[180 - deg];
    if (deg <= 270) return -jag_m7_sin_q12[deg - 180];
    return -jag_m7_sin_q12[360 - deg];
}
static uint16_t jag_m7_inv_dz_q12[240];
static uint8_t jag_m7_inv_dz_ready;

static const ConsoleImage *jag_bg_image(uint8_t layer) {
    if (layer >= MACO_BACKGROUND_LAYERS) return NULL;
    uint16_t id = maco_background_ids[layer];
    if (!id || id > MACO_SPRITE_ID_MAX) return NULL;
    uint8_t slot = maco_sprite_slot[id];
    if (slot == 255) return NULL;
    return &maco_sprites[slot][0];
}

static void jag_mode7_render(ConsoleCanvas c, const ConsoleImage *floor_img,
                             const ConsoleImage *sky_img,
                             int16_t cam_x, int16_t cam_y, int16_t cam_a,
                             int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    int32_t w = (int32_t)c.width;
    int32_t h = (int32_t)c.height;
    int32_t fw = (int32_t)floor_img->width;
    int32_t fh = (int32_t)floor_img->height;
    const uint16_t *fpx = floor_img->pixels;
    int32_t horizon = (sky_sy > 0 && sky_sy < h - 16) ? (int32_t)sky_sy : (h * 7 / 20);
    if (horizon < 16) horizon = 16;
    if (horizon > h - 16) horizon = h - 16;

    if (sky_img && sky_img->pixels && sky_img->width && sky_img->height) {
        int32_t sw = (int32_t)sky_img->width;
        int32_t sh = (int32_t)sky_img->height;
        const uint16_t *sky_px = sky_img->pixels;
        int32_t base_tx = (int32_t)sky_scroll % sw;
        if (base_tx < 0) base_tx += sw;
        uint32_t v_step = ((uint32_t)sh << 16) / (uint32_t)horizon;
        uint32_t v = 0;
        for (int32_t y = 0; y < horizon; y++, v += v_step) {
            int32_t row_y = (int32_t)(v >> 16);
            if (row_y >= sh) row_y = sh - 1;
            const uint16_t *srow = sky_px + (uint32_t)row_y * (uint32_t)sw;
            uint16_t *drow = c.pixels + (uint32_t)y * c.stride;
            int32_t tx = base_tx;
            int32_t rem = w;
            while (rem > 0) {
                int32_t chunk = sw - tx;
                if (chunk > rem) chunk = rem;
                const uint16_t *sp = srow + tx;
                if (!(((uintptr_t)drow | (uintptr_t)sp) & 3u)) {
                    uint32_t *d32 = (uint32_t *)(void *)drow;
                    const uint32_t *s32 = (const uint32_t *)(const void *)sp;
                    int32_t pairs = chunk >> 1;
                    for (int32_t i = 0; i < pairs; i++) d32[i] = s32[i];
                    if (chunk & 1) drow[chunk - 1] = sp[chunk - 1];
                } else {
                    for (int32_t i = 0; i < chunk; i++) drow[i] = sp[i];
                }
                drow += chunk;
                rem -= chunk;
                tx = 0;
            }
        }
    } else {
        uint32_t *d32 = (uint32_t *)(void *)c.pixels;
        uint32_t sky_pair = ((uint32_t)MACO_SKY_COLOR << 16) | (uint32_t)MACO_SKY_COLOR;
        uint32_t words = ((uint32_t)horizon * c.stride) >> 1;
        for (uint32_t i = 0; i < words; i++) d32[i] = sky_pair;
    }

    if (!jag_m7_inv_dz_ready) {
        for (uint32_t k = 1; k < 240u; k++)
            jag_m7_inv_dz_q12[k] = (uint16_t)(4096u / k);
        jag_m7_inv_dz_ready = 1u;
    }
    uint8_t world_shift = (floor_img->native_tile <= 3u)
        ? (uint8_t)floor_img->native_tile : 0u;
    int32_t fx = jag_m7_sin12((int32_t)cam_a + 90);
    int32_t fy = jag_m7_sin12((int32_t)cam_a);
    int32_t rx = -fy;
    int32_t ry = fx;
    int32_t scale_pct = zoom > 0 ? (int32_t)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    int32_t proj = ((4200 * 100) / scale_pct) >> world_shift;
    int32_t cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
    int32_t cy_q16 = ((int32_t)cam_y << 16) >> world_shift;
    uint16_t grass_p = fpx[0] ? fpx[0] : fpx[((uint32_t)fw * (uint32_t)fh) >> 1];
    uint32_t grass32 = ((uint32_t)grass_p << 16) | (uint32_t)grass_p;
    int is_512 = (fw == 512 && fh == 512);
    int32_t half_w = w >> 1;
    int32_t qtr_w = w >> 2;
    /* Optimized 4x2 chunky floor (80 unique texels per row pair).
     * Writes both scanlines directly in one pass to eliminate the RAM re-read copy. */
    for (int32_t y = horizon; y < h; y += 2) {
        int32_t dz = (y - horizon) + 1;
        int32_t dist_q4 = (proj * (int32_t)jag_m7_inv_dz_q12[dz]) >> 8;
        int32_t step_x = (rx * dist_q4) >> 7;
        int32_t step_y = (ry * dist_q4) >> 7;
        int32_t step_x4 = step_x << 2;
        int32_t step_y4 = step_y << 2;
        int32_t wx = cx_q16 + fx * dist_q4 - step_x * half_w;
        int32_t wy = cy_q16 + fy * dist_q4 - step_y * half_w;
        uint32_t *dp = (uint32_t *)(void *)(c.pixels + (uint32_t)y * c.stride);
        uint32_t *dp2 = (y + 1 < h) ? (uint32_t *)(void *)(c.pixels + (uint32_t)(y + 1) * c.stride) : dp;
        if (is_512) {
            int32_t wx_end = wx + step_x * (w - 4);
            int32_t wy_end = wy + step_y * (w - 4);
            int32_t tx0 = wx >> 16, ty0 = wy >> 16;
            int32_t tx1 = wx_end >> 16, ty1 = wy_end >> 16;
            if ((uint32_t)tx0 < 512u && (uint32_t)tx1 < 512u &&
                (uint32_t)ty0 < 512u && (uint32_t)ty1 < 512u) {
                for (int32_t x = 0; x < qtr_w; x++) {
                    uint16_t p = fpx[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                    uint32_t p32 = ((uint32_t)p << 16) | p;
                    dp[0] = p32; dp[1] = p32; dp += 2;
                    dp2[0] = p32; dp2[1] = p32; dp2 += 2;
                    wx += step_x4;
                    wy += step_y4;
                }
            } else if ((tx0 < 0 && tx1 < 0) || (tx0 >= 512 && tx1 >= 512) ||
                       (ty0 < 0 && ty1 < 0) || (ty0 >= 512 && ty1 >= 512)) {
                for (int32_t x = 0; x < half_w; x += 4) {
                    dp[0] = grass32; dp[1] = grass32; dp[2] = grass32; dp[3] = grass32; dp += 4;
                    dp2[0] = grass32; dp2[1] = grass32; dp2[2] = grass32; dp2[3] = grass32; dp2 += 4;
                }
            } else {
                for (int32_t x = 0; x < qtr_w; x++) {
                    int32_t tx = wx >> 16;
                    int32_t ty = wy >> 16;
                    uint16_t p = ((uint32_t)tx < 512u && (uint32_t)ty < 512u)
                        ? fpx[((uint32_t)ty << 9) + (uint32_t)tx]
                        : grass_p;
                    uint32_t p32 = ((uint32_t)p << 16) | p;
                    dp[0] = p32; dp[1] = p32; dp += 2;
                    dp2[0] = p32; dp2[1] = p32; dp2 += 2;
                    wx += step_x4;
                    wy += step_y4;
                }
            }
        } else {
            for (int32_t x = 0; x < qtr_w; x++) {
                int32_t tx = wx >> 16;
                int32_t ty = wy >> 16;
                uint16_t p = ((uint32_t)tx < (uint32_t)fw && (uint32_t)ty < (uint32_t)fh)
                    ? fpx[(uint32_t)ty * (uint32_t)fw + (uint32_t)tx]
                    : grass_p;
                uint32_t p32 = ((uint32_t)p << 16) | p;
                dp[0] = p32; dp[1] = p32; dp += 2;
                dp2[0] = p32; dp2[1] = p32; dp2 += 2;
                wx += step_x4;
                wy += step_y4;
            }
        }
    }
}

static void jag_draw_sprite_scaled(ConsoleCanvas c, const ConsoleImage *img,
                                   int16_t cx, int16_t cy, int16_t sx, int16_t sy) {
    if (!img || !img->pixels || !img->width || !img->height) return;
    int32_t dw = ((int32_t)img->width * sx) / 100;
    int32_t dh = ((int32_t)img->height * sy) / 100;
    if (dw <= 0 || dh <= 0) return;
    int32_t x0 = (int32_t)cx - (dw >> 1);
    int32_t y0 = (int32_t)cy - (dh >> 1);
    int32_t w = (int32_t)c.width;
    int32_t h = (int32_t)c.height;
    int32_t left = x0 < 0 ? -x0 : 0;
    int32_t top = y0 < 0 ? -y0 : 0;
    int32_t right = x0 + dw > w ? w - x0 : dw;
    int32_t bottom = y0 + dh > h ? h - y0 : dh;
    if (left >= right || top >= bottom) return;
    uint32_t u_step = ((uint32_t)img->width << 16) / (uint32_t)dw;
    uint32_t v_step = ((uint32_t)img->height << 16) / (uint32_t)dh;
    uint32_t v = (uint32_t)top * v_step;
    for (int32_t dy = top; dy < bottom; dy++, v += v_step) {
        const uint16_t *srow = img->pixels + (v >> 16) * (uint32_t)img->width;
        uint16_t *drow = c.pixels + (uint32_t)(y0 + dy) * c.stride + x0;
        uint32_t u = (uint32_t)left * u_step;
        for (int32_t dx = left; dx < right; dx++, u += u_step) {
            uint16_t p = srow[u >> 16];
            if (p) drow[dx] = p;
        }
    }
}
void maco_fade(uint8_t in, uint16_t frames) {
    fade_target = in ? 0 : 255;
    if (in) fade_alpha = 255;
    fade_frames = frames; fade_left = frames;
    if (!frames) fade_alpha = fade_target;
}
void plat_init(void) {
    console_video_init();
    console_audio_platform_init();
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= JAGUAR_MAP_WIDTH * 16 || y >= 240) return 1;
    if (y < 0) return 0;
    uint8_t safe_level = level < MACO_MAP_COUNT ? level : 0;
    return maco_meta_solid[maco_maps[safe_level][(y >> 4) * JAGUAR_MAP_WIDTH + (x >> 4)]];
}
void plat_begin_frame(void) { sprite_count = text_count = 0; }
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (graph > MACO_SPRITE_ID_MAX || maco_sprite_slot[graph] == 255 || sprite_count >= JAGUAR_SPRITE_CAP) return;
    const ConsoleImage *img = &maco_sprites[maco_sprite_slot[graph]][0];
    sprites[sprite_count].graph = graph; sprites[sprite_count].flip = flip;
    sprites[sprite_count].sx = 100; sprites[sprite_count].sy = 100;
    sprites[sprite_count].x = (int16_t)(x - (int16_t)(img->width >> 1));
    sprites[sprite_count++].y = (int16_t)(y - (int16_t)(img->height >> 1));
}
void maco_console_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                                 int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    (void)angle; (void)alpha;
    if (id > MACO_SPRITE_ID_MAX || maco_sprite_slot[id] == 255 || sprite_count >= JAGUAR_SPRITE_CAP) return;
    sprites[sprite_count].graph = (uint8_t)id;
    sprites[sprite_count].flip = flip;
    sprites[sprite_count].x = x;
    sprites[sprite_count].y = y;
    sprites[sprite_count].sx = sx ? sx : 100;
    sprites[sprite_count++].sy = sy ? sy : 100;
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 16) return;
    texts[text_count].text = text; texts[text_count].number = 0;
    texts[text_count].x = x; texts[text_count++].y = y;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 16) return;
    texts[text_count].number = 1; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count++].y = y;
}
void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    extern void console_video_begin_noclear(void);
    const ConsoleImage *m7_floor = (hw_console_mode == 7) ? jag_bg_image(0) : NULL;
    if (tiled) maco_world_width = (int16_t)(JAGUAR_MAP_WIDTH * 16);
    if (m7_floor) {
        console_video_begin_noclear();
        ConsoleCanvas c = console_video_canvas();
        if (c.pixels) {
            jag_mode7_render(c, m7_floor, jag_bg_image(1),
                             hw_console_aff_px[0], hw_console_aff_py[0],
                             hw_console_aff_ang[0],
                             hw_console_aff_sx[0] ? hw_console_aff_sx[0] : 100,
                             hw_console_sx[1], hw_console_sy[1]);
        }
    } else {
        console_video_begin();
        if (tiled) jaguar_draw_map(maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0, scroll_x);
    }
    for (unsigned i = 0; i < sprite_count; i++) {
        const ConsoleImage *img = &maco_sprites[maco_sprite_slot[sprites[i].graph]][sprites[i].flip & 1];
        if (sprites[i].sx != 100 || sprites[i].sy != 100) {
            jag_draw_sprite_scaled(console_video_canvas(), img,
                                   sprites[i].x, sprites[i].y,
                                   sprites[i].sx, sprites[i].sy);
        } else {
            console_video_image(img, 0, 0, img->width, img->height,
                                sprites[i].x, sprites[i].y, 0);
        }
    }
    for (unsigned i = 0; i < text_count; i++) {
        char buf[7]; const char *str = texts[i].text;
        if (texts[i].number) {
            uint16_t v = texts[i].value < 0 ? -(uint16_t)texts[i].value : texts[i].value;
            unsigned n = 6; buf[n] = 0;
            do { buf[--n] = '0' + v % 10; v /= 10; } while (v);
            if (texts[i].value < 0) buf[--n] = '-';
            str = buf + n;
        }
        console_video_text(str, texts[i].x, texts[i].y, 15);
    }
    if (fade_left) {
        fade_left--;
        fade_alpha = fade_target ? 255 - (uint32_t)fade_left * 255 / fade_frames : (uint32_t)fade_left * 255 / fade_frames;
    }
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
    audio_tick(); console_video_present();
    uint8_t next = console_input_poll(); pressed = next & ~keys; keys = next;
}
void plat_clear_scene(void) {}
uint8_t maco_key_down(uint8_t key) { return key < 7 && (keys & (1 << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (pressed & (1 << key)) != 0; }
/* The native prototype retains scores in RAM; EEPROM is available in the VM backend only. */
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
int macondo_console_run(void) { maco_run(); return 0; }
