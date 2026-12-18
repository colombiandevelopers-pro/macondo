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
#ifdef MACONDO_NATIVE_FMTOWNS
void console_video_dirty(int16_t x, int16_t y, uint16_t w, uint16_t h);
#endif
#include "../../hal/hal_gfx.h"

static uint8_t keys, pressed, sprite_count, text_count, music_id;
static int16_t render_mode;
static uint8_t font_id;
static uint8_t scroll_active, scroll_type, scroll_id;
static int16_t scroll_x, scroll_y, scroll_speed_x, scroll_speed_y;
static uint8_t benchmark_started;
static uint16_t benchmark_start, benchmark_frames, benchmark_fps;
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
static uint8_t graphics_ready;
#endif
#define CONSOLE_SPRITE_CAP (MACO_MAX_ENTITIES < 64 ? 64 : MACO_MAX_ENTITIES)
static struct { uint8_t graph, flip; int16_t x, y; } sprites[CONSOLE_SPRITE_CAP];
static struct { const char *text; int16_t value, x, y; uint8_t number; } texts[16];
static uint16_t sprite_image[256];
static uint16_t fade_alpha, fade_target, fade_frames, fade_left;
static uint8_t fade_r, fade_g, fade_b;

static const ConsoleAsset* console_asset(uint8_t id, uint8_t type) {
    for (unsigned i = 0; i < CONSOLE_ASSET_COUNT; i++)
        if (console_assets[i].id == id && console_assets[i].type == type) return &console_assets[i];
    return NULL;
}

static uint8_t asset_ready(uint8_t id, uint8_t type) {
    for (uint8_t i = 0; i < maco_asset_count; i++)
        if (maco_asset_ids[i] == id && maco_asset_types[i] == type) return maco_res[i];
    return 0;
}

int16_t maco_render_mode(void) { return render_mode; }
void maco_set_render_mode(int16_t mode) {
    render_mode = (int16_t)(mode < 0 ? 0 : mode > 2 ? 2 : mode);
}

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
        if (id >= CONSOLE_MAP_COUNT || !maco_res[maco_map_res[id]]) return;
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
    const ConsoleImage* image;
    if (level >= CONSOLE_MAP_COUNT || script_map_ready[level]) return;
    image = map_image_for_level(level);
    if (!image || !image->pixels) return;
    script_map_pixels[level] = (uint16_t*)malloc(MACO_SCRIPT_MAP_PIXELS * sizeof(uint16_t));
    if (!script_map_pixels[level]) return;
    memcpy(script_map_pixels[level], image->pixels, MACO_SCRIPT_MAP_PIXELS * sizeof(uint16_t));
    script_clear_color = image->pixels[0];
    script_map_ready[level] = 1;
}

static uint16_t script_tile_pixel(uint16_t pixel) {
#if MACONDO_TARGET_PORT == 57
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    return (uint16_t)(0x8000u | (g << 10) | (r << 5) | b);
#elif MACONDO_TARGET_PORT == 36 || MACONDO_TARGET_PORT == 37 || MACONDO_TARGET_PORT == 38 || \
    MACONDO_TARGET_PORT == 39 || MACONDO_TARGET_PORT == 40 || MACONDO_TARGET_PORT == 42 || \
    MACONDO_TARGET_PORT == 43 || MACONDO_TARGET_PORT >= 46
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    return (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32) | b);
#elif MACONDO_TARGET_PORT == 41 || MACONDO_TARGET_PORT == 44 || MACONDO_TARGET_PORT == 45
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
    render_mode = 0;
    font_id = 0;
    scroll_active = 0;
    scroll_x = scroll_y = 0;
    scroll_speed_x = scroll_speed_y = 0;
    benchmark_started = 0;
    benchmark_start = benchmark_frames = benchmark_fps = 0;
#if MACO_SCRIPT_MAP
    for (unsigned i = 0; i < (CONSOLE_MAP_COUNT ? CONSOLE_MAP_COUNT : 1); i++) {
        script_map_pixels[i] = NULL;
        script_map_ready[i] = 0;
    }
#endif
    for (unsigned i = 0; i < 256; i++) sprite_image[i] = 0xffff;
    for (unsigned i = 0; i < CONSOLE_ASSET_COUNT; i++)
        if (console_assets[i].type == 1 && console_assets[i].id < 256)
            sprite_image[console_assets[i].id] = console_assets[i].image;
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    /* Native Dreamcast assets live in GRAPHICS.BIN, not linked ROM arrays. */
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
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    if (!graphics_ready) return 0;
#endif
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0 || level >= CONSOLE_MAP_COUNT) return 0;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        uint8_t solid = maco_script_map_solid[(y >> 4) * 40 + (x >> 4)];
        return solid == 0xFF ? 0 : solid;
    }
#endif
    return console_maps[level].solid[(y >> 4) * 40 + (x >> 4)];
}
void plat_begin_frame(void) { sprite_count = text_count = 0; }
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_image[graph] == 0xffff || sprite_count == CONSOLE_SPRITE_CAP) return;
    sprites[sprite_count].graph = graph; sprites[sprite_count].flip = flip;
    sprites[sprite_count].x = x;
    sprites[sprite_count++].y = y;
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
static void draw_map(int16_t scroll) {
#if MACO_SCRIPT_MAP
    if (maco_script_map_active && maco_platform_level < CONSOLE_MAP_COUNT &&
        script_map_ready[maco_platform_level]) {
        ConsoleCanvas canvas = console_video_canvas();
        if (!canvas.pixels || !script_map_pixels[maco_platform_level]) return;
        for (unsigned row = 0; row < 240; row++)
            memcpy(canvas.pixels + row * canvas.stride,
                   script_map_pixels[maco_platform_level] + row * 640 + scroll,
                   320 * sizeof(uint16_t));
#ifdef MACONDO_NATIVE_FMTOWNS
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
#ifdef MACONDO_NATIVE_ASTROCADE
    console_video_map(image, scroll);
    return;
#endif
#if !defined(MACONDO_NATIVE_3DO) && !defined(MACONDO_NATIVE_CDI) && !defined(MACONDO_NATIVE_PLAYDATE) && !defined(MACONDO_NATIVE_ASTROCADE)
    if (!image->pixels) return;
    ConsoleCanvas canvas = console_video_canvas();
    if (!canvas.pixels) return;
    for (unsigned row = 0; row < 240; row++)
        memcpy(canvas.pixels + row * canvas.stride, image->pixels + row * 640 + scroll, 320 * sizeof(uint16_t));
#ifdef MACONDO_NATIVE_FMTOWNS
    console_video_dirty(0, 0, 320, 240);
#endif
#endif
#endif
}
static void overlay(void) {
#ifdef MACONDO_NATIVE_CDI
    console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
#elif defined(MACONDO_NATIVE_3DO)
    if (fade_alpha) console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);
#elif defined(MACONDO_NEOGEO) || defined(MACONDO_NATIVE_PLAYDATE) || defined(MACONDO_NATIVE_ASTROCADE)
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
#ifdef MACONDO_NATIVE_FMTOWNS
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
      MACONDO_TARGET_PORT >= 46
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
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    if (!graphics_ready) return NULL;
#endif
    uint8_t id = layer < MACO_BACKGROUND_LAYERS ? maco_background_ids[layer] : 0;
    if (!maco_background_ready_layer(layer) || sprite_image[id] == 0xffff) return NULL;
    return &console_images[sprite_image[id]];
}
static const ConsoleImage* background_image(void) { return background_image_layer(0); }
/* Transparent sky strips repeat horizontally. Layer 0 moves at half the camera
 * speed; higher layers move progressively slower, the classic depth cue. */
static void draw_parallax(int16_t scroll) {
    int layer;
    for (layer = MACO_BACKGROUND_LAYERS - 1; layer >= 0; --layer) {
        const ConsoleImage* image = background_image_layer((uint8_t)layer);
        if (!image || !image->width || image->height >= 240) continue;
        int16_t offset = (int16_t)((uint16_t)(scroll / (2 << layer)) % image->width);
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
        if (scroll_id >= CONSOLE_MAP_COUNT) return;
        if (!maco_res[maco_map_res[scroll_id]]) { scroll_active = 0; return; }
        image = &console_images[console_native_map_image[scroll_id]];
#endif
    } else {
        return;
    }
    if (!image->pixels || !image->width || !image->height) return;
    scroll_x = (int16_t)wrap_coordinate(scroll_x + scroll_speed_x, image->width);
    scroll_y = (int16_t)wrap_coordinate(scroll_y + scroll_speed_y, image->height);
    for (int y = -scroll_y; y < MACO_VIEW_H; y += image->height)
        for (int x = -scroll_x; x < MACO_VIEW_W; x += image->width)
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
    if (fade_left) {
        fade_left--;
        fade_alpha = fade_target ? 255 - (uint32_t)fade_left * 255 / fade_frames : (uint32_t)fade_left * 255 / fade_frames;
    }
#ifdef MACONDO_NATIVE_NDS
    {
        const ConsoleImage* cover = NULL;
        if (tiled && maco_platform_level < CONSOLE_MAP_COUNT)
            cover = &console_images[console_native_map_image[maco_platform_level]];
        /* Native map images are opaque and 640x240; draw_map overwrites the
         * complete 320x240 canvas, so clearing it first is wasted memory
         * bandwidth on the slow ARM9 main-RAM bus. */
        if (!cover || !cover->pixels || cover->width < MACO_VIEW_W || cover->height < MACO_VIEW_H)
            console_video_begin();
    }
#else
    console_video_begin();
#endif
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    if (!graphics_ready) console_video_text("DISC GRAPHICS ERROR", 0, 0, 15);
#endif
    const ConsoleImage *background = background_image();
    /* Short images are parallax strips; 320x240 images keep the historical
     * full-frame background behavior. */
    bool parallax = false;
    for (uint8_t layer = 0; layer < MACO_BACKGROUND_LAYERS; ++layer) {
        const ConsoleImage *strip = background_image_layer(layer);
        if (strip && strip->height < 240) parallax = true;
    }
    if (background && !(scroll_active && scroll_type == 1) && (!tiled || background->height >= 240))
        console_video_image(background, 0, 0, background->width, background->height, 0, 0, 0);
    if (scroll_active) draw_scroll();
#ifdef MACONDO_DREAMCAST_EXTERNAL_MAPS
    if (graphics_ready && tiled && maco_platform_level < CONSOLE_MAP_COUNT) draw_map(scroll_x);
#else
    if (tiled && maco_platform_level < CONSOLE_MAP_COUNT) draw_map(scroll_x);
#endif
    if (tiled && parallax) draw_parallax(scroll_x);
    for (unsigned i = 0; i < sprite_count; i++) {
        const ConsoleImage *image = &console_images[sprite_image[sprites[i].graph]];
        console_video_image(image, 0, 0, image->width, image->height,
                            sprites[i].x - (image->width / 2), sprites[i].y - (image->height / 2),
                            sprites[i].flip);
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
        if (font_id) draw_font_text(str, texts[i].x, texts[i].y);
        else console_video_text(str, texts[i].x, texts[i].y, 15);
    }
    overlay();
    console_audio_update(); console_video_present();
    uint8_t next = console_input_poll();
    pressed = next & ~keys; keys = next;
}
void plat_clear_scene(void) { scroll_active = 0; hal_stop_sound_effects(); }
#if defined(MACONDO_NATIVE_SATURN) || defined(MACONDO_NEOGEO) || defined(MACONDO_TARGET_N64) || defined(N64) || \
    (MACONDO_TARGET_PORT >= 39 && MACONDO_TARGET_PORT <= 43)
int main(void) { maco_run(); return 0; }
#endif
uint8_t maco_key_down(uint8_t key) { return key < 7 && (keys & (1 << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (pressed & (1 << key)) != 0; }
static void fill_save_name(char* name, uint8_t id) {
    name[0] = 'v';
    name[1] = (char)('0' + (id / 10u) % 10u);
    name[2] = (char)('0' + (id % 10u));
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
