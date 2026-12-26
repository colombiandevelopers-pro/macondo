/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native CD-i soundmap tone driver. GPL-2.0.
 * A single Level A stereo soundmap (D_ASTRO, 18 sound groups) is looped
 * through the CD-i audio device. Music and SFX square waves are mixed into
 * the soundmap buffer whenever a note starts or changes. */
#include <string.h>
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#include <csd.h>
#include <sysio.h>
#include <cdfm.h>
#include <memory.h>

extern char *csd_devname();
extern void free();
extern int open();
extern int close();
extern int sc_atten();
extern int sm_creat();
extern int sd_loop();
extern int sm_out();
extern int sm_off();
extern int sm_close();

#define CDI_SOUND_GROUPS 18
#define CDI_MAP_BYTES (CDI_SOUND_GROUPS * 128)

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static bool map_dirty;
static int audio_path = -1;
static int audio_sm = -1;
static char *audio_buf;
static STAT_BLK audio_stat;
static uint16_t music_hz, sfx_hz;

static void build_soundmap(void) {
    unsigned char *p = (unsigned char *)audio_buf;
    int g, k, i;
    unsigned pm = 0, ps = 0;
    unsigned mhalf = 1, shalf = 1;
    if (!audio_buf) return;
    if (music_hz) {
        mhalf = 18900u / (unsigned)music_hz;
        if (mhalf < 1u) mhalf = 1u;
        if (mhalf > 4000u) mhalf = 4000u;
    }
    if (sfx_hz) {
        shalf = 18900u / (unsigned)sfx_hz;
        if (shalf < 1u) shalf = 1u;
        if (shalf > 4000u) shalf = 4000u;
    }
    {
        unsigned char *sg = p;
        for (i = 0; i < 16; i++) sg[i] = 0; /* F=0, R=0 */
        for (k = 0; k < 28; k++) {
            int a = 0, b = 0;
            int val;
            if (music_hz) a += (pm < mhalf) ? 32 : -32;
            if (sfx_hz) a += (ps < shalf) ? 48 : -48;
            if (music_hz) { pm++; if (pm >= mhalf * 2u) pm = 0; }
            if (sfx_hz) { ps++; if (ps >= shalf * 2u) ps = 0; }
            if (music_hz) b += (pm < mhalf) ? 32 : -32;
            if (sfx_hz) b += (ps < shalf) ? 48 : -48;
            if (music_hz) { pm++; if (pm >= mhalf * 2u) pm = 0; }
            if (sfx_hz) { ps++; if (ps >= shalf * 2u) ps = 0; }
            if (a > 127) a = 127;
            if (a < -128) a = -128;
            if (b > 127) b = 127;
            if (b < -128) b = -128;
            val = a;
            sg[16 + 0 + 4 * k] = (unsigned char)(signed char)val;
            sg[16 + 1 + 4 * k] = (unsigned char)(signed char)val;
            val = b;
            sg[16 + 2 + 4 * k] = (unsigned char)(signed char)val;
            sg[16 + 3 + 4 * k] = (unsigned char)(signed char)val;
        }
        {
            uint32_t first[32];
            uint32_t *d = (uint32_t *)(void *)p;
            for (i = 0; i < 32; i++) first[i] = d[i];
            for (g = 1; g < CDI_SOUND_GROUPS; g++) {
                uint32_t *dg = d + g * 32;
                for (i = 0; i < 32; i++) dg[i] = first[i];
            }
        }
    }
    map_dirty = false;
}

bool console_audio_platform_init(void) {
    int i;
    char *dev_name;
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    audio_path = -1;
    audio_sm = -1;
    audio_buf = NULL;
    dev_name = csd_devname(DT_AUDIO, 1);
    if (!dev_name) return false;
    audio_path = open(dev_name, UPDAT_);
    free(dev_name);
    if (audio_path < 0) return false;
    sc_atten(audio_path, 0);
    audio_stat.asy_stat = 0;
    audio_stat.asy_sig = 0;
    audio_sm = sm_creat(audio_path, D_ASTRO, CDI_SOUND_GROUPS, &audio_buf);
    if (audio_sm < 0 || !audio_buf) {
        close(audio_path);
        audio_path = -1;
        audio_sm = -1;
        return false;
    }
    for (i = 0; i < CDI_MAP_BYTES; i++) audio_buf[i] = 0;
    music_hz = sfx_hz = 0;
    map_dirty = false;
    sd_loop(audio_path, audio_sm, 0, 1, 0x0FFF);
    sm_out(audio_path, audio_sm, &audio_stat);
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    if (audio_path >= 0) sm_off(audio_path);
    if (audio_path >= 0 && audio_sm >= 0) sm_close(audio_path, audio_sm);
    if (audio_path >= 0) close(audio_path);
    audio_path = -1;
    audio_sm = -1;
    audio_buf = NULL;
    ready = false;
}

void console_audio_initialize(void) {
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void) {
    console_audio_platform_shutdown();
}

static int find_asset(uint16_t id, uint8_t type) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].id == id && console_tones[i].type == type) return i;
    return -1;
}

bool console_audio_load(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (index < 0) return false;
    loaded[index] = 1;
    return true;
}

void console_audio_unload(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (index < 0) return;
    loaded[index] = 0;
    if (music_index == index) {
        music_index = -1; music_handle = 0; music_hz = 0; map_dirty = true;
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; sfx_hz = 0; map_dirty = true;
    }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    const CdiTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        music_hz = tone->freqs[0];
        map_dirty = true;
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    sfx_hz = tone->freqs[0];
    map_dirty = true;
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const CdiTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; music_hz = 0; map_dirty = true; }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                music_hz = tone->freqs[music_pos];
                map_dirty = true;
            }
        }
    }
    if (sfx_index >= 0) {
        const CdiTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0; sfx_hz = 0; map_dirty = true;
            } else {
                sfx_left = tone->frames[sfx_pos];
                sfx_hz = tone->freqs[sfx_pos];
                map_dirty = true;
            }
        }
    }
    if (map_dirty) build_soundmap();
}

void console_audio_update(void) {
    console_audio_platform_pump();
}

bool hal_load_sound(uint16_t id, const char *path) {
    (void)path;
    return console_audio_load(id, ASSET_SOUND);
}

bool hal_load_music(uint16_t id, const char *path) {
    (void)path;
    return console_audio_load(id, ASSET_MUSIC);
}

void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }

void hal_stop_sound_effects(void) {
    if (sfx_index >= 0) {
        sfx_index = -1; sfx_handle = 0; sfx_hz = 0; map_dirty = true;
    }
}

void hal_stop_music(void) {
    if (music_index >= 0) {
        music_index = -1; music_handle = 0; music_hz = 0; map_dirty = true;
    }
}

void hal_unload_all_sounds(void) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND)
            console_audio_unload(console_tones[i].id, ASSET_SOUND);
}

void hal_unload_all_music(void) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC)
            console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}

void hal_stop_sound_handle(int16_t handle) {
    if (handle && sfx_handle == handle) {
        sfx_index = -1; sfx_handle = 0; sfx_hz = 0; map_dirty = true;
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; music_hz = 0; map_dirty = true;
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
