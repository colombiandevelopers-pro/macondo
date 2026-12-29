/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native MS-DOS backend using DJGPP and Allegro 4 (DOSlegro). GPL-2.0. */
#include <allegro.h>
#include <stdlib.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif

#define DOS_AUDIO_RATE   22050
#define DOS_AUDIO_FRAMES 2048

enum {
    DOS_VIDEO_NONE = 0,
    DOS_VIDEO_16BPP,
    DOS_VIDEO_16BPP_2X,
    DOS_VIDEO_8BPP_240,
    DOS_VIDEO_8BPP_200
};

static BITMAP *frame_bmp;
static int video_mode_kind = DOS_VIDEO_NONE;
static uint8_t *rgb565_to_8;
static BITMAP *frame8_bmp;

static volatile unsigned long timer_ticks;
static volatile unsigned long frame_ticks;

static AUDIOSTREAM *audio_stream;
static int16_t mix_buffer[DOS_AUDIO_FRAMES * 2];
static bool audio_ready;
static bool joy_ready;

static void dos_timer_handler(void) {
    timer_ticks++;
    frame_ticks++;
}
END_OF_STATIC_FUNCTION(dos_timer_handler)

bool console_audio_platform_init(void) {
    if (audio_ready) return true;
    reserve_voices(2, 0);
    if (install_sound(DIGI_AUTODETECT, MIDI_NONE, NULL) != 0) {
        return false;
    }
    if (!digi_driver || digi_driver->id == DIGI_NONE) {
        remove_sound();
        return false;
    }
    audio_stream = play_audio_stream(DOS_AUDIO_FRAMES, 16, 1, DOS_AUDIO_RATE, 255, 128);
    if (!audio_stream) {
        remove_sound();
        return false;
    }
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    if (audio_stream) {
        stop_audio_stream(audio_stream);
        audio_stream = NULL;
    }
    remove_sound();
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    if (!audio_ready || !audio_stream) return;
    uint16_t *out = (uint16_t *)get_audio_stream_buffer(audio_stream);
    if (!out) return;
    console_audio_mix(mix_buffer, DOS_AUDIO_FRAMES, DOS_AUDIO_RATE);
    /* Allegro 4 16-bit audio streams use unsigned 0..65535 samples (0x8000 = 0). */
    for (unsigned i = 0; i < DOS_AUDIO_FRAMES * 2; i++) {
        out[i] = (uint16_t)((uint16_t)mix_buffer[i] ^ 0x8000u);
    }
    free_audio_stream_buffer(audio_stream);
}

static void init_8bpp_fallback(void) {
    PALETTE pal;
    for (int i = 0; i < 256; i++) {
        int r = (i >> 5) & 7;
        int g = (i >> 2) & 7;
        int b = i & 3;
        pal[i].r = (unsigned char)((r * 63 + 3) / 7);
        pal[i].g = (unsigned char)((g * 63 + 3) / 7);
        pal[i].b = (unsigned char)((b * 63 + 1) / 3);
    }
    set_palette(pal);
    rgb565_to_8 = (uint8_t *)malloc(65536u);
    if (rgb565_to_8) {
        for (unsigned p = 0; p < 65536u; p++) {
            unsigned r = (p >> 13) & 7u;
            unsigned g = (p >> 8) & 7u;
            unsigned b = (p >> 3) & 3u;
            rgb565_to_8[p] = (uint8_t)((r << 5) | (g << 2) | b);
        }
    }
    frame8_bmp = create_bitmap_ex(8, 320, video_mode_kind == DOS_VIDEO_8BPP_200 ? 200 : 240);
}

void console_video_init(void) {
    if (allegro_init() != 0) {
        exit(1);
    }
    install_timer();
    install_keyboard();
    joy_ready = (install_joystick(JOY_TYPE_AUTODETECT) == 0 && num_joysticks > 0);

    LOCK_VARIABLE(timer_ticks);
    LOCK_VARIABLE(frame_ticks);
    LOCK_FUNCTION(dos_timer_handler);
    install_int_ex(dos_timer_handler, BPS_TO_TIMER(60));

    set_color_depth(16);
    if (set_gfx_mode(GFX_AUTODETECT, 320, 240, 0, 0) == 0) {
        video_mode_kind = DOS_VIDEO_16BPP;
    } else if (set_gfx_mode(GFX_AUTODETECT, 640, 480, 0, 0) == 0) {
        video_mode_kind = DOS_VIDEO_16BPP_2X;
    } else {
        set_color_depth(8);
        if (set_gfx_mode(GFX_MODEX, 320, 240, 0, 0) == 0) {
            video_mode_kind = DOS_VIDEO_8BPP_240;
            init_8bpp_fallback();
        } else if (set_gfx_mode(GFX_VGA, 320, 200, 0, 0) == 0) {
            video_mode_kind = DOS_VIDEO_8BPP_200;
            init_8bpp_fallback();
        } else {
            allegro_exit();
            exit(1);
        }
    }

    frame_bmp = create_bitmap_ex(16, 320, 240);
    if (!frame_bmp) {
        console_video_shutdown();
        exit(1);
    }
    clear_to_color(frame_bmp, 0);
}

void console_video_shutdown(void) {
    remove_int(dos_timer_handler);
    if (frame_bmp) {
        destroy_bitmap(frame_bmp);
        frame_bmp = NULL;
    }
    if (frame8_bmp) {
        destroy_bitmap(frame8_bmp);
        frame8_bmp = NULL;
    }
    free(rgb565_to_8);
    rgb565_to_8 = NULL;
    set_gfx_mode(GFX_TEXT, 0, 0, 0, 0);
    allegro_exit();
}

void console_video_begin(void) {
    if (frame_bmp) {
        clear_to_color(frame_bmp, 0);
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!frame_bmp || !text) return;
    textout_ex(frame_bmp, font, text, x, y, 0xFFFF, -1);
}

void console_video_present(void) {
    if (!frame_bmp) return;
    while (frame_ticks == 0) {
        console_audio_platform_pump();
        rest(0);
    }
    if (frame_ticks > 4) {
        frame_ticks = 0;
    } else {
        frame_ticks--;
    }
    console_audio_platform_pump();

    if (video_mode_kind == DOS_VIDEO_16BPP) {
        blit(frame_bmp, screen, 0, 0, 0, 0, 320, 240);
    } else if (video_mode_kind == DOS_VIDEO_16BPP_2X) {
        stretch_blit(frame_bmp, screen, 0, 0, 320, 240, 0, 0, 640, 480);
    } else if (frame8_bmp && rgb565_to_8) {
        int rows = (video_mode_kind == DOS_VIDEO_8BPP_200) ? 200 : 240;
        for (int y = 0; y < rows; y++) {
            const uint16_t *src = (const uint16_t *)frame_bmp->line[y];
            uint8_t *dst = frame8_bmp->line[y];
            for (int x = 0; x < 320; x++) {
                dst[x] = rgb565_to_8[src[x]];
            }
        }
        blit(frame8_bmp, screen, 0, 0, 0, 0, 320, rows);
    }
}

uint16_t console_input_poll_ex(void) {
    uint16_t keys = 0;
    if (keyboard_needs_poll()) poll_keyboard();
    if ((key[KEY_ALT] && key[KEY_X]) || ((key[KEY_LCONTROL] || key[KEY_RCONTROL]) && key[KEY_Q])) {
        console_audio_platform_shutdown();
        console_video_shutdown();
        exit(0);
    }
    if (key[KEY_LEFT] || key[KEY_A]) keys |= 1u << HAL_KEY_LEFT;
    if (key[KEY_RIGHT] || key[KEY_D]) keys |= 1u << HAL_KEY_RIGHT;
    if (key[KEY_UP] || key[KEY_W]) keys |= 1u << HAL_KEY_UP;
    if (key[KEY_DOWN] || key[KEY_S]) keys |= 1u << HAL_KEY_DOWN;
    if (key[KEY_SPACE] || key[KEY_Z] || key[KEY_LCONTROL]) keys |= 1u << HAL_KEY_FIRE;
    if (key[KEY_ESC] || key[KEY_X]) keys |= 1u << HAL_KEY_ESC;
    if (key[KEY_ENTER] || key[KEY_ENTER_PAD]) keys |= 1u << HAL_KEY_ENTER;
    if (key[KEY_RSHIFT] || key[KEY_TAB]) keys |= 1u << HAL_KEY_SELECT;
    if (key[KEY_C]) keys |= 1u << HAL_KEY_X;
    if (key[KEY_V]) keys |= 1u << HAL_KEY_Y;
    if (key[KEY_Q]) keys |= 1u << HAL_KEY_L;
    if (key[KEY_E]) keys |= 1u << HAL_KEY_R;

    if (joy_ready) {
        poll_joystick();
        if (joy[0].stick[0].axis[0].d1) keys |= 1u << HAL_KEY_LEFT;
        if (joy[0].stick[0].axis[0].d2) keys |= 1u << HAL_KEY_RIGHT;
        if (joy[0].stick[0].axis[1].d1) keys |= 1u << HAL_KEY_UP;
        if (joy[0].stick[0].axis[1].d2) keys |= 1u << HAL_KEY_DOWN;
        if (joy[0].num_buttons > 0 && joy[0].button[0].b) keys |= 1u << HAL_KEY_FIRE;
        if (joy[0].num_buttons > 1 && joy[0].button[1].b) keys |= 1u << HAL_KEY_ESC;
        if (joy[0].num_buttons > 2 && joy[0].button[2].b) keys |= 1u << HAL_KEY_X;
        if (joy[0].num_buttons > 3 && joy[0].button[3].b) keys |= 1u << HAL_KEY_Y;
        if (joy[0].num_buttons > 4 && joy[0].button[4].b) keys |= 1u << HAL_KEY_L;
        if (joy[0].num_buttons > 5 && joy[0].button[5].b) keys |= 1u << HAL_KEY_R;
        if (joy[0].num_buttons > 6 && joy[0].button[6].b) keys |= 1u << HAL_KEY_SELECT;
        if (joy[0].num_buttons > 7 && joy[0].button[7].b) keys |= 1u << HAL_KEY_ENTER;
    }
    return keys;
}
uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
    console_audio_platform_pump();
}

uint16_t console_clock(void) {
    return (uint16_t)timer_ticks;
}

uint16_t console_clock_hz(void) {
    return 60;
}

ConsoleCanvas console_video_canvas(void) {
    uint16_t stride = 320;
    if (frame_bmp && frame_bmp->h > 1) {
        stride = (uint16_t)((const uint16_t *)frame_bmp->line[1] - (const uint16_t *)frame_bmp->line[0]);
    }
    ConsoleCanvas canvas = {
        frame_bmp ? (uint16_t *)frame_bmp->line[0] : NULL,
        320,
        240,
        stride,
        CONSOLE_RGB565
    };
    return canvas;
}
