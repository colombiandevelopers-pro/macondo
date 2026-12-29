/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Shared ROM resource/rendering HAL. GPL-2.0. */
#include "console_assets.h"
#include "audio.h"
#include "../../vm/bytecode.h"
#include "game_console_assets.h"

static uint16_t keys, previous;
static uint16_t keys_mp[HAL_KEY_MAX_PLAYERS], previous_mp[HAL_KEY_MAX_PLAYERS];
static uint8_t text_color;
static uint8_t loaded[CONSOLE_ASSET_COUNT + CONSOLE_MAP_COUNT + 1];
static const ConsoleAsset* font;
static uint8_t fade_r, fade_g, fade_b, fade_alpha;
static int16_t fade_start, fade_target;
static uint16_t fade_frames, fade_elapsed;
static uint8_t scroll_type;
static uint16_t scroll_id;
static int16_t scroll_speed_x, scroll_speed_y;
static int32_t scroll_x, scroll_y;

static int find_asset(uint16_t id, uint8_t type) {
    for (unsigned i = 0; i != CONSOLE_ASSET_COUNT; i++)
        if (console_assets[i].id == id && console_assets[i].type == type) return (int)i;
    return -1;
}
static int find_map(uint16_t id) {
    for (unsigned i = 0; i != CONSOLE_MAP_COUNT; i++) if (console_maps[i].id == id) return (int)i;
    return -1;
}
static const ConsoleImage* ready_image(uint16_t id) {
    int index = find_asset(id, ASSET_SPRITE);
    return index >= 0 && loaded[index] ? &console_images[console_assets[index].image] : NULL;
}
#if defined(__GNUC__) || defined(__clang__)
__attribute__((weak)) uint16_t console_input_poll_ex(void) { return (uint16_t)console_input_poll(); }
__attribute__((weak)) uint16_t console_input_poll_player(uint8_t player) {
    return player == 0 ? console_input_poll_ex() : 0u;
}
void console_hal_poll(void) {
    for (uint8_t p = 0; p < HAL_KEY_MAX_PLAYERS; p++) {
        previous_mp[p] = keys_mp[p];
        keys_mp[p] = console_input_poll_player(p);
    }
    previous = keys_mp[0];
    keys = keys_mp[0];
}
#else
void console_hal_poll(void) {
    previous = keys;
    keys = (uint16_t)console_input_poll();
    previous_mp[0] = previous;
    keys_mp[0] = keys;
}
#endif
void hal_init(int16_t w, int16_t h, const char* title) {
    (void)w; (void)h; (void)title;
    keys = previous = text_color = 0;
    font = NULL;
    for (unsigned i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    fade_alpha = fade_frames = fade_elapsed = scroll_type = 0;
    fade_r = fade_g = fade_b = 0;
    console_video_init();
#if MACONDO_TARGET_PORT == 7 || defined(MACONDO_DISC_EXTERNAL_ASSETS)
    if (!console_disc_graphics_init()) {
        fprintf(stderr, "Cannot load ASSETS/GRAPHICS.BIN\n");
        exit(1);
    }
#endif
    console_audio_initialize();
}
void hal_shutdown(void) {
    console_audio_shutdown();
#if MACONDO_TARGET_PORT == 7 || defined(MACONDO_DISC_EXTERNAL_ASSETS)
    free(console_disc_graphics);
    console_disc_graphics = NULL;
#endif
    console_video_shutdown();
}
bool hal_should_close(void) { return false; }
bool hal_key_down(HalKey key) {
    int player = (int)key / HAL_KEY_PLAYER_STRIDE;
    int btn = (int)key % HAL_KEY_PLAYER_STRIDE;
    return key >= 0 && player < HAL_KEY_MAX_PLAYERS && (keys_mp[player] & (1u << btn)) != 0;
}
bool hal_key_pressed(HalKey key) {
    int player = (int)key / HAL_KEY_PLAYER_STRIDE;
    int btn = (int)key % HAL_KEY_PLAYER_STRIDE;
    return key >= 0 && player < HAL_KEY_MAX_PLAYERS && (keys_mp[player] & ~previous_mp[player] & (1u << btn)) != 0;
}
void hal_begin_frame(void) {
    console_video_begin();
    if (fade_elapsed < fade_frames) {
        fade_elapsed++;
        fade_alpha = fade_start + (int32_t)(fade_target-fade_start) * fade_elapsed / fade_frames;
    }
}
void hal_end_frame(void) { console_video_overlay(fade_r, fade_g, fade_b, fade_alpha); console_audio_update(); console_video_present(); }
void hal_draw_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    if (!s || x < 0 || y < 0 || x > 312 || y > 224) return;
    if (font) {
        const ConsoleImage* image = &console_images[font->image];
        int origin = x;
        while (*s && y <= 224) {
            unsigned ch = (unsigned char)*s++;
            if (ch == '\n') { x = origin; y += 16; continue; }
            if (ch < 32 || ch > 126) ch = '?';
            unsigned glyph = ch - 32;
            if (x + 16 <= 320) console_video_image(image, (glyph % 16)*16, (glyph / 16)*16, 16, 16, x, y, 0);
            x += font->advances[glyph];
        }
        return;
    }
    char clipped[41]; unsigned n = 0, capacity = (unsigned)(320-x)/8;
    while (s[n] && n < capacity) {
        unsigned char c = (unsigned char)s[n];
        clipped[n++] = c >= 32 && c <= 126 ? (char)c : '?';
    }
    clipped[n] = '\0';
    console_video_text(clipped, x, y, color ? color : text_color);
}
void hal_set_font(uint16_t id) {
    int index = find_asset(id, ASSET_FONT);
    font = index >= 0 && loaded[index] ? &console_assets[index] : NULL;
}
void hal_set_text_color(uint8_t color) { text_color = color; }
uint16_t hal_benchmark_clock(void) { return console_clock(); }
uint16_t hal_benchmark_clock_hz(void) { return console_clock_hz(); }
void hal_set_render_mode(uint8_t mode) { (void)mode; }
uint8_t hal_render_mode(void) { return HAL_RENDER_IMMEDIATE; }
uint16_t hal_max_sprites(void) { return 128; }
bool hal_register_resource(const char* p, unsigned char* d, size_t n) { (void)p; (void)d; (void)n; return false; }
bool hal_register_resource_archive(const char* p, const char* a, long o, size_t s, size_t n, bool z) { (void)p; (void)a; (void)o; (void)s; (void)n; (void)z; return false; }
void hal_register_asset(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; }
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    (void)path;
    if (type == ASSET_SOUND || type == ASSET_MUSIC) return console_audio_load(id, type);
    int index = type == ASSET_TILED ? find_map(id) : find_asset(id, type);
    if (index < 0) return false;
    if (type == ASSET_TILED) index += CONSOLE_ASSET_COUNT;
    loaded[index] = 1;
    return true;
}
void hal_unload_resource(uint16_t id, uint8_t type) {
    if (type == ASSET_SOUND || type == ASSET_MUSIC) { console_audio_unload(id, type); return; }
    int index = type == ASSET_TILED ? find_map(id) : find_asset(id, type);
    if (index < 0) return;
    if (type == ASSET_TILED) index += CONSOLE_ASSET_COUNT;
    else if (font == &console_assets[index]) font = NULL;
    loaded[index] = 0;
}
bool hal_load_sprite(uint16_t id, const char* p) { return hal_load_resource(id, ASSET_SPRITE, p); }
void hal_unload_all_sprites(void) {
    for (unsigned i = 0; i != CONSOLE_ASSET_COUNT; i++) if (console_assets[i].type == ASSET_SPRITE) loaded[i] = 0;
}
void hal_draw_sprite(uint16_t id, int16_t x, int16_t y, uint8_t flip) {
    const ConsoleImage* image = ready_image(id);
    if (image) console_video_image(image, 0, 0, image->width, image->height, x-image->width/2, y-image->height/2, flip);
}
void hal_draw_background(uint16_t id) {
    const ConsoleImage* image = ready_image(id);
    if (image) console_video_image(image, 0, 0, image->width, image->height, 0, 0, 0);
}
/* The shared VM console path only has one background layer. */
void hal_draw_background_layer(uint16_t id, uint8_t layer) {
    if (!layer) hal_draw_background(id);
}
void hal_clear_background(void) {}
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) { fade_r = r; fade_g = g; fade_b = b; }
static void fade_to(uint8_t target, uint16_t frames) {
    fade_start = fade_alpha; fade_target = target; fade_frames = frames; fade_elapsed = 0;
    if (!frames) fade_alpha = target;
}
void hal_fade_in(uint16_t frames) { fade_alpha = 255; fade_to(0, frames); }
void hal_fade_out(uint16_t frames) { fade_to(255, frames); }
static void draw_map(int32_t sx, int32_t sy, uint8_t index) {
    unsigned count = CONSOLE_MAP_COUNT;
    if (index >= count || !loaded[CONSOLE_ASSET_COUNT+index]) return;
    const ConsoleMap* map = &console_maps[index];
    for (unsigned layer = 0; layer < map->layers; layer++) {
        for (unsigned row = 0; row < map->height; row++) {
            int32_t y = (int32_t)row*map->tile_height-sy;
            if (y <= -(int32_t)map->tile_height || y >= 240) continue;
            for (unsigned col = 0; col < map->width; col++) {
                int32_t x = (int32_t)col*map->tile_width-sx;
                if (x <= -(int32_t)map->tile_width || x >= 320) continue;
                uint32_t cell = map->cells[(layer*map->height+row)*map->width+col];
                unsigned image = cell & 0x00ffffff;
                if (!image) continue;
                uint8_t flip = ((cell >> 31) & 1) | ((cell >> 29) & 2) | ((cell >> 27) & 4);
                console_video_image(&console_images[image-1], 0, 0, map->tile_width, map->tile_height, x, y, flip);
            }
        }
    }
}
void hal_draw_tilemap(int16_t x, uint8_t id) { draw_map(x, 0, id); }
void hal_script_map_bind(const uint16_t* cells, const uint8_t* solid, uint8_t width, uint8_t height) {
    (void)cells; (void)solid; (void)width; (void)height;
}
void hal_script_map_clear(void) {}
bool hal_platform_solid(uint8_t id, int16_t x, int16_t y) {
    unsigned count = CONSOLE_MAP_COUNT;
    if (id >= count || !loaded[CONSOLE_ASSET_COUNT+id] || x < 0 || y < 0) return false;
    const ConsoleMap* map = &console_maps[id];
    unsigned tx = x/map->tile_width, ty = y/map->tile_height;
    return tx < map->width && ty < map->height && map->solid[ty*map->width+tx] != 0;
}
void hal_scroll_start(uint8_t type, uint16_t id, int16_t x, int16_t y) {
    scroll_type = type; scroll_id = id; scroll_speed_x = x; scroll_speed_y = y; scroll_x = scroll_y = 0;
}
void hal_scroll_stop(void) { scroll_type = 0; }
static int32_t wrap(int32_t value, int32_t size) { value %= size; return value < 0 ? value+size : value; }
void hal_scroll_draw(void) {
    int32_t w, h;
    const ConsoleImage* image = NULL;
    if (scroll_type == ASSET_SPRITE) { image = ready_image(scroll_id); if (!image) return; w = image->width; h = image->height; }
    else {
        unsigned count = CONSOLE_MAP_COUNT;
        if (scroll_type != ASSET_TILED || scroll_id >= count) return;
        w = (int32_t)console_maps[scroll_id].width*console_maps[scroll_id].tile_width;
        h = (int32_t)console_maps[scroll_id].height*console_maps[scroll_id].tile_height;
    }
    scroll_x = wrap(scroll_x+scroll_speed_x, w); scroll_y = wrap(scroll_y+scroll_speed_y, h);
    for (int32_t y = -scroll_y; y < 240; y += h) for (int32_t x = -scroll_x; x < 320; x += w) {
        if (image) console_video_image(image, 0, 0, image->width, image->height, x, y, 0);
        else draw_map(-x, -y, scroll_id);
    }
}
