/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Amstrad CPC 464/6128: Mode 1 (320x200, four inks), software bitmap blits,
 * AY-3-8912 tones and K1 joystick/keyboard input. The screen uses the normal
 * $C000 base; the CRT places code/data in low RAM.
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#define SCREEN_COLS 40
#define SCREEN_ROWS 25
#define LEVEL_ROWS MACO_COL_ROWS
#define SCREEN ((volatile uint8_t *)0xC000u)

#define maps maco_level_maps
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
static uint8_t compact_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)((30 - MACO_COL_ROWS) + row);
    uint8_t meta = maps[level < MACO_MAP_COUNT ? level : 0][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
}
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;
static uint16_t tone_a, tone_b;
static uint8_t psg_reg, psg_val, psg_line, psg_result;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[12], shown[12];
static uint8_t text_count, shown_count;

static const uint16_t row80[25] = {
    0, 80, 160, 240, 320, 400, 480, 560, 640, 720,
    800, 880, 960, 1040, 1120, 1200, 1280, 1360, 1440, 1520,
    1600, 1680, 1760, 1840, 1920
};
typedef struct { uint8_t graph; int16_t x, y; uint8_t flip; } QueuedSprite;
static QueuedSprite queue[8];
static uint8_t queue_count;
static uint8_t box_c0[8], box_c1[8], box_r0[8], box_r1[8], box_count;
static uint16_t scr_y[200];

/* Gate Array hardware colour indices (0..31) for pens 0..3:
 * Pen 0 = Blue BG (0x04), Pen 1 = Green Orb/Shadow (0x12),
 * Pen 2 = White Text/Player (0x0B), Pen 3 = Yellow (0x18). */
static const uint8_t cpc_fade_ink[9][4] = {
    {0x14, 0x14, 0x14, 0x14},
    {0x14, 0x14, 0x14, 0x14},
    {0x14, 0x14, 0x14, 0x14},
    {0x14, 0x14, 0x14, 0x14},
    {0x04, 0x04, 0x00, 0x00},
    {0x04, 0x16, 0x00, 0x18},
    {0x04, 0x12, 0x0B, 0x18},
    {0x04, 0x12, 0x0B, 0x18},
    {0x04, 0x12, 0x0B, 0x18},
};

static void psg_write(uint8_t reg, uint8_t value) {
    psg_reg = reg; psg_val = value;
    __asm
        ld bc, #0xf782
        out (c), c
        ld a, (_psg_reg)
        ld c, a
        ld b, #0xf4
        out (c), c
        ld bc, #0xf6c0
        out (c), c
        ld bc, #0xf600
        out (c), c
        ld a, (_psg_val)
        ld c, a
        ld b, #0xf4
        out (c), c
        ld bc, #0xf680
        out (c), c
        ld bc, #0xf600
        out (c), c
    __endasm;
}

static uint8_t cpc_scan(uint8_t line) {
    psg_line = (uint8_t)(0x40 | (line & 0x0F));
    __asm
        ld bc, #0xf782
        out (c), c
        ld bc, #0xf40e
        out (c), c
        ld bc, #0xf6c0
        out (c), c
        ld bc, #0xf600
        out (c), c
        ld bc, #0xf792
        out (c), c
        ld a, (_psg_line)
        ld c, a
        ld b, #0xf6
        out (c), c
        ld b, #0xf4
        in a, (c)
        ld (_psg_result), a
        ld bc, #0xf782
        out (c), c
        ld bc, #0xf600
        out (c), c
    __endasm;
    return psg_result;
}

static void cpc_set_ink(uint8_t pen, uint8_t hw_col) {
    psg_reg = (uint8_t)(pen & 0x1Fu);
    psg_val = (uint8_t)(0x40u | (hw_col & 0x1Fu));
    __asm
        ld b, #0x7f
        ld a, (_psg_reg)
        out (c), a
        ld a, (_psg_val)
        out (c), a
    __endasm;
}

static void cpc_set_mode(uint8_t mode) {
    psg_val = (uint8_t)(0x8Cu | (mode & 3u));
    __asm
        ld b, #0x7f
        ld a, (_psg_val)
        out (c), a
    __endasm;
}

static uint8_t cpc_vsync(void) {
    __asm
        ld b, #0xf5
        in a, (c)
        and #0x01
        ld (_psg_result), a
    __endasm;
    return psg_result;
}

static void apply_fade(void) {
    uint8_t i;
    uint8_t level = fade_level > 8 ? 8 : fade_level;
    for (i = 0; i < 4; ++i) cpc_set_ink(i, cpc_fade_ink[level][i]);
    cpc_set_ink(16, cpc_fade_ink[level][0]);
}

static void put_tile(uint8_t col, uint8_t row, uint8_t tile) {
    const uint8_t *src;
    volatile uint8_t *dst;
    uint8_t y;
    if (tile >= MACO_BG_TILE_COUNT || col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    src = MACO_BG_TILES + (uint16_t)tile * MACO_BG_TILE_BYTES;
    dst = SCREEN + row80[row] + (uint16_t)col * 2u;
    for (y = 0; y < 8; ++y) {
        dst[0] = src[0];
        dst[1] = src[1];
        src += 2;
        dst += 0x800u;
    }
}

static void write_cell(int16_t wc, uint8_t screen_col, uint8_t screen_row) {
    const uint8_t *tiles;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80 || screen_row >= LEVEL_ROWS) {
        put_tile(screen_col, screen_row, 0);
        return;
    }
    (void)tiles;
    put_tile(screen_col, screen_row, compact_tile(loaded_level, wc, screen_row));
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    uint16_t offset;
    const uint8_t *tiles;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, 0);
        return;
    }
    (void)offset; (void)tiles;
    for (row = 0; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, compact_tile(loaded_level, wc, row));
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < SCREEN_COLS; ++col) write_column(first + col, col);
    loaded_col = first;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 12) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 12) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

static void draw_texts(void) {
    uint8_t i;
    static const uint16_t p10[4] = {10000, 1000, 100, 10};
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        Text *s_old = &shown[i];
        uint8_t col, row;
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (!text_force && i < shown_count &&
            t->text == s_old->text && t->value == s_old->value &&
            t->x == s_old->x && t->y == s_old->y && t->is_int == s_old->is_int) {
            continue;
        }
        col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        if (row >= SCREEN_ROWS) { shown[i] = *t; continue; }
        if (t->is_int) {
            uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            uint8_t n = 0, k, started = 0;
            if (t->value < 0) digits[n++] = '-';
            for (k = 0; k < 4; ++k) {
                uint16_t unit = p10[k];
                uint8_t d = 0;
                while (v >= unit) { v -= unit; d++; }
                if (d || started) { digits[n++] = (char)('0' + d); started = 1; }
            }
            digits[n++] = (char)('0' + (uint8_t)v);
            digits[n] = 0;
            s = digits;
            pad = 4;
        }
        while (s && *s && col < SCREEN_COLS) {
            uint8_t c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_tile(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST));
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) {
            write_cell(loaded_col + col, col, row);
            col++;
        }
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    apply_fade();
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

static void ay_tone(uint8_t ch, uint16_t period) {
    if (ch == 0) {
        tone_a = period;
        psg_write(0, (uint8_t)(period & 0xFF));
        psg_write(1, (uint8_t)(period >> 8));
        psg_write(8, (uint8_t)(period ? 15 : 0));
    } else {
        tone_b = period;
        psg_write(2, (uint8_t)(period & 0xFF));
        psg_write(3, (uint8_t)(period >> 8));
        psg_write(9, (uint8_t)(period ? 15 : 0));
    }
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    ay_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; ay_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; ay_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    ay_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        ay_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; ay_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; ay_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

void plat_init(void) {
    uint16_t i;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    {
        __asm
            EXTERN cpc_enable_fw_exx_set
            EXTERN cpc_enable_process_exx_set
            di
            call cpc_enable_fw_exx_set
            push ix
            push iy
            ei
            ld b, #10
            ld hl, #_asset_name_cpc
            ld de, #0xC000
            call 0xBC77
            jr nc, cpc_asset_fail
            ld hl, #0x0800
            call 0xBC83
            call 0xBC7A
            jr cpc_asset_ok
cpc_asset_fail:
            call 0xBC7D
cpc_asset_ok:
            pop iy
            pop ix
            di
            call cpc_enable_process_exx_set
            jr cpc_asset_done
_asset_name_cpc:
            defb 'A','S','S','E','T','S','.','B','I','N'
cpc_asset_done:
        __endasm;
    }
#endif
    __asm di __endasm;
    for (i = 0; i < 200u; ++i)
        scr_y[i] = (uint16_t)(0xC000u + (uint16_t)(i & 7u) * 0x800u + row80[(uint8_t)(i >> 3)]);
    maco_unpack_rom();
    maco_prepare_tiles();
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = box_count = 0;
    music_on = sfx_on = 0;
    tone_a = tone_b = 0;
    cpc_set_mode(1);
    for (i = 0; i < 16384u; ++i) SCREEN[i] = 0;
    psg_write(7, 0x38);                    /* tone A/B/C, no noise */
    psg_write(8, 0);
    psg_write(9, 0);
    psg_write(10, 0);
    apply_fade();
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) { text_count = 0; queue_count = 0; }

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (graph > MACO_SPRITE_ID_MAX || queue_count == 8) return;
    queue[queue_count].graph = graph;
    queue[queue_count].x = x;
    queue[queue_count].y = y;
    queue[queue_count].flip = flip;
    queue_count++;
}

static void erase_sprite_boxes(void) {
    uint8_t i, r, c, y;
    for (i = 0; i < box_count; ++i) {
        if (loaded_level == 0xFF) {
            uint8_t y0 = (uint8_t)(box_r0[i] << 3);
            uint8_t y1 = (uint8_t)((box_r1[i] << 3) + 8u);
            uint8_t x0 = (uint8_t)(box_c0[i] << 1);
            uint8_t span = (uint8_t)((box_c1[i] - box_c0[i] + 1u) << 1);
            for (y = y0; y < y1; ++y) {
                volatile uint8_t *d = (volatile uint8_t *)scr_y[y] + x0;
                uint8_t k;
                for (k = 0; k < span; ++k) d[k] = 0;
            }
        } else {
            uint8_t r0 = box_r0[i], r1 = box_r1[i];
            uint8_t c0 = box_c0[i], c1 = box_c1[i];
            for (r = r0; r <= r1; ++r)
                for (c = c0; c <= c1; ++c)
                    write_cell(loaded_col + c, c, r);
        }
    }
    box_count = 0;
}

static void draw_sprites(void) {
    static const uint8_t rev4[16] = {0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15};
    uint8_t n, q, yb, bx;
    for (n = 0; n < queue_count; ++n) {
        uint8_t slot = maco_sprite_slot[queue[n].graph];
        uint8_t base, flip = queue[n].flip;
        int16_t sx, sy, c0, c1, r0, r1;
        uint8_t sh, nsh;
        if (slot == 0xFF) continue;
        base = maco_sprite_base[slot];
        sx = queue[n].x - 8;
        sy = queue[n].y - 8;
        c0 = sx >> 3; c1 = (sx + 15) >> 3;
        r0 = sy >> 3; r1 = (sy + 15) >> 3;
        if (c1 >= 0 && c0 < SCREEN_COLS && r1 >= 0 && r0 < SCREEN_ROWS && box_count < 8) {
            box_c0[box_count] = c0 < 0 ? 0 : (uint8_t)c0;
            box_c1[box_count] = c1 >= SCREEN_COLS ? SCREEN_COLS - 1 : (uint8_t)c1;
            box_r0[box_count] = r0 < 0 ? 0 : (uint8_t)r0;
            box_r1[box_count] = r1 >= SCREEN_ROWS ? SCREEN_ROWS - 1 : (uint8_t)r1;
            box_count++;
        }
        sh = (uint8_t)(sx & 3);
        nsh = (uint8_t)(4u - sh);
        for (q = 0; q < 4; ++q) {
            uint8_t qx = flip ? ((q & 2) ? 0 : 8) : ((q & 2) ? 8 : 0);
            uint8_t qy = (q & 1) ? 8 : 0;
            const uint8_t *tile = MACO_SPRITE_TILES + (uint16_t)(base + q) * MACO_SPRITE_TILE_BYTES;
            for (yb = 0; yb < 8; ++yb) {
                int16_t py = sy + qy + yb;
                volatile uint8_t *row_ptr;
                if ((uint16_t)py >= 200u) continue;
                row_ptr = (volatile uint8_t *)scr_y[(uint8_t)py];
                for (bx = 0; bx < 2; ++bx) {
                    uint8_t b = tile[yb * 2 + bx];
                    int16_t px0, dcol;
                    if (!b) continue;
                    if (flip) b = (uint8_t)(rev4[b & 0x0Fu] | (rev4[b >> 4] << 4));
                    px0 = sx + qx + (int16_t)((flip ? (1u - bx) : bx) << 2);
                    dcol = px0 >> 2;
                    if (!sh) {
                        if ((uint16_t)dcol < 80u) {
                            uint8_t m = (uint8_t)((b | (b >> 4)) & 0x0Fu);
                            uint8_t mask = (uint8_t)(m | (m << 4));
                            row_ptr[dcol] = (uint8_t)((row_ptr[dcol] & ~mask) | b);
                        }
                    } else {
                        uint8_t lo = (uint8_t)(b & 0x0Fu);
                        uint8_t hi = (uint8_t)(b & 0xF0u);
                        uint8_t bL = (uint8_t)((lo >> sh) | ((hi >> sh) & 0xF0u));
                        uint8_t bR = (uint8_t)(((lo << nsh) & 0x0Fu) | (hi << nsh));
                        if (bL && (uint16_t)dcol < 80u) {
                            uint8_t m = (uint8_t)((bL | (bL >> 4)) & 0x0Fu);
                            uint8_t mask = (uint8_t)(m | (m << 4));
                            row_ptr[dcol] = (uint8_t)((row_ptr[dcol] & ~mask) | bL);
                        }
                        if (bR && (uint16_t)(dcol + 1) < 80u) {
                            uint8_t m = (uint8_t)((bR | (bR >> 4)) & 0x0Fu);
                            uint8_t mask = (uint8_t)(m | (m << 4));
                            row_ptr[dcol + 1] = (uint8_t)((row_ptr[dcol + 1] & ~mask) | bR);
                        }
                    }
                }
            }
        }
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    {
        uint16_t w = 8000;
        while (cpc_vsync() && --w) { }
        w = 8000;
        while (!cpc_vsync() && --w) { }
    }
    erase_sprite_boxes();
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) { loaded_level = level; loaded_col = -1; box_count = 0; }
        if (!tiled) draw_view(0);
        else if (loaded_col < 0) draw_view(first);
        else if (first == loaded_col + 1) { write_column(first + SCREEN_COLS - 1, SCREEN_COLS - 1); loaded_col = first; }
        else if (first == loaded_col - 1) { write_column(first, 0); loaded_col = first; }
        else draw_view(first);
        text_force = 1;
        text_changed = 1;
    }
    draw_sprites();
    if (text_changed) { draw_texts(); text_force = 0; }
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    {
        uint8_t k = cpc_scan(9);
        next = 0;
        if (!(k & 0x04)) next |= 1;
        if (!(k & 0x08)) next |= 2;
        if (!(k & 0x01)) next |= 4;
        if (!(k & 0x02)) next |= 8;
        if (!(k & 0x10) || !(cpc_scan(5) & 0x80)) next |= 16 | 32 | 64;
        if (!(cpc_scan(2) & 0x04)) next |= 64; /* RETURN -> START */
    }
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) { loaded_level = 254; }

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

void main(void) { maco_run(); }
