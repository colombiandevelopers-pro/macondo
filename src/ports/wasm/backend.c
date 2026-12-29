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
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "game_console_font.h"
#include "game_console_save.h"

#define WASM_WIDTH        320
#define WASM_HEIGHT       240
#define WASM_AUDIO_RATE   48000
#define WASM_AUDIO_FRAMES 2048
#define WASM_MAX_PADS     4

static uint16_t frame_pixels[WASM_WIDTH * WASM_HEIGHT];
static uint16_t prev_hud_pixels[WASM_WIDTH * WASM_HEIGHT];
static bool hud_tex_valid = false;
static SDL_Window *window = NULL;
static SDL_Renderer *renderer = NULL;
static SDL_Texture *texture = NULL;
typedef struct {
    const void *src;
    SDL_Texture *tex;
    uint16_t w, h;
} WasmTexCache;
typedef struct {
    SDL_Texture *tex;
    int16_t cx, cy, sx, sy, angle;
    uint16_t w, h;
    uint8_t flip, alpha;
} WasmHwSpr;
#define WASM_HW_SPR_CAP 32
static WasmTexCache wasm_tex_cache[WASM_HW_SPR_CAP];
static WasmHwSpr wasm_hw_spr[WASM_HW_SPR_CAP];
static uint32_t wasm_spr_argb[64 * 64];
static uint8_t wasm_hw_spr_count;

void console_hw_begin_sprites(void) { wasm_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!renderer || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 64 || image->height > 64) return 0;
    if (wasm_hw_spr_count >= WASM_HW_SPR_CAP) return 0;
    SDL_Texture *st = NULL;
    int slot = -1;
    for (int k = 0; k < WASM_HW_SPR_CAP; k++) {
        if (wasm_tex_cache[k].src == image->pixels &&
            wasm_tex_cache[k].w == image->width &&
            wasm_tex_cache[k].h == image->height) {
            st = wasm_tex_cache[k].tex;
            break;
        }
        if (slot < 0 && !wasm_tex_cache[k].tex) slot = k;
    }
    if (!st) {
        if (slot < 0) return 0;
        st = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888,
                               SDL_TEXTUREACCESS_STATIC,
                               image->width, image->height);
        if (!st) return 0;
        const uint16_t *src = (const uint16_t *)image->pixels;
        unsigned total = (unsigned)image->width * image->height;
        for (unsigned i = 0; i < total; i++) {
            uint16_t c = src[i];
            if (!c) { wasm_spr_argb[i] = 0u; continue; }
            uint32_t r = (c >> 11) & 31u, g = (c >> 5) & 63u, b = c & 31u;
            r = (r << 3) | (r >> 2);
            g = (g << 2) | (g >> 4);
            b = (b << 3) | (b >> 2);
            wasm_spr_argb[i] = 0xFF000000u | (r << 16) | (g << 8) | b;
        }
        SDL_UpdateTexture(st, NULL, wasm_spr_argb, (int)image->width * 4);
        SDL_SetTextureBlendMode(st, SDL_BLENDMODE_BLEND);
        wasm_tex_cache[slot].src = image->pixels;
        wasm_tex_cache[slot].tex = st;
        wasm_tex_cache[slot].w = image->width;
        wasm_tex_cache[slot].h = image->height;
    }
    SDL_SetTextureAlphaMod(st, alpha);
    uint8_t idx = wasm_hw_spr_count++;
    wasm_hw_spr[idx].tex = st;
    wasm_hw_spr[idx].cx = cx; wasm_hw_spr[idx].cy = cy;
    wasm_hw_spr[idx].sx = sx ? sx : 100; wasm_hw_spr[idx].sy = sy ? sy : 100;
    wasm_hw_spr[idx].angle = angle;
    wasm_hw_spr[idx].w = image->width; wasm_hw_spr[idx].h = image->height;
    wasm_hw_spr[idx].flip = flip; wasm_hw_spr[idx].alpha = alpha;
    return 1;
}
void console_hw_end_sprites(void) {}
#ifdef MACONDO_HAS_VIDEO
static SDL_Texture *video_texture = NULL;
static SDL_Texture *hud_texture = NULL;
static uint32_t hud_argb[WASM_WIDTH * WASM_HEIGHT];
static uint16_t video_tex_w = 0, video_tex_h = 0;
static uint32_t last_video_gen = 0;
#endif

static SDL_AudioDeviceID audio_dev = 0;
static int16_t mix_buffer[WASM_AUDIO_FRAMES * 2];
static bool audio_ready = false;
static unsigned actual_audio_rate = WASM_AUDIO_RATE;

static void wasm_unlock_audio(void) {
    EM_ASM({
        if (typeof Module !== 'undefined' && Module.SDL2 && Module.SDL2.audioContext) {
            if (Module.SDL2.audioContext.state === 'suspended') {
                Module.SDL2.audioContext.resume().catch(function() {});
            }
        }
    });
}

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
    audio_dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, SDL_AUDIO_ALLOW_FREQUENCY_CHANGE);
    if (!audio_dev) return false;
    actual_audio_rate = have.freq > 0 ? (unsigned)have.freq : WASM_AUDIO_RATE;
    SDL_PauseAudioDevice(audio_dev, 0);
    wasm_unlock_audio();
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
    const Uint32 target_bytes = (Uint32)(WASM_AUDIO_FRAMES * 2 * sizeof(int16_t) * 4);
    while (SDL_GetQueuedAudioSize(audio_dev) < target_bytes) {
        console_audio_mix(mix_buffer, WASM_AUDIO_FRAMES, actual_audio_rate);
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
    hud_tex_valid = false;
#ifdef MACONDO_HAS_VIDEO
    video_tex_w = 0;
    video_tex_h = 0;
    last_video_gen = 0;
    macondo_video_set_direct(1);
#endif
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
#ifdef MACONDO_HAS_VIDEO
    if (video_texture) {
        SDL_DestroyTexture(video_texture);
        video_texture = NULL;
    }
    if (hud_texture) {
        SDL_DestroyTexture(hud_texture);
        hud_texture = NULL;
    }
#endif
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
#ifdef MACONDO_HAS_VIDEO
    const uint16_t *vp = NULL;
    uint16_t vw = 0, vh = 0;
    uint8_t vfmt = 0;
    if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
        vfmt == CONSOLE_RGB565 && vw && vh) {
        uint32_t gen = macondo_video_get_frame_gen();
        int out_w = 0, out_h = 0;
        SDL_RenderSetLogicalSize(renderer, 0, 0);
        SDL_GetRendererOutputSize(renderer, &out_w, &out_h);
        if (out_w <= 0) out_w = WASM_WIDTH;
        if (out_h <= 0) out_h = WASM_HEIGHT;
        if (!video_texture || video_tex_w != vw || video_tex_h != vh) {
            if (video_texture) SDL_DestroyTexture(video_texture);
            SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
            video_texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGB565,
                                              SDL_TEXTUREACCESS_STREAMING, vw, vh);
            SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "0");
            video_tex_w = vw;
            video_tex_h = vh;
            last_video_gen = 0;
        }
        if (video_texture && gen != last_video_gen) {
            SDL_UpdateTexture(video_texture, NULL, vp, (int)vw * 2);
            last_video_gen = gen;
        }
        if (!hud_texture) {
            hud_texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888,
                                            SDL_TEXTUREACCESS_STREAMING,
                                            WASM_WIDTH, WASM_HEIGHT);
            if (hud_texture) SDL_SetTextureBlendMode(hud_texture, SDL_BLENDMODE_BLEND);
        }
        if (hud_texture &&
            (!hud_tex_valid || memcmp(frame_pixels, prev_hud_pixels, sizeof(frame_pixels)) != 0)) {
            for (int i = 0; i < WASM_WIDTH * WASM_HEIGHT; i++) {
                uint16_t p = frame_pixels[i];
                if (!p) {
                    hud_argb[i] = 0;
                } else {
                    uint32_t r = ((p >> 11) & 31u);
                    uint32_t g = ((p >> 5) & 63u);
                    uint32_t b = (p & 31u);
                    r = (r << 3) | (r >> 2);
                    g = (g << 2) | (g >> 4);
                    b = (b << 3) | (b >> 2);
                    hud_argb[i] = 0xFF000000u | (r << 16) | (g << 8) | b;
                }
            }
            SDL_UpdateTexture(hud_texture, NULL, hud_argb, WASM_WIDTH * 4);
            memcpy(prev_hud_pixels, frame_pixels, sizeof(frame_pixels));
            hud_tex_valid = true;
        }
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        SDL_RenderClear(renderer);
        if (video_texture) {
            int dw = out_w, dh = (int)(((int64_t)out_w * vh) / vw);
            if (dh > out_h) {
                dh = out_h;
                dw = (int)(((int64_t)out_h * vw) / vh);
            }
            SDL_Rect dst = {(out_w - dw) / 2, (out_h - dh) / 2, dw, dh};
            SDL_RenderCopy(renderer, video_texture, NULL, &dst);
        }
        if (hud_texture) {
            int hw = out_w, hh = (out_w * WASM_HEIGHT) / WASM_WIDTH;
            if (hh > out_h) {
                hh = out_h;
                hw = (out_h * WASM_WIDTH) / WASM_HEIGHT;
            }
            SDL_Rect hdst = {(out_w - hw) / 2, (out_h - hh) / 2, hw, hh};
            SDL_RenderCopy(renderer, hud_texture, NULL, &hdst);
        }
        SDL_RenderPresent(renderer);
        return;
    }
    last_video_gen = 0;
    SDL_RenderSetLogicalSize(renderer, WASM_WIDTH, WASM_HEIGHT);
#endif
    SDL_UpdateTexture(texture, NULL, frame_pixels, WASM_WIDTH * (int)sizeof(uint16_t));
    SDL_RenderClear(renderer);
    SDL_RenderCopy(renderer, texture, NULL, NULL);
    for (uint8_t i = 0; i < wasm_hw_spr_count; i++) {
        const WasmHwSpr *sp = &wasm_hw_spr[i];
        if (!sp->tex) continue;
        int dw = ((int)sp->w * (sp->sx < 0 ? -sp->sx : sp->sx)) / 100;
        int dh = ((int)sp->h * (sp->sy < 0 ? -sp->sy : sp->sy)) / 100;
        if (dw < 1) dw = 1;
        if (dh < 1) dh = 1;
        SDL_Rect dst = { sp->cx - dw / 2, sp->cy - dh / 2, dw, dh };
        SDL_RendererFlip rf = SDL_FLIP_NONE;
        if (sp->flip & 1u) rf = (SDL_RendererFlip)(rf | SDL_FLIP_HORIZONTAL);
        if (sp->flip & 2u) rf = (SDL_RendererFlip)(rf | SDL_FLIP_VERTICAL);
        SDL_RenderCopyEx(renderer, sp->tex, NULL, &dst, (double)sp->angle, NULL, rf);
    }
    SDL_RenderPresent(renderer);
}

uint16_t console_input_poll_ex(void) {
    SDL_Event ev;
    while (SDL_PollEvent(&ev)) {
        if (ev.type == SDL_CONTROLLERDEVICEADDED || ev.type == SDL_CONTROLLERDEVICEREMOVED) {
            refresh_pads();
        } else if (ev.type == SDL_KEYDOWN || ev.type == SDL_MOUSEBUTTONDOWN || ev.type == SDL_CONTROLLERBUTTONDOWN) {
            wasm_unlock_audio();
        }
    }

    uint16_t keys = 0;
    const Uint8 *kb = SDL_GetKeyboardState(NULL);
    if (kb) {
        if (kb[SDL_SCANCODE_LEFT] || kb[SDL_SCANCODE_A]) keys |= 1u << HAL_KEY_LEFT;
        if (kb[SDL_SCANCODE_RIGHT] || kb[SDL_SCANCODE_D]) keys |= 1u << HAL_KEY_RIGHT;
        if (kb[SDL_SCANCODE_UP] || kb[SDL_SCANCODE_W]) keys |= 1u << HAL_KEY_UP;
        if (kb[SDL_SCANCODE_DOWN] || kb[SDL_SCANCODE_S]) keys |= 1u << HAL_KEY_DOWN;
        if (kb[SDL_SCANCODE_SPACE] || kb[SDL_SCANCODE_Z] || kb[SDL_SCANCODE_LCTRL]) keys |= 1u << HAL_KEY_FIRE;
        if (kb[SDL_SCANCODE_ESCAPE] || kb[SDL_SCANCODE_X]) keys |= 1u << HAL_KEY_ESC;
        if (kb[SDL_SCANCODE_RETURN] || kb[SDL_SCANCODE_KP_ENTER]) keys |= 1u << HAL_KEY_ENTER;
        if (kb[SDL_SCANCODE_C] || kb[SDL_SCANCODE_TAB] || kb[SDL_SCANCODE_RSHIFT] || kb[SDL_SCANCODE_LSHIFT])
            keys |= 1u << HAL_KEY_SELECT;
        if (kb[SDL_SCANCODE_C]) keys |= 1u << HAL_KEY_X;
        if (kb[SDL_SCANCODE_V]) keys |= 1u << HAL_KEY_Y;
        if (kb[SDL_SCANCODE_Q]) keys |= 1u << HAL_KEY_L;
        if (kb[SDL_SCANCODE_E]) keys |= 1u << HAL_KEY_R;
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
                SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_LEFTSHOULDER)) {
                keys |= 1u << HAL_KEY_ESC;
            }
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_Y) ||
                SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_BACK)) {
                keys |= 1u << HAL_KEY_SELECT;
            }
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_START)) {
                keys |= 1u << HAL_KEY_ENTER;
            }
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_X)) keys |= 1u << HAL_KEY_X;
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_Y)) keys |= 1u << HAL_KEY_Y;
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_LEFTSHOULDER)) keys |= 1u << HAL_KEY_L;
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)) keys |= 1u << HAL_KEY_R;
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
            if (SDL_JoystickGetButton(joy, 1) || SDL_JoystickGetButton(joy, 4)) keys |= 1u << HAL_KEY_ESC;
            if (SDL_JoystickGetButton(joy, 2)) keys |= 1u << HAL_KEY_X;
            if (SDL_JoystickGetButton(joy, 3) || SDL_JoystickGetButton(joy, 6)) keys |= 1u << HAL_KEY_SELECT;
            if (SDL_JoystickGetButton(joy, 3)) keys |= 1u << HAL_KEY_Y;
            if (SDL_JoystickGetButton(joy, 4)) keys |= 1u << HAL_KEY_L;
            if (SDL_JoystickGetButton(joy, 5)) keys |= 1u << HAL_KEY_R;
            if (SDL_JoystickGetButton(joy, 7) || SDL_JoystickGetButton(joy, 9)) keys |= 1u << HAL_KEY_ENTER;
        }
    }
    return keys;
}

uint16_t console_input_poll_player(uint8_t player) {
    if (player >= WASM_MAX_PADS) return 0;
    if (player == 0u) return console_input_poll_ex();
    uint16_t keys = 0;
    SDL_GameController *pad = controllers[player];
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
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_A)) keys |= 1u << HAL_KEY_FIRE;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_B)) keys |= 1u << HAL_KEY_ESC;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_START)) keys |= 1u << HAL_KEY_ENTER;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_BACK)) keys |= 1u << HAL_KEY_SELECT;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_X)) keys |= 1u << HAL_KEY_X;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_Y)) keys |= 1u << HAL_KEY_Y;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_LEFTSHOULDER)) keys |= 1u << HAL_KEY_L;
        if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_RIGHTSHOULDER)) keys |= 1u << HAL_KEY_R;
        return keys;
    }
    SDL_Joystick *joy = joysticks[player];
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
        if (SDL_JoystickGetButton(joy, 2)) keys |= 1u << HAL_KEY_X;
        if (SDL_JoystickGetButton(joy, 3)) keys |= 1u << HAL_KEY_Y;
        if (SDL_JoystickGetButton(joy, 4)) keys |= 1u << HAL_KEY_L;
        if (SDL_JoystickGetButton(joy, 5)) keys |= 1u << HAL_KEY_R;
        if (SDL_JoystickGetButton(joy, 6) || SDL_JoystickGetButton(joy, 8)) keys |= 1u << HAL_KEY_SELECT;
        if (SDL_JoystickGetButton(joy, 7) || SDL_JoystickGetButton(joy, 9)) keys |= 1u << HAL_KEY_ENTER;
    }
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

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
