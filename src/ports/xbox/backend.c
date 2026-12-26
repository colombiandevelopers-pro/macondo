/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Xbox (nxdk) backend: SDL2 video, queued stereo PCM and Xbox
 * controller input. SDL2 is provided by nxdk; memory is constrained, so the
 * shared 320x240 RGB565 canvas is scaled 2x into the 640x480 framebuffer.
 * GPL-2.0. */
#include <SDL.h>
#include <hal/audio.h>
#include <hal/video.h>
#include <xboxkrnl/xboxkrnl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif

#define XBOX_W 320
#define XBOX_H 240
/* nxdk's SDL2 Xbox audio driver runs the hardware at 48 kHz.  Producing at
 * 44.1 kHz leaves the queue short and causes crackling/underruns. */
#define XBOX_AUDIO_RATE 48000
#define XBOX_AUDIO_FRAMES 1024
#define XBOX_AUDIO_BYTES (XBOX_AUDIO_FRAMES * 2u * sizeof(int16_t))
#define XBOX_AUDIO_BUFFERS 16u
#define XBOX_AUDIO_TARGET_QUEUED 14u

extern AC97_DEVICE ac97Device;

static uint16_t frame_pixels[XBOX_W * XBOX_H];
#ifdef MACONDO_HAS_VIDEO
static uint16_t *video_composite;
static SDL_Texture *video_texture;
#endif
static SDL_Window *window;
static SDL_Renderer *renderer;
static SDL_Texture *texture;
static SDL_GameController *controller;
static SDL_Joystick *joystick;
static uint8_t *audio_buffers[XBOX_AUDIO_BUFFERS];
static bool audio_ready;
static bool video_ready;
static bool quit_requested;
static uint8_t held_keys;
static uint8_t axis_keys;
static uint32_t last_frame_ms;

/* Drive MCPX AC97 directly via a 16-buffer contiguous DMA ring (~300 ms
 * queued ahead) instead of nxdk SDL2's 2-buffer driver, which latches
 * analogDrained/LVB and stalls ("dsound: warning: Voice is not playing")
 * whenever video decode exceeds one 21 ms buffer. */
static void xbox_audio_fill_and_submit(void) {
    uint8_t slot = ac97Device.nextDescriptor & (XBOX_AUDIO_BUFFERS - 1u);
    uint8_t *buf = audio_buffers[slot];
    if (!buf) return;
    console_audio_mix((int16_t *)(void *)buf, XBOX_AUDIO_FRAMES, XBOX_AUDIO_RATE);
    XAudioProvideSamples(buf, (unsigned short)XBOX_AUDIO_BYTES, FALSE);
}

bool console_audio_platform_init(void) {
    if (audio_ready) return true;
    memset(audio_buffers, 0, sizeof(audio_buffers));
    for (unsigned i = 0; i < XBOX_AUDIO_BUFFERS; i++) {
        audio_buffers[i] = (uint8_t *)MmAllocateContiguousMemoryEx(
            XBOX_AUDIO_BYTES, 0, 0xFFFFFFFFu, 0, PAGE_READWRITE | PAGE_WRITECOMBINE);
        if (!audio_buffers[i]) {
            for (unsigned j = 0; j < i; j++) {
                MmFreeContiguousMemory(audio_buffers[j]);
                audio_buffers[j] = NULL;
            }
            return false;
        }
        memset(audio_buffers[i], 0, XBOX_AUDIO_BYTES);
    }
    XAudioInit(16, 2, NULL, NULL);
    for (unsigned i = 0; i < XBOX_AUDIO_TARGET_QUEUED; i++)
        xbox_audio_fill_and_submit();
    audio_ready = true;
    XAudioPlay();
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    XAudioPause();
    for (unsigned i = 0; i < XBOX_AUDIO_BUFFERS; i++) {
        if (audio_buffers[i]) {
            MmFreeContiguousMemory(audio_buffers[i]);
            audio_buffers[i] = NULL;
        }
    }
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    volatile unsigned char *pb;
    unsigned civ, next, queued, guard;
    if (!audio_ready || !ac97Device.mmio) return;
    pb = (volatile unsigned char *)ac97Device.mmio;
    civ = pb[0x114] & 31u;
    next = ac97Device.nextDescriptor & 31u;
    queued = (next - civ) & 31u;
    /* If the ring ever got corrupted/overrun, reset cursor ahead of CIV. */
    if (queued > XBOX_AUDIO_BUFFERS) queued = 0u;
    for (guard = 0u; guard < XBOX_AUDIO_TARGET_QUEUED && queued < XBOX_AUDIO_TARGET_QUEUED; guard++) {
        xbox_audio_fill_and_submit();
        queued++;
    }
    /* Resume AC97 if LVB halted or playback bit dropped (e.g. xemu stall). */
    if ((pb[0x116] & 0x04u) || (pb[0x176] & 0x04u) || (pb[0x11B] & 1u) == 0u || (pb[0x17B] & 1u) == 0u) {
        pb[0x116] = 0xFFu;
        pb[0x176] = 0xFFu;
        XAudioPlay();
    }
}

static void refresh_controller(void) {
    /* Do not leave a button stuck down when the pad is unplugged or replaced. */
    held_keys = 0;
    axis_keys = 0;
    if (controller) {
        SDL_GameControllerClose(controller);
        controller = NULL;
    }
    if (joystick) {
        SDL_JoystickClose(joystick);
        joystick = NULL;
    }
    for (int i = 0; i < SDL_NumJoysticks(); i++) {
        if (SDL_IsGameController(i)) {
            controller = SDL_GameControllerOpen(i);
            if (controller) return;
        }
    }
    if (SDL_NumJoysticks() > 0) joystick = SDL_JoystickOpen(0);
}

void console_video_init(void) {
    /* Video is required; audio and controller support are not.  nxdk SDL2 can
     * fail to initialise audio or the game-controller/joystick subsystems on
     * a unit without the corresponding device, and aborting here leaves the
     * title on a black screen.  Keep the optional subsystems isolated so the
     * game still renders when only video is available. */
    /* Nearest-neighbour keeps the 320x240 canvas crisp when xemu/SDL scale it
     * to 640x480; linear filtering would blur every pixel-art edge. */
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "0");
    /* nxdk's SDL2 Xbox video driver reads XVideoGetMode() during SDL_Init and
     * pixelFormatSelector() aborts when no mode has been selected (bpp 0).
     * Select the native 640x480 mode before initialising SDL. */
    if (!XVideoSetMode(640, 480, 32, 60) &&
        !XVideoSetMode(640, 480, 16, 60)) {
        fprintf(stderr, "Xbox video: no 640x480 video mode available\n");
        exit(1);
    }
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        fprintf(stderr, "Xbox video: cannot initialise SDL video: %s\n", SDL_GetError());
        exit(1);
    }
    SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER);
    SDL_InitSubSystem(SDL_INIT_JOYSTICK);
    window = SDL_CreateWindow("Macondo", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                              640, 480, 0);
    if (!window) {
        fprintf(stderr, "Xbox video: cannot create the SDL window: %s\n", SDL_GetError());
        SDL_Quit();
        exit(1);
    }
    renderer = SDL_CreateRenderer(window, -1, 0);
    if (!renderer) {
        fprintf(stderr, "Xbox video: cannot create the SDL renderer: %s\n", SDL_GetError());
        SDL_DestroyWindow(window);
        window = NULL;
        SDL_Quit();
        exit(1);
    }
    SDL_RenderSetLogicalSize(renderer, 640, 480);
    texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGB565, SDL_TEXTUREACCESS_STREAMING,
                                XBOX_W, XBOX_H);
    if (!texture) {
        fprintf(stderr, "Xbox video: cannot create the RGB565 texture: %s\n", SDL_GetError());
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        renderer = NULL;
        window = NULL;
        SDL_Quit();
        exit(1);
    }
    SDL_ShowCursor(SDL_DISABLE);
    refresh_controller();
    memset(frame_pixels, 0, sizeof(frame_pixels));
    last_frame_ms = SDL_GetTicks();
    video_ready = true;
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    video_ready = false;
    if (controller) SDL_GameControllerClose(controller);
    if (joystick) SDL_JoystickClose(joystick);
#ifdef MACONDO_HAS_VIDEO
    if (video_texture) SDL_DestroyTexture(video_texture);
    video_texture = NULL;
    free(video_composite);
    video_composite = NULL;
#endif
    if (texture) SDL_DestroyTexture(texture);
    if (renderer) SDL_DestroyRenderer(renderer);
    if (window) SDL_DestroyWindow(window);
    controller = NULL;
    joystick = NULL;
    texture = NULL;
    renderer = NULL;
    window = NULL;
    SDL_Quit();
}

void console_video_begin(void) {
    memset(frame_pixels, 0, sizeof(frame_pixels));
}

void console_video_present(void) {
    uint32_t now;
    if (video_ready && texture && renderer) {
#ifdef MACONDO_HAS_VIDEO
        const uint16_t *vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_RGB565 && vw && vh) {
            if (!video_composite)
                video_composite = (uint16_t *)malloc(640u * 480u * sizeof(uint16_t));
            if (!video_texture)
                video_texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGB565,
                                                  SDL_TEXTUREACCESS_STREAMING, 640, 480);
            if (video_composite && video_texture) {
                if (vw <= 640u && vh <= 480u) {
                    unsigned vx0 = (640u - vw) / 2u;
                    unsigned vy0 = (480u - vh) / 2u;
                    for (unsigned y = 0; y < 480u; y++) {
                        uint16_t *dst = video_composite + y * 640u;
                        if (y < vy0 || y >= vy0 + vh) {
                            memset(dst, 0, 640u * sizeof(uint16_t));
                        } else {
                            if (vx0) memset(dst, 0, vx0 * sizeof(uint16_t));
                            memcpy(dst + vx0, vp + (size_t)(y - vy0) * vw, (size_t)vw * sizeof(uint16_t));
                            if (vx0 + vw < 640u)
                                memset(dst + vx0 + vw, 0, (640u - vx0 - vw) * sizeof(uint16_t));
                        }
                    }
                } else {
                    unsigned dw = 640u, dh = ((unsigned)vh * 640u) / vw;
                    if (dh > 480u) { dh = 480u; dw = ((unsigned)vw * 480u) / vh; }
                    if (!dw) dw = 1u;
                    if (!dh) dh = 1u;
                    unsigned vx0 = (640u - dw) / 2u;
                    unsigned vy0 = (480u - dh) / 2u;
                    for (unsigned y = 0; y < 480u; y++) {
                        uint16_t *dst = video_composite + y * 640u;
                        if (y < vy0 || y >= vy0 + dh) {
                            memset(dst, 0, 640u * sizeof(uint16_t));
                        } else {
                            const uint16_t *src = vp + (size_t)(((y - vy0) * vh) / dh) * vw;
                            if (vx0) memset(dst, 0, vx0 * sizeof(uint16_t));
                            for (unsigned x = 0; x < dw; x++)
                                dst[vx0 + x] = src[(x * vw) / dw];
                            if (vx0 + dw < 640u)
                                memset(dst + vx0 + dw, 0, (640u - vx0 - dw) * sizeof(uint16_t));
                        }
                    }
                }
                for (unsigned sy = 0; sy < XBOX_H; sy++) {
                    const uint16_t *srow = frame_pixels + sy * XBOX_W;
                    for (unsigned sx = 0; sx < XBOX_W; sx++) {
                        uint16_t p = srow[sx];
                        if (!p) continue;
                        uint16_t *drow = video_composite + (sy * 2u) * 640u + sx * 2u;
                        drow[0] = p; drow[1] = p;
                        drow[640u] = p; drow[641u] = p;
                    }
                }
                SDL_UpdateTexture(video_texture, NULL, video_composite, 640 * sizeof(uint16_t));
                SDL_RenderClear(renderer);
                SDL_RenderCopy(renderer, video_texture, NULL, NULL);
                SDL_RenderPresent(renderer);
                now = SDL_GetTicks();
                if ((uint32_t)(now - last_frame_ms) < 16u) {
                    SDL_Delay(16u - (uint32_t)(now - last_frame_ms));
                    now = SDL_GetTicks();
                }
                last_frame_ms = now;
                return;
            }
        }
#endif
        SDL_UpdateTexture(texture, NULL, frame_pixels, XBOX_W * sizeof(uint16_t));
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, NULL, NULL);
        SDL_RenderPresent(renderer);
    }
    /* The nxdk software renderer presents without waiting for VBlank.  Without
     * a frame cap the game runs many times faster than real time and the
     * queued audio is starved.  Pace against the previous present so the time
     * spent updating the game counts towards the 60 Hz budget. */
    now = SDL_GetTicks();
    if ((uint32_t)(now - last_frame_ms) < 16u) {
        SDL_Delay(16u - (uint32_t)(now - last_frame_ms));
        now = SDL_GetTicks();
    }
    last_frame_ms = now;
}

static void button_state(uint8_t bit, bool down) {
    if (down) held_keys |= bit;
    else held_keys &= (uint8_t)~bit;
}

static void axis_state(uint8_t bit, bool active) {
    if (active) axis_keys |= bit;
}

static void poll_events(void) {
    SDL_Event event;
    while (SDL_PollEvent(&event)) {
        switch (event.type) {
            case SDL_QUIT:
                quit_requested = true;
                break;
            case SDL_KEYDOWN:
            case SDL_KEYUP: {
                bool down = event.type == SDL_KEYDOWN;
                switch (event.key.keysym.sym) {
                    case SDLK_LEFT: button_state(1u << HAL_KEY_LEFT, down); break;
                    case SDLK_RIGHT: button_state(1u << HAL_KEY_RIGHT, down); break;
                    case SDLK_UP: button_state(1u << HAL_KEY_UP, down); break;
                    case SDLK_DOWN: button_state(1u << HAL_KEY_DOWN, down); break;
                    case SDLK_SPACE: case SDLK_z: button_state(1u << HAL_KEY_FIRE, down); break;
                    case SDLK_ESCAPE: case SDLK_BACKSPACE: case SDLK_x: button_state(1u << HAL_KEY_ESC, down); break;
                    case SDLK_RETURN: button_state(1u << HAL_KEY_ENTER, down); break;
                    default: break;
                }
                break;
            }
            case SDL_CONTROLLERBUTTONDOWN:
            case SDL_CONTROLLERBUTTONUP: {
                bool down = event.type == SDL_CONTROLLERBUTTONDOWN;
                switch (event.cbutton.button) {
                    case SDL_CONTROLLER_BUTTON_DPAD_LEFT: button_state(1u << HAL_KEY_LEFT, down); break;
                    case SDL_CONTROLLER_BUTTON_DPAD_RIGHT: button_state(1u << HAL_KEY_RIGHT, down); break;
                    case SDL_CONTROLLER_BUTTON_DPAD_UP: button_state(1u << HAL_KEY_UP, down); break;
                    case SDL_CONTROLLER_BUTTON_DPAD_DOWN: button_state(1u << HAL_KEY_DOWN, down); break;
                    case SDL_CONTROLLER_BUTTON_A: button_state(1u << HAL_KEY_FIRE, down); break;
                    case SDL_CONTROLLER_BUTTON_B: button_state(1u << HAL_KEY_ESC, down); break;
                    case SDL_CONTROLLER_BUTTON_START: button_state(1u << HAL_KEY_ENTER, down); break;
                    case SDL_CONTROLLER_BUTTON_BACK: button_state(1u << HAL_KEY_ESC, down); break;
                    default: break;
                }
                break;
            }
            case SDL_CONTROLLERDEVICEADDED:
            case SDL_CONTROLLERDEVICEREMOVED:
                refresh_controller();
                break;
            default:
                break;
        }
    }
    /* Recompute stick directions separately: clearing them through
     * button_state() would also erase a D-pad press handled above. */
    axis_keys = 0;
    if (controller) {
        Sint16 x = SDL_GameControllerGetAxis(controller, SDL_CONTROLLER_AXIS_LEFTX);
        Sint16 y = SDL_GameControllerGetAxis(controller, SDL_CONTROLLER_AXIS_LEFTY);
        axis_state(1u << HAL_KEY_LEFT, x < -16000);
        axis_state(1u << HAL_KEY_RIGHT, x > 16000);
        axis_state(1u << HAL_KEY_UP, y < -16000);
        axis_state(1u << HAL_KEY_DOWN, y > 16000);
    } else if (joystick) {
        Sint16 x = SDL_JoystickGetAxis(joystick, 0);
        Sint16 y = SDL_JoystickGetAxis(joystick, 1);
        axis_state(1u << HAL_KEY_LEFT, x < -16000);
        axis_state(1u << HAL_KEY_RIGHT, x > 16000);
        axis_state(1u << HAL_KEY_UP, y < -16000);
        axis_state(1u << HAL_KEY_DOWN, y > 16000);
    }
}

uint8_t console_input_poll(void) {
    poll_events();
    return held_keys | axis_keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)SDL_GetTicks();
}

uint16_t console_clock_hz(void) {
    return 1000;
}

bool macondo_xbox_should_quit(void) {
    return quit_requested;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {frame_pixels, XBOX_W, XBOX_H, XBOX_W, CONSOLE_RGB565};
    return canvas;
}
