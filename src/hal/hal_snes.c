/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "hal_gfx.h"
#include <snes.h>
#include <string.h>
#include "game_snes_gfx.h"
#include "game_snes_map.h"
#include "game_snes_bg.h"
#include "game_snes_audio.h"

#ifdef MACONDO_FX_ENABLE
#include "../fx/fx_hal.h"
#endif

#define HAL_AUDIO_SOUND 2
#define HAL_AUDIO_MUSIC 6
#define HAL_AUDIO_MAX MACONDO_SNES_AUDIO_COUNT

static u8 oam_index;
#define SNES_OAM_ENTRIES 128
#define SNES_SPRITES_PER_LINE 17
static u16 sprite_queue_tile[SNES_OAM_ENTRIES];
static s16 sprite_queue_x[SNES_OAM_ENTRIES];
static s16 sprite_queue_y[SNES_OAM_ENTRIES];
static u8 sprite_queue_flip[SNES_OAM_ENTRIES];
static u8 sprite_queue_count;
static bool sprite_queue_flushed;
static u8 sprite_rotation;
static bool scroll_active;
static u8 scroll_type;
static u16 scroll_id;
static s16 scroll_speed_x, scroll_speed_y;
static u16 scroll_bg_x, scroll_bg_y;   /* BG1 hardware offsets, wrap natively at 256 */
static s16 scroll_map_x;                /* VM pixels, wrapped to the map width */
static u8 audio_loaded[HAL_AUDIO_MAX];
static u8 audio_slots[HAL_AUDIO_MAX];
static brrsamples audio_samples[HAL_AUDIO_MAX];
static bool audio_ready;
static uint16_t active_background = 0xFFFFu;
static bool background_visible;
static uint16_t active_music = 0xFFFFu;
static int16_t music_handle;
static uint16_t music_handle_sequence;
static u16 fade_color;
static u8 text_map_dirty;
static u8 current_text_flags[128];
static u16 previous_text_cells[32 * 32];
static u16 current_text_cells[32 * 32];
static u16 previous_text_count;
static u16 current_text_count;
static u8 snes_font_tiles[128 * 32];
static u16 snes_text_map[32 * 32];
static const u16 snes_font_palette[16] = {
    0x0000, 0x7FFF, 0x0000, 0x0000,
    0x0000, 0x0000, 0x0000, 0x0000,
    0x0000, 0x0000, 0x0000, 0x0000,
    0x0000, 0x0000, 0x0000, 0x0000
};

static const u8 snes_font_letters[26][7] = {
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

static const u8 snes_font_digits[10][7] = {
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31},
    {30,1,1,14,1,1,30}, {2,6,10,18,31,2,2}, {31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14}, {31,1,2,4,8,8,8}, {14,17,17,14,17,17,14},
    {14,17,17,15,1,1,14}
};

static u8 font_row(char character, u8 row) {
    if (character >= 'a' && character <= 'z') character = (char)(character - 'a' + 'A');
    if (character >= 'A' && character <= 'Z')
        return snes_font_letters[(u8)(character - 'A')][row];
    if (character >= '0' && character <= '9')
        return snes_font_digits[(u8)(character - '0')][row];
    switch (character) {
        case ':': return (row == 1 || row == 2 || row == 4 || row == 5) ? 4 : 0;
        case '-': return row == 3 ? 31 : 0;
        case '_': return row == 6 ? 31 : 0;
        case '.': return row >= 5 ? 12 : 0;
        case '!': return row == 5 ? 0 : 4;
        case '?':
            if (row == 0) return 14;
            if (row == 1) return 17;
            if (row == 2) return 1;
            if (row == 3) return 2;
            if (row == 4) return 4;
            return row == 6 ? 4 : 0;
        case '/':
            if (row == 0) return 1;
            if (row < 3) return 2;
            if (row == 3) return 4;
            if (row < 6) return 8;
            return 16;
        case '+': return (row == 3) ? 31 : ((row == 2 || row == 4) ? 4 : 0);
        case '=': return (row == 1 || row == 3) ? 31 : 0;
        case '\'': return row < 2 ? 4 : (row == 2 ? 8 : 0);
        default: return 0;
    }
}

static void init_snes_font(void) {
    u16 character;
    u8 row;
    memset(snes_font_tiles, 0, sizeof(snes_font_tiles));
    memset(snes_text_map, 0, sizeof(snes_text_map));
    for (character = 32; character < 127; character++) {
        for (row = 0; row < 7; row++) {
            u8 bits = font_row((char)character, row);
            u8 column;
            for (column = 0; column < 5; column++) {
                if (bits & (1u << (4 - column)))
                    snes_font_tiles[character * 32 + row * 2] |= (u8)(0x40u >> column);
            }
        }
    }
    text_map_dirty = 1;
}

static void hal_vblank(void) {
    if (text_map_dirty) {
        dmaCopyVram((u8*)snes_text_map, 0x6800, sizeof(snes_text_map));
        text_map_dirty = 0;
    }
    oamUpdate();
}

static u16 sprite_tile_offset(uint16_t sprite_id) {
    uint8_t i;
    for (i = 0; i < MACONDO_SNES_SPRITE_COUNT; i++)
        if (macondo_snes_sprites[i].id == sprite_id)
            return macondo_snes_sprites[i].tile_offset;
    return 0xFFFF;
}

static int16_t audio_asset_index(uint16_t id, uint8_t type) {
    uint8_t i;
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++)
        if (macondo_snes_audio[i].id == id && macondo_snes_audio[i].type == type)
            return (int16_t)i;
    return -1;
}

static bool load_audio_asset(uint16_t id, uint8_t type) {
    int16_t index = audio_asset_index(id, type);
    uint8_t i;
    const MacondoSnesAudioInfo* asset;
    if (!audio_ready || index < 0) return false;
    if (audio_loaded[index]) return true;
    asset = &macondo_snes_audio[index];
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++)
        if (audio_loaded[i]) audio_slots[i]++;
    audio_slots[index] = 0;
    spcSetSoundEntry(15, 8, asset->pitch, asset->length,
                     (u8*)asset->data, &audio_samples[index]);
    audio_loaded[index] = 1;
    spcProcess();
    return true;
}

static const MacondoSnesBackgroundInfo* find_background(uint16_t id) {
    uint8_t i;
    for (i = 0; i < MACONDO_SNES_BACKGROUND_COUNT; i++)
        if (macondo_snes_backgrounds[i].id == id)
            return &macondo_snes_backgrounds[i];
    return NULL;
}

static void load_background(const MacondoSnesBackgroundInfo* background) {
    if (!background) return;
    if (active_background == background->id) {
        if (!background_visible) bgSetEnable(1);
        background_visible = true;
        return;
    }
    setScreenOff();
    bgSetGfxPtr(1, 0x4000);
    bgSetMapPtr(1, 0x2000, SC_32x32);
    bgInitTileSet(1, (u8*)background->tiles, (u8*)background->palette,
                  1, background->tile_size, 16 * sizeof(u16), BG_16COLORS, 0x4000);
    bgInitMapSet(1, (u8*)background->map, 32 * 32 * sizeof(u16), SC_32x32, 0x2000);
    bgSetScroll(1, 0, 0);
    bgSetEnable(1);
    active_background = background->id;
    background_visible = true;
    setScreenOn();
}

void hal_init(int16_t width, int16_t height, const char* title) {
    (void)width; (void)height; (void)title;
    spcBoot();
    spcAllocateSoundRegion(MACONDO_SNES_AUDIO_REGION_BLOCKS);
    audio_ready = true;
    setFadeEffectInit();
    fade_color = 0;
    setPaletteColor(0, fade_color);

    init_snes_font();
    bgInitTileSet(0, snes_font_tiles, (u8*)snes_font_palette, 0,
                  sizeof(snes_font_tiles), sizeof(snes_font_palette), BG_16COLORS, 0x3000);
    bgInitMapSet(0, (u8*)snes_text_map, sizeof(snes_text_map), SC_32x32, 0x6800);

    setMode(BG_MODE1, 0);
    bgSetGfxPtr(0, 0x3000);
    bgSetMapPtr(0, 0x6800, SC_32x32);
    bgSetEnable(0);
    bgSetDisable(1);
    bgSetDisable(2);
    oamInitGfxSet((u8*)macondo_snes_sprite_tiles,
                  sizeof(macondo_snes_sprite_tiles),
                  (u8*)macondo_snes_sprite_palette,
                  sizeof(macondo_snes_sprite_palette),
                  0, 0x0000, OBJ_SIZE16_L32);
    oam_index = 0;
#ifdef MACONDO_FX_ENABLE
    fx_hal_init(FX_VIDEO_SCANLINE);
#endif
    nmiSet(hal_vblank);
    setScreenOn();
}

void hal_shutdown(void) {
    if (audio_ready) {
        spcStop();
        spcProcess();
        audio_ready = false;
    }
}
bool hal_should_close(void) { return false; }
bool hal_load_sprite(uint16_t id, const char* path) {
    (void)path;
    return sprite_tile_offset(id) != 0xFFFF;
}
void hal_unload_all_sprites(void) {}
bool hal_register_resource(const char* path, unsigned char* data, size_t size) {
    (void)path; (void)data; (void)size; return false;
}
void hal_register_asset(uint16_t id, uint8_t type, const char* path) {
    (void)id; (void)type; (void)path;
}

void hal_draw_background(uint16_t sprite_id) {
    load_background(find_background(sprite_id));
}
/* SNES mode 1 reserves one bitmap BG (BG2) for the classic background. */
void hal_draw_background_layer(uint16_t sprite_id, uint8_t layer) {
    if (!layer) hal_draw_background(sprite_id);
}
void hal_clear_background(void) {
    if (background_visible) bgSetDisable(1);
    background_visible = false;
}

void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) {
    fade_color = (u16)((r >> 3) | ((u16)(g >> 3) << 5) | ((u16)(b >> 3) << 10));
    setPaletteColor(0, fade_color);
}

static u8 fade_delay(uint16_t frames) {
    uint16_t delay;
    if (!frames) return 1;
    delay = (uint16_t)((frames + 14u) / 15u);
    if (delay > 255) delay = 255;
    return (u8)delay;
}

void hal_fade_in(uint16_t frames) {
    if (!frames) {
        setBrightness(15);
        return;
    }
    setBrightness(0);
    setFadeEffectEx(FADE_IN, fade_delay(frames));
}

void hal_fade_out(uint16_t frames) {
    if (!frames) {
        setBrightness(0);
        return;
    }
    setFadeEffectEx(FADE_OUT, fade_delay(frames));
}

static void track_text_cell(u16 cell) {
    u8 mask = (u8)(1u << (cell & 7));
    u8* flags = &current_text_flags[cell >> 3];
    if (*flags & mask) return;
    *flags |= mask;
    if (current_text_count < 32 * 32)
        current_text_cells[current_text_count++] = cell;
}

static void draw_text_map(u8 column, u8 row, const char* text) {
    u16 cell;
    if (!text || column >= 32 || row >= 28) return;
    while (*text && column < 32) {
        u8 character = (u8)*text++;
        u16 entry;
        if (character == ' ') {
            entry = 0;
        } else {
            if (character < 32 || character >= 127) character = '?';
            entry = (u16)character | 0x2000u;
        }
        cell = (u16)row * 32 + column;
        if (snes_text_map[cell] != entry) {
            snes_text_map[cell] = entry;
            text_map_dirty = 1;
        }
        track_text_cell(cell);
        column++;
    }
}

void hal_begin_frame(void) {
    oam_index = 0;
    oamClear(0, 0);
    sprite_queue_count = 0;
    sprite_queue_flushed = false;
#ifdef MACONDO_FX_ENABLE
    fx_hal_begin_frame();
#endif
    current_text_count = 0;
    memset(current_text_flags, 0, sizeof(current_text_flags));
}

/* Actor sprites are queued and written to OAM in one pass. When more sprites
   are queued than fit on one scanline (34 slivers = 17 16px objects), the start
   index rotates every frame: the PPU drops the highest OAM entries on crowded
   lines, so rotating turns permanent dropouts into the classic flicker and
   every actor stays visible. */
static void flush_sprite_queue(void) {
    u8 i;
    u8 start = 0;
    if (sprite_queue_flushed) return;
    sprite_queue_flushed = true;
    if (sprite_queue_count > SNES_SPRITES_PER_LINE)
        start = (u8)(sprite_rotation % sprite_queue_count);
    for (i = 0; i < sprite_queue_count && oam_index < SNES_OAM_ENTRIES; i++) {
        u8 index = (u8)(start + i);
        uint16_t oam_id;
        if (index >= sprite_queue_count) index = (u8)(index - sprite_queue_count);
        oam_id = (uint16_t)oam_index << 2;
        oamSet(oam_id, (u16)sprite_queue_x[index], (u16)sprite_queue_y[index], 3,
               sprite_queue_flip[index], 0, sprite_queue_tile[index], 0);
        oamSetEx(oam_id, OBJ_SMALL, OBJ_SHOW);
        oam_index++;
    }
}

void hal_draw_sprite(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip) {
    uint16_t tile = sprite_tile_offset(sprite_id);
    if (tile != 0xFFFF) {
        int16_t screen_x = (int16_t)(x * 4 / 5);
        int16_t screen_y = (int16_t)(y * 14 / 15);
        if (screen_x < -15 || screen_x > 255 || screen_y < -15 || screen_y > 223) return;
        if (sprite_queue_count >= SNES_OAM_ENTRIES) return;
        sprite_queue_tile[sprite_queue_count] = tile;
        sprite_queue_x[sprite_queue_count] = screen_x;
        sprite_queue_y[sprite_queue_count] = screen_y;
        sprite_queue_flip[sprite_queue_count] = (u8)(flip & 1);
        sprite_queue_count++;
        return;
    }

    {
        char glyph[2] = {'*', '\0'};
        int column = x * 4 / 5 / 8, row = y * 14 / 15 / 8;
        if (column < 0) column = 0;
        if (column > 30) column = 30;
        if (row < 0) row = 0;
        if (row > 27) row = 27;
        draw_text_map((u8)column, (u8)row, glyph);
    }
}

void hal_draw_text(const char* text, int16_t x, int16_t y, uint8_t color_id) {
    int column = x * 4 / 5 / 8;
    int row = y * 14 / 15 / 8;
    (void)color_id;
    if (column < 0) column = 0;
    if (column > 31) column = 31;
    if (row < 0) row = 0;
    if (row > 27) row = 27;
    draw_text_map((u8)column, (u8)row, text);
}

void hal_set_font(uint16_t id) { (void)id; }
void hal_set_text_color(uint8_t id) { (void)id; }
void hal_script_map_bind(const uint16_t* cells, const uint8_t* solid, uint8_t width, uint8_t height) {
    (void)cells; (void)solid; (void)width; (void)height;
}
void hal_script_map_clear(void) {}

bool hal_platform_solid(uint8_t map_id, int16_t x, int16_t y) {
    uint16_t cell;
    uint8_t selected_map = (uint8_t)(map_id % MACONDO_SNES_MAP_COUNT);
    if (x < 0 || x >= MACONDO_SNES_MAP_WIDTH * 16 || y >= MACONDO_SNES_MAP_HEIGHT * 16)
        return true;
    if (y < 0) return false;
    cell = (uint16_t)(y / 16) * MACONDO_SNES_MAP_WIDTH + (uint16_t)(x / 16);
    return macondo_snes_solid_maps[selected_map][cell] != 0;
}

static void draw_platform_oam(int16_t x, int16_t y, uint16_t tile, uint8_t size) {
    uint16_t oam_id;
    if (oam_index >= 128) return;
    if (x < -31 || x > 255 || y < -31 || y > 223) return;
    oam_id = (uint16_t)oam_index << 2;
    oamSet(oam_id, (u16)x, (u16)y, 2, 0, 0, tile, 0);
    oamSetEx(oam_id, size, OBJ_SHOW);
    oam_index++;
}

/* Draws the visible platform columns. With wrap, column indices are taken
   modulo the map width so the level repeats forever. */
static void draw_platforms(int16_t scroll_x, uint8_t map_id, bool wrap) {
    uint8_t row;
    uint8_t step;
    uint8_t first_column;
    uint8_t column_count = 21;
    uint8_t selected_map = (uint8_t)(map_id % MACONDO_SNES_MAP_COUNT);
    uint8_t ground_row = MACONDO_SNES_MAP_HEIGHT - 2;
    if (!wrap) {
        if (scroll_x < 0) scroll_x = 0;
        if (scroll_x > 320) scroll_x = 320;
    }
    first_column = (uint8_t)(scroll_x / 16);

    /* Platforms use small OAM objects; the two solid floor rows are batched into
       32x32 OBJ tiles to stay below the SNES per-scanline sprite limit. */
    for (row = 0; row < ground_row; row++) {
        int16_t screen_y = (int16_t)((row * 16 * 14) / 15);
        for (step = 0; step < column_count; step++) {
            uint8_t column = (uint8_t)(first_column + step);
            uint8_t map_column = column;
            uint16_t cell;
            int16_t screen_x;
            if (map_column >= MACONDO_SNES_MAP_WIDTH) {
                if (!wrap) break;
                map_column = (uint8_t)(map_column - MACONDO_SNES_MAP_WIDTH);
            }
            cell = (uint16_t)row * MACONDO_SNES_MAP_WIDTH + map_column;
            if (!macondo_snes_solid_maps[selected_map][cell]) continue;
            screen_x = (int16_t)((((int16_t)column * 16 - scroll_x) * 4) / 5);
            draw_platform_oam(screen_x, screen_y, MACONDO_SNES_PLATFORM_TILE_OFFSET, OBJ_SMALL);
        }
    }

    for (step = 0; step <= column_count; step = (uint8_t)(step + 2)) {
        uint8_t column = (uint8_t)((first_column & 0xFE) + step);
        uint8_t map_column = column;
        uint8_t next_column;
        uint16_t top;
        uint16_t bottom;
        bool full_block;
        int16_t screen_x = (int16_t)(((int16_t)column * 16 - scroll_x) * 4 / 5);
        int16_t screen_y = (int16_t)((ground_row * 16 * 14) / 15);
        if (map_column >= MACONDO_SNES_MAP_WIDTH) {
            if (!wrap) break;
            map_column = (uint8_t)(map_column - MACONDO_SNES_MAP_WIDTH);
        }
        next_column = (uint8_t)(map_column + 1);
        if (next_column >= MACONDO_SNES_MAP_WIDTH) next_column = wrap ? 0 : 0xFF;
        top = (uint16_t)ground_row * MACONDO_SNES_MAP_WIDTH;
        bottom = top + MACONDO_SNES_MAP_WIDTH;
        full_block = next_column != 0xFF &&
            macondo_snes_solid_maps[selected_map][top + map_column] &&
            macondo_snes_solid_maps[selected_map][top + next_column] &&
            macondo_snes_solid_maps[selected_map][bottom + map_column] &&
            macondo_snes_solid_maps[selected_map][bottom + next_column];
        if (full_block) {
            draw_platform_oam(screen_x, screen_y,
                              MACONDO_SNES_PLATFORM_LARGE_TILE_OFFSET, OBJ_LARGE);
        } else {
            uint8_t row_index;
            for (row_index = ground_row; row_index < MACONDO_SNES_MAP_HEIGHT; row_index++) {
                uint16_t cell = (uint16_t)row_index * MACONDO_SNES_MAP_WIDTH + map_column;
                if (macondo_snes_solid_maps[selected_map][cell])
                    draw_platform_oam(screen_x,
                        (int16_t)((row_index * 16 * 14) / 15),
                        MACONDO_SNES_PLATFORM_TILE_OFFSET, OBJ_SMALL);
            }
        }
    }
}

void hal_draw_tilemap(int16_t scroll_x, uint8_t map_id) {
    /* Actors keep OAM priority over platforms. */
    flush_sprite_queue();
    draw_platforms(scroll_x, map_id, false);
}

void hal_set_render_mode(uint8_t mode) { (void)mode; }
uint8_t hal_render_mode(void) { return HAL_RENDER_IMMEDIATE; }
uint16_t hal_max_sprites(void) { return SNES_OAM_ENTRIES; }

void hal_scroll_start(uint8_t type, uint16_t id, int16_t speed_x, int16_t speed_y) {
    hal_scroll_stop();
    scroll_type = type;
    scroll_id = id;
    scroll_speed_x = speed_x;
    scroll_speed_y = speed_y;
    scroll_bg_x = scroll_bg_y = 0;
    scroll_map_x = 0;
    if (type == 1) {
        const MacondoSnesBackgroundInfo* background = find_background(id);
        if (!background) return;
        load_background(background);
    } else if (type != 4) {
        return;
    }
    scroll_active = true;
}

void hal_scroll_stop(void) {
    if (scroll_active && scroll_type == 1) bgSetScroll(1, 0, 0);
    scroll_active = false;
}

void hal_scroll_draw(void) {
    if (!scroll_active) return;
    if (scroll_type == 1) {
        /* BG1 uses a 32x32 tile map (256x256 px): the PPU wraps it in hardware,
           so an infinite scroll is just a register write per frame. */
        if (!background_visible) load_background(find_background(scroll_id));
        scroll_bg_x = (u16)(scroll_bg_x + scroll_speed_x);
        scroll_bg_y = (u16)(scroll_bg_y + scroll_speed_y);
        bgSetScroll(1, scroll_bg_x, scroll_bg_y);
    } else {
        scroll_map_x = (s16)(scroll_map_x + scroll_speed_x);
        while (scroll_map_x >= MACONDO_SNES_MAP_WIDTH * 16) scroll_map_x -= MACONDO_SNES_MAP_WIDTH * 16;
        while (scroll_map_x < 0) scroll_map_x += MACONDO_SNES_MAP_WIDTH * 16;
        /* Platforms are written after the actors, in hal_end_frame. */
    }
}

void hal_end_frame(void) {
    u16 i;
    flush_sprite_queue();
    if (scroll_active && scroll_type == 4) draw_platforms(scroll_map_x, (uint8_t)scroll_id, true);
    sprite_rotation++;
    if (audio_ready) spcProcess();
    for (i = 0; i < previous_text_count; i++) {
        u16 cell = previous_text_cells[i];
        u8 mask = (u8)(1u << (cell & 7));
        if (!(current_text_flags[cell >> 3] & mask) && snes_text_map[cell] != 0) {
            snes_text_map[cell] = 0;
            text_map_dirty = 1;
        }
    }
    previous_text_count = current_text_count;
    memcpy(previous_text_cells, current_text_cells, (size_t)current_text_count * sizeof(u16));
#ifdef MACONDO_FX_ENABLE
    fx_hal_end_frame();
#else
    WaitForVBlank();
#endif
}

uint16_t hal_benchmark_clock(void) { return snes_vblank_count; }
uint16_t hal_benchmark_clock_hz(void) { return (REG_STAT78 & 0x10) ? 50 : 60; }

static u16 key_mask(HalKey key) {
    switch (key) {
        case HAL_KEY_LEFT: return KEY_LEFT;
        case HAL_KEY_RIGHT: return KEY_RIGHT;
        case HAL_KEY_UP: return KEY_UP;
        case HAL_KEY_DOWN: return KEY_DOWN;
        case HAL_KEY_FIRE: return KEY_A;
        case HAL_KEY_ESC: return KEY_B;
        case HAL_KEY_ENTER: return KEY_START;
        case HAL_KEY_SELECT: return KEY_SELECT;
        case HAL_KEY_X: return KEY_X;
        case HAL_KEY_Y: return KEY_Y;
        case HAL_KEY_L: return KEY_L;
        case HAL_KEY_R: return KEY_R;
        default: return 0;
    }
}

bool hal_key_down(HalKey key) {
    u8 player = (u8)((int)key / HAL_KEY_PLAYER_STRIDE);
    HalKey btn = (HalKey)((int)key % HAL_KEY_PLAYER_STRIDE);
    if (player >= 2) return false;
    return (padsCurrent(player) & key_mask(btn)) != 0;
}
bool hal_key_pressed(HalKey key) {
    u8 player = (u8)((int)key / HAL_KEY_PLAYER_STRIDE);
    HalKey btn = (HalKey)((int)key % HAL_KEY_PLAYER_STRIDE);
    if (player >= 2) return false;
    return (padsDown(player) & key_mask(btn)) != 0;
}

bool hal_load_sound(uint16_t id, const char* path) {
    (void)path;
    return load_audio_asset(id, HAL_AUDIO_SOUND);
}

void hal_play_sound(uint16_t id) {
    int16_t index = audio_asset_index(id, HAL_AUDIO_SOUND);
    if (!audio_ready || index < 0 || !audio_loaded[index]) return;
    spcPlaySound(audio_slots[index]);
    spcProcess();
}

/* PVSnesLib shares the SPC player with music; do not interrupt the track. */
int16_t hal_play_sound_handle(uint16_t id) { hal_play_sound(id); return -1; }
void hal_stop_sound_handle(int16_t handle) { (void)handle; }
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_pause_music_handle(int16_t handle) { (void)handle; }
void hal_stop_sound_effects(void) {}
void hal_unload_all_sounds(void) {}

bool hal_load_music(uint16_t id, const char* path) {
    (void)path;
    return load_audio_asset(id, HAL_AUDIO_MUSIC);
}

int16_t hal_play_music_handle(uint16_t id) {
    int16_t index = audio_asset_index(id, HAL_AUDIO_MUSIC);
    if (!audio_ready || index < 0 || !audio_loaded[index]) return -1;
    if (active_music != id) {
        spcStop();
        spcProcess();
        spcPlaySound(audio_slots[index]);
        spcProcess();
        active_music = id;
    }
    music_handle_sequence = music_handle_sequence == 32767 ? 1 : (uint16_t)(music_handle_sequence + 1);
    music_handle = (int16_t)music_handle_sequence;
    return music_handle;
}
void hal_play_music(uint16_t id) { if (active_music != id) (void)hal_play_music_handle(id); }
void hal_stop_music_handle(int16_t handle) {
    if (handle > 0 && handle == music_handle) hal_stop_music();
}

void hal_stop_music(void) {
    if (audio_ready && active_music != 0xFFFFu) {
        spcStop();
        spcProcess();
    }
    active_music = 0xFFFFu;
    music_handle = 0;
}
void hal_unload_all_music(void) { hal_stop_music(); }

bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    if (type == 1) return find_background(id) != NULL || hal_load_sprite(id, path);
    if (type == 2) return hal_load_sound(id, path);
    if (type == 6) return hal_load_music(id, path);
    return type == 3 || type == 4 || type == 5;
}
void hal_unload_resource(uint16_t id, uint8_t type) {
    /* ROM/VRAM data is statically laid out; the VM suppresses unloaded assets. */
    if (type == 6 && active_music == id) hal_stop_music();
}
