/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native WebAssembly backend using Emscripten SDL2: 320x240 RGB565 software
 * framebuffer, queued WebAudio stereo PCM and keyboard/gamepad input. GPL-2.0. */
#include <SDL.h>
#include <emscripten.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#include "game_console_font.h"
#include "game_console_save.h"

#define WASM_WIDTH        320
#define WASM_HEIGHT       240
#define WASM_AUDIO_RATE   22050
#define WASM_AUDIO_FRAMES 512
#define WASM_MAX_PADS     4

static uint16_t frame_pixels[WASM_WIDTH * WASM_HEIGHT];
static SDL_Window *window = NULL;
static SDL_Renderer *renderer = NULL;
static SDL_Texture *texture = NULL;

static SDL_AudioDeviceID audio_dev = 0;
static int16_t mix_buffer[WASM_AUDIO_FRAMES * 2];
static bool audio_ready = false;

static SDL_GameController *controllers[WASM_MAX_PADS];
static SDL_Joystick *joysticks[WASM_MAX_PADS];

static void refresh_pads(void) {
    for (int i = 0; i < WASM_MAX_PADS; i++) {
        if (controllers[i]) {
            SDL_GameControllerClose(controllers[i]);
            controllers[i] = NULL;
        }
        if (joysticks[i]) {
            SDL_JoystickClose(joysticks[i]);
            joysticks[i] = NULL;
        }
    }
    int count = SDL_NumJoysticks();
    int pad_idx = 0;
    for (int i = 0; i < count && pad_idx < WASM_MAX_PADS; i++) {
        if (SDL_IsGameController(i)) {
            controllers[pad_idx] = SDL_GameControllerOpen(i);
            if (controllers[pad_idx]) pad_idx++;
        } else {
            joysticks[pad_idx] = SDL_JoystickOpen(i);
            if (joysticks[pad_idx]) pad_idx++;
        }
    }
}

bool console_audio_platform_init(void) {
    if (audio_ready) return true;
    SDL_AudioSpec want, have;
    SDL_zero(want);
    want.freq = WASM_AUDIO_RATE;
    want.format = AUDIO_S16SYS;
    want.channels = 2;
    want.samples = WASM_AUDIO_FRAMES;
    want.callback = NULL;
    audio_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, 0);
    if (!audio_dev) return false;
    SDL_PauseAudioDevice(audio_dev, 0);
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    if (audio_dev) {
        SDL_CloseAudioDevice(audio_dev);
        audio_dev = 0;
    }
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    if (!audio_ready || !audio_dev) return;
    const Uint32 target_bytes = (Uint32)(WASM_AUDIO_FRAMES * 2 * sizeof(int16_t) * 2);
    while (SDL_GetQueuedAudioSize(audio_dev) < target_bytes) {
        console_audio_mix(mix_buffer, WASM_AUDIO_FRAMES, WASM_AUDIO_RATE);
        if (SDL_QueueAudio(audio_dev, mix_buffer, sizeof(mix_buffer)) != 0) {
            break;
        }
    }
}

void console_video_init(void) {
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMECONTROLLER | SDL_INIT_JOYSTICK) != 0) {
        exit(1);
    }
    refresh_pads();

    window = SDL_CreateWindow(
        MACONDO_GAME_TITLE,
        SDL_WINDOWPOS_CENTERED,
        SDL_WINDOWPOS_CENTERED,
        640,
        480,
        SDL_WINDOW_RESIZABLE
    );
    if (!window) {
        SDL_Quit();
        exit(1);
    }
    renderer = SDL_CreateRenderer(window, -1, SDL_RENDERER_ACCELERATED);
    if (!renderer) {
        renderer = SDL_CreateRenderer(window, -1, 0);
    }
    if (!renderer) {
        SDL_DestroyWindow(window);
        SDL_Quit();
        exit(1);
    }
    SDL_RenderSetLogicalSize(renderer, WASM_WIDTH, WASM_HEIGHT);
    texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGB565, SDL_TEXTUREACCESS_STREAMING,
                                WASM_WIDTH, WASM_HEIGHT);
    if (!texture) {
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        SDL_Quit();
        exit(1);
    }
    memset(frame_pixels, 0, sizeof(frame_pixels));
}

void console_video_shutdown(void) {
    for (int i = 0; i < WASM_MAX_PADS; i++) {
        if (controllers[i]) {
            SDL_GameControllerClose(controllers[i]);
            controllers[i] = NULL;
        }
        if (joysticks[i]) {
            SDL_JoystickClose(joysticks[i]);
            joysticks[i] = NULL;
        }
    }
    if (texture) {
        SDL_DestroyTexture(texture);
        texture = NULL;
    }
    if (renderer) {
        SDL_DestroyRenderer(renderer);
        renderer = NULL;
    }
    if (window) {
        SDL_DestroyWindow(window);
        window = NULL;
    }
    SDL_Quit();
}

void console_video_begin(void) {
    memset(frame_pixels, 0, sizeof(frame_pixels));
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    int16_t cx = x;
    while (*text) {
        unsigned char ch = (unsigned char)*text++;
        if (ch == '\n') {
            cx = x;
            y += 8;
            continue;
        }
        if (ch >= 128) ch = '?';
        for (int row = 0; row < 8; row++) {
            int16_t py = y + row;
            if (py < 0 || py >= WASM_HEIGHT) continue;
            unsigned char bits = console_font[ch][row];
            for (int col = 0; col < 8; col++) {
                int16_t px = cx + col;
                if (px < 0 || px >= WASM_WIDTH) continue;
                if (bits & (0x80u >> col)) {
                    frame_pixels[py * WASM_WIDTH + px] = 0xFFFFu;
                }
            }
        }
        cx += 8;
    }
}

void console_video_present(void) {
    console_audio_platform_pump();
    if (!renderer || !texture) return;
    SDL_UpdateTexture(texture, NULL, frame_pixels, WASM_WIDTH * (int)sizeof(uint16_t));
    SDL_RenderClear(renderer);
    SDL_RenderCopy(renderer, texture, NULL, NULL);
    SDL_RenderPresent(renderer);
}

uint8_t console_input_poll(void) {
    SDL_Event ev;
    while (SDL_PollEvent(&ev)) {
        if (ev.type == SDL_CONTROLLERDEVICEADDED || ev.type == SDL_CONTROLLERDEVICEREMOVED) {
            refresh_pads();
        }
    }

    uint8_t keys = 0;
    const Uint8 *kb = SDL_GetKeyboardState(NULL);
    if (kb) {
        if (kb[SDL_SCANCODE_LEFT] || kb[SDL_SCANCODE_A]) keys |= 1u << HAL_KEY_LEFT;
        if (kb[SDL_SCANCODE_RIGHT] || kb[SDL_SCANCODE_D]) keys |= 1u << HAL_KEY_RIGHT;
        if (kb[SDL_SCANCODE_UP] || kb[SDL_SCANCODE_W]) keys |= 1u << HAL_KEY_UP;
        if (kb[SDL_SCANCODE_DOWN] || kb[SDL_SCANCODE_S]) keys |= 1u << HAL_KEY_DOWN;
        if (kb[SDL_SCANCODE_SPACE] || kb[SDL_SCANCODE_Z] || kb[SDL_SCANCODE_LCTRL]) keys |= 1u << HAL_KEY_FIRE;
        if (kb[SDL_SCANCODE_ESCAPE] || kb[SDL_SCANCODE_X]) keys |= 1u << HAL_KEY_ESC;
        if (kb[SDL_SCANCODE_RETURN] || kb[SDL_SCANCODE_KP_ENTER]) keys |= 1u << HAL_KEY_ENTER;
    }

    for (int i = 0; i < WASM_MAX_PADS; i++) {
        SDL_GameController *pad = controllers[i];
        if (pad) {
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_LEFT)) keys |= 1u << HAL_KEY_LEFT;
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_RIGHT)) keys |= 1u << HAL_KEY_RIGHT;
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_UP)) keys |= 1u << HAL_KEY_UP;
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_DPAD_DOWN)) keys |= 1u << HAL_KEY_DOWN;

            Sint16 ax = SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX);
            Sint16 ay = SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY);
            if (ax < -8000) keys |= 1u << HAL_KEY_LEFT;
            if (ax > 8000) keys |= 1u << HAL_KEY_RIGHT;
            if (ay < -8000) keys |= 1u << HAL_KEY_UP;
            if (ay > 8000) keys |= 1u << HAL_KEY_DOWN;

            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_A) ||
                SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_X)) {
                keys |= 1u << HAL_KEY_FIRE;
            }
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_B) ||
                SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_BACK)) {
                keys |= 1u << HAL_KEY_ESC;
            }
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_START)) {
                keys |= 1u << HAL_KEY_ENTER;
            }
            continue;
        }
        SDL_Joystick *joy = joysticks[i];
        if (joy) {
            Sint16 ax = SDL_JoystickGetAxis(joy, 0);
            Sint16 ay = SDL_JoystickGetAxis(joy, 1);
            Uint8 hat = SDL_JoystickGetHat(joy, 0);
            if (ax < -8000 || (hat & SDL_HAT_LEFT)) keys |= 1u << HAL_KEY_LEFT;
            if (ax > 8000 || (hat & SDL_HAT_RIGHT)) keys |= 1u << HAL_KEY_RIGHT;
            if (ay < -8000 || (hat & SDL_HAT_UP)) keys |= 1u << HAL_KEY_UP;
            if (ay > 8000 || (hat & SDL_HAT_DOWN)) keys |= 1u << HAL_KEY_DOWN;
            if (SDL_JoystickGetButton(joy, 0)) keys |= 1u << HAL_KEY_FIRE;
            if (SDL_JoystickGetButton(joy, 1)) keys |= 1u << HAL_KEY_ESC;
            if (SDL_JoystickGetButton(joy, 7) || SDL_JoystickGetButton(joy, 9)) keys |= 1u << HAL_KEY_ENTER;
        }
    }
    return keys;
}

uint16_t console_clock(void) {
    return (uint16_t)emscripten_get_now();
}

void console_hal_poll(void) {
    (void)console_input_poll();
    console_audio_platform_pump();
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {
        frame_pixels,
        WASM_WIDTH,
        WASM_HEIGHT,
        WASM_WIDTH,
        CONSOLE_RGB565
    };
    return canvas;
}
