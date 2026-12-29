/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* cc65 platform layer for the native PC Engine port (HuC6280 + HuC6270 VDC).
 *
 * 256x224 display. The 128x32 BAT holds the whole 640x240 level, so there is
 * no column streaming: scrolling is a register write. BYR is fixed at 16 so
 * screen line 16 shows world line 32; the top 16 lines show BAT rows 2-3,
 * which hold the HUD text and are displayed with BXR = 0 (see pce_irq.s).
 *
 * VRAM (words): BAT 0000-0FFF, BG tiles 1000, sprite patterns 2000, SAT 7F00.
 */
#include <stdint.h>
#include <string.h>
#include <pce.h>
#include <joystick.h>
#include "maco_rt.h"
#include "maco_assets.h"

/* The fixed 32 KiB HuCard window (ROM) is tight for large games. Bank 4 is
   permanently mapped at MPR2 ($4000-$5FFF) by the startup constructor, so
   platform code can live in the ROM2 area next to RODATA. */
#ifdef __CC65__
#pragma code-name(push, "ROM2CODE")
#endif

#define VDC_SEL (*(volatile uint8_t *)0x0200)
#define VDC_LO (*(volatile uint8_t *)0x0202)
#define VDC_HI (*(volatile uint8_t *)0x0203)
#define VCE_CTRL (*(volatile uint8_t *)0x0400)
#define VCE_ADDR_LO (*(volatile uint8_t *)0x0402)
#define VCE_ADDR_HI (*(volatile uint8_t *)0x0403)
#define VCE_DATA_LO (*(volatile uint8_t *)0x0404)
#define VCE_DATA_HI (*(volatile uint8_t *)0x0405)
#define PSG_CH (*(volatile uint8_t *)0x0800)
#define PSG_MAIN (*(volatile uint8_t *)0x0801)
#define PSG_LO (*(volatile uint8_t *)0x0802)
#define PSG_HI (*(volatile uint8_t *)0x0803)
#define PSG_CTRL (*(volatile uint8_t *)0x0804)
#define PSG_PAN (*(volatile uint8_t *)0x0805)
#define PSG_WAVE (*(volatile uint8_t *)0x0806)

#define VRAM_TILES 0x1000u
#define VRAM_SPRITES 0x2000u
#define VRAM_SAT 0x7F00u
#define BAT_WIDTH 128
#ifndef MACO_MAP_WIDTH
#define MACO_MAP_WIDTH 40
#endif
#define PCE_TILES_PER_ROW (MACO_MAP_WIDTH * 2)
#define TEXT_COLS 32
#define TEXT_ROWS 28
#define HUD_BAT_ROW 2
#define FIRST_WORLD_ROW (MACO_CAM_Y / 8 + 2)
#define MAX_TEXTS 12
#define TILE(n) ((uint16_t)((VRAM_TILES >> 4) + (n)))

extern uint16_t pce_level_x;
extern uint8_t pce_vdc_reg;
extern void __fastcall__ pce_set_bank(uint8_t bank);

#ifdef MACO_PCE_BANKED
/* The banked generator stores large arrays in 8 KiB HuCard banks 4..127,
   mapped at $6000-$7FFF. Only data lives there; all code stays in the fixed
   image so an interrupt can never switch code out from under the CPU. */
#define PCE_WINDOW ((const uint8_t *)0x6000)
static const uint8_t *pce_data(const PceBlob *blob) {
    pce_set_bank(blob->bank);
    return PCE_WINDOW + blob->offset;
}
#endif

typedef struct {
    const char *text;
    int16_t value, x, y;
    uint8_t row, column, is_int, length;
} TextDraw;

static TextDraw texts[MAX_TEXTS], shown[MAX_TEXTS];
static TextDraw *next_text, *next_shown;
static uint8_t text_base_col[MAX_TEXTS];
static uint8_t text_count, shown_count, text_force, text_changed;
static uint8_t keys, previous_keys, pressed_keys;
static uint16_t sat[64 * 4];
static uint8_t sprite_count, sprites_used;
static uint8_t loaded_level;
static int16_t cam_x;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t spr_pattern[MACO_SPRITE_ID_MAX + 1];
#ifndef MACO_PCE_BANKED
#endif

/* ---- VDC access ----------------------------------------------------------- */
static void vdc_select(uint8_t reg) {
    pce_vdc_reg = reg;
    VDC_SEL = reg;
}

static void vdc_set(uint8_t reg, uint16_t value) {
    vdc_select(reg);
    VDC_LO = (uint8_t)value;
    VDC_HI = (uint8_t)(value >> 8);
}

static void vram_seek(uint16_t address) {
    vdc_set(0, address);
    vdc_select(2);
}

static void vram_put(uint16_t value) {
    VDC_LO = (uint8_t)value;
    VDC_HI = (uint8_t)(value >> 8);
}

static void vram_copy(uint16_t address, const uint8_t *data, uint16_t bytes) {
    vram_seek(address);
    for (; bytes; bytes -= 2, data += 2) {
        VDC_LO = data[0];
        VDC_HI = data[1];
    }
}

#ifdef MACO_PCE_BANKED
static void upload_banked_chunks(uint16_t address, const PceBlob *chunks, uint8_t count) {
    uint16_t byte_offset = 0;
    uint8_t index;
    for (index = 0; index < count; ++index) {
        pce_set_bank(chunks[index].bank);
        vram_copy((uint16_t)(address + (byte_offset >> 1)),
                  PCE_WINDOW + chunks[index].offset, chunks[index].length);
        byte_offset += chunks[index].length;
    }
}
#endif

static void bat_put(uint8_t col, uint8_t row, uint16_t entry) {
    vram_seek((uint16_t)row * BAT_WIDTH + col);
    vram_put(entry);
}

/* ---- palettes and fades ---------------------------------------------------- */
static void apply_palettes(void) {
    const uint16_t *bg = maco_bg_fade + (uint16_t)fade_level * MACO_BG_FADE_STRIDE;
    const uint16_t *spr = maco_spr_fade + (uint16_t)fade_level * MACO_SPR_FADE_STRIDE;
    uint8_t i;
    VCE_ADDR_LO = 0; VCE_ADDR_HI = 0;
    for (i = 0; i < 16; ++i) { VCE_DATA_LO = (uint8_t)bg[i]; VCE_DATA_HI = (uint8_t)(bg[i] >> 8); }
    VCE_ADDR_LO = 0; VCE_ADDR_HI = 1;
    for (i = 0; i < 16; ++i) { VCE_DATA_LO = (uint8_t)spr[i]; VCE_DATA_HI = (uint8_t)(spr[i] >> 8); }
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
}

void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* ---- audio: square waves on PSG channels 0 (music) and 1 (effects) -------- */
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;

static void tone(uint8_t channel, uint16_t period) {
    PSG_CH = channel;
    if (!period) { PSG_CTRL = 0x80; return; }
    PSG_LO = (uint8_t)period;
    PSG_HI = (uint8_t)(period >> 8) & 0x0F;
    PSG_CTRL = channel ? 0x9F : 0x98;
}

static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos >= MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos >= MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); }
    }
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    tone(0, maco_music_period[0]);
}

void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }

void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    tone(1, maco_sfx_period[0]);
}

static void init_psg(void) {
    uint8_t ch, i;
    PSG_MAIN = 0xFF;
    for (ch = 0; ch < 6; ++ch) {
        PSG_CH = ch;
        PSG_CTRL = 0x00;               /* off, reset the waveform index */
        PSG_PAN = 0xFF;
        if (ch < 2)
            for (i = 0; i < 32; ++i) PSG_WAVE = i < 16 ? 0x1F : 0x00;
        PSG_CTRL = 0x80;
    }
}

/* ---- level ------------------------------------------------------------------ */
static uint8_t level_tile(int16_t wc, uint8_t wr) {
    if (loaded_level == 0xFF || wc < 0 || wc >= PCE_TILES_PER_ROW || wr < FIRST_WORLD_ROW) return 0;
#ifdef MACO_PCE_BANKED
    {
        uint8_t lvl = loaded_level < MACO_PCE_MAP_COUNT ? loaded_level : 0;
        const PceBlob *column = &maco_pce_col[lvl];
        return pce_data(column)[(uint16_t)wc * MACO_COL_ROWS + (wr - FIRST_WORLD_ROW)];
    }
#else
    {
        uint8_t lvl = loaded_level < MACO_MAP_COUNT ? loaded_level : 0;
        uint8_t meta = maco_level_maps[lvl][(wr >> 1) * MACO_MAP_WIDTH + (uint8_t)(wc >> 1)];
        return maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
    }
#endif
}

/* Writes every level row into the BAT (rows FIRST_WORLD_ROW..29). */
static void load_level(void) {
    uint8_t wr, wc;
#ifdef MACO_PCE_BANKED
    const uint8_t *column_base = 0;
    if (loaded_level != 0xFF)
        column_base = pce_data(&maco_pce_col[loaded_level < MACO_PCE_MAP_COUNT ? loaded_level : 0]);
#elif !defined(MACO_COMPACT_MAPS)
    const uint8_t *column;
#endif
    vdc_set(5, 0x0000);                      /* display and interrupts off */
    for (wr = FIRST_WORLD_ROW; wr < 30; ++wr) {
        vram_seek((uint16_t)wr * BAT_WIDTH);
        if (loaded_level == 0xFF) {
            for (wc = 0; wc < PCE_TILES_PER_ROW; ++wc) vram_put(TILE(0));
        } else {
#ifdef MACO_PCE_BANKED
            const uint8_t *column = column_base + (wr - FIRST_WORLD_ROW);
            for (wc = 0; wc < PCE_TILES_PER_ROW; ++wc, column += MACO_COL_ROWS) vram_put(TILE(*column));
#else
            uint8_t lvl = loaded_level < MACO_MAP_COUNT ? loaded_level : 0;
            const uint8_t *cells = maco_level_maps[lvl];
            uint16_t row_off = (uint16_t)(wr >> 1) * MACO_MAP_WIDTH;
            uint8_t r_odd = (uint8_t)((wr & 1) << 1);
            for (wc = 0; wc < PCE_TILES_PER_ROW; ++wc) {
                uint8_t meta = cells[row_off + (uint8_t)(wc >> 1)];
                vram_put(TILE(maco_meta_tile[(meta << 2) | r_odd | (uint8_t)(wc & 1)]));
            }
#endif
        }
    }
    text_force = 1;
    vdc_set(5, 0x00CC);
}

void plat_init(void) {
    uint16_t i;
    uint8_t g, slot;
    (void)maco_map_widths;                    /* PCE uses the uniform MACO_MAP_WIDTH */
    vdc_set(5, 0x0000);
    VCE_CTRL = 0x00;                          /* 5.37 MHz dot clock: 256 px */
    vdc_set(10, 0x0202); vdc_set(11, 0x041F);  /* horizontal: 32 tiles */
    vdc_set(12, 0x1702); vdc_set(13, 0x00DF); vdc_set(14, 0x000C); /* 224 lines */
    vdc_set(9, 0x0020);                       /* 128x32 BAT */
    vdc_set(7, 0); vdc_set(8, MACO_CAM_Y);
    vdc_set(6, 64 + 16);                      /* raster interrupt at line 16 */
    vdc_set(15, 0x0010);                      /* auto SATB DMA every frame */
    vdc_set(19, VRAM_SAT);
    vram_seek(0);
    for (i = 0; i < BAT_WIDTH * 32; ++i) vram_put(TILE(0));
#ifdef MACO_PCE_BANKED
    upload_banked_chunks(VRAM_TILES, maco_pce_bg_chunks, MACO_PCE_BG_CHUNK_COUNT);
    upload_banked_chunks(VRAM_SPRITES, maco_pce_sprite_chunks, MACO_PCE_SPRITE_CHUNK_COUNT);
#else
    vram_copy(VRAM_TILES, maco_bg_tiles, MACO_BG_TILE_COUNT * MACO_BG_TILE_BYTES);
    vram_copy(VRAM_SPRITES, maco_sprite_tiles, MACO_SPRITE_TILE_COUNT * MACO_SPRITE_TILE_BYTES);
#endif
    memset(sat, 0, sizeof(sat));
    vram_copy(VRAM_SAT, (const uint8_t *)sat, sizeof(sat));
    for (g = 0; g <= MACO_SPRITE_ID_MAX; ++g) {
        slot = maco_sprite_slot[g];
        spr_pattern[g] = slot;
    }
    text_count = shown_count = text_force = text_changed = 0;
    keys = previous_keys = pressed_keys = 0;
    sprite_count = sprites_used = 0;
    loaded_level = 0xFF;
    cam_x = 0;
    pce_level_x = 0;
    music_on = sfx_on = 0;
    fade_level = fade_target = 8;
    fade_count = 0;
    apply_palettes();
    init_psg();
    joy_install(joy_static_stddrv);
    vdc_set(5, 0x00CC);                       /* BG + sprites, VBlank + raster IRQ */
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    const uint8_t *cells;
    if (x < 0 || x >= MACO_MAP_WIDTH * 16 || y >= 240) return 1;
    if (y < 0) return 0;
#ifdef MACO_PCE_BANKED
    cells = pce_data(&maco_pce_map[level < MACO_PCE_MAP_COUNT ? level : 0]);
#else
    cells = maco_level_maps[level < MACO_MAP_COUNT ? level : 0];
#endif
    return maco_meta_solid[cells[(uint8_t)(y >> 4) * MACO_MAP_WIDTH + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) {
    text_count = 0;
    next_text = texts;
    next_shown = shown;
    sprite_count = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint16_t *entry;
    uint8_t slot;
    if (graph > MACO_SPRITE_ID_MAX || (slot = spr_pattern[graph]) == 0xFF || sprite_count >= 64) return;
    if (x <= -8 || x >= MACO_VIEW_W + 8 || y <= -8 || y >= MACO_VIEW_H + 8) return;
    entry = &sat[sprite_count << 2];
    sprite_count++;
    entry[0] = (uint16_t)(y - 8 + 64);
    entry[1] = (uint16_t)(x - 8 + 32);
    entry[2] = (uint16_t)((VRAM_SPRITES >> 5) + ((uint16_t)maco_sprite_base[slot] << 1));
    entry[3] = (flip ? 0x0880 : 0x0080) | maco_sprite_pal[slot];
}

static uint8_t text_col(int16_t x) {
    int16_t c = x < 0 ? 0 : (int16_t)(x / 8);
    if (c >= TEXT_COLS) return TEXT_COLS - 1;
    return (uint8_t)c;
}

static uint8_t text_row(int16_t y) {
    int16_t r = y < 0 ? 0 : (int16_t)(y / 8);
    if (r >= TEXT_ROWS) return TEXT_ROWS - 1;
    return (uint8_t)r;
}

static void queue_text(const char *text, int16_t value, uint8_t is_int, int16_t x, int16_t y) {
    TextDraw *t = next_text, *old = next_shown;
    if (text_count >= MAX_TEXTS) return;
    if (text_count >= shown_count || old->text != text || old->value != value ||
        old->x != x || old->y != y || old->is_int != is_int)
        text_changed = 1;
    text_count++;
    next_text = t + 1;
    next_shown = old + 1;
    t->text = text; t->value = value; t->is_int = is_int; t->x = x; t->y = y;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) { if (text) queue_text(text, 0, 0, x, y); }
void maco_draw_int(int16_t value, int16_t x, int16_t y) { queue_text(0, value, 1, x, y); }

/* Screen row -> BAT row: HUD rows 0-1 live in BAT rows 2-3, others follow BYR. */
static uint8_t bat_row(uint8_t row) {
    return (uint8_t)(row + HUD_BAT_ROW);
}

static void restore_cell(uint8_t row, int16_t wc) {
    if (row < 2) { bat_put((uint8_t)wc, bat_row(row), TILE(0)); return; }
    bat_put((uint8_t)wc, bat_row(row), TILE(level_tile(wc, bat_row(row))));
}

static void write_text(TextDraw *t, uint8_t base) {
    char digits[7];
    const char *s = t->text;
    uint8_t col = t->column, length = 0, c;
    if (t->is_int) {
        uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
        uint8_t n = 6;
        digits[6] = 0;
        do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
        if (t->value < 0) digits[--n] = '-';
        s = &digits[n];
    }
    vram_seek((uint16_t)bat_row(t->row) * BAT_WIDTH + base + col);
    while (*s && col < TEXT_COLS) {
        c = (uint8_t)*s++;
        if (c >= 'a' && c <= 'z') c -= 32;
        if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
        vram_put(TILE(MACO_FONT_BASE + c - MACO_FONT_FIRST));
        col++; length++;
    }
    t->length = length;
}

static void commit_text(void) {
    uint8_t i, j;
    if (text_count == shown_count && !text_force && !text_changed) return;
    text_force = 0;
    text_changed = 0;
    for (i = 0; i < shown_count; i++)
        for (j = 0; j < shown[i].length; j++)
            restore_cell(shown[i].row, (int16_t)(text_base_col[i] + shown[i].column + j));
    for (i = 0; i < text_count; i++) {
        texts[i].column = text_col(texts[i].x);
        texts[i].row = text_row(texts[i].y);
        text_base_col[i] = texts[i].row < 2 ? 0 : (uint8_t)(cam_x >> 3);
        write_text(&texts[i], text_base_col[i]);
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

void plat_clear_scene(void) {}

void plat_end_frame(uint8_t has_tiled, int16_t scroll_x) {
    uint8_t i, level = has_tiled ? maco_platform_level : 0xFF;
    uint8_t joy;
    if (has_tiled) maco_world_width = (int16_t)(MACO_MAP_WIDTH << 4);
    for (i = sprite_count; i < sprites_used; ++i) sat[i << 2] = 0;
    waitvsync();
    /* Vertical blank: upload the sprite table (DMA'd to the VDC next frame). */
    vram_copy(VRAM_SAT, (const uint8_t *)sat, (uint16_t)(sprite_count > sprites_used ? sprite_count : sprites_used) << 3);
    sprites_used = sprite_count;
    if (level != loaded_level) {
        loaded_level = level;
        load_level();
    }
    cam_x = has_tiled ? scroll_x : 0;
    pce_level_x = (uint16_t)cam_x;
    commit_text();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palettes();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    joy = joy_read(JOY_1);
    previous_keys = keys;
    keys = joy;
    pressed_keys = keys & ~previous_keys;
}

static uint8_t key_mask(uint8_t key) {
    switch (key) {
        case 0: return JOY_LEFT_MASK;
        case 1: return JOY_RIGHT_MASK;
        case 2: return JOY_UP_MASK;
        case 3: return JOY_DOWN_MASK;
        case 4: return JOY_BTN_I_MASK;
        case 5: return JOY_BTN_II_MASK;
        case 6: return JOY_RUN_MASK;
        case 7: return JOY_SELECT_MASK;
        default: return 0;
    }
}

uint8_t maco_key_down(uint8_t key) { return (keys & key_mask(key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return (pressed_keys & key_mask(key)) != 0; }
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

/* Hardware capability hooks (PC Engine: HuC6270 VDC scroll, RCR raster IRQ & PSG stereo pan). */
static uint8_t pce_hdma_type;
static int16_t pce_hdma_p1, pce_hdma_p2;
void maco_pce_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    pce_hdma_type = type;
    pce_hdma_p1 = p1;
    pce_hdma_p2 = p2;
    if (type == 4 && p1 > 0 && p1 < 240) {
        /* HuC6270 RCR (reg 6): scanline compare offset is +64. */
        vdc_set(6, (uint16_t)(64 + p1));
        vdc_set(7, (uint16_t)p2);
    } else if (type == 1 && p1 > 0) {
        static const int8_t sin16[16] = {0, 2, 4, 5, 6, 5, 4, 2, 0, -2, -4, -5, -6, -5, -4, -2};
        static uint8_t wave_step;
        wave_step = (uint8_t)(wave_step + (p2 ? (uint8_t)p2 : 1u));
        vdc_set(7, (uint16_t)(pce_level_x + (int16_t)((sin16[wave_step & 15u] * p1) >> 2)));
    } else if (type == 0) {
        vdc_set(6, 0);
    }
}
void maco_pce_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    (void)layer;
    vdc_set(7, (uint16_t)sx);
    vdc_set(8, (uint16_t)sy);
}
void maco_pce_set_audio_pan(int16_t handle, int16_t pan) {
    int16_t p = pan < -100 ? -100 : pan > 100 ? 100 : pan;
    uint8_t l = (uint8_t)((100 - p) * 15 / 200);
    uint8_t r = (uint8_t)((100 + p) * 15 / 200);
    (void)handle;
    PSG_CH = 0;
    PSG_PAN = (uint8_t)((l << 4) | r);
}

int main(void) {
    maco_run();
    return 0;
}

#ifdef __CC65__
#pragma code-name(pop)
#endif
