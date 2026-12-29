/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Neo Geo Pocket Color: K2GE 2bpp tile/sprite screen and .m8t tones.
 *
 * The layout mirrors the WonderSwan/Lynx ports: pre-rendered 8x8 map columns
 * are streamed through a 32-column hardware ring with a per-pixel horizontal
 * scroll, sprites are four 8x8 OAM entries (16x16), and palettes are pre-faded
 * in ROM.  Text lives on the fixed SCR2 plane in front of the scrolling SCR1
 * map, so a moving camera never repaints the HUD.  The NGPC exposes only
 * sixteen 4-colour palettes per plane, so the asset generator selects a palette
 * for every map cell and sprite frame (the same per-tile model as GBC).
 *
 * Tile RAM is 512 tiles x 16 bytes (2bpp).  Background and sprite tiles share
 * that bank; MACO_SPRITE_TILE_BASE is emitted by the asset generator.  Audio is
 * a tiny polling Z80 driver for the T6W28 (three tone channels + noise); the
 * main CPU only appends register commands in Z80 RAM.
 */
#include "maco_rt.h"
#include "maco_assets.h"

#define CELL_W 20
#define CELL_H MACO_COL_ROWS
#ifndef OVERLAY_FIRST_ROW
#define OVERLAY_FIRST_ROW (MACO_CAM_Y / 8)
#endif
#define OFFSCREEN_Y 200
#define RING_COLS 32
/* 64 hardware 8x8 sprites = sixteen 16x16 actors (four quadrants each). */
#define NGPC_SPRITE_MAX 16
#define NGPC_SCRIPT_QUEUE 16

#define HW8(addr)  (*(volatile uint8_t *)(addr))
#define HW16(addr) (*(volatile uint16_t *)(addr))

#define HW_WATCHDOG        HW8(0x006F)
#define HW_JOYPAD          HW8(0x6F82)
#define HW_USR_SHUTDOWN    HW8(0x6F85)
#define HW_USR_ANSWER      HW8(0x6F86)
#define HW_WIN_X           HW8(0x8002)
#define HW_WIN_Y           HW8(0x8003)
#define HW_WIN_W           HW8(0x8004)
#define HW_WIN_H           HW8(0x8005)
#define HW_SCR_PRIO        HW8(0x8030)
#define HW_SCR1_OFS_X      HW8(0x8032)
#define HW_SCR1_OFS_Y      HW8(0x8033)
#define HW_SCR2_OFS_X      HW8(0x8034)
#define HW_SCR2_OFS_Y      HW8(0x8035)
#define HW_SPR_OFS_X       HW8(0x8020)
#define HW_SPR_OFS_Y       HW8(0x8021)
#define HW_BG_CTL          HW8(0x8118)
#define HW_PAL_BG          HW16(0x83E0)
#define HW_SOUNDCPU_CTRL   HW16(0x00B8)

#define HW_SCR1_MAP        ((volatile uint16_t *)0x9000)
#define HW_SCR2_MAP        ((volatile uint16_t *)0x9800)
#define HW_TILE_DATA       ((volatile uint16_t *)0xA000)
#define HW_SPR_VRAM        ((volatile uint8_t *)0x8800)
#define HW_SPR_PAL_IDX     ((volatile uint8_t *)0x8C00)
#define HW_PAL_SCR1        ((volatile uint16_t *)0x8280)
#define HW_PAL_SCR2        ((volatile uint16_t *)0x8300)
#define HW_PAL_SPR         ((volatile uint16_t *)0x8200)
#define HW_Z80_RAM         ((volatile uint8_t *)0x7000)

#define SND_COUNT          HW8(0x7003)
#define SND_BUF            ((volatile uint8_t *)0x7004)
#define SND_MAX            5

#define VECTORS            ((Isr *)0x6FB8)
#define VECTOR_VBLANK      5

#define PAD_UP             0x01
#define PAD_DOWN           0x02
#define PAD_LEFT           0x04
#define PAD_RIGHT          0x08
#define PAD_A              0x10
#define PAD_B              0x20
#define PAD_OPTION         0x40

typedef void (*Isr)(void);

static void bios_shutdown(void)
{
    __asm(" ld rw3,0");
    __asm(" ldf 3");
    __asm(" add w,w");
    __asm(" add w,w");
    __asm(" ld xix,0xfffe00");
    __asm(" ld xix,(xix+w)");
    __asm(" call xix");
}

static void __interrupt isr_none(void) { }

static volatile uint8_t vbl_flag;
static void __interrupt isr_vblank(void)
{
    HW_WATCHDOG = 0x4E;
    vbl_flag = 1;
}

/* Small polling T6W28 driver.  Z80 address 0 maps to CPU 0x7000.  The command
 * area (count at +3, three-byte commands at +4) is the same layout used by the
 * MIT-licensed NgpCraft base template. */
static const uint8_t z80_driver[] = {
    0xC3, 0x13, 0x00,
    0x00,
    0x00, 0x00, 0x00,
    0x00, 0x00, 0x00,
    0x00, 0x00, 0x00,
    0x00, 0x00, 0x00,
    0x00, 0x00, 0x00,
    0xF3,
    0x31, 0x00, 0x10,
    0x3A, 0x03, 0x00,
    0xB7,
    0x28, 0xFA,
    0x47,
    0x21, 0x04, 0x00,
    0x7E,
    0x32, 0x01, 0x40,
    0x32, 0x00, 0x40,
    0x23,
    0x7E,
    0x32, 0x01, 0x40,
    0x32, 0x00, 0x40,
    0x23,
    0x7E,
    0x32, 0x01, 0x40,
    0x32, 0x00, 0x40,
    0x23,
    0x10, 0xE6,
    0xAF,
    0x32, 0x03, 0x00,
    0x18, 0xD6
};

#ifndef MACO_MAP_COUNT
#define MACO_MAP_COUNT 2
#endif

static const uint8_t *map_image(uint8_t level)
{
    return maco_ngpc_map(level);
}

uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level;
static int16_t loaded_first;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t text_force;
static uint8_t sprite_count;
static uint8_t script_pending;
static uint8_t script_graph[NGPC_SCRIPT_QUEUE], script_flip[NGPC_SCRIPT_QUEUE];
static int16_t script_x[NGPC_SCRIPT_QUEUE], script_y[NGPC_SCRIPT_QUEUE];
static uint8_t music_on, music_pos, music_left;
static uint8_t sfx_on, sfx_pos, sfx_left;

typedef struct { MACO_TEXT text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[10], shown[10];
static char text_digits[7];
static uint8_t text_count, shown_count;

static uint16_t cell_entry(uint16_t tile, uint8_t pal)
{
    uint16_t entry;
    entry = (uint16_t)(tile & 0xFFu);
    entry |= (uint16_t)(((tile >> 8) & 1u) << 8);
    entry |= (uint16_t)((uint16_t)(pal & 15u) << 9);
    return entry;
}

static void put_cell(uint8_t col, uint8_t row, uint16_t tile, uint8_t pal)
{
    HW_SCR1_MAP[(uint16_t)row * 32u + col] = cell_entry(tile, pal);
}

/* SCR2 stays at offset 0 and holds the HUD; tile 0 is transparent so the
 * scrolling SCR1 map shows through the glyph gaps. */
static void put_cell2(uint8_t col, uint8_t row, uint16_t tile, uint8_t pal)
{
    HW_SCR2_MAP[(uint16_t)row * 32u + col] = cell_entry(tile, pal);
}

#if MACO_MAP_OVERLAY
#define OVERLAY_FIRST_ROW (MACO_CAM_Y / 8)
#endif

/* Map width helper shared by the overlay and normal scrolling paths. */
static uint16_t ngpc_map_w(uint8_t level)
{
#ifdef MACO_WIDE_MAPS
    return maco_map_widths[level < MACO_MAP_COUNT ? level : 0];
#else
    (void)level;
    return 40u;
#endif
}

#if MACO_MAP_OVERLAY
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty)
{
    const uint8_t *cells;
    uint16_t w = ngpc_map_w(loaded_level);
    if (tx >= w || ty >= 15) return 0;
    cells = map_image(loaded_level);
    return cells[(uint16_t)ty * w + tx];
}

void plat_map_dirty(uint8_t tx, uint8_t ty)
{
    uint8_t meta, r, c, wr, wc, nt_row, q;
    uint16_t w = ngpc_map_w(loaded_level);
    if (tx >= w || ty >= 15) return;
    meta = (uint8_t)maco_map_get(tx, ty);
    for (r = 0; r < 2; ++r) {
        wr = (uint8_t)((ty << 1) + r);
        if (wr < OVERLAY_FIRST_ROW) continue;
        nt_row = (uint8_t)(wr - OVERLAY_FIRST_ROW);
        if (nt_row >= CELL_H) continue;
        for (c = 0; c < 2; ++c) {
            wc = (uint8_t)((tx << 1) + c);
            q = (uint8_t)((meta << 2) | (r << 1) | c);
            put_cell((uint8_t)(wc & 31), nt_row, maco_meta_tile[q], maco_meta_pal[q]);
        }
    }
}

void plat_map_dirty_all(void)
{
    loaded_level = 0xFF;
    loaded_first = -1;
}
#endif

static void write_column(int16_t wc, uint8_t screen_col)
{
    uint8_t row;
    const uint16_t *tiles;
    const uint8_t *pals;
    uint16_t offset;
    uint16_t w = ngpc_map_w(loaded_level);
    if (loaded_level >= MACO_MAP_COUNT || wc < 0 || wc >= (int16_t)(w << 1)) {
        for (row = 0; row < CELL_H; ++row) put_cell(screen_col, row, 0, 0);
        return;
    }
#if MACO_MAP_OVERLAY
    if (maco_overlay_active) {
        uint8_t wx = (uint8_t)(wc >> 1);
        uint8_t odd = (uint8_t)(wc & 1);
        for (row = 0; row < CELL_H; ++row) {
            uint8_t wr = (uint8_t)(row + OVERLAY_FIRST_ROW);
            uint8_t meta = (uint8_t)maco_map_get(wx, (uint8_t)(wr >> 1));
            uint8_t q = (uint8_t)((meta << 2) | ((wr & 1) << 1) | odd);
            put_cell(screen_col, row, maco_meta_tile[q], maco_meta_pal[q]);
        }
        return;
    }
#endif
    {
        const uint8_t *cells = map_image(loaded_level);
        uint8_t wx = (uint8_t)(wc >> 1);
        uint8_t odd = (uint8_t)(wc & 1);
        for (row = 0; row < CELL_H; ++row) {
            uint8_t wr = (uint8_t)(row + OVERLAY_FIRST_ROW);
            uint8_t meta = cells[(uint16_t)(wr >> 1) * w + wx];
            uint8_t q = (uint8_t)((meta << 2) | ((wr & 1) << 1) | odd);
            put_cell(screen_col, row, maco_meta_tile[q], maco_meta_pal[q]);
        }
    }
    (void)offset;
    (void)tiles;
    (void)pals;
}

static void fill_ring(int16_t first)
{
    uint8_t j;
    uint8_t col;
    int16_t wc;
    for (j = 0; j < RING_COLS; ++j) {
        wc = (int16_t)(first + j);
        col = (uint8_t)(wc & (RING_COLS - 1));
        write_column(wc, col);
    }
}

void maco_draw_text(MACO_TEXT text, int16_t x, int16_t y)
{
    if (!text || text_count == 10) return;
    texts[text_count].text = text;
    texts[text_count].value = 0;
    texts[text_count].x = x;
    texts[text_count].y = y;
    texts[text_count].is_int = 0;
    text_count++;
}

void maco_draw_int(int16_t value, int16_t x, int16_t y)
{
    if (text_count == 10) return;
    texts[text_count].text = 0;
    texts[text_count].value = value;
    texts[text_count].x = x;
    texts[text_count].y = y;
    texts[text_count].is_int = 1;
    text_count++;
}

static uint8_t text_length(Text *t)
{
    uint8_t n;
    if (t->is_int) {
        uint16_t v;
        v = (uint16_t)(t->value < 0 ? -t->value : t->value);
        n = 1;
        while (v >= 10u) { v /= 10u; n++; }
        if (t->value < 0) n++;
        return n;
    }
    n = 0;
    while (t->text && t->text[n]) n++;
    return n;
}

static uint8_t text_row(Text *t)
{
    int16_t y = t->y;
    if (y >= MACO_CAM_Y) y = (int16_t)(y - MACO_CAM_Y);
    return y < 0 ? 0 : (uint8_t)(y >> 3);
}

static void erase_texts(void)
{
    uint8_t i, j, col, row, length;
    for (i = 0; i < shown_count; ++i) {
        col = shown[i].x < 0 ? 0 : (uint8_t)(shown[i].x >> 3);
        row = text_row(&shown[i]);
        if (row >= CELL_H) continue;
        length = text_length(&shown[i]);
        for (j = 0; j < length && col < CELL_W; ++j, ++col)
            put_cell2(col, row, 0, 0);
    }
}

static void draw_texts(void)
{
    uint8_t i;
    erase_texts();
    for (i = 0; i < text_count; ++i) {
        Text *t;
        uint8_t col, row;
        const char *s;
        t = &texts[i];
        col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        row = text_row(t);
        s = t->text;
        if (row >= CELL_H) { shown[i] = *t; continue; }
        if (t->is_int) {
            uint16_t v;
            uint8_t n;
            v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            n = 6;
            text_digits[6] = 0;
            do { text_digits[--n] = (char)('0' + v % 10u); v /= 10u; } while (v);
            if (t->value < 0) text_digits[--n] = '-';
            s = &text_digits[n];
        }
        while (s && *s && col < CELL_W) {
            uint8_t c;
            c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_cell2(col, row,
                      (uint16_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST),
                      MACO_FONT_PALETTE);
            col++;
        }
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

static void apply_palette(void)
{
    uint16_t i;
    const uint16_t *src;
    src = maco_bg_fade + (uint16_t)fade_level * MACO_BG_FADE_STRIDE;
    for (i = 0; i < MACO_BG_FADE_STRIDE; ++i) HW_PAL_SCR1[i] = src[i];
    for (i = 0; i < MACO_BG_FADE_STRIDE; ++i) HW_PAL_SCR2[i] = src[i];
    src = maco_spr_fade + (uint16_t)fade_level * MACO_SPR_FADE_STRIDE;
    for (i = 0; i < MACO_SPR_FADE_STRIDE; ++i) HW_PAL_SPR[i] = src[i];
    HW_PAL_BG = maco_bg_fade[(uint16_t)fade_level * MACO_BG_FADE_STRIDE];
}

void maco_fade(uint8_t fade_in, uint16_t frames)
{
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    apply_palette();
    text_force = 1;
}

void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

static void sound_start(void)
{
    uint16_t i;
    /* Hold both CPUs while the driver is written, and start from a known
     * command queue: the BIOS leaves its own data in the shared Z80 RAM. */
    HW_SOUNDCPU_CTRL = 0xAAAAu;
    SND_COUNT = 0;
    for (i = 0; i < SND_MAX * 3u; ++i) SND_BUF[i] = 0;
    for (i = 0; i < sizeof(z80_driver); ++i) HW_Z80_RAM[i] = z80_driver[i];
    HW_SOUNDCPU_CTRL = 0x5555u;
}

static uint8_t psg_command(uint8_t reg, uint16_t period, uint8_t attn)
{
    uint8_t count, base;
    count = SND_COUNT;
    if (count >= SND_MAX) return 0;
    /* SND_BUF is the first command slot: base is relative to it, not to the
     * 0x7000 window.  The old base also added 4 and moved slot 4 over the
     * driver code at 0x7013. */
    base = (uint8_t)((uint16_t)count * 3u);
    SND_BUF[base] = (uint8_t)(0x80u | (uint8_t)(reg << 5) | (uint8_t)(period & 15u));
    SND_BUF[base + 1] = (uint8_t)((period >> 4) & 0x3Fu);
    SND_BUF[base + 2] = (uint8_t)(0x90u | (uint8_t)(reg << 5) | (attn & 15u));
    SND_COUNT = (uint8_t)(count + 1u);
    return 1;
}

static void sound_silence(uint8_t reg)
{
    psg_command(reg, 0, 15);
}

void maco_play_music(uint8_t id)
{
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1;
    music_pos = 0;
    music_left = maco_music_frames[0];
    psg_command(0, maco_music_period[0], 0);
}

void maco_stop_music(void)
{
    music_on = 0;
    sound_silence(0);
}

void maco_stop_sound_effects(void)
{
    sfx_on = 0;
    sound_silence(1);
}

void plat_stop_music_if(uint8_t id)
{
    if (id == MACO_MUSIC_ID) maco_stop_music();
}

void maco_play_sound(uint8_t id)
{
    if (id != MACO_SFX_ID) return;
    sfx_on = 1;
    sfx_pos = 0;
    sfx_left = maco_sfx_frames[0];
    psg_command(1, maco_sfx_period[0], 0);
}

static void audio_tick(void)
{
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        psg_command(0, maco_music_period[music_pos], 0);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) {
            sfx_on = 0;
            sound_silence(1);
        } else {
            sfx_left = maco_sfx_frames[sfx_pos];
            psg_command(1, maco_sfx_period[sfx_pos], 0);
        }
    }
}

void plat_init(void)
{
    uint16_t i;
    volatile uint8_t *dst;
    __asm(" di");
    for (i = 0; i < 18; ++i) VECTORS[i] = isr_none;
    VECTORS[VECTOR_VBLANK] = isr_vblank;
    __asm(" ei");

    HW_USR_ANSWER &= (uint8_t)0x9F;
    HW_WIN_X = 0;
    HW_WIN_Y = 0;
    HW_WIN_W = 160;
    HW_WIN_H = 152;
    HW_SCR_PRIO |= 0x80;                    /* SCR2 (HUD) in front of SCR1 */
    HW_SCR1_OFS_X = 0;
    HW_SCR1_OFS_Y = 0;
    HW_SCR2_OFS_X = 0;
    HW_SCR2_OFS_Y = 0;
    HW_SPR_OFS_X = 0;
    HW_SPR_OFS_Y = 0;
    HW_BG_CTL = 0x80;

    for (i = 0; i < 8; ++i) HW_TILE_DATA[i] = 0;
    for (i = 0; i < 32u * 32u; ++i) HW_SCR1_MAP[i] = 0;
    for (i = 0; i < 32u * 32u; ++i) HW_SCR2_MAP[i] = 0;
    for (i = 0; i < 64u * 4u; ++i) HW_SPR_VRAM[i] = 0;
    for (i = 0; i < 64; ++i) HW_SPR_PAL_IDX[i] = 0;

    dst = (uint8_t *)0xA000;
    for (i = 0; i < (uint16_t)MACO_BG_TILE_COUNT * 16u; ++i)
        dst[i] = maco_bg_tiles[i];
    dst = (uint8_t *)(0xA000u + (uint16_t)MACO_SPRITE_TILE_BASE * 16u);
    for (i = 0; i < (uint16_t)MACO_SPRITE_TILE_COUNT * 16u; ++i)
        dst[i] = maco_sprite_tiles[i];

    loaded_level = 0xFF;
    loaded_first = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    sprite_count = 0;
    script_pending = 0;
    music_on = sfx_on = 0;
    apply_palette();
    sound_start();
    sound_silence(0);
    sound_silence(1);
    sound_silence(2);
    sound_silence(3);
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y)
{
    const uint8_t *map;
    uint16_t w;
    if (level >= MACO_MAP_COUNT) return 0;
    w = ngpc_map_w(level);
    if (x < 0 || x >= (int16_t)(w << 4) || y >= 240) return 1;
    if (y < 0) return 0;
    map = map_image(level);
    return maco_meta_solid[map[(uint16_t)(y >> 4) * w + (uint16_t)(x >> 4)]];
}

void plat_begin_frame(void)
{
    text_count = 0;
    sprite_count = 0;
    script_pending = 0;
}

static void put_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip)
{
    uint8_t slot, pal, q, n;
    uint16_t base;
    int16_t sx, sy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    if (sprite_count >= NGPC_SPRITE_MAX) return;
    base = maco_sprite_base[slot];
    pal = maco_sprite_pal[slot];
    sx = x - 8;
    sy = y - 8;
    n = (uint8_t)(sprite_count * 4u);
    sprite_count++;
    for (q = 0; q < 4; ++q) {
        uint16_t tile, flags;
        uint8_t qx, qy;
        uint16_t index;
        qx = (q & 2) ? 8 : 0;
        qy = (q & 1) ? 8 : 0;
        if (flip) qx = (uint8_t)(8 - qx);
        index = (uint16_t)n + q;
        tile = (uint16_t)(MACO_SPRITE_TILE_BASE + base + q);
        flags = (uint16_t)(3u << 3);
        if (flip) flags |= 0x80u;
        if (tile & 0x100u) flags |= 1u;
        HW_SPR_VRAM[index * 4u] = (uint8_t)(tile & 0xFFu);
        HW_SPR_VRAM[index * 4u + 1u] = (uint8_t)flags;
        HW_SPR_VRAM[index * 4u + 2u] = (uint8_t)(sx + qx);
        HW_SPR_VRAM[index * 4u + 3u] = (uint8_t)(sy + qy);
        HW_SPR_PAL_IDX[index] = pal;
    }
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip)
{
    uint8_t n;
    /* Script sprites (HUD, formation) are queued and flushed after entity
       sprites, so player/enemy shots always get OAM slots even on a busy
       frame. */
    if (maco_script_sprites != 0) {
        n = script_pending;
        if (n < NGPC_SCRIPT_QUEUE) {
            script_graph[n] = graph;
            script_flip[n] = flip;
            script_x[n] = x;
            script_y[n] = y;
            script_pending = (uint8_t)(n + 1u);
        }
        return;
    }
    put_sprite(graph, x, y, flip);
}

static void flush_script_sprites(void)
{
    uint8_t i;
    for (i = 0; i < script_pending; ++i)
        put_sprite(script_graph[i], script_x[i], script_y[i], script_flip[i]);
}

static void finish_sprites(void)
{
    uint8_t i;
    for (i = (uint8_t)(sprite_count * 4u); i < 64; ++i) {
        HW_SPR_VRAM[(uint16_t)i * 4u + 1u] = 0;
        HW_SPR_VRAM[(uint16_t)i * 4u + 3u] = OFFSCREEN_Y;
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x)
{
    uint8_t level, text_changed, i;
    int16_t first, wc;
    if (!tiled) {
        level = 0xFF;
        scroll_x = 0;
    } else {
        level = maco_platform_level;
        if (level >= MACO_MAP_COUNT) level = 0xFF;
    }
    first = (int16_t)(scroll_x >> 3);
    if (first < 0) first = 0;
    {
        /* Last 8 px column that still fills the 160 px (20-cell) view: 60 on
         * a 40-column map, as before, and further on wide maps instead of
         * freezing the scroll at 480 px. */
        uint16_t map_w = ngpc_map_w(level < MACO_MAP_COUNT ? level : 0);
        int16_t max_first = (int16_t)(map_w << 1) - 20;
        if (first > max_first) first = max_first;
#ifdef MACO_WIDE_MAPS
        if (level < MACO_MAP_COUNT) maco_world_width = (int16_t)(map_w << 4);
#endif
    }

    text_changed = text_force || text_count != shown_count;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a, *b;
        a = &texts[i];
        b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }

    if (level != loaded_level) {
        loaded_level = level;
        loaded_first = -1;
    }
    if (level < MACO_MAP_COUNT) {
        if (loaded_first < 0 || first > loaded_first + 1 || first < loaded_first - 1) {
            fill_ring(first);
        } else if (first == loaded_first + 1) {
            wc = (int16_t)(first + CELL_W - 1);
            write_column(wc, (uint8_t)(wc & (RING_COLS - 1)));
        } else if (first == loaded_first - 1) {
            write_column(first, (uint8_t)(first & (RING_COLS - 1)));
        }
        /* The ring covers 256 pixels; the low three bits give per-pixel
         * smoothness while the high bits select the ring's first column. */
        HW_SCR1_OFS_X = (uint8_t)(((uint16_t)(first & (RING_COLS - 1)) << 3) |
                                  (uint8_t)(scroll_x & 7));
        HW_SCR1_OFS_Y = 0;
        loaded_first = first;
    } else if (loaded_first < 0) {
        fill_ring(first);
        HW_SCR1_OFS_X = 0;
        HW_SCR1_OFS_Y = 0;
        loaded_first = first;
    }

    if (text_changed) draw_texts();
    text_force = 0;

    flush_script_sprites();
    finish_sprites();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palette();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();

    if (HW_USR_SHUTDOWN) {
        bios_shutdown();
        for (;;) { }
    }

    vbl_flag = 0;
    while (!vbl_flag) { }
    {
        uint8_t pad, next;
        pad = HW_JOYPAD;
        next = 0;
        if (pad & PAD_LEFT) next |= 1;
        if (pad & PAD_RIGHT) next |= 2;
        if (pad & PAD_UP) next |= 4;
        if (pad & PAD_DOWN) next |= 8;
        if (pad & PAD_A) next |= 16;
        if (pad & PAD_B) next |= 32;
        if (pad & PAD_OPTION) next |= 64;
        maco_pressed = next & (uint8_t)~maco_keys;
        maco_keys = next;
    }
}

void plat_clear_scene(void)
{
    loaded_level = 0xFF;
    loaded_first = -1;
}

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

/* Hardware capability hooks (NGPC: dual-layer SCR1/SCR2 scroll, K2GE window, T6W28 pan). */
void maco_ngpc_set_audio_pan(int16_t handle, int16_t pan)
{
    int16_t p = pan < -100 ? -100 : pan > 100 ? 100 : pan;
    uint8_t att_l = (uint8_t)(p > 0 ? (p * 15 / 100) : 0);
    uint8_t att_r = (uint8_t)(p < 0 ? ((-p) * 15 / 100) : 0);
    (void)handle;
    /* T6W28 dual PSG ports: 0x4000 right / 0x4001 left channel 0 volume. */
    *(volatile uint8_t *)0x4000u = (uint8_t)(0x90u | (att_r & 0x0Fu));
    *(volatile uint8_t *)0x4001u = (uint8_t)(0x90u | (att_l & 0x0Fu));
}
void maco_ngpc_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy)
{
    if (layer == 0) {
        HW_SCR1_OFS_X = (uint8_t)sx;
        HW_SCR1_OFS_Y = (uint8_t)sy;
    } else if (layer == 1) {
        HW_SCR2_OFS_X = (uint8_t)sx;
        HW_SCR2_OFS_Y = (uint8_t)sy;
    }
}
void maco_ngpc_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2)
{
    if (x2 > x1 && y2 > y1) {
        uint8_t wx = (uint8_t)(x1 < 0 ? 0 : x1 > 160 ? 160 : x1);
        uint8_t wy = (uint8_t)(y1 < 0 ? 0 : y1 > 152 ? 152 : y1);
        uint8_t ww = (uint8_t)((x2 - x1) > 160 ? 160 : (x2 - x1));
        uint8_t wh = (uint8_t)((y2 - y1) > 152 ? 152 : (y2 - y1));
        HW_WIN_X = wx; HW_WIN_Y = wy; HW_WIN_W = ww; HW_WIN_H = wh;
    } else {
        HW_WIN_X = 0; HW_WIN_Y = 0; HW_WIN_W = 160; HW_WIN_H = 152;
    }
}

void main(void) { maco_run(); }
