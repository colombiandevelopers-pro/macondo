/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* N64/Saturn/Neo Geo native event runtime adapter. No bytecode interpreter.
 * Maps are pre-rendered on the host. N64/Saturn copy native framebuffer rows;
 * Neo Geo draws the map as hardware strips (not one strip per tile). */
#include <string.h>
#include <stdlib.h>
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "audio.h"
#include "save.h"
#include "game_console_assets.h"
#ifdef MACONDO_HAS_VIDEO
#include "video.h"
#endif
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
void console_video_dirty(int16_t x, int16_t y, uint16_t w, uint16_t h);
#endif
#include "../../hal/hal_gfx.h"
#ifdef MACONDO_NATIVE_POKEMINI
void console_video_number(int16_t value, int16_t x, int16_t y);
void console_video_text_pm(const char *text, int16_t x, int16_t y);
void console_video_sprite_pm(const ConsoleImage *image, int16_t cx, int16_t cy,
                             uint8_t flip);
#endif
#ifdef MACONDO_NATIVE_TI99
void console_video_sprite(uint16_t image_index, int16_t cx, int16_t cy, uint8_t flip);
static char ti99_text_ram[33];
#endif
#ifdef MACONDO_NATIVE_GW_STM32
uint16_t *gw_stm32_map_cache(void);
#endif

static uint16_t keys, pressed;
static uint16_t keys_mp[4], pressed_mp[4];
static uint8_t sprite_count, text_count, music_id;
#if (defined(__GNUC__) || defined(__clang__)) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_CDI) && !defined(MACONDO_NATIVE_VITA)
__attribute__((weak)) uint16_t console_input_poll_ex(void) { return (uint16_t)console_input_poll(); }
__attribute__((weak)) uint16_t console_input_poll_player(uint8_t player) {
    return player == 0 ? console_input_poll_ex() : 0u;
}
#endif
#ifdef MACONDO_NATIVE_VITA
extern uint16_t vita_input_poll_ex(void);
static uint16_t vita_keys, vita_pressed;
#include "../../hal/hal_raycast.h"
static RcState vita_rc_state;
#endif
static int16_t render_mode;
static uint8_t font_id;
static uint8_t scroll_active, scroll_type, scroll_id;
static int16_t scroll_x, scroll_y, scroll_speed_x, scroll_speed_y;
static uint8_t benchmark_started;
static uint16_t benchmark_start, benchmark_frames, benchmark_fps;
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_DISC_EXTERNAL_ASSETS)
static uint8_t graphics_ready;
#endif
#ifdef MACONDO_NATIVE_COCO
/* CMOC does not fold a ternary expression in an array dimension. */
#define CONSOLE_SPRITE_CAP 128
#elif defined(MACONDO_NATIVE_POKEMINI)
#define CONSOLE_SPRITE_CAP 16
#else
#define CONSOLE_SPRITE_CAP (MACO_MAX_ENTITIES < 128 ? 128 : MACO_MAX_ENTITIES)
#endif
/* Parallel queues with write cursors avoid struct-array indexing multiplies
 * and dynamic element-size multiplies on 8-bit targets. */
static uint8_t sprite_graph_queue[CONSOLE_SPRITE_CAP], sprite_flip_queue[CONSOLE_SPRITE_CAP];
static int16_t sprite_x_queue[CONSOLE_SPRITE_CAP], sprite_y_queue[CONSOLE_SPRITE_CAP];
#if !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_TI99)
static int16_t sprite_sx_queue[CONSOLE_SPRITE_CAP], sprite_sy_queue[CONSOLE_SPRITE_CAP];
static int16_t sprite_angle_queue[CONSOLE_SPRITE_CAP];
static uint8_t sprite_alpha_queue[CONSOLE_SPRITE_CAP];
static int16_t hw_console_mode;
static int16_t hw_console_sx[4], hw_console_sy[4];
static int16_t hw_console_aff_sx[4], hw_console_aff_sy[4];
static int16_t hw_console_aff_ang[4], hw_console_aff_px[4], hw_console_aff_py[4];
#if !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_TI99)
static uint8_t hw_console_hdma_type;
static int16_t hw_console_hdma_p1, hw_console_hdma_p2;
static uint8_t hw_console_blend_mode, hw_console_blend_alpha = 255;

#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NATIVE_VB) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_PC88)
#if defined(MACONDO_NATIVE_3DO)
extern void console_hw_begin_sprites(void);
extern int console_hw_draw_sprite(const ConsoleImage *image,
                                  int16_t cx, int16_t cy,
                                  uint8_t flip, int16_t sx,
                                  int16_t sy, int16_t angle,
                                  uint8_t alpha, uint8_t blend_mode);
extern void console_hw_end_sprites(void);
#elif !defined(MACONDO_NATIVE_ARCHIMEDES) && !defined(MACONDO_NATIVE_CDI)
__attribute__((weak)) void console_hw_begin_sprites(void) {}
__attribute__((weak)) int console_hw_draw_sprite(const ConsoleImage *image,
                                                  int16_t cx, int16_t cy,
                                                  uint8_t flip, int16_t sx,
                                                  int16_t sy, int16_t angle,
                                                  uint8_t alpha, uint8_t blend_mode) {
    (void)image; (void)cx; (void)cy; (void)flip; (void)sx; (void)sy;
    (void)angle; (void)alpha; (void)blend_mode;
    return 0;
}
__attribute__((weak)) void console_hw_end_sprites(void) {}
#endif
#endif
static uint8_t hw_console_mosaic;
static int16_t hw_console_win_x1, hw_console_win_y1, hw_console_win_x2, hw_console_win_y2;
static uint8_t hw_console_reverb;
#endif
#endif
#ifdef MACONDO_NATIVE_SATURN
extern void console_video_image_ex(const ConsoleImage* image, int16_t cx, int16_t cy,
                                   uint8_t flip, int16_t scale_x, int16_t scale_y, uint8_t alpha);
#endif
static uint8_t *sprite_graph_cursor, *sprite_flip_cursor;
static int16_t *sprite_x_cursor, *sprite_y_cursor;
static const char *text_string_queue[16];
#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_ASTROCADE)
static char text_copy_queue[16][40];
#endif
static int16_t text_value_queue[16], text_x_queue[16], text_y_queue[16];
static uint8_t text_number_queue[16];
static const char **text_string_cursor;
static int16_t *text_value_cursor, *text_x_cursor, *text_y_cursor;
static uint8_t *text_number_cursor;
#ifdef MACONDO_NATIVE_POKEMINI
static const ConsoleImage* pm_image_lookup[CONSOLE_IMAGE_COUNT];
static const ConsoleImage* pm_map_image0;
#if CONSOLE_MAP_COUNT > 1
static const ConsoleImage* pm_map_image1;
#endif
static uint8_t sprite_image_pm[256];
#define SPRITE_IMAGE_LOOKUP(g) sprite_image_pm[(g)]
#define SPRITE_IMAGE_MISSING(g) (sprite_image_pm[(g)] == 0xffu)
#else
#define SPRITE_IMAGE_LOOKUP(g) sprite_image[(g)]
#define SPRITE_IMAGE_MISSING(g) (sprite_image[(g)] == 0xffffu)
#endif
static uint16_t sprite_image[256];
#ifdef MACONDO_NATIVE_VITA
static void vita_rc_load_wall_group(int wall_idx, const uint16_t *ids, int count) {
    const ConsoleImage *imgs[4];
    int s, total_w = 0, tx, ty;
    if (wall_idx < 0 || wall_idx >= RC_NUM_WALLS || count <= 0 || count > 4) return;
    for (s = 0; s < count; s++) {
        uint16_t id = ids[s];
        if (id >= 256u || SPRITE_IMAGE_MISSING(id)) return;
        imgs[s] = &console_images[SPRITE_IMAGE_LOOKUP(id)];
        if (!imgs[s]->pixels || !imgs[s]->width || !imgs[s]->height) return;
        total_w += (int)imgs[s]->width;
    }
    if (total_w <= 0) return;
    for (tx = 0; tx < RC_TEX_SZ; tx++) {
        int gx = (tx * total_w) / RC_TEX_SZ;
        int sw, sh;
        const uint16_t *src;
        s = 0;
        while (s < count - 1 && gx >= (int)imgs[s]->width) {
            gx -= (int)imgs[s]->width;
            s++;
        }
        sw = (int)imgs[s]->width;
        sh = (int)imgs[s]->height;
        src = imgs[s]->pixels;
        if (gx >= sw) gx = sw - 1;
        for (ty = 0; ty < RC_TEX_SZ; ty++) {
            int gy = (ty * sh) / RC_TEX_SZ;
            uint16_t sp = src[gy * sw + gx];
            unsigned r5 = sp >> 11;
            unsigned g5 = (sp >> 6) & 31u;
            unsigned b5 = (sp >> 1) & 31u;
            RcPixel p;
            p.r = (uint8_t)((r5 << 3) | (r5 >> 2));
            p.g = (uint8_t)((g5 << 3) | (g5 >> 2));
            p.b = (uint8_t)((b5 << 3) | (b5 >> 2));
            p.a = 255;
            vita_rc_state.wall_tex[wall_idx][tx * RC_TEX_SZ + ty] = p;
        }
    }
    vita_rc_state.tex_loaded[wall_idx] = 1;
}

static void vita_rc_ensure_textures(void) {
    static const uint16_t w1[4] = {2, 3, 4, 5};
    static const uint16_t w2[4] = {6, 7, 8, 9};
    static const uint16_t w3[4] = {10, 11, 12, 13};
    static const uint16_t w4[4] = {14, 15, 16, 17};
    static const uint16_t d5[2] = {18, 19};
    static const uint16_t d6[2] = {20, 21};
    if (vita_rc_state.textures_ready) return;
    vita_rc_load_wall_group(0, w1, 4);
    vita_rc_load_wall_group(1, w2, 4);
    vita_rc_load_wall_group(2, w3, 4);
    vita_rc_load_wall_group(3, w4, 4);
    vita_rc_load_wall_group(4, d5, 2);
    vita_rc_load_wall_group(5, d6, 2);
    vita_rc_state.textures_ready = 1;
}

static void vita_rc_present(void) {
    ConsoleCanvas c;
    int y, x, max_h, max_w;
    if (!vita_rc_state.active || !vita_rc_state.initialized) return;
    c = console_video_canvas();
    if (!c.pixels || c.format != CONSOLE_RGB565) return;
    max_h = RC_H < (int)c.height ? RC_H : (int)c.height;
    max_w = RC_W < (int)c.width ? RC_W : (int)c.width;
    for (y = 0; y < max_h; y++) {
        const RcPixel *src = &vita_rc_state.fb[y * RC_W];
        uint16_t *dst = c.pixels + (uint32_t)y * c.stride;
        for (x = 0; x < max_w; x++) {
            RcPixel p = src[x];
            dst[x] = (uint16_t)(((p.r >> 3) << 11) | ((p.g >> 2) << 5) | (p.b >> 3));
        }
    }
}
#endif
static uint16_t fade_alpha, fade_target, fade_frames, fade_left;

/* Decimal formatting without division: the Casio Loopy SH7021 is an SH-1
 * core, and GCC's SH-2 division-by-constant emits the SH-2-only DMULU.L. */
static char *maco_format_u16(char *buffer, uint16_t value) {
    static const uint16_t powers[4] = { 10000u, 1000u, 100u, 10u };
    int i, length = 0, started = 0;
    for (i = 0; i < 4; i++) {
        uint16_t place = powers[i];
        char digit = '0';
        while (value >= place) {
            value = (uint16_t)(value - place);
            digit++;
        }
        if (digit != '0' || started) {
            buffer[length++] = digit;
            started = 1;
        }
    }
    buffer[length++] = (char)('0' + value);
    buffer[length] = '\0';
    return buffer;
}
static uint8_t fade_r, fade_g, fade_b;

static const ConsoleAsset* console_asset(uint8_t id, uint8_t type) {
    unsigned i;
    for (i = 0; i < CONSOLE_ASSET_COUNT; i++)
        if (console_assets[i].id == id && console_assets[i].type == type) return &console_assets[i];
    return NULL;
}

static uint8_t asset_ready(uint8_t id, uint8_t type) {
    uint8_t i;
    for (i = 0; i < maco_asset_count; i++)
        if (maco_asset_ids[i] == id && maco_asset_types[i] == type) return maco_res[i];
    return 0;
}

int16_t maco_render_mode(void) { return render_mode; }
void maco_set_render_mode(int16_t mode) {
    render_mode = (int16_t)(mode < 0 ? 0 : mode > 2 ? 2 : mode);
}

#ifdef MACONDO_NATIVE_COCO
void maco_benchmark_tick(void) {
    benchmark_started = 1;
    benchmark_fps = console_clock_hz();
}
#else
void maco_benchmark_tick(void) {
    uint16_t now = console_clock(), frequency = console_clock_hz();
    uint16_t elapsed;
    if (!frequency) return;
    if (!benchmark_started) {
        benchmark_started = 1;
        benchmark_start = now;
        benchmark_frames = 0;
        return;
    }
    elapsed = (uint16_t)(now - benchmark_start);
    if (benchmark_frames < 65535u) benchmark_frames++;
    if (elapsed >= frequency) {
        uint32_t fps = (uint32_t)benchmark_frames * frequency / elapsed;
        benchmark_fps = (uint16_t)(fps > 32767u ? 32767u : fps);
        benchmark_frames = 0;
        benchmark_start = now;
    }
}
#endif

int16_t maco_benchmark_fps(void) {
    return console_clock_hz() ? (int16_t)benchmark_fps : -1;
}

static int wrap_coordinate(int value, int size) {
    if (size <= 0) return 0;
    value %= size;
    return value < 0 ? value + size : value;
}

void maco_start_scroll(uint8_t type, uint8_t id, int16_t speed_x, int16_t speed_y) {
    scroll_active = 0;
    if (type == 1) {
        if (!asset_ready(id, 1) || sprite_image[id] == 0xffff) return;
    } else if (type == 4) {
        volatile uint8_t res_index;
        if (id >= CONSOLE_MAP_COUNT) return;
        res_index = maco_map_res[id];
        if (!maco_res[res_index]) return;
    } else {
        return;
    }
    scroll_type = type;
    scroll_id = id;
    scroll_speed_x = speed_x;
    scroll_speed_y = speed_y;
    scroll_x = scroll_y = 0;
    scroll_active = 1;
}

void maco_stop_scroll(void) {
    scroll_active = 0;
}

void maco_set_font(uint8_t id) {
    font_id = id;
}

int16_t maco_play_sound_handle(uint8_t id) {
    console_audio_load(id, 2);
    return hal_play_sound_handle(id);
}
int16_t maco_play_music_handle(uint8_t id) {
    console_audio_load(id, 6);
    return hal_play_music_handle(id);
}
void maco_stop_sound_handle(int16_t handle) { hal_stop_sound_handle(handle); }
void maco_pause_sound_handle(int16_t handle) { hal_pause_sound_handle(handle); }
void maco_stop_music_handle(int16_t handle) { hal_stop_music_handle(handle); music_id = 0; }
void maco_pause_music_handle(int16_t handle) { hal_pause_music_handle(handle); }

#ifdef MACONDO_NATIVE_SATURN
/* Uncached Low Work RAM (0x20200000..0x202FFFFF) is separate from High Work RAM
 * where Yaul links code/rodata/bss. backend.c uses 0x20200000..0x202257FF for
 * bg_cache; 0x20240000..0x2028AFFF holds the active 640x240 BGR1555 map. */
#define SATURN_MAP_CACHE_ADDR ((uint16_t *)0x20240000u)
static uint8_t saturn_cached_map_level = 0xFFu;
static void saturn_assemble_map(uint8_t level) {
    const ConsoleMap *map = &console_maps[level];
    uint16_t *cache = SATURN_MAP_CACHE_ADDR;
    const uint16_t sky = (uint16_t)(0x8000u | (31u << 10) | (22u << 5) | 11u);
    ConsoleCanvas cache_canvas;
    unsigned y, x;
    cache_canvas.pixels = cache;
    cache_canvas.width = 640u;
    cache_canvas.height = 240u;
    cache_canvas.stride = 640u;
    cache_canvas.format = CONSOLE_BGR555;
    for (y = 0; y < 640u * 240u; y += 2u) {
        *(uint32_t *)(cache + y) = ((uint32_t)sky << 16) | sky;
    }
    for (y = 0; y < map->height; y++) {
        for (x = 0; x < map->width; x++) {
            uint32_t value = map->cells[y * map->width + x];
            unsigned ident = value & 0x00FFFFFFu;
            const ConsoleImage *tile;
            uint8_t flip = 0;
            if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
            tile = &console_images[ident - 1];
            if (!tile->pixels || tile->width < 16 || tile->height < 16) continue;
            if (value & 0x80000000u) flip |= 1;
            if (value & 0x40000000u) flip |= 2;
            console_raster_image(cache_canvas, tile, 0, 0, 16, 16,
                                 (int16_t)(x * 16), (int16_t)(y * 16), flip);
        }
    }
    saturn_cached_map_level = level;
}
#endif

#if MACO_SCRIPT_MAP
#define MACO_SCRIPT_MAP_PIXELS (640u * 240u)
static uint16_t* script_map_pixels[CONSOLE_MAP_COUNT ? CONSOLE_MAP_COUNT : 1];
static uint8_t script_map_ready[CONSOLE_MAP_COUNT ? CONSOLE_MAP_COUNT : 1];
static uint16_t script_clear_color;

static const ConsoleImage* map_image_for_level(uint8_t level) {
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    if (!graphics_ready || level >= CONSOLE_MAP_COUNT) return NULL;
    return &console_images[CONSOLE_IMAGE_COUNT - CONSOLE_MAP_COUNT + level];
#else
    if (level >= CONSOLE_MAP_COUNT) return NULL;
    return &console_images[console_native_map_image[level]];
#endif
}

static void script_map_init(uint8_t level) {
#ifdef MACONDO_NATIVE_SATURN
    if (level >= CONSOLE_MAP_COUNT) return;
    if (script_map_ready[level] && saturn_cached_map_level == level) return;
    if (saturn_cached_map_level != level) saturn_assemble_map(level);
    script_map_pixels[level] = SATURN_MAP_CACHE_ADDR;
    script_clear_color = SATURN_MAP_CACHE_ADDR[0];
    script_map_ready[level] = 1;
#else
    const ConsoleImage* image;
    if (level >= CONSOLE_MAP_COUNT || script_map_ready[level]) return;
    image = map_image_for_level(level);
    if (!image || !image->pixels) return;
    script_map_pixels[level] = (uint16_t*)malloc(MACO_SCRIPT_MAP_PIXELS * sizeof(uint16_t));
    if (!script_map_pixels[level]) return;
    memcpy(script_map_pixels[level], image->pixels, MACO_SCRIPT_MAP_PIXELS * sizeof(uint16_t));
    script_clear_color = image->pixels[0];
    script_map_ready[level] = 1;
#endif
}

static uint16_t script_tile_pixel(uint16_t pixel) {
#if MACONDO_TARGET_PORT == 57
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    return (uint16_t)(0x8000u | (g << 10) | (r << 5) | b);
#elif MACONDO_TARGET_PORT == 7 || MACONDO_TARGET_PORT == 36 || MACONDO_TARGET_PORT == 37 || MACONDO_TARGET_PORT == 38 || \
    MACONDO_TARGET_PORT == 39 || MACONDO_TARGET_PORT == 40 || MACONDO_TARGET_PORT == 42 || \
    MACONDO_TARGET_PORT == 43 || (MACONDO_TARGET_PORT >= 46 && MACONDO_TARGET_PORT != 63)
    /* PS3 (port 63) keeps the canonical RGBA5551 canvas format. */
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    return (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32) | b);
#elif MACONDO_TARGET_PORT == 8 || MACONDO_TARGET_PORT == 41 || MACONDO_TARGET_PORT == 44 || MACONDO_TARGET_PORT == 45
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    return (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
#else
    return pixel;
#endif
}

static void script_map_fill_cell(uint8_t level, uint8_t tx, uint8_t ty) {
    uint16_t tile, image_index;
    const ConsoleImage* image;
    uint16_t* destination;
    unsigned y, x;
    if (tx >= 40 || ty >= 15 || !script_map_ready[level]) return;
    destination = script_map_pixels[level] + (unsigned)ty * 16 * 640 + (unsigned)tx * 16;
    tile = maco_script_map_cells[ty * 40 + tx];
    if (tile == 0 || tile >= CONSOLE_SCRIPT_TILE_COUNT) {
        for (y = 0; y < 16; y++)
            for (x = 0; x < 16; x++) destination[y * 640 + x] = script_clear_color;
        return;
    }
    image_index = console_script_tiles[tile];
    if (image_index >= CONSOLE_IMAGE_COUNT) return;
    image = &console_images[image_index];
    if (!image->pixels || image->width < 16 || image->height < 16) return;
    for (y = 0; y < 16; y++)
        for (x = 0; x < 16; x++) destination[y * 640 + x] = script_tile_pixel(image->pixels[y * image->width + x]);
}

void plat_map_dirty(uint8_t tx, uint8_t ty) {
    if (!maco_script_map_active) return;
    script_map_init(maco_platform_level);
    script_map_fill_cell(maco_platform_level, tx, ty);
}

void plat_map_dirty_all(void) {
    unsigned i, y, x;
    uint8_t level = maco_platform_level;
    if (!maco_script_map_active || level >= CONSOLE_MAP_COUNT) return;
    script_map_init(level);
    if (!script_map_ready[level]) return;
    for (i = 0; i < MACO_SCRIPT_MAP_PIXELS; i++) script_map_pixels[level][i] = script_clear_color;
    for (y = 0; y < 15; y++) for (x = 0; x < 40; x++) script_map_fill_cell(level, (uint8_t)x, (uint8_t)y);
}
#endif

void plat_init(void) {
    unsigned i;
#ifdef MACONDO_AMIGA_CD32_DEBUG
    *(volatile uint16_t *)0x00DFF180u = 0x0FFFu; /* debug: white = plat_init */
#endif
    render_mode = 0;
    font_id = 0;
    scroll_active = 0;
    scroll_x = scroll_y = 0;
    scroll_speed_x = scroll_speed_y = 0;
    benchmark_started = 0;
    benchmark_start = benchmark_frames = benchmark_fps = 0;
#if MACO_SCRIPT_MAP
    for (i = 0; i < (CONSOLE_MAP_COUNT ? CONSOLE_MAP_COUNT : 1); i++) {
        script_map_pixels[i] = NULL;
        script_map_ready[i] = 0;
    }
#endif
    for (i = 0; i < 256; i++) sprite_image[i] = 0xffff;
#ifdef MACONDO_NATIVE_POKEMINI
    for (i = 0; i < 256; i++) sprite_image_pm[i] = 0xffu;
    for (i = 0; i < CONSOLE_IMAGE_COUNT; i++) pm_image_lookup[i] = &console_images[i];
#if CONSOLE_MAP_COUNT > 0
    pm_map_image0 = pm_image_lookup[console_native_map_image[0]];
#endif
#if CONSOLE_MAP_COUNT > 1
    pm_map_image1 = pm_image_lookup[console_native_map_image[1]];
#endif
#endif
    for (i = 0; i < CONSOLE_ASSET_COUNT; i++)
        if (console_assets[i].type == 1 && console_assets[i].id < 256) {
            sprite_image[console_assets[i].id] = console_assets[i].image;
#ifdef MACONDO_NATIVE_POKEMINI
            if (console_assets[i].image < 255)
                sprite_image_pm[console_assets[i].id] = (uint8_t)console_assets[i].image;
#endif
        }
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_DISC_EXTERNAL_ASSETS)
    /* External disc assets live in GRAPHICS.BIN, not linked ROM arrays. */
    graphics_ready = console_disc_graphics_init();
#endif
    console_video_init(); console_audio_initialize();
}
void maco_play_sound(uint8_t id) { console_audio_load(id, 2); hal_play_sound(id); }
void maco_play_music(uint8_t id) {
    if (music_id == id) return;
    console_audio_load(id, 6); hal_play_music(id); music_id = id;
}
void maco_stop_music(void) { hal_stop_music(); music_id = 0; }
void maco_stop_sound_effects(void) { hal_stop_sound_effects(); }
#if defined(MACO_ENABLE_VIDEO) && MACO_ENABLE_VIDEO
void maco_play_video(uint8_t id, uint8_t loop) {
#ifdef MACONDO_HAS_VIDEO
    macondo_video_play(id, loop);
#else
    (void)id; (void)loop;
#endif
}
void maco_pause_video(uint8_t id) {
#ifdef MACONDO_HAS_VIDEO
    macondo_video_pause(id);
#else
    (void)id;
#endif
}
void maco_stop_video(uint8_t id) {
#ifdef MACONDO_HAS_VIDEO
    macondo_video_stop(id);
#else
    (void)id;
#endif
}
#endif
void plat_stop_music_if(uint8_t id) { if (id == music_id) maco_stop_music(); }
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { fade_r = r; fade_g = g; fade_b = b; }
void maco_set_mode(int16_t width, int16_t height) {
    /* Fixed framebuffer ports accept only their compiled native canvas size. */
    (void)width;
    (void)height;
}
void maco_fade(uint8_t in, uint16_t frames) {
    fade_target = in ? 0 : 255;
    if (in) fade_alpha = 255;
    fade_frames = fade_left = frames;
    if (!frames) fade_alpha = fade_target;
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_DISC_EXTERNAL_ASSETS)
    if (!graphics_ready) return 0;
#endif
    if (level >= CONSOLE_MAP_COUNT) return 0;
    if (x < 0 || x >= (int16_t)(console_maps[level].width << 4) || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        uint8_t solid = maco_script_map_solid[(y >> 4) * 40 + (x >> 4)];
        return solid == 0xFF ? 0 : solid;
    }
#endif
#ifdef MACONDO_NATIVE_TI99
    {
        static const uint8_t solid_bits[8] = {1u,2u,4u,8u,16u,32u,64u,128u};
        unsigned cell = (unsigned)((y >> 4) * 40 + (x >> 4));
        uint8_t packed = console_maps[level].solid[cell >> 3];
        return (packed & solid_bits[cell & 7u]) ? 1u : 0u;
    }
#else
    return console_maps[level].solid[(y >> 4) * console_maps[level].width + (x >> 4)];
#endif
}
#ifdef MACO_PLAT_WORLD_WIDTH
int16_t plat_world_width(uint8_t level) {
    int32_t w;
    if (level >= CONSOLE_MAP_COUNT) return 640;
    w = (int32_t)console_maps[level].width << 4;
    if (w < 640) return 640;
    return w > 32000 ? 32000 : (int16_t)w;
}
#endif
void plat_begin_frame(void) {
    sprite_count = text_count = 0;
    sprite_graph_cursor = sprite_graph_queue;
    sprite_flip_cursor = sprite_flip_queue;
    sprite_x_cursor = sprite_x_queue;
    sprite_y_cursor = sprite_y_queue;
    text_string_cursor = text_string_queue;
    text_value_cursor = text_value_queue;
    text_x_cursor = text_x_queue;
    text_y_cursor = text_y_queue;
    text_number_cursor = text_number_queue;
}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (SPRITE_IMAGE_MISSING(graph) || sprite_count >= CONSOLE_SPRITE_CAP) return;
#if !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_TI99)
    sprite_sx_queue[sprite_count] = 100;
    sprite_sy_queue[sprite_count] = 100;
    sprite_angle_queue[sprite_count] = 0;
    sprite_alpha_queue[sprite_count] = 255;
#endif
    *sprite_graph_cursor++ = graph;
    *sprite_flip_cursor++ = flip;
    *sprite_x_cursor++ = x;
    *sprite_y_cursor++ = y;
    sprite_count++;
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 16) return;
#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_ASTROCADE)
    {
        unsigned k = 0;
        while (k < 39 && text[k]) {
            text_copy_queue[text_count][k] = text[k];
            k++;
        }
        text_copy_queue[text_count][k] = '\0';
        *text_string_cursor++ = text_copy_queue[text_count];
    }
#else
    *text_string_cursor++ = text;
#endif
    *text_value_cursor++ = 0;
    *text_number_cursor++ = 0;
    *text_x_cursor++ = x;
    *text_y_cursor++ = y;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 16) return;
    *text_string_cursor++ = NULL;
    *text_number_cursor++ = 1;
    *text_value_cursor++ = value;
    *text_x_cursor++ = x;
    *text_y_cursor++ = y;
    text_count++;
}
static void draw_map(int16_t scroll) {
#ifdef MACONDO_NATIVE_GW_STM32
    /* The Game & Watch firmware bank is small, so map cells stay compact.
       The 640x240 RGB565 map is assembled from tiles once per level in an AXI
       SRAM cache and each frame just copies the visible 320x240 window. */
    if (maco_platform_level < CONSOLE_MAP_COUNT) {
        static uint8_t cached_level = 0xFFu;
        const ConsoleMap *map = &console_maps[maco_platform_level];
        ConsoleCanvas canvas = console_video_canvas();
        uint16_t *cache = gw_stm32_map_cache();
        int max_scroll = (int)map->width * 16 - (int)MACO_VIEW_W;
        unsigned y, x;
        if (max_scroll < 0) max_scroll = 0;
        if (scroll < 0) scroll = 0;
        if (scroll > max_scroll) scroll = max_scroll;
        if (cache && canvas.pixels) {
            if (cached_level != maco_platform_level) {
                const uint16_t sky = (uint16_t)((11u << 11) | (22u << 6) |
                                                ((22u << 1) & 32u) | 31u);
                ConsoleCanvas cache_canvas;
                cache_canvas.pixels = cache;
                cache_canvas.width = 640u;
                cache_canvas.height = 240u;
                cache_canvas.stride = 640u;
                cache_canvas.format = CONSOLE_RGB565;
                for (y = 0; y < 240u; y++) {
                    uint16_t *row = cache + y * 640u;
                    for (x = 0; x < 640u; x++) row[x] = sky;
                }
                for (y = 0; y < map->height; y++) {
                    for (x = 0; x < map->width; x++) {
                        uint32_t value = map->cells[y * map->width + x];
                        unsigned ident = value & 0x00FFFFFFu;
                        const ConsoleImage *tile;
                        uint8_t flip = 0;
                        if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                        tile = &console_images[ident - 1];
                        if (!tile->pixels || tile->width < 16 || tile->height < 16) continue;
                        if (value & 0x80000000u) flip |= 1;
                        if (value & 0x40000000u) flip |= 2;
                        console_raster_image(cache_canvas, tile, 0, 0, 16, 16,
                                             (int16_t)(x * 16), (int16_t)(y * 16), flip);
                    }
                }
                cached_level = (uint8_t)maco_platform_level;
            }
            for (y = 0; y < MACO_VIEW_H; y++) {
                const uint16_t *src = cache + y * 640u + (unsigned)scroll;
                uint16_t *dst = canvas.pixels + y * canvas.stride;
                for (x = 0; x < MACO_VIEW_W; x++) dst[x] = src[x];
            }
        }
    }
    return;
#elif defined(MACONDO_NATIVE_SATURN)
    if (maco_platform_level < CONSOLE_MAP_COUNT) {
        ConsoleCanvas canvas = console_video_canvas();
        const ConsoleMap *map = &console_maps[maco_platform_level];
        uint16_t *cache = SATURN_MAP_CACHE_ADDR;
        int max_scroll = (int)map->width * 16 - (int)MACO_VIEW_W;
        unsigned y, x;
        if (max_scroll < 0) max_scroll = 0;
        if (scroll < 0) scroll = 0;
        if (scroll > max_scroll) scroll = max_scroll;
        if (canvas.pixels) {
            if (map->width > 40) {
                int first_col = scroll >> 4;
                int last_col = (scroll + (int)MACO_VIEW_W + 15) >> 4;
                int tx, ty;
                if (last_col > (int)map->width) last_col = (int)map->width;
                for (ty = 0; ty < (int)map->height; ty++) {
                    for (tx = first_col; tx < last_col; tx++) {
                        uint32_t value = map->cells[(unsigned)ty * map->width + (unsigned)tx];
                        unsigned ident = value & 0x00FFFFFFu;
                        uint8_t flip = 0;
                        if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                        if (value & 0x80000000u) flip |= 1;
                        if (value & 0x40000000u) flip |= 2;
                        console_raster_image(canvas, &console_images[ident - 1], 0, 0, 16, 16,
                                             (int16_t)(tx * 16 - scroll),
                                             (int16_t)(ty * 16 - (int)MACO_CAM_Y), flip);
                    }
                }
                return;
            }
#if MACO_SCRIPT_MAP
            if (maco_script_map_active && script_map_ready[maco_platform_level] &&
                saturn_cached_map_level == maco_platform_level) {
                cache = script_map_pixels[maco_platform_level];
            } else
#endif
            if (saturn_cached_map_level != maco_platform_level) {
                saturn_assemble_map((uint8_t)maco_platform_level);
            }
            for (y = 0; y < MACO_VIEW_H; y++) {
                const uint32_t *src = (const uint32_t *)(cache + y * 640u + ((unsigned)scroll & ~1u));
                uint32_t *dst = (uint32_t *)(canvas.pixels + y * canvas.stride);
                if (((unsigned)scroll & 1u) == 0u) {
                    for (x = 0; x < MACO_VIEW_W / 2u; x++) dst[x] = src[x];
                } else {
                    const uint16_t *src16 = cache + y * 640u + (unsigned)scroll;
                    uint16_t *dst16 = canvas.pixels + y * canvas.stride;
                    for (x = 0; x < MACO_VIEW_W; x++) dst16[x] = src16[x];
                }
            }
        }
    }
    return;
#elif defined(MACONDO_NATIVE_FMTOWNS)
    if (maco_platform_level < CONSOLE_MAP_COUNT) {
        static uint16_t fmtowns_map_cache[640u * 240u];
        static uint8_t fmtowns_cached_level = 0xFFu;
        ConsoleCanvas canvas = console_video_canvas();
        const ConsoleMap *map = &console_maps[maco_platform_level];
        int max_scroll = (int)map->width * 16 - (int)MACO_VIEW_W;
        unsigned y, x;
        if (max_scroll < 0) max_scroll = 0;
        if (scroll < 0) scroll = 0;
        if (scroll > max_scroll) scroll = max_scroll;
        if (canvas.pixels) {
            if (fmtowns_cached_level != maco_platform_level) {
                const uint16_t sky = (uint16_t)(0x8000u | (22u << 10) | (11u << 5) | 31u);
                ConsoleCanvas cache_canvas;
                cache_canvas.pixels = fmtowns_map_cache;
                cache_canvas.width = 640u;
                cache_canvas.height = 240u;
                cache_canvas.stride = 640u;
                cache_canvas.format = canvas.format;
                for (y = 0; y < 640u * 240u; y++) fmtowns_map_cache[y] = sky;
                for (y = 0; y < map->height; y++) {
                    for (x = 0; x < map->width; x++) {
                        uint32_t value = map->cells[y * map->width + x];
                        unsigned ident = value & 0x00FFFFFFu;
                        const ConsoleImage *tile;
                        uint8_t flip = 0;
                        if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                        tile = &console_images[ident - 1];
                        if (!tile->pixels || tile->width < 16 || tile->height < 16) continue;
                        if (value & 0x80000000u) flip |= 1;
                        if (value & 0x40000000u) flip |= 2;
                        console_raster_image(cache_canvas, tile, 0, 0, 16, 16,
                                             (int16_t)(x * 16), (int16_t)(y * 16), flip);
                    }
                }
                fmtowns_cached_level = (uint8_t)maco_platform_level;
            }
            for (y = 0; y < MACO_VIEW_H; y++) {
                memcpy(canvas.pixels + y * canvas.stride,
                       fmtowns_map_cache + y * 640u + (unsigned)scroll,
                       MACO_VIEW_W * sizeof(uint16_t));
            }
            console_video_dirty(0, 0, 320, 240);
        }
    }
    return;
#elif defined(MACONDO_NATIVE_AMIGA) || defined(MACONDO_NATIVE_ATARIST) || defined(MACONDO_NATIVE_CD32) || defined(MACONDO_NATIVE_PCFX) || defined(MACONDO_NATIVE_3DO) || defined(MACONDO_NATIVE_PLAYDATE)
    if (maco_platform_level < CONSOLE_MAP_COUNT) {
        const ConsoleMap *map = &console_maps[maco_platform_level];
        int max_scroll = (int)map->width * 16 - (int)MACO_VIEW_W;
        int first_col, last_col, tx, ty;
        if (max_scroll < 0) max_scroll = 0;
        if (scroll < 0) scroll = 0;
        if (scroll > max_scroll) scroll = max_scroll;
        first_col = scroll >> 4;
        last_col = (scroll + (int)MACO_VIEW_W + 15) >> 4;
        if (last_col > (int)map->width) last_col = (int)map->width;
        for (ty = 0; ty < (int)map->height; ty++) {
            for (tx = first_col; tx < last_col; tx++) {
                uint32_t value = map->cells[(unsigned)ty * map->width + (unsigned)tx];
                unsigned ident = value & 0x00FFFFFFu;
                uint8_t flip = 0;
                if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                if (value & 0x80000000u) flip |= 1;
                if (value & 0x40000000u) flip |= 2;
                console_video_image(&console_images[ident - 1], 0, 0, 16, 16,
                                    (int16_t)(tx * 16 - scroll),
                                    (int16_t)(ty * 16 - (int)MACO_CAM_Y), flip);
            }
        }
    }
    return;
#elif defined(MACONDO_NATIVE_NGAGE)
    if (maco_platform_level < CONSOLE_MAP_COUNT) {
        const ConsoleMap *map = &console_maps[maco_platform_level];
        ConsoleCanvas canvas = console_video_canvas();
        if (canvas.pixels) {
            int max_scroll = (int)map->width * 16 - (int)MACO_VIEW_W;
            int first_col, last_col, tx, ty;
            unsigned row, col;
            /* Sky blue RGB565 matching rgba16(88, 176, 248, 255). */
            const uint16_t sky = 0x5D9Fu;
            for (row = 0; row < canvas.height; row++) {
                uint16_t *dst = canvas.pixels + row * canvas.stride;
                for (col = 0; col < canvas.width; col++) dst[col] = sky;
            }
            if (max_scroll < 0) max_scroll = 0;
            if (scroll < 0) scroll = 0;
            if (scroll > max_scroll) scroll = max_scroll;
            first_col = scroll >> 4;
            last_col = (scroll + (int)MACO_VIEW_W + 15) >> 4;
            if (last_col > (int)map->width) last_col = (int)map->width;
            for (ty = 0; ty < (int)map->height; ty++) {
                for (tx = first_col; tx < last_col; tx++) {
                    uint32_t value = map->cells[(unsigned)ty * map->width + (unsigned)tx];
                    unsigned ident = value & 0x00FFFFFFu;
                    uint8_t flip = 0;
                    if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                    if (value & 0x80000000u) flip |= 1;
                    if (value & 0x40000000u) flip |= 2;
                    console_raster_image(canvas, &console_images[ident - 1], 0, 0, 16, 16,
                                         (int16_t)(tx * 16 - scroll),
                                         (int16_t)(ty * 16 - (int)MACO_CAM_Y), flip);
                }
            }
        }
    }
    return;
#elif defined(MACONDO_NATIVE_TI99)
    console_video_map_level(maco_platform_level, scroll);
#else
#if MACO_SCRIPT_MAP
    if (maco_script_map_active && maco_platform_level < CONSOLE_MAP_COUNT &&
        script_map_ready[maco_platform_level]) {
        ConsoleCanvas canvas = console_video_canvas();
        if (!canvas.pixels || !script_map_pixels[maco_platform_level]) return;
        for (unsigned row = 0; row < 240; row++)
            memcpy(canvas.pixels + row * canvas.stride,
                   script_map_pixels[maco_platform_level] + row * 640 + scroll,
                   320 * sizeof(uint16_t));
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
        console_video_dirty(0, 0, 320, 240);
#endif
        return;
    }
#endif
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    uint16_t map_image = maco_platform_level < CONSOLE_MAP_COUNT
        ? (uint16_t)(CONSOLE_IMAGE_COUNT - CONSOLE_MAP_COUNT + maco_platform_level)
        : 0;
    const ConsoleImage *image = &console_images[map_image];
#elif defined(MACONDO_NATIVE_POKEMINI)
    const ConsoleImage *image;
    if (maco_platform_level == 0) image = pm_map_image0;
#if CONSOLE_MAP_COUNT > 1
    else if (maco_platform_level == 1) image = pm_map_image1;
#endif
    else return;
#else
    const ConsoleImage *image = &console_images[console_native_map_image[maco_platform_level]];
#endif
#ifdef MACONDO_NEOGEO
    /* Keep sprite and background scroll pixel-exact, even though strip source
       coordinates are 16-pixel aligned. The extra edge strip covers the gap. */
    uint16_t source = scroll & ~15, width = image->width - source;
    if (width > 336) width = 336;
    console_video_image(image, source, 0, width, 240, -(scroll & 15), 0, 0);
#else
#ifdef MACONDO_NATIVE_ATARIST
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_AMIGA
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_X68000
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_PC88
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_VB
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_PCFX
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_3DO
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_CDI
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_PLAYDATE
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_NGAGE
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_ASTROCADE
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_LOOPY
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_COCO
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_POKEMINI
    console_video_map(image, scroll);
    return;
#endif
#ifdef MACONDO_NATIVE_TI99
    console_video_map(image, scroll);
    return;
#endif
#if !defined(MACONDO_NATIVE_3DO) && !defined(MACONDO_NATIVE_CDI) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_NGAGE) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_TI99)
    if (maco_platform_level < CONSOLE_MAP_COUNT && console_maps[maco_platform_level].width > 40) {
        const ConsoleMap *map = &console_maps[maco_platform_level];
        ConsoleCanvas canvas = console_video_canvas();
        if (canvas.pixels) {
            int max_scroll = (int)map->width * 16 - (int)MACO_VIEW_W;
            int first_col, last_col, tx, ty;
            if (max_scroll < 0) max_scroll = 0;
            if (scroll < 0) scroll = 0;
            if (scroll > max_scroll) scroll = max_scroll;
            first_col = scroll >> 4;
            last_col = (scroll + (int)MACO_VIEW_W + 15) >> 4;
            if (last_col > (int)map->width) last_col = (int)map->width;
            for (ty = 0; ty < (int)map->height; ty++) {
                for (tx = first_col; tx < last_col; tx++) {
                    uint32_t value = map->cells[(unsigned)ty * map->width + (unsigned)tx];
                    unsigned ident = value & 0x00FFFFFFu;
                    uint8_t flip = 0;
                    if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                    if (value & 0x80000000u) flip |= 1;
                    if (value & 0x40000000u) flip |= 2;
                    console_raster_image(canvas, &console_images[ident - 1], 0, 0, 16, 16,
                                         (int16_t)(tx * 16 - scroll),
                                         (int16_t)(ty * 16 - (int)MACO_CAM_Y), flip);
                }
            }
        }
        return;
    }
    if (!image->pixels) return;
    ConsoleCanvas canvas = console_video_canvas();
    if (!canvas.pixels) return;
    for (unsigned row = 0; row < 240; row++)
        memcpy(canvas.pixels + row * canvas.stride, image->pixels + row * 640 + scroll, 320 * sizeof(uint16_t));
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
    console_video_dirty(0, 0, 320, 240);
#endif
#endif
#endif
#endif
}
static void overlay(void) {
#ifdef MACONDO_NATIVE_CDI
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
#elif defined(MACONDO_NATIVE_3DO)
    if (fade_alpha) console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
#elif defined(MACONDO_NEOGEO) || defined(MACONDO_NATIVE_PLAYDATE) || defined(MACONDO_NATIVE_ASTROCADE) || defined(MACONDO_NATIVE_LOOPY) || defined(MACONDO_NATIVE_COCO) || defined(MACONDO_NATIVE_POKEMINI) || defined(MACONDO_NATIVE_TI99)
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
#else
    if (!fade_alpha) return;
#ifdef MACONDO_NATIVE_ATARIST
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
    return;
#endif
#ifdef MACONDO_NATIVE_AMIGA
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
    return;
#endif
#ifdef MACONDO_NATIVE_X68000
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
    return;
#endif
#ifdef MACONDO_NATIVE_VB
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
    return;
#endif
#ifdef MACONDO_NATIVE_PCFX
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
    return;
#endif
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
    console_video_dirty(0, 0, 320, 240);
#endif
    /* A bounded-cost ordered dissolve avoids reading/blending every pixel in
       uncached framebuffer/VDP2 memory during transitions. */
    static const uint8_t bayer[64] = {0,32,8,40,2,34,10,42,48,16,56,24,50,18,58,26,
        12,44,4,36,14,46,6,38,60,28,52,20,62,30,54,22,
        3,35,11,43,1,33,9,41,51,19,59,27,49,17,57,25,
        15,47,7,39,13,45,5,37,63,31,55,23,61,29,53,21};
    uint8_t masks[8]; unsigned coverage = (fade_alpha * 64 + 127) / 255;
    for (unsigned y = 0; y < 8; y++) {
        masks[y] = 0;
        for (unsigned x = 0; x < 8; x++) if (bayer[y*8+x] < coverage) masks[y] |= 1u << x;
    }
#ifdef MACONDO_NATIVE_SATURN
    uint16_t color = 0x8000 | (fade_r >> 3) | ((fade_g >> 3) << 5) | ((fade_b >> 3) << 10);
#elif MACONDO_TARGET_PORT == 57
    uint16_t color = (uint16_t)(0x8000u | ((fade_g >> 3) << 10) |
                                ((fade_r >> 3) << 5) | (fade_b >> 3));
#elif MACONDO_TARGET_PORT == 7 || MACONDO_TARGET_PORT == 36 || MACONDO_TARGET_PORT == 37 || MACONDO_TARGET_PORT == 38 || \
      MACONDO_TARGET_PORT == 39 || MACONDO_TARGET_PORT == 40 || MACONDO_TARGET_PORT == 42 || MACONDO_TARGET_PORT == 43 || \
      (MACONDO_TARGET_PORT >= 46 && MACONDO_TARGET_PORT != 93)
    uint16_t color = ((fade_r >> 3) << 11) | ((fade_g >> 2) << 5) | (fade_b >> 3);
#elif MACONDO_TARGET_PORT == 41 || MACONDO_TARGET_PORT == 44 || MACONDO_TARGET_PORT == 45
    uint16_t color = 0x8000 | (fade_r >> 3) | ((fade_g >> 3) << 5) | ((fade_b >> 3) << 10);
#else
    uint16_t color = ((fade_r >> 3) << 11) | ((fade_g >> 3) << 6) | ((fade_b >> 3) << 1) | 1;
#endif
    ConsoleCanvas c = console_video_canvas();
    if (!c.pixels) return;
    for (unsigned y = 0; y < c.height; y++) {
        uint8_t mask = masks[y & 7]; uint16_t *row = c.pixels + y * c.stride;
        if (!mask) continue;
        if (mask == 0xFFu) {
            if (!(((uintptr_t)row) & 3u) && !(c.width & 1u)) {
                uint32_t pair = (uint32_t)color | ((uint32_t)color << 16);
                uint32_t* row32 = (uint32_t*)(void*)row;
                for (unsigned x = 0; x < c.width; x += 2) row32[x >> 1] = pair;
            } else {
                for (unsigned x = 0; x < c.width; x++) row[x] = color;
            }
            continue;
        }
        /* The 8x8 pattern repeats every eight pixels along the row.  Iterating
         * one set bit at a time avoids testing all eight bits for every block. */
        for (unsigned bit = 0; bit < 8 && bit < c.width; bit++) {
            if (!(mask & (1u << bit))) continue;
            for (unsigned x = bit; x < c.width; x += 8) row[x] = color;
        }
    }
#endif
}
static const ConsoleImage* background_image_layer(uint8_t layer) {
    uint8_t id = layer < MACO_BACKGROUND_LAYERS ? maco_background_ids[layer] : 0;
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_DISC_EXTERNAL_ASSETS)
    if (!graphics_ready) return NULL;
#endif
#ifdef MACONDO_HAS_VIDEO
    if (macondo_video_owns(id)) return NULL;
#endif
    if (!maco_background_ready_layer(layer) || SPRITE_IMAGE_MISSING(id)) return NULL;
    return &console_images[SPRITE_IMAGE_LOOKUP(id)];
}
static const ConsoleImage* background_image(void) { return background_image_layer(0); }
/* Transparent sky strips repeat horizontally. Layer 0 moves at half the camera
 * speed; higher layers move progressively slower, the classic depth cue. */
static void draw_parallax(int16_t scroll) {
    int layer;
    for (layer = MACO_BACKGROUND_LAYERS - 1; layer >= 0; --layer) {
        const ConsoleImage* image;
        int16_t offset;
        image = background_image_layer((uint8_t)layer);
        if (!image || !image->width || image->height >= 240) continue;
        offset = (int16_t)((uint16_t)(scroll / (2 << layer)) % image->width);
        console_video_image(image, 0, 0, image->width, image->height, -offset, 0, 0);
        if (offset) console_video_image(image, 0, 0, image->width, image->height,
                                        (int16_t)(image->width - offset), 0, 0);
    }
}

/* start_scroll()/stop_scroll(): a sprite or pre-rendered map image repeated
   around the current 320x240 viewport. This mirrors the desktop HAL's wrapping
   layer without requiring per-tile submissions. */
static void draw_scroll(void) {
    const ConsoleImage* image;
    int y, x;
    if (!scroll_active) return;
    if (scroll_type == 1) {
        const ConsoleAsset* asset = console_asset(scroll_id, 1);
        if (!asset || !asset_ready(scroll_id, 1) || asset->image >= CONSOLE_IMAGE_COUNT) {
            scroll_active = 0;
            return;
        }
        image = &console_images[asset->image];
    } else if (scroll_type == 4) {
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
        if (!graphics_ready || scroll_id >= CONSOLE_MAP_COUNT) return;
        image = &console_images[CONSOLE_IMAGE_COUNT - CONSOLE_MAP_COUNT + scroll_id];
#else
        {
            volatile uint8_t res_index;
            if (scroll_id >= CONSOLE_MAP_COUNT) return;
            res_index = maco_map_res[scroll_id];
            if (!maco_res[res_index]) { scroll_active = 0; return; }
        }
        image = &console_images[console_native_map_image[scroll_id]];
#endif
    } else {
        return;
    }
    if (!image->pixels || !image->width || !image->height) return;
    scroll_x = (int16_t)wrap_coordinate(scroll_x + scroll_speed_x, image->width);
    scroll_y = (int16_t)wrap_coordinate(scroll_y + scroll_speed_y, image->height);
    for (y = -scroll_y; y < MACO_VIEW_H; y += image->height)
        for (x = -scroll_x; x < MACO_VIEW_W; x += image->width)
            console_video_image(image, 0, 0, image->width, image->height,
                                (int16_t)x, (int16_t)y, 0);
}

static void draw_font_text(const char* text, int16_t x, int16_t y) {
    const ConsoleAsset* font = console_asset(font_id, 5);
    const ConsoleImage* image;
    if (!font || !font->advances || font->image >= CONSOLE_IMAGE_COUNT ||
        !asset_ready(font_id, 5) || !(image = &console_images[font->image])->pixels) {
        console_video_text(text, x, y, 15);
        return;
    }
    while (text && *text && x < MACO_VIEW_W) {
        unsigned glyph = (unsigned char)*text++;
        uint8_t advance;
        if (glyph < 32 || glyph > 126) {
            x = (int16_t)(x + 4);
            continue;
        }
        glyph -= 32;
        advance = font->advances[glyph];
        if (!advance) advance = 8;
        console_video_image(image, (uint16_t)((glyph % 16) * 16), (uint16_t)((glyph / 16) * 16),
                            advance, 16, x, y, 0);
        x = (int16_t)(x + advance);
    }
}


void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
#if !defined(MACONDO_NATIVE_TI99) || MACO_ENABLE_BACKGROUND
    const ConsoleImage *background;
    bool parallax;
    uint8_t layer;
#endif
    unsigned i;
    uint16_t next;
#ifndef MACONDO_NATIVE_POKEMINI
    if (fade_left) {
        fade_left--;
#ifdef MACONDO_NATIVE_TI99
        {
            uint16_t left = fade_left;
            uint16_t frames = fade_frames ? fade_frames : 1u;
            uint16_t alpha;
            if (left > 255u) left = 255u;
            alpha = (uint16_t)((uint16_t)(left * 255u) / frames);
            if (alpha > 255u) alpha = 255u;
            fade_alpha = fade_target ? 255u - alpha : alpha;
        }
#else
        fade_alpha = fade_target ? 255 - (uint32_t)fade_left * 255 / fade_frames : (uint32_t)fade_left * 255 / fade_frames;
#endif
    }
#endif
#ifdef MACONDO_NATIVE_NDS
    {
        const ConsoleImage* cover = NULL;
        if (tiled && maco_platform_level < CONSOLE_MAP_COUNT)
            cover = &console_images[console_native_map_image[maco_platform_level]];
        /* Mode 7 and full-screen opaque maps overwrite the entire 320x240 canvas,
         * so clearing it first is wasted bandwidth on the slow ARM9 main-RAM bus. */
        if (!(hw_console_mode == 7 && background_image()) &&
            (!cover || !cover->pixels || cover->width < MACO_VIEW_W || cover->height < MACO_VIEW_H))
            console_video_begin();
    }
#elif defined(MACONDO_NATIVE_POKEMINI)
    /* Full-screen map blits overwrite the whole 96x64 buffer, so clearing
     * first only wastes S1C88 cycles. */
    if (!(tiled && maco_platform_level < CONSOLE_MAP_COUNT))
        console_video_begin();
#elif defined(MACONDO_NATIVE_GW_STM32)
    /* The compact tilemap renderer overwrites the full 320x240 canvas from
     * the cached map, so only non-tilemap frames need a clear. */
    if (!(tiled && maco_platform_level < CONSOLE_MAP_COUNT))
        console_video_begin();
#elif defined(MACONDO_NATIVE_NGAGE) || defined(MACONDO_NATIVE_PCFX) || defined(MACONDO_NATIVE_VB)
    /* Mode 7 overwrites the full canvas every frame. */
    if (!(hw_console_mode == 7 && background_image()))
        console_video_begin();
#else
    console_video_begin();
#endif
    /* Transparent tiles show the script's backdrop color (set_fade_color),
     * matching the SNES/PS1 and 8-bit backends. */
#if !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_3DO) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_CDI) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_PC88) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_VB)
    if (hw_console_mode != 7 && (fade_r || fade_g || fade_b))
        console_raster_clear(console_video_canvas(), fade_r, fade_g, fade_b);
#endif
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_DISC_EXTERNAL_ASSETS)
    if (!graphics_ready) console_video_text("DISC GRAPHICS ERROR", 0, 0, 15);
#endif
#if !defined(MACONDO_NATIVE_TI99) || MACO_ENABLE_BACKGROUND
    background = NULL;
    parallax = false;
#ifdef MACONDO_NATIVE_POKEMINI
    if (maco_background_count) {
#endif
    background = background_image();
#if defined(MACONDO_NATIVE_LOOPY) || defined(MACONDO_NATIVE_PCFX) || defined(MACONDO_NATIVE_VB) || defined(MACONDO_NEOGEO) || defined(MACONDO_NATIVE_CDI) || defined(MACONDO_NATIVE_PC98) || defined(MACONDO_NATIVE_X68000) || defined(MACONDO_NATIVE_AMIGA) || defined(MACONDO_NATIVE_CD32) || defined(MACONDO_NATIVE_ARCHIMEDES) || defined(MACONDO_NATIVE_SUPRACAN)
    if (hw_console_mode == 7 && background) {
        extern void console_video_mode7(const ConsoleImage *floor_img,
                                        const ConsoleImage *sky_img,
                                        int16_t cam_x, int16_t cam_y, int16_t cam_a,
                                        int16_t zoom, int16_t sky_scroll, int16_t sky_sy);
        console_video_mode7(background, background_image_layer(1),
                            hw_console_aff_px[0], hw_console_aff_py[0],
                            hw_console_aff_ang[0],
                            hw_console_aff_sx[0] ? hw_console_aff_sx[0] : 100,
                            hw_console_sx[1], hw_console_sy[1]);
    } else
#endif
#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_CD32) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NATIVE_VB) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_PC88) && !defined(MACONDO_NATIVE_CDI) && !defined(MACONDO_NATIVE_PC98) && !defined(MACONDO_NATIVE_ARCHIMEDES) && !defined(MACONDO_NATIVE_SUPRACAN)
    if (hw_console_mode == 7 && background) {
        ConsoleCanvas m7c = console_video_canvas();
        if (m7c.pixels) {
            const ConsoleImage *sky = background_image_layer(1);
            int16_t m7_zoom = hw_console_aff_sx[0] ? hw_console_aff_sx[0] : 100;
#ifdef N64
            {
                extern void n64_mode7_rdpq_begin(const ConsoleImage* floor_img,
                                                 const ConsoleImage* sky_img,
                                                 int16_t cam_x, int16_t cam_y, int16_t cam_a,
                                                 int16_t zoom, int16_t sky_scroll,
                                                 int16_t horizon_y);
                n64_mode7_rdpq_begin(background, sky,
                                     hw_console_aff_px[0], hw_console_aff_py[0],
                                     hw_console_aff_ang[0], m7_zoom,
                                     hw_console_sx[1], hw_console_sy[1]);
            }
#elif defined(MACONDO_NATIVE_SATURN)
            {
                extern uint8_t maco_saturn_mode7_is_active(void);
                extern void maco_saturn_mode7_render(const ConsoleImage *floor_img,
                                                     const ConsoleImage *sky_img,
                                                     int16_t cam_x, int16_t cam_y, int16_t cam_a,
                                                     int16_t zoom, int16_t sky_scroll,
                                                     int16_t horizon_y);
                if (maco_saturn_mode7_is_active()) {
                    maco_saturn_mode7_render(background, sky,
                                             hw_console_aff_px[0], hw_console_aff_py[0],
                                             hw_console_aff_ang[0], m7_zoom,
                                             hw_console_sx[1], hw_console_sy[1]);
                } else {
                    console_raster_mode7(m7c, background, sky,
                                         hw_console_aff_px[0], hw_console_aff_py[0],
                                         hw_console_aff_ang[0], m7_zoom,
                                         hw_console_sx[1], hw_console_sy[1]);
                }
            }
#else
            console_raster_mode7(m7c, background, sky,
                                 hw_console_aff_px[0], hw_console_aff_py[0],
                                 hw_console_aff_ang[0], m7_zoom,
                                 hw_console_sx[1], hw_console_sy[1]);
#endif
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
            console_video_dirty(0, 0, m7c.width, m7c.height);
#endif
        }
    } else
#endif
    {
    /* Short images are parallax strips; 320x240 images keep the historical
     * full-frame background behavior. */
    for (layer = 0; layer < MACO_BACKGROUND_LAYERS; ++layer) {
        const ConsoleImage *strip = background_image_layer(layer);
        if (strip && strip->height < 240) parallax = true;
    }
    if (background && !(scroll_active && scroll_type == 1) && (!tiled || background->height >= 240))
        console_video_image(background, 0, 0, background->width, background->height, 0, 0, 0);
    }
#ifdef MACONDO_NATIVE_POKEMINI
    }
#endif
#endif
#ifdef MACONDO_HAS_VIDEO
    {
        ConsoleCanvas video_canvas = console_video_canvas();
        macondo_video_update(video_canvas, maco_background_id);
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
        if (macondo_video_is_active() && video_canvas.width && video_canvas.height)
            console_video_dirty(0, 0, video_canvas.width, video_canvas.height);
#endif
    }
#endif
#if !defined(MACONDO_NATIVE_TI99) || MACO_ENABLE_SCROLL
    if (scroll_active) draw_scroll();
#endif
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    if (graphics_ready && tiled && maco_platform_level < CONSOLE_MAP_COUNT) draw_map(scroll_x);
#else
    if (tiled && maco_platform_level < CONSOLE_MAP_COUNT) draw_map(scroll_x);
#endif
#if !defined(MACONDO_NATIVE_TI99) || MACO_ENABLE_BACKGROUND
    if (tiled && parallax) draw_parallax(scroll_x);
#endif
#ifdef MACONDO_NATIVE_VITA
    vita_rc_present();
#endif
#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NATIVE_VB) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_PC88) && !defined(MACONDO_NATIVE_ARCHIMEDES) && !defined(MACONDO_NATIVE_CDI)
    console_hw_begin_sprites();
#endif
    {
        const uint8_t *pg = sprite_graph_queue;
        const uint8_t *pf = sprite_flip_queue;
        const int16_t *px = sprite_x_queue;
        const int16_t *py = sprite_y_queue;
        for (i = 0; i < sprite_count; i++) {
            uint8_t graph = *pg++;
            uint8_t sflip = *pf++;
            int16_t sx = *px++;
            int16_t sy = *py++;
#ifdef MACONDO_NATIVE_TI99
            console_video_sprite((uint16_t)SPRITE_IMAGE_LOOKUP(graph), sx, sy, sflip);
#else
            const ConsoleImage *image = &console_images[SPRITE_IMAGE_LOOKUP(graph)];
#if defined(MACONDO_NATIVE_LOOPY) || defined(MACONDO_NATIVE_NEOGEO) || defined(MACONDO_NEOGEO) || defined(MACONDO_NATIVE_CDI) || defined(MACONDO_NATIVE_PC98) || defined(MACONDO_NATIVE_X68000) || defined(MACONDO_NATIVE_AMIGA) || defined(MACONDO_NATIVE_CD32) || defined(MACONDO_NATIVE_ARCHIMEDES) || defined(MACONDO_NATIVE_SUPRACAN)
            {
                extern void console_video_image_ex(const ConsoleImage *image,
                                                   int16_t cx, int16_t cy,
                                                   uint8_t flip, int16_t sx_pct,
                                                   int16_t sy_pct, int16_t angle_deg,
                                                   uint8_t alpha);
                if (sprite_angle_queue[i] != 0 || sprite_sx_queue[i] != 100 ||
                    sprite_sy_queue[i] != 100 || sprite_alpha_queue[i] != 255) {
                    console_video_image_ex(image, sx, sy, sflip,
                                           sprite_sx_queue[i], sprite_sy_queue[i],
                                           sprite_angle_queue[i], sprite_alpha_queue[i]);
                } else {
                    console_video_image(image, 0, 0, image->width, image->height,
                                        sx - (image->width / 2),
                                        sy - (image->height / 2), sflip);
                }
            }
#elif defined(MACONDO_NATIVE_POKEMINI)
            console_video_sprite_pm(image, sx, sy, sflip);
#elif defined(MACONDO_NATIVE_SATURN)
            {
                extern uint8_t maco_saturn_mode7_is_active(void);
                extern void maco_saturn_mode7_sprite(const ConsoleImage *img, int16_t cx, int16_t cy,
                                                     uint8_t flip, int16_t scale_x, int16_t scale_y,
                                                     int16_t angle_deg, uint8_t alpha);
                if (maco_saturn_mode7_is_active()) {
                    maco_saturn_mode7_sprite(image, sx, sy, sflip,
                                             sprite_sx_queue[i], sprite_sy_queue[i],
                                             sprite_angle_queue[i], sprite_alpha_queue[i]);
                } else if (sprite_angle_queue[i] != 0) {
                    console_raster_image_rotscale(console_video_canvas(), image, sx, sy, sflip,
                                                  sprite_sx_queue[i], sprite_sy_queue[i],
                                                  sprite_angle_queue[i], sprite_alpha_queue[i]);
                } else if (sprite_sx_queue[i] != 100 || sprite_sy_queue[i] != 100 || sprite_alpha_queue[i] != 255) {
                    console_video_image_ex(image, sx, sy, sflip,
                                           sprite_sx_queue[i], sprite_sy_queue[i], sprite_alpha_queue[i]);
                } else {
                    console_video_image(image, 0, 0, image->width, image->height,
                                        sx - (image->width / 2),
                                        sy - (image->height / 2), sflip);
                }
            }
#elif !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NATIVE_VB) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_PC88)
#ifdef N64
            extern bool n64_mode7_rdpq_is_open(void);
            extern void n64_mode7_rdpq_sprite(const ConsoleImage* img, int16_t cx, int16_t cy,
                                              uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                                              int16_t angle_deg, uint8_t alpha);
            if (n64_mode7_rdpq_is_open()) {
                n64_mode7_rdpq_sprite(image, sx, sy, sflip,
                                      sprite_sx_queue[i], sprite_sy_queue[i],
                                      sprite_angle_queue[i], sprite_alpha_queue[i]);
            } else
#endif
#if !defined(MACONDO_NATIVE_ARCHIMEDES)
            if (console_hw_draw_sprite(image, sx, sy, sflip,
                                       sprite_sx_queue[i], sprite_sy_queue[i],
                                       sprite_angle_queue[i], sprite_alpha_queue[i],
                                       hw_console_blend_mode)) {
                continue;
            }
#endif
            if (sprite_angle_queue[i] != 0 || sprite_sx_queue[i] != 100 ||
                sprite_sy_queue[i] != 100 || sprite_alpha_queue[i] != 255) {
                ConsoleCanvas scv = console_video_canvas();
                console_raster_image_rotscale(scv, image, sx, sy, sflip,
                                              sprite_sx_queue[i], sprite_sy_queue[i],
                                              sprite_angle_queue[i], sprite_alpha_queue[i]);
#if defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_NATIVE_PIPPIN)
                console_video_dirty(0, 0, scv.width, scv.height);
#endif
            } else {
                console_video_image(image, 0, 0, image->width, image->height,
                                    sx - (image->width / 2),
                                    sy - (image->height / 2), sflip);
            }
#else
            console_video_image(image, 0, 0, image->width, image->height,
                                sx - (image->width / 2),
                                sy - (image->height / 2), sflip);
#endif
#endif
        }
    }
#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NATIVE_VB) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_PC88) && !defined(MACONDO_NATIVE_ARCHIMEDES) && !defined(MACONDO_NATIVE_CDI)
    console_hw_end_sprites();
#endif
    {
        const uint8_t *pn = text_number_queue;
        const int16_t *pv = text_value_queue;
        const int16_t *px = text_x_queue;
        const int16_t *py = text_y_queue;
        const char *const *ps = text_string_queue;
        for (i = 0; i < text_count; i++) {
            const char *str = *ps++;
            uint8_t is_number = *pn++;
            int16_t value = *pv++;
            int16_t tx = *px++;
            int16_t ty = *py++;
#ifdef MACONDO_NATIVE_POKEMINI
            if (is_number) console_video_number(value, tx, ty);
            else console_video_text_pm(str, tx, ty);
#elif defined(MACONDO_NATIVE_TI99)
            {
                char buf[7];
                unsigned n = 0;
                if (is_number) {
                    uint16_t v = value < 0 ? -(uint16_t)value : value;
                    char *out = buf;
                    if (value < 0) *out++ = '-';
                    maco_format_u16(out, v);
                    str = buf;
                }
                while (str[n] && n < sizeof(ti99_text_ram) - 1u) {
                    ti99_text_ram[n] = str[n];
                    n++;
                }
                ti99_text_ram[n] = 0;
                console_video_text(ti99_text_ram, tx, ty, 15);
            }
#else
            {
                char buf[7];
                if (is_number) {
                    uint16_t v = value < 0 ? -(uint16_t)value : value;
                    char *out = buf;
                    if (value < 0) *out++ = '-';
                    maco_format_u16(out, v);
                    str = buf;
                }
                if (font_id) draw_font_text(str, tx, ty);
#ifdef N64
                else {
                    extern bool n64_mode7_rdpq_is_open(void);
                    extern void n64_mode7_rdpq_text(const char* s, int16_t x, int16_t y);
                    if (n64_mode7_rdpq_is_open()) n64_mode7_rdpq_text(str, tx, ty);
                    else console_video_text(str, tx, ty, 15);
                }
#else
                else console_video_text(str, tx, ty, 15);
#endif
            }
#endif
        }
    }
#ifdef MACONDO_NATIVE_LOOPY
    if (hw_console_mosaic > 0 ||
        (hw_console_win_x2 > hw_console_win_x1 && hw_console_win_y2 > hw_console_win_y1) ||
        hw_console_hdma_type == 1 || hw_console_hdma_type == 4) {
        extern void console_video_post_fx(uint8_t hdma_type, int16_t p1, int16_t p2,
                                          uint8_t mosaic, int16_t wx1, int16_t wy1,
                                          int16_t wx2, int16_t wy2);
        console_video_post_fx(hw_console_hdma_type, hw_console_hdma_p1, hw_console_hdma_p2,
                              hw_console_mosaic, hw_console_win_x1, hw_console_win_y1,
                              hw_console_win_x2, hw_console_win_y2);
    }
#endif
#if !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_3DO) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_CDI) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_PC88) && !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_LOOPY) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_VB)
    /* Hardware-capability post-pass for linear 16bpp framebuffer ports:
     * HDMA effects (raster wave, sky gradient, split scroll), mosaic, and window mask. */
    if (hw_console_mosaic > 0 || (hw_console_win_x2 > hw_console_win_x1 && hw_console_win_y2 > hw_console_win_y1) ||
        hw_console_hdma_type == 1 || hw_console_hdma_type == 3 || hw_console_hdma_type == 4) {
        ConsoleCanvas fx_cv = console_video_canvas();
        if (fx_cv.pixels && fx_cv.width > 0 && fx_cv.height > 0 && fx_cv.stride >= fx_cv.width) {
            if (hw_console_hdma_type == 1) {
                static const int8_t sin64[64] = {
                    0, 3, 6, 9, 12, 15, 18, 21, 23, 25, 27, 29, 30, 31, 32, 32,
                    32, 31, 30, 29, 27, 25, 23, 21, 18, 15, 12, 9, 6, 3, 0, -3,
                    -6, -9, -12, -15, -18, -21, -23, -25, -27, -29, -30, -31, -32, -32, -32, -31,
                    -30, -29, -27, -25, -23, -21, -18, -15, -12, -9, -6, -3, 0, 0, 0, 0
                };
                static uint16_t wave_tmp[320];
                static uint8_t wave_phase;
                int amp = hw_console_hdma_p1 > 0 ? (hw_console_hdma_p1 > 16 ? 16 : hw_console_hdma_p1) : 4;
                int w = fx_cv.width <= 320 ? fx_cv.width : 320;
                wave_phase = (uint8_t)(wave_phase + (hw_console_hdma_p2 ? (uint8_t)hw_console_hdma_p2 : 2u));
                for (int y = 0; y < fx_cv.height; y++) {
                    int shift = (sin64[(uint8_t)(y + wave_phase) & 63u] * amp) >> 5;
                    shift %= w;
                    if (shift < 0) shift += w;
                    if (!shift) continue;
                    uint16_t *row = fx_cv.pixels + (uint32_t)y * fx_cv.stride;
                    for (int x = 0; x < w; x++) wave_tmp[x] = row[x];
                    for (int x = 0; x < w; x++) {
                        int sx = x - shift;
                        if (sx < 0) sx += w;
                        row[x] = wave_tmp[sx];
                    }
                }
            }
            if (hw_console_hdma_type == 4 && hw_console_hdma_p2 != 0) {
                int split_y = (hw_console_hdma_p1 > 0 && hw_console_hdma_p1 < fx_cv.height) ? hw_console_hdma_p1 : (fx_cv.height / 2);
                int shift = hw_console_hdma_p2;
                int w = fx_cv.width;
                shift %= w;
                if (shift < 0) shift += w;
                if (shift > 0 && shift < w) {
                    static uint16_t row_tmp[320];
                    int copy_w = w <= 320 ? w : 320;
                    for (int y = split_y; y < fx_cv.height; y++) {
                        uint16_t *row = fx_cv.pixels + (uint32_t)y * fx_cv.stride;
                        for (int x = 0; x < copy_w; x++) row_tmp[x] = row[x];
                        for (int x = 0; x < copy_w; x++) {
                            int sx = x - shift;
                            if (sx < 0) sx += copy_w;
                            row[x] = row_tmp[sx];
                        }
                    }
                }
            }
            if (hw_console_hdma_type == 3) {
                int band_h = hw_console_hdma_p1 > 0 ? hw_console_hdma_p1 : fx_cv.height / 2;
                if (band_h > fx_cv.height) band_h = fx_cv.height;
                uint8_t fmt = fx_cv.format;
                for (int y = 0; y < band_h; y++) {
                    uint16_t *row = fx_cv.pixels + (uint32_t)y * fx_cv.stride;
                    unsigned add_b = 8u - (unsigned)(y * 8 / (band_h ? band_h : 1));
                    if (!add_b) continue;
                    if (fmt == CONSOLE_RGB565 || fmt == CONSOLE_GRB555 || fmt == CONSOLE_RGB555) {
                        for (int x = 0; x < fx_cv.width; x++) {
                            uint16_t p = row[x];
                            unsigned b = (p & 31u) + add_b;
                            if (b > 31u) b = 31u;
                            row[x] = (uint16_t)((p & ~31u) | b);
                        }
                    } else if (fmt == CONSOLE_RGBA5551) {
                        for (int x = 0; x < fx_cv.width; x++) {
                            uint16_t p = row[x];
                            unsigned b = ((p >> 1) & 31u) + add_b;
                            if (b > 31u) b = 31u;
                            row[x] = (uint16_t)((p & ~0x003Eu) | (b << 1));
                        }
                    } else if (fmt == CONSOLE_BGR555) {
                        for (int x = 0; x < fx_cv.width; x++) {
                            uint16_t p = row[x];
                            unsigned b = ((p >> 10) & 31u) + add_b;
                            if (b > 31u) b = 31u;
                            row[x] = (uint16_t)((p & ~0x7C00u) | (b << 10));
                        }
                    } else if (fmt == CONSOLE_RBG556) {
                        for (int x = 0; x < fx_cv.width; x++) {
                            uint16_t p = row[x];
                            unsigned b = ((p >> 6) & 31u) + add_b;
                            if (b > 31u) b = 31u;
                            row[x] = (uint16_t)((p & ~0x07C0u) | (b << 6));
                        }
                    }
                }
            }
            if (hw_console_mosaic > 0) {
                int blk = (int)hw_console_mosaic + 1;
                for (int y = 0; y < fx_cv.height; y += blk) {
                    uint16_t *srow = fx_cv.pixels + (uint32_t)y * fx_cv.stride;
                    for (int x = 0; x < fx_cv.width; x += blk) {
                        uint16_t c = srow[x];
                        int xe = x + blk; if (xe > fx_cv.width) xe = fx_cv.width;
                        int ye = y + blk; if (ye > fx_cv.height) ye = fx_cv.height;
                        for (int yy = y; yy < ye; yy++) {
                            uint16_t *drow = fx_cv.pixels + (uint32_t)yy * fx_cv.stride;
                            for (int xx = x; xx < xe; xx++) drow[xx] = c;
                        }
                    }
                }
            }
            if (hw_console_win_x2 > hw_console_win_x1 && hw_console_win_y2 > hw_console_win_y1) {
                int x1 = hw_console_win_x1 < 0 ? 0 : hw_console_win_x1;
                int y1 = hw_console_win_y1 < 0 ? 0 : hw_console_win_y1;
                int x2 = hw_console_win_x2 > fx_cv.width ? fx_cv.width : hw_console_win_x2;
                int y2 = hw_console_win_y2 > fx_cv.height ? fx_cv.height : hw_console_win_y2;
                for (int y = 0; y < fx_cv.height; y++) {
                    uint16_t *row = fx_cv.pixels + (uint32_t)y * fx_cv.stride;
                    if (y < y1 || y >= y2) {
                        for (int x = 0; x < fx_cv.width; x++) row[x] = 0;
                    } else {
                        for (int x = 0; x < x1; x++) row[x] = 0;
                        for (int x = x2; x < fx_cv.width; x++) row[x] = 0;
                    }
                }
            }
        }
    }
#endif
#ifndef MACONDO_NATIVE_POKEMINI
    overlay();
#endif
    console_audio_update(); console_video_present();
#ifdef MACONDO_NATIVE_VITA
    {
        uint16_t next16 = vita_input_poll_ex();
        vita_pressed = (uint16_t)(next16 & (uint16_t)~vita_keys);
        vita_keys = next16;
        next = next16;
        pressed = vita_pressed;
        keys = next;
    }
#elif (defined(__GNUC__) || defined(__clang__)) && !defined(MACONDO_NATIVE_TI99) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_CDI)
    for (uint8_t p = 0; p < 4u; p++) {
        uint16_t n16 = console_input_poll_player(p);
        pressed_mp[p] = (uint16_t)(n16 & (uint16_t)~keys_mp[p]);
        keys_mp[p] = n16;
    }
    next = keys_mp[0];
    pressed = pressed_mp[0];
    keys = next;
#else
    next = (uint16_t)console_input_poll();
    pressed = (uint16_t)(next & (uint16_t)~keys); keys = next;
    pressed_mp[0] = pressed; keys_mp[0] = keys;
#endif
}
void plat_clear_scene(void) {
    scroll_active = 0;
#ifdef MACONDO_NATIVE_VITA
    vita_rc_state.active = 0;
#endif
    hal_stop_sound_effects();
#ifdef MACONDO_HAS_VIDEO
    macondo_video_stop(0);
#endif
}
#if defined(MACONDO_NATIVE_SATURN) || defined(MACONDO_NEOGEO) || defined(MACONDO_TARGET_N64) || defined(N64) || \
    (MACONDO_TARGET_PORT >= 39 && MACONDO_TARGET_PORT <= 43)
int main(void) { maco_run(); return 0; }
#endif
#ifdef MACONDO_NATIVE_VITA
uint8_t maco_key_down(uint8_t key) { return key < 16 && (vita_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 16 && (vita_pressed & (1u << key)) != 0; }
#elif defined(MACONDO_NATIVE_TI99)
uint8_t maco_key_down(uint8_t key) { return key < 12u && (keys & (uint16_t)(1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 12u && (pressed & (uint16_t)(1u << key)) != 0; }
#else
uint8_t maco_key_down(uint8_t key) {
    uint8_t player = (uint8_t)(key / 12u);
    uint8_t btn = (uint8_t)(key % 12u);
    if (player == 0) return (keys & (1u << btn)) != 0;
    return player < 4u && (keys_mp[player] & (1u << btn)) != 0;
}
uint8_t maco_key_pressed(uint8_t key) {
    uint8_t player = (uint8_t)(key / 12u);
    uint8_t btn = (uint8_t)(key % 12u);
    if (player == 0) return (pressed & (1u << btn)) != 0;
    return player < 4u && (pressed_mp[player] & (1u << btn)) != 0;
}
#endif
static void fill_save_name(char* name, uint8_t id) {
    uint8_t tens = 0, ones = id;
    while (ones >= 10u) {
        ones = (uint8_t)(ones - 10u);
        tens++;
    }
    while (tens >= 10u) tens = (uint8_t)(tens - 10u);
    name[0] = 'v';
    name[1] = (char)('0' + tens);
    name[2] = (char)('0' + ones);
    name[3] = '\0';
}
static void fill_save_entry(VariableEntry *entry, uint8_t id, int16_t value) {
    memset(entry, 0, sizeof(*entry));
    entry->id = id;
    entry->scope = 1;
    entry->type = VAR_INT;
    fill_save_name(entry->name, id);
    entry->value.integer = value;
}
void maco_save_var(uint8_t id, int16_t *value) {
    VariableEntry entry;
    if (!value) return;
    fill_save_entry(&entry, id, *value);
    console_save_variable(&entry);
}
void maco_restore_var(uint8_t id, int16_t *value) {
    VariableEntry entry;
    if (!value) return;
    fill_save_entry(&entry, id, *value);
    if (console_restore_variable(&entry)) *value = (int16_t)entry.value.integer;
}
#if MACO_USE_STRINGS
void maco_save_string(uint8_t id, char* value) {
    VariableEntry entry;
    if (!value) return;
    memset(&entry, 0, sizeof(entry));
    entry.id = id;
    entry.scope = 1;
    entry.type = VAR_STRING;
    fill_save_name(entry.name, id);
    maco_str_copy(entry.value.string, value);
    console_save_variable(&entry);
}
void maco_restore_string(uint8_t id, char* value) {
    VariableEntry entry;
    if (!value) return;
    memset(&entry, 0, sizeof(entry));
    entry.id = id;
    entry.scope = 1;
    entry.type = VAR_STRING;
    fill_save_name(entry.name, id);
    if (console_restore_variable(&entry)) maco_str_copy(value, entry.value.string);
}
#endif

#if !defined(MACONDO_NATIVE_COCO) && !defined(MACONDO_NATIVE_POKEMINI) && !defined(MACONDO_NATIVE_TI99)
/* Shared hardware-capability state for 32/64-bit and modern console ports
 * (N64, Dreamcast, Saturn, Neo Geo, Jaguar, PS2, PSP, Xbox, GC, Wii, Switch,
 * 3DS, NDS, MS-DOS, PortMaster, WASM, Android). Backends can query or extend
 * these hooks when enabling native GPU/VDP/RDP/PVR2 rendering paths. */

void maco_console_set_video_mode(int16_t mode) {
    hw_console_mode = mode;
#ifdef N64
    {
        extern uint8_t maco_n64_mode7_active;
        maco_n64_mode7_active = (mode == 7) ? 1u : 0u;
    }
#elif defined(MACONDO_NATIVE_SATURN)
    {
        extern void maco_saturn_set_video_mode(int16_t mode);
        maco_saturn_set_video_mode(mode);
    }
#endif
}
void maco_console_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer < 4) { hw_console_sx[layer] = sx; hw_console_sy[layer] = sy; }
}
void maco_console_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                                   int16_t angle, int16_t px, int16_t py) {
    if (layer < 4) {
        hw_console_aff_sx[layer] = sx; hw_console_aff_sy[layer] = sy;
        hw_console_aff_ang[layer] = angle;
        hw_console_aff_px[layer] = px; hw_console_aff_py[layer] = py;
    }
}
void maco_console_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    hw_console_hdma_type = type; hw_console_hdma_p1 = p1; hw_console_hdma_p2 = p2;
#ifdef MACONDO_NATIVE_VITA
    if (type == 5) {
        rc_init(&vita_rc_state);
        vita_rc_state.map_base = p1;
        vita_rc_state.zbuf_base = p2;
        vita_rc_state.active = 1;
        vita_rc_state.textures_ready = 0;
        memset(vita_rc_state.tex_loaded, 0, sizeof(vita_rc_state.tex_loaded));
    } else if (type == 6) {
        vita_rc_state.px_maco = p1;
        vita_rc_state.py_maco = p2;
    } else if (type == 7 && vita_rc_state.active) {
        vita_rc_state.ang_deg = p1;
        vita_rc_state.bob_y = p2;
        vita_rc_ensure_textures();
        rc_sync_map(&vita_rc_state, maco_array_cells, vita_rc_state.map_base, MACONDO_ARRAY_CELLS);
        rc_render(&vita_rc_state, maco_array_cells, vita_rc_state.zbuf_base, MACONDO_ARRAY_CELLS);
    }
#endif
}
void maco_console_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                                 int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
#if !defined(MACONDO_NEOGEO) && !defined(MACONDO_NATIVE_ASTROCADE) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ATARIST) && !defined(MACONDO_NATIVE_AMIGA) && !defined(MACONDO_NATIVE_X68000) && !defined(MACONDO_NATIVE_VB) && !defined(MACONDO_NATIVE_PCFX) && !defined(MACONDO_NATIVE_PC88)
    if (SPRITE_IMAGE_MISSING((uint8_t)id) || sprite_count >= CONSOLE_SPRITE_CAP) return;
    sprite_sx_queue[sprite_count] = sx ? sx : 100;
    sprite_sy_queue[sprite_count] = sy ? sy : 100;
    sprite_angle_queue[sprite_count] = angle;
    if (hw_console_blend_mode == 1 && hw_console_blend_alpha < alpha)
        alpha = hw_console_blend_alpha;
    else if (hw_console_blend_mode == 4 && alpha > 128)
        alpha = 128;
    sprite_alpha_queue[sprite_count] = alpha;
    *sprite_graph_cursor++ = (uint8_t)id;
    *sprite_flip_cursor++ = flip;
    *sprite_x_cursor++ = x;
    *sprite_y_cursor++ = y;
    sprite_count++;
#else
    (void)sx; (void)sy; (void)angle; (void)alpha;
    plat_draw_sprite((uint8_t)id, x, y, flip);
#endif
}
void maco_console_set_blend(uint8_t mode, uint8_t alpha) {
    hw_console_blend_mode = mode; hw_console_blend_alpha = alpha;
}
void maco_console_set_mosaic(uint8_t level) {
    hw_console_mosaic = level > 15 ? 15 : level;
}
void maco_console_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    hw_console_win_x1 = x1; hw_console_win_y1 = y1;
    hw_console_win_x2 = x2; hw_console_win_y2 = y2;
}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((weak)) void console_audio_set_reverb(uint8_t depth) { (void)depth; }
__attribute__((weak)) void console_audio_set_pan(int16_t handle, int16_t pan) { (void)handle; (void)pan; }
#endif
void maco_console_set_reverb(uint8_t depth) {
    hw_console_reverb = depth;
#if defined(__GNUC__) || defined(__clang__)
    console_audio_set_reverb(depth);
#endif
}
void maco_console_set_audio_pan(int16_t handle, int16_t pan) {
#if defined(__GNUC__) || defined(__clang__)
    console_audio_set_pan(handle, pan);
#else
    (void)handle; (void)pan;
#endif
}
#endif
