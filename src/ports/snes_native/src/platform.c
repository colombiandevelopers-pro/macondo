/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SNES platform layer for natively compiled Macondo games (PVSnesLib).
 *
 * Video layout (mode 1):
 *   BG1  level, pre-rendered 4bpp tiles, 64x32 map, hardware scrolled
 *   BG2  bitmap background (draw_background), 4bpp
 *   BG3  text, 2bpp font with shadow, high priority
 *   OBJ  16x16 actors
 * VRAM (words): OBJ 0000, BG2 map 2000, font 3000, BG2 tiles 4000,
 *               BG1 tiles 5000, text map 6800, BG1 map 7000.
 */
#include <snes.h>
#include <string.h>
#include "maco_rt.h"
#define MACONDO_SNES_GFX_EXTERN
#include "game_snes_gfx.h"
#include "game_snes_map.h"
#include "game_snes_bg.h"
#include "game_snes_audio.h"
#include "game_snes_level.h"
#include "game_snes_spc.h"

#define VRAM_BG2_MAP 0x2000
#define VRAM_FONT 0x3000
#define VRAM_BG2_GFX 0x4000
#define VRAM_LEVEL_GFX 0x5000
#define VRAM_TEXT_MAP 0x6800
#define VRAM_LEVEL_MAP 0x7000
#define TEXT_ROWS 28
#define MAX_TEXTS 16

typedef struct {
    const char *text;
    int16_t value;
    u8 column, row, is_int, length;
} TextDraw;

static u16 sprite_tile[256];
static u16 text_map[32 * TEXT_ROWS];
static u8 font_tiles[128 * 16];
static TextDraw texts[MAX_TEXTS], shown[MAX_TEXTS];
static u8 text_count, shown_count;
static u8 text_dirty;
static u8 oam_used, current_oam;
static u16 scroll_hw;
static u8 level_loaded = 0xFF;
static u8 level_enabled;
static u8 background_shown;
static u8 background_enabled;
static u16 fade_pos = 15u << 8;
static u16 fade_target = 15u << 8;
static u16 fade_step;
static u8 blanked;
static u8 audio_ready;
static void spc_upload(void);
#if MACONDO_SNES_FULL_WIDTH
static u16 ring_lo;
static int16_t pending_col = -1;
static void write_column(u8 level, u16 col);
#endif
static int16_t music_playing = -1;

static const u8 font_letters[26][7] = {
    {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {14,17,16,16,16,17,14},
    {30,17,17,17,17,17,30}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16},
    {14,17,16,23,17,17,15}, {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14},
    {7,2,2,2,18,18,12}, {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17}, {17,25,21,19,17,17,17}, {14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17},
    {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14},
    {17,17,17,17,17,10,4}, {17,17,17,21,21,21,10}, {17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4}, {31,1,2,4,8,16,31}
};
static const u8 font_digits[10][7] = {
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31},
    {30,1,1,14,1,1,30}, {2,6,10,18,31,2,2}, {31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14}, {31,1,2,4,8,8,8}, {14,17,17,14,17,17,14},
    {14,17,17,15,1,1,14}
};
static const u16 text_palette[4] = {0x0000, 0x7FFF, 0x0000, 0x0000};

static u8 font_row(u8 c, u8 row) {
    if (c >= 'a' && c <= 'z') c = (u8)(c - 32);
    if (c >= 'A' && c <= 'Z') return font_letters[c - 'A'][row];
    if (c >= '0' && c <= '9') return font_digits[c - '0'][row];
    switch (c) {
        case ':': return (row == 1 || row == 2 || row == 4 || row == 5) ? 4 : 0;
        case '-': return row == 3 ? 31 : 0;
        case '=': return (row == 2 || row == 3) ? 31 : 0;
        case '.': return row >= 5 ? 12 : 0;
        case '!': return row == 5 ? 0 : 4;
        case '+': return row == 3 ? 31 : ((row == 2 || row == 4) ? 4 : 0);
        case '/': return (u8)(row < 7 ? (1 << (row * 5 / 7)) : 0);
        case '?': return row == 0 ? 14 : row == 1 ? 17 : row == 2 ? 1 : row == 3 ? 2 : (row == 4 || row == 6) ? 4 : 0;
        default: return 0;
    }
}

static void build_font(void) {
    u16 c;
    u8 row, bits;
    memset(font_tiles, 0, sizeof(font_tiles));
    for (c = 33; c < 127; c++) {
        for (row = 0; row < 7; row++) {
            bits = (u8)(font_row((u8)c, row) << 1);
            font_tiles[c * 16 + row * 2] |= bits;
            /* Plane 1 holds a one-pixel drop shadow (color 2). */
            font_tiles[c * 16 + (row + 1) * 2 + 1] |= (u8)(bits >> 1);
        }
        for (row = 0; row < 8; row++)
            font_tiles[c * 16 + row * 2 + 1] &= (u8)~font_tiles[c * 16 + row * 2];
    }
}

static void vblank(void) {
    if (!vblank_flag) return;
    if (text_dirty) {
        dmaCopyVram((u8 *)text_map, VRAM_TEXT_MAP, sizeof(text_map));
        text_dirty = 0;
    }
#if MACONDO_SNES_FULL_WIDTH
    if (pending_col >= 0 && level_loaded < MACONDO_SNES_LEVEL_MAP_COUNT) {
        write_column(level_loaded, (u16)pending_col);
        pending_col = -1;
    }
#endif
    REG_BG1HOFS = (u8)scroll_hw;
    REG_BG1HOFS = (u8)(scroll_hw >> 8);
    if (!blanked) REG_INIDISP = (u8)(fade_pos >> 8);
}

#if MACONDO_SNES_FULL_WIDTH
/* Full-width 1:1 levels: each map is column-major 16x16 metatile indices
 * (width * 15 bytes).  The 64-column BG1 map is a ring; ring_lo is the first
 * 8x8 world column currently held in VRAM (slot = col & 63). */
static void write_column(u8 level, u16 col) {
    u8 slot = (u8)(col & 63), row;
    u16 address = VRAM_LEVEL_MAP + (slot >= 32 ? 0x400 : 0) + (slot & 31);
#if MACONDO_SNES_METATILE_MAPS
    u16 meta_col = col >> 1;
    u8 odd = (u8)(col & 1);
    const u8 *src = macondo_snes_level_maps[level] + meta_col * 15u;
    REG_VMAIN = 0x81;
    REG_VMADDLH = address;
    for (row = 0; row < 28; row++) {
        u8 mt = src[row >> 1];
        u16 q = ((u16)mt << 2) | (u16)((row & 1) << 1) | odd;
        REG_VMDATALH = macondo_snes_metatiles[q];
    }
    REG_VMAIN = 0x80;
#else
    const u16 *src = macondo_snes_level_maps[level] + col * 28u;
    REG_VMAIN = 0x81;
    REG_VMADDLH = address;
    for (row = 0; row < 28; row++) REG_VMDATALH = src[row];
    REG_VMAIN = 0x80;
#endif
}
#endif

static void load_level_map(u8 level) {
    if (level >= MACONDO_SNES_LEVEL_MAP_COUNT) level = 0;
    blanked = 1;
    REG_INIDISP = 0x80;
#if MACONDO_SNES_FULL_WIDTH
    {
        u16 col, max_c;
        pending_col = -1;
#if MACONDO_SNES_METATILE_MAPS
        max_c = macondo_snes_map_cols[level];
        if (max_c > 64) max_c = 64;
#else
        max_c = 64;
#endif
        for (col = 0; col < max_c; col++) write_column(level, col);
        ring_lo = 0;
    }
#else
    dmaCopyVram((u8 *)macondo_snes_level_maps[level], VRAM_LEVEL_MAP, 4096);
#endif
    level_loaded = level;
    REG_INIDISP = (u8)(fade_pos >> 8);
    blanked = 0;
}

static const MacondoSnesBackgroundInfo *find_background(u8 id) {
    u8 i;
    for (i = 0; i < MACONDO_SNES_BACKGROUND_COUNT; i++)
        if (macondo_snes_backgrounds[i].id == id) return &macondo_snes_backgrounds[i];
    return 0;
}

static void show_background(u8 id) {
    const MacondoSnesBackgroundInfo *bg;
    if (!id) {
        if (background_enabled) { bgSetDisable(1); background_enabled = 0; }
        return;
    }
    if (id != background_shown) {
        bg = find_background(id);
        if (!bg) return;
        blanked = 1;
        REG_INIDISP = 0x80;
        dmaCopyVram((u8 *)bg->tiles, VRAM_BG2_GFX, bg->tile_size);
        dmaCopyVram((u8 *)bg->map, VRAM_BG2_MAP, 32 * 32 * 2);
        dmaCopyCGram((u8 *)bg->palette, 16, 32);
        REG_INIDISP = (u8)(fade_pos >> 8);
        blanked = 0;
        background_shown = id;
    }
    if (!background_enabled) { bgSetEnable(1); background_enabled = 1; }
}

void plat_init(void) {
    u8 i;
    consoleInit();
    setScreenOff();
    blanked = 1;
    text_count = shown_count = text_dirty = oam_used = current_oam = 0;
    scroll_hw = 0;
    level_enabled = background_shown = background_enabled = 0;
    fade_pos = fade_target = 15u << 8;
    fade_step = 1;
    music_playing = -1;
    audio_ready = 0;
    spc_upload();

    memset(sprite_tile, 0xFF, sizeof(sprite_tile));
    for (i = 0; i < MACONDO_SNES_SPRITE_COUNT; i++)
        sprite_tile[macondo_snes_sprites[i].id & 255] = macondo_snes_sprites[i].tile_offset;

    build_font();
    memset(text_map, 0, sizeof(text_map));
    dmaCopyVram(font_tiles, VRAM_FONT, sizeof(font_tiles));
    dmaCopyVram((u8 *)text_map, VRAM_TEXT_MAP, sizeof(text_map));
    dmaCopyCGram((u8 *)text_palette, 0, sizeof(text_palette));
    dmaCopyVram((u8 *)macondo_snes_level_tiles, VRAM_LEVEL_GFX, MACONDO_SNES_LEVEL_TILE_BYTES);
    dmaCopyCGram((u8 *)macondo_snes_level_palette, MACONDO_SNES_LEVEL_PALETTE * 16, 32);
#if MACONDO_SNES_FULL_WIDTH
    load_level_map(0);
    blanked = 1;
#else
    dmaCopyVram((u8 *)macondo_snes_level_map_0, VRAM_LEVEL_MAP, 4096);
#endif
    level_loaded = 0;

    setMode(BG_MODE1, BG3_MODE1_PRIORITY_HIGH);
    bgSetGfxPtr(0, VRAM_LEVEL_GFX);
    bgSetMapPtr(0, VRAM_LEVEL_MAP, SC_64x32);
    bgSetGfxPtr(1, VRAM_BG2_GFX);
    bgSetMapPtr(1, VRAM_BG2_MAP, SC_32x32);
    bgSetGfxPtr(2, VRAM_FONT);
    bgSetMapPtr(2, VRAM_TEXT_MAP, SC_32x32);
    oamInitGfxSet((u8 *)macondo_snes_sprite_tiles, sizeof(macondo_snes_sprite_tiles),
                  (u8 *)macondo_snes_sprite_palette, sizeof(macondo_snes_sprite_palette),
                  0, 0x0000, OBJ_SIZE16_L32);
    for (i = 0; i < 128; i++) {
        oamSet((u16)i << 2, 0, 240, 3, 0, 0, 0, 0);
        oamSetEx((u16)i << 2, OBJ_SMALL, OBJ_SHOW);
    }
    bgSetEnable(0);
    level_enabled = 1;
    bgSetDisable(1);
    bgSetEnable(2);
    nmiSet(vblank);
    blanked = 0;
    setScreenOn();
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
#if MACONDO_SNES_SOLID_BITS
    u16 w, cx, cy, idx;
    if (level >= MACONDO_SNES_MAP_COUNT) level = 0;
    w = macondo_snes_map_widths[level];
    if (x < 0 || (u16)x >= (u16)(w << 4) || y >= MACONDO_SNES_MAP_HEIGHT * 16) return 1;
    if (y < 0) return 0;
    cx = (u16)(x >> 4);
    cy = (u16)(y >> 4);
    idx = (u16)(macondo_snes_solid_offsets[level] + cy * macondo_snes_map_row_bytes[level] + (cx >> 3));
    return (macondo_snes_solid_bits[idx] & (u8)(1u << (cx & 7))) ? 1 : 0;
#else
    if (x < 0 || x >= MACONDO_SNES_MAP_WIDTH * 16 || y >= MACONDO_SNES_MAP_HEIGHT * 16) return 1;
    if (y < 0) return 0;
    if (level >= MACONDO_SNES_MAP_COUNT) level = 0;
    return macondo_snes_solid_maps[level][(u16)(y >> 4) * MACONDO_SNES_MAP_WIDTH + (u16)(x >> 4)];
#endif
}

void plat_begin_frame(void) {
    text_count = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    u16 tile = sprite_tile[graph];
    int16_t sx, sy;
    if (tile == 0xFFFF || current_oam >= 128) return;
    sx = macondo_snes_x_scale[x + 32] - 8;
    sy = (y >= -32 && y <= 272) ? macondo_snes_y_scale[y + 32] - 8 : 240;
    if (sx < -16 || sx > 255 || sy < -16 || sy > 223) return;
    oamSet((u16)current_oam << 2, (u16)sx, (u16)sy, 3, flip, 0, tile, 0);
    current_oam++;
}

static u8 text_column(int16_t x) {
    int16_t c = (x >= -32 && x <= 352) ? macondo_snes_x_scale[x + 32] : (int16_t)(x * 4 / 5);
    c >>= 3;
    if (c < 0) return 0;
    return c > 31 ? 31 : (u8)c;
}

static u8 text_row(int16_t y) {
    int16_t r = (y >= -32 && y <= 272) ? macondo_snes_y_scale[y + 32] : (int16_t)(y * 14 / 15);
    r >>= 3;
    if (r < 0) return 0;
    return r > TEXT_ROWS - 1 ? TEXT_ROWS - 1 : (u8)r;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    TextDraw *t;
    if (text_count >= MAX_TEXTS || !text) return;
    t = &texts[text_count++];
    t->text = text; t->is_int = 0; t->value = 0;
    t->column = text_column(x); t->row = text_row(y);
}

void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    TextDraw *t;
    if (text_count >= MAX_TEXTS) return;
    t = &texts[text_count++];
    t->text = 0; t->is_int = 1; t->value = value;
    t->column = text_column(x); t->row = text_row(y);
}

static u8 write_text(TextDraw *t) {
    char digits[8];
    const char *s = t->text;
    u16 cell = (u16)t->row * 32 + t->column;
    u8 column = t->column, length = 0;
    if (t->is_int) {
        u16 v = (u16)(t->value < 0 ? -t->value : t->value);
        u8 n = 7;
        digits[7] = 0;
        do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
        if (t->value < 0) digits[--n] = '-';
        s = &digits[n];
    }
    while (*s && column < 32) {
        u8 c = (u8)*s++;
        text_map[cell++] = (c > 32 && c < 127) ? (u16)(c | 0x2000) : 0;
        column++; length++;
    }
    return length;
}

static void commit_text(void) {
    u8 i, same = text_count == shown_count;
    u16 cell;
    for (i = 0; same && i < text_count; i++) {
        TextDraw *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->column != b->column ||
            a->row != b->row || a->is_int != b->is_int) same = 0;
    }
    if (same) return;
    for (i = 0; i < shown_count; i++) {
        cell = (u16)shown[i].row * 32 + shown[i].column;
        memset(&text_map[cell], 0, (u16)shown[i].length * 2);
    }
    for (i = 0; i < text_count; i++) {
        texts[i].length = write_text(&texts[i]);
        shown[i] = texts[i];
    }
    shown_count = text_count;
    text_dirty = 1;
}

void plat_end_frame(uint8_t has_tiled, int16_t scroll_x) {
    u8 i;
    for (i = current_oam; i < oam_used; i++) oamSetXY((u16)i << 2, 0, 240);
    oam_used = current_oam;
    current_oam = 0;
    if (has_tiled) {
        if (level_loaded != maco_platform_level) load_level_map(maco_platform_level);
        if (!level_enabled) { bgSetEnable(0); level_enabled = 1; }
#if MACONDO_SNES_FULL_WIDTH
        scroll_hw = (u16)scroll_x;
        if (pending_col < 0) {
            /* Keep the 33 visible 8x8 columns inside the 64-column ring. */
            u16 first = (u16)(scroll_hw >> 3);
            u16 last = (u16)((scroll_hw + 263u) >> 3);
#if MACONDO_SNES_METATILE_MAPS
            u16 max_col = macondo_snes_map_cols[level_loaded] - 1u;
#else
            u16 max_col = 79u;
#endif
            if (last > max_col) last = max_col;
            if (last > (u16)(ring_lo + 63u)) {
                pending_col = (int16_t)(ring_lo + 64u);
                ring_lo++;
            } else if (first < ring_lo) {
                ring_lo--;
                pending_col = (int16_t)ring_lo;
            }
        }
#else
        scroll_hw = (u16)macondo_snes_x_scale[scroll_x + 32];
#endif
    } else if (level_enabled) {
        bgSetDisable(0);
        level_enabled = 0;
    }
    show_background(maco_background_ready() ? maco_background_id : 0);
    commit_text();
    if (fade_pos != fade_target) {
        if (fade_pos < fade_target) {
            fade_pos = (u16)(fade_target - fade_pos > fade_step ? fade_pos + fade_step : fade_target);
        } else {
            fade_pos = (u16)(fade_pos - fade_target > fade_step ? fade_pos - fade_step : fade_target);
        }
    }
    WaitForVBlank();
}

void plat_clear_scene(void) {
    show_background(0);
}

static u16 key_mask(uint8_t key) {
    switch (key) {
        case 0: return KEY_LEFT;
        case 1: return KEY_RIGHT;
        case 2: return KEY_UP;
        case 3: return KEY_DOWN;
        /* Separate action buttons: A = FIRE (jump/action), B = ESC
           (fire/aim/secondary), Start = ENTER.  Keeping A and B distinct
           prevents the fire button from also triggering jump. */
        case 4: return KEY_A;
        case 5: return KEY_B;
        case 6: return KEY_START;
        default: return 0;
    }
}

uint8_t maco_key_down(uint8_t key) { return (padsCurrent(0) & key_mask(key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return (padsDown(0) & key_mask(key)) != 0; }

static int16_t audio_index(uint8_t id, uint8_t type) {
    u8 i;
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++)
        if (macondo_snes_audio[i].id == id && macondo_snes_audio[i].type == type) return i;
    return -1;
}

/* ---- audio: own SPC700 driver (spc/driver.asm) -------------------------
 * All BRR samples are uploaded once at boot through the IPL ROM; playing a
 * sound is then a single, non-blocking port command. Voice 0 plays music
 * (looping samples), voice 1 effects. */
#define APU0 (*(vuint8 *)0x2140)
#define APU1 (*(vuint8 *)0x2141)
#define APU2 (*(vuint8 *)0x2142)
#define APU3 (*(vuint8 *)0x2143)
#define SPC_DIR 0x0300u
#define SPC_SAMPLES 0x0400u
#define SPC_PITCH_8KHZ 0x0400u

u8 spc_ipl_index;          /* shared with spcIplBytes (spc_ipl.asm) */
static u8 spc_seq;
void spcIplBytes(const u8 *data, u16 length);
#define ipl_index spc_ipl_index

static void ipl_block(u16 address, u8 first) {
    u8 kick;
    APU2 = (u8)address;
    APU3 = (u8)(address >> 8);
    APU1 = 1;
    if (first) {
        kick = 0xCC;
    } else {
        kick = (u8)(ipl_index + 2);
        if (!kick) kick = 1;
    }
    APU0 = kick;
    while (APU0 != kick) {}
    ipl_index = 0;
}

#define ipl_bytes spcIplBytes

static void spc_upload(void) {
    u8 i, directory[4 * (MACONDO_SNES_AUDIO_COUNT + 1)];
    u16 address = SPC_SAMPLES;
    /* A zero-length IPL block never gets an acknowledgement. Games without
     * audio must not enter this upload sequence or their boot hangs. */
    if (MACONDO_SNES_AUDIO_COUNT == 0) return;
    while (APU0 != 0xAA || APU1 != 0xBB) {}
    ipl_block(0x0200, 1);
    ipl_bytes(macondo_snes_spc_driver, sizeof(macondo_snes_spc_driver));
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++) {
        directory[i * 4] = (u8)address;
        directory[i * 4 + 1] = (u8)(address >> 8);
        directory[i * 4 + 2] = (u8)address;          /* loops restart the sample */
        directory[i * 4 + 3] = (u8)(address >> 8);
        address += macondo_snes_audio[i].length;
    }
    ipl_block(SPC_DIR, 0);
    ipl_bytes(directory, 4 * MACONDO_SNES_AUDIO_COUNT);
    ipl_block(SPC_SAMPLES, 0);
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++)
        ipl_bytes(macondo_snes_audio[i].data, macondo_snes_audio[i].length);
    /* Start the driver: address with a zero "transfer" flag. */
    APU2 = 0x00;
    APU3 = 0x02;
    APU1 = 0;
    spc_seq = (u8)(ipl_index + 2);
    if (!spc_seq) spc_seq = 1;
    APU0 = spc_seq;
    while (APU0 != spc_seq) {}
    audio_ready = 1;
}

static void spc_command(u8 command) {
    if (!audio_ready) return;
    APU1 = command;
    APU2 = (u8)SPC_PITCH_8KHZ;
    APU3 = (u8)(SPC_PITCH_8KHZ >> 8);
    spc_seq++;
    if (!spc_seq) spc_seq = 1;
    APU0 = spc_seq;
}

void maco_play_sound(uint8_t id) {
    int16_t i = audio_index(id, 2);
    if (i >= 0) spc_command((u8)(0x80 | i));
}

void maco_play_music(uint8_t id) {
    int16_t i = audio_index(id, 6);
    if (i < 0 || music_playing == (int16_t)id) return;
    spc_command((u8)i);
    music_playing = id;
}

void maco_stop_music(void) {
    if (music_playing >= 0) spc_command(0x7F);
    music_playing = -1;
}

void maco_stop_sound_effects(void) {
    if (audio_ready) spc_command(0xFF);
}

void plat_stop_music_if(uint8_t id) {
    if (music_playing == (int16_t)id) maco_stop_music();
}

void maco_set_fade_color(int16_t r, int16_t g, int16_t b) {
    u16 color = (u16)(((u8)r >> 3) | ((u16)((u8)g >> 3) << 5) | ((u16)((u8)b >> 3) << 10));
    setPaletteColor(0, color);
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    if (!frames) {
        fade_pos = fade_target = fade_in ? (15u << 8) : 0;
        return;
    }
    if (fade_in) fade_pos = 0;
    fade_target = fade_in ? (15u << 8) : 0;
    fade_step = (u16)((15u << 8) / frames);
    if (!fade_step) fade_step = 1;
}

/* Save record: magic, presence bits and one 16-bit value per variable. */
typedef struct {
    char magic[4];
    u8 present[8];
    int16_t values[64];
    u16 checksum;
} SaveRecord;
static SaveRecord save_record;

static u16 save_checksum(void) {
    const u8 *bytes = (const u8 *)&save_record;
    u16 sum = 0x6D2Bu, i;
    for (i = 0; i < sizeof(save_record) - 2; i++) sum = (u16)((sum << 5) | (sum >> 11)) ^ bytes[i];
    return sum;
}

static u8 load_save(void) {
    consoleLoadSram((u8 *)&save_record, sizeof(save_record));
    if (!memcmp(save_record.magic, "MCN1", 4) && save_record.checksum == save_checksum()) return 1;
    memset(&save_record, 0, sizeof(save_record));
    memcpy(save_record.magic, "MCN1", 4);
    return 0;
}

void maco_save_var(uint8_t id, int16_t *value) {
    if (id >= 64) return;
    load_save();
    save_record.values[id] = *value;
    save_record.present[id >> 3] |= (u8)(1u << (id & 7));
    save_record.checksum = save_checksum();
    consoleCopySram((u8 *)&save_record, sizeof(save_record));
}

void maco_restore_var(uint8_t id, int16_t *value) {
    if (id >= 64 || !load_save()) return;
    if (save_record.present[id >> 3] & (1u << (id & 7))) *value = save_record.values[id];
}

int main(void) {
    maco_run();
    return 0;
}
