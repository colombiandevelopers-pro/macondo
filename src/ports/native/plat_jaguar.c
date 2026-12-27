/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Jaguar AOT adapter: cached compressed map blocks + pre-mirrored blitter sprites.
 * Reuses the established OP/video/SSI backend, never the Macondo VM. */
#include "maco_rt.h"
#include "console_backend.h"
#include "audio.h"
#include "maco_assets.h"

static uint8_t keys, pressed, sprite_count, text_count;
#define JAGUAR_SPRITE_CAP (MACO_MAX_ENTITIES < 128 ? 128 : MACO_MAX_ENTITIES)
static struct { uint8_t graph, flip; int16_t x, y; } sprites[JAGUAR_SPRITE_CAP];
static struct { const char *text; int16_t value, x, y; uint8_t number; } texts[16];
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
    sprites[sprite_count].graph = graph; sprites[sprite_count].flip = flip;
    sprites[sprite_count].x = x - 8; sprites[sprite_count++].y = y - 8;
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
    if (tiled) maco_world_width = (int16_t)(JAGUAR_MAP_WIDTH * 16);
    console_video_begin();
    if (tiled) jaguar_draw_map(maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0, scroll_x);
    for (unsigned i = 0; i < sprite_count; i++)
        console_video_image(&maco_sprites[maco_sprite_slot[sprites[i].graph]][sprites[i].flip & 1],
                            0, 0, 16, 16, sprites[i].x, sprites[i].y, 0);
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
