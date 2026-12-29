/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PortMaster backend: aarch64 SDL2 + OpenGL ES 2.0 (dynamic resolution,
 * gamecontrollerdb.txt mappings, queued SDL2 stereo PCM). GPL-2.0. */
#include <SDL.h>
#include <GLES2/gl2.h>
#include <math.h>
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
#include "game_console_font.h"
#include "game_console_save.h"

#define PM_WIDTH        320
#define PM_HEIGHT       240
#define PM_AUDIO_RATE   22050
#define PM_AUDIO_FRAMES 512
#define PM_MAX_PADS     4

static uint16_t frame_pixels[PM_WIDTH * PM_HEIGHT];
static uint16_t prev_hud_pixels[PM_WIDTH * PM_HEIGHT];
static bool hud_tex_valid = false;
static SDL_Window *window = NULL;
static SDL_GLContext gl_ctx = NULL;
static SDL_Renderer *renderer = NULL;
static SDL_Texture *sw_texture = NULL;
#ifdef MACONDO_HAS_VIDEO
static SDL_Texture *sw_video_texture = NULL;
static SDL_Texture *sw_hud_texture = NULL;
static uint32_t hud_argb[PM_WIDTH * PM_HEIGHT];
static GLuint video_gl_tex = 0;
static uint16_t video_tex_w = 0, video_tex_h = 0;
static uint32_t last_video_gen = 0;
#endif

static GLuint gl_program = 0;
static GLuint gl_tex = 0;
static GLint attr_pos = -1;
static GLint attr_uv = -1;
static GLint unif_tex = -1;
static GLint unif_colorkey = -1;
static GLint unif_alpha = -1;

typedef struct {
    const void *src;
    GLuint tex;
    uint16_t w, h;
} PmGlTexCache;
typedef struct {
    GLuint tex;
    int16_t cx, cy, sx, sy, angle;
    uint16_t w, h;
    uint8_t flip, alpha;
} PmHwSpr;
#define PM_HW_SPR_CAP 32
static PmGlTexCache pm_tex_cache[PM_HW_SPR_CAP];
static PmHwSpr pm_hw_spr[PM_HW_SPR_CAP];
static uint8_t pm_hw_spr_count;

void console_hw_begin_sprites(void) { pm_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!gl_ctx || !gl_program || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 128 || image->height > 128) return 0;
    if (pm_hw_spr_count >= PM_HW_SPR_CAP) return 0;
    GLuint tx = 0;
    int slot = -1;
    for (int k = 0; k < PM_HW_SPR_CAP; k++) {
        if (pm_tex_cache[k].src == image->pixels &&
            pm_tex_cache[k].w == image->width &&
            pm_tex_cache[k].h == image->height) {
            tx = pm_tex_cache[k].tex;
            break;
        }
        if (slot < 0 && !pm_tex_cache[k].tex) slot = k;
    }
    if (!tx) {
        if (slot < 0) return 0;
        glGenTextures(1, &tx);
        if (!tx) return 0;
        glBindTexture(GL_TEXTURE_2D, tx);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glPixelStorei(GL_UNPACK_ALIGNMENT, 2);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, image->width, image->height, 0,
                     GL_RGB, GL_UNSIGNED_SHORT_5_6_5, image->pixels);
        pm_tex_cache[slot].src = image->pixels;
        pm_tex_cache[slot].tex = tx;
        pm_tex_cache[slot].w = image->width;
        pm_tex_cache[slot].h = image->height;
    }
    PmHwSpr *sp = &pm_hw_spr[pm_hw_spr_count++];
    sp->tex = tx; sp->cx = cx; sp->cy = cy;
    sp->sx = sx ? sx : 100; sp->sy = sy ? sy : 100;
    sp->angle = angle; sp->w = image->width; sp->h = image->height;
    sp->flip = flip; sp->alpha = alpha;
    return 1;
}
void console_hw_end_sprites(void) {}

static SDL_AudioDeviceID audio_dev = 0;
static int16_t mix_buffer[PM_AUDIO_FRAMES * 2];
static bool audio_ready = false;

static SDL_GameController *controllers[PM_MAX_PADS];
static SDL_Joystick *joysticks[PM_MAX_PADS];
static bool quit_requested = false;
static uint32_t last_frame_ms = 0;

bool portmaster_should_quit(void) {
    return quit_requested;
}

static GLuint compile_shader(GLenum type, const char *src) {
    GLuint shader = glCreateShader(type);
    if (!shader) return 0;
    glShaderSource(shader, 1, &src, NULL);
    glCompileShader(shader);
    GLint ok = 0;
    glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        glDeleteShader(shader);
        return 0;
    }
    return shader;
}

static bool init_gles2(void) {
    static const char *vs_src =
        "attribute vec2 a_pos;\n"
        "attribute vec2 a_uv;\n"
        "varying vec2 v_uv;\n"
        "void main() {\n"
        "    v_uv = a_uv;\n"
        "    gl_Position = vec4(a_pos, 0.0, 1.0);\n"
        "}\n";
    static const char *fs_src =
        "precision mediump float;\n"
        "varying vec2 v_uv;\n"
        "uniform sampler2D u_tex;\n"
        "uniform float u_colorkey;\n"
        "uniform float u_alpha;\n"
        "void main() {\n"
        "    vec4 c = texture2D(u_tex, v_uv);\n"
        "    if (u_colorkey > 0.5 && (c.r + c.g + c.b) < 0.004) discard;\n"
        "    gl_FragColor = vec4(c.rgb, c.a * u_alpha);\n"
        "}\n";

    GLuint vs = compile_shader(GL_VERTEX_SHADER, vs_src);
    GLuint fs = compile_shader(GL_FRAGMENT_SHADER, fs_src);
    if (!vs || !fs) {
        if (vs) glDeleteShader(vs);
        if (fs) glDeleteShader(fs);
        return false;
    }
    gl_program = glCreateProgram();
    glAttachShader(gl_program, vs);
    glAttachShader(gl_program, fs);
    glLinkProgram(gl_program);
    glDeleteShader(vs);
    glDeleteShader(fs);

    GLint linked = 0;
    glGetProgramiv(gl_program, GL_LINK_STATUS, &linked);
    if (!linked) {
        glDeleteProgram(gl_program);
        gl_program = 0;
        return false;
    }

    attr_pos = glGetAttribLocation(gl_program, "a_pos");
    attr_uv = glGetAttribLocation(gl_program, "a_uv");
    unif_tex = glGetUniformLocation(gl_program, "u_tex");
    unif_colorkey = glGetUniformLocation(gl_program, "u_colorkey");
    unif_alpha = glGetUniformLocation(gl_program, "u_alpha");

    glGenTextures(1, &gl_tex);
    glBindTexture(GL_TEXTURE_2D, gl_tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 2);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, PM_WIDTH, PM_HEIGHT, 0,
                 GL_RGB, GL_UNSIGNED_SHORT_5_6_5, frame_pixels);
    return true;
}

static void load_controller_mappings(void) {
    const char *env_db = SDL_getenv("SDL_GAMECONTROLLERCONFIG_FILE");
    if (env_db && *env_db) {
        SDL_GameControllerAddMappingsFromFile(env_db);
    }
    SDL_GameControllerAddMappingsFromFile("gamecontrollerdb.txt");
    SDL_GameControllerAddMappingsFromFile("../gamecontrollerdb.txt");
}

static void refresh_pads(void) {
    for (int i = 0; i < PM_MAX_PADS; i++) {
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
    for (int i = 0; i < count && pad_idx < PM_MAX_PADS; i++) {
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
    want.freq = PM_AUDIO_RATE;
    want.format = AUDIO_S16SYS;
    want.channels = 2;
    want.samples = PM_AUDIO_FRAMES;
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
    /* Keep ~45 ms buffered via main-thread queueing so audio globals stay race-free. */
    const Uint32 target_bytes = (Uint32)(PM_AUDIO_FRAMES * 2 * sizeof(int16_t) * 2);
    while (SDL_GetQueuedAudioSize(audio_dev) < target_bytes) {
        console_audio_mix(mix_buffer, PM_AUDIO_FRAMES, PM_AUDIO_RATE);
        if (SDL_QueueAudio(audio_dev, mix_buffer, sizeof(mix_buffer)) != 0) {
            break;
        }
    }
}

void console_video_init(void) {
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_GAMECONTROLLER | SDL_INIT_JOYSTICK) != 0) {
        exit(1);
    }
    load_controller_mappings();
    refresh_pads();

    SDL_DisplayMode dm;
    int win_w = 640;
    int win_h = 480;
    if (SDL_GetCurrentDisplayMode(0, &dm) == 0 && dm.w > 0 && dm.h > 0) {
        win_w = dm.w;
        win_h = dm.h;
    }

    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_ES);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 2);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 0);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);

    window = SDL_CreateWindow(
        MACONDO_GAME_TITLE,
        SDL_WINDOWPOS_CENTERED,
        SDL_WINDOWPOS_CENTERED,
        win_w,
        win_h,
        SDL_WINDOW_OPENGL | SDL_WINDOW_FULLSCREEN_DESKTOP | SDL_WINDOW_RESIZABLE
    );
    if (window) {
        gl_ctx = SDL_GL_CreateContext(window);
        if (gl_ctx && init_gles2()) {
            SDL_GL_SetSwapInterval(1);
        } else {
            if (gl_ctx) {
                SDL_GL_DeleteContext(gl_ctx);
                gl_ctx = NULL;
            }
            SDL_DestroyWindow(window);
            window = NULL;
        }
    }

    if (!window) {
        window = SDL_CreateWindow(
            MACONDO_GAME_TITLE,
            SDL_WINDOWPOS_CENTERED,
            SDL_WINDOWPOS_CENTERED,
            win_w,
            win_h,
            SDL_WINDOW_FULLSCREEN_DESKTOP | SDL_WINDOW_RESIZABLE
        );
        if (!window) {
            SDL_Quit();
            exit(1);
        }
        renderer = SDL_CreateRenderer(window, -1, SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
        if (!renderer) {
            renderer = SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE);
        }
        if (!renderer) {
            SDL_DestroyWindow(window);
            SDL_Quit();
            exit(1);
        }
        SDL_RenderSetLogicalSize(renderer, PM_WIDTH, PM_HEIGHT);
        sw_texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGB565, SDL_TEXTUREACCESS_STREAMING,
                                       PM_WIDTH, PM_HEIGHT);
    }

    SDL_ShowCursor(SDL_DISABLE);
    memset(frame_pixels, 0, sizeof(frame_pixels));
    hud_tex_valid = false;
#ifdef MACONDO_HAS_VIDEO
    last_video_gen = 0;
    video_tex_w = 0;
    video_tex_h = 0;
    macondo_video_set_direct(1);
#endif
    last_frame_ms = SDL_GetTicks();
}

void console_video_shutdown(void) {
    for (int i = 0; i < PM_MAX_PADS; i++) {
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
    if (sw_video_texture) {
        SDL_DestroyTexture(sw_video_texture);
        sw_video_texture = NULL;
    }
    if (sw_hud_texture) {
        SDL_DestroyTexture(sw_hud_texture);
        sw_hud_texture = NULL;
    }
#endif
    if (sw_texture) {
        SDL_DestroyTexture(sw_texture);
        sw_texture = NULL;
    }
    if (renderer) {
        SDL_DestroyRenderer(renderer);
        renderer = NULL;
    }
    if (gl_ctx) {
#ifdef MACONDO_HAS_VIDEO
        if (video_gl_tex) glDeleteTextures(1, &video_gl_tex);
        video_gl_tex = 0;
#endif
        if (gl_tex) glDeleteTextures(1, &gl_tex);
        if (gl_program) glDeleteProgram(gl_program);
        gl_tex = 0;
        gl_program = 0;
        SDL_GL_DeleteContext(gl_ctx);
        gl_ctx = NULL;
    }
    if (window) {
        SDL_DestroyWindow(window);
        window = NULL;
    }
    SDL_Quit();
}

void console_video_begin(void) {
    memset(frame_pixels, 0, sizeof(frame_pixels));
    pm_hw_spr_count = 0;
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
            if (py < 0 || py >= PM_HEIGHT) continue;
            unsigned char bits = console_font[ch][row];
            for (int col = 0; col < 8; col++) {
                int16_t px = cx + col;
                if (px < 0 || px >= PM_WIDTH) continue;
                if (bits & (0x80u >> col)) {
                    frame_pixels[py * PM_WIDTH + px] = 0xFFFFu;
                }
            }
        }
        cx += 8;
    }
}

void console_video_present(void) {
    console_audio_platform_pump();

    if (gl_ctx && gl_program) {
        static const GLfloat pos[8] = {
            -1.0f,  1.0f,
             1.0f,  1.0f,
            -1.0f, -1.0f,
             1.0f, -1.0f,
        };
        static const GLfloat uv[8] = {
            0.0f, 0.0f,
            1.0f, 0.0f,
            0.0f, 1.0f,
            1.0f, 1.0f,
        };
        int draw_w = 0, draw_h = 0;
        SDL_GL_GetDrawableSize(window, &draw_w, &draw_h);
        if (draw_w <= 0 || draw_h <= 0) {
            SDL_GetWindowSize(window, &draw_w, &draw_h);
        }
        if (draw_w <= 0) draw_w = PM_WIDTH;
        if (draw_h <= 0) draw_h = PM_HEIGHT;

        glViewport(0, 0, draw_w, draw_h);
        glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        glUseProgram(gl_program);
        glActiveTexture(GL_TEXTURE0);
        glUniform1i(unif_tex, 0);
        glEnableVertexAttribArray((GLuint)attr_pos);
        glVertexAttribPointer((GLuint)attr_pos, 2, GL_FLOAT, GL_FALSE, 0, pos);
        glEnableVertexAttribArray((GLuint)attr_uv);
        glVertexAttribPointer((GLuint)attr_uv, 2, GL_FLOAT, GL_FALSE, 0, uv);
        bool hud_overlay = false;
#ifdef MACONDO_HAS_VIDEO
        const uint16_t *vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_RGB565 && vw && vh) {
            uint32_t gen = macondo_video_get_frame_gen();
            if (!video_gl_tex) {
                glGenTextures(1, &video_gl_tex);
                glBindTexture(GL_TEXTURE_2D, video_gl_tex);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
                video_tex_w = 0;
                video_tex_h = 0;
                last_video_gen = 0;
            } else {
                glBindTexture(GL_TEXTURE_2D, video_gl_tex);
            }
            glPixelStorei(GL_UNPACK_ALIGNMENT, 2);
            if (video_tex_w != vw || video_tex_h != vh) {
                glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, vw, vh, 0,
                             GL_RGB, GL_UNSIGNED_SHORT_5_6_5, vp);
                video_tex_w = vw;
                video_tex_h = vh;
                last_video_gen = gen;
            } else if (gen != last_video_gen) {
                glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, vw, vh,
                                GL_RGB, GL_UNSIGNED_SHORT_5_6_5, vp);
                last_video_gen = gen;
            }
            int vvp_w = draw_w, vvp_h = (int)(((int64_t)draw_w * vh) / vw);
            if (vvp_h > draw_h) {
                vvp_h = draw_h;
                vvp_w = (int)(((int64_t)draw_h * vw) / vh);
            }
            glViewport((draw_w - vvp_w) / 2, (draw_h - vvp_h) / 2, vvp_w, vvp_h);
            glUniform1f(unif_colorkey, 0.0f);
            glUniform1f(unif_alpha, 1.0f);
            glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
            hud_overlay = true;
        } else {
            last_video_gen = 0;
        }
#endif
        int vp_w = draw_w;
        int vp_h = (draw_w * PM_HEIGHT) / PM_WIDTH;
        if (vp_h > draw_h) {
            vp_h = draw_h;
            vp_w = (draw_h * PM_WIDTH) / PM_HEIGHT;
        }
        int vp_x = (draw_w - vp_w) / 2;
        int vp_y = (draw_h - vp_h) / 2;

        glViewport(vp_x, vp_y, vp_w, vp_h);
        glBindTexture(GL_TEXTURE_2D, gl_tex);
        if (!hud_tex_valid || memcmp(frame_pixels, prev_hud_pixels, sizeof(frame_pixels)) != 0) {
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, PM_WIDTH, PM_HEIGHT,
                            GL_RGB, GL_UNSIGNED_SHORT_5_6_5, frame_pixels);
            memcpy(prev_hud_pixels, frame_pixels, sizeof(frame_pixels));
            hud_tex_valid = true;
        }
        glUniform1f(unif_colorkey, hud_overlay ? 1.0f : 0.0f);
        glUniform1f(unif_alpha, 1.0f);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        /* Hardware GLES2 sprite quads (colorkey, alpha blend, scale, flip, 360-deg rot). */
        if (pm_hw_spr_count) {
            glEnable(GL_BLEND);
            glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
            glUniform1f(unif_colorkey, 1.0f);
            for (uint8_t i = 0; i < pm_hw_spr_count; i++) {
                const PmHwSpr *sp = &pm_hw_spr[i];
                float hw = ((float)sp->w * (float)(sp->sx < 0 ? -sp->sx : sp->sx)) * (0.01f / (float)PM_WIDTH);
                float hh = ((float)sp->h * (float)(sp->sy < 0 ? -sp->sy : sp->sy)) * (0.01f / (float)PM_HEIGHT);
                float px = ((float)sp->cx / ((float)PM_WIDTH * 0.5f)) - 1.0f;
                float py = 1.0f - ((float)sp->cy / ((float)PM_HEIGHT * 0.5f));
                float rad = (float)sp->angle * 0.0174532925f;
                float cs = cosf(rad), sn = sinf(rad);
                GLfloat spos[8] = {
                    px + (-hw * cs -   hh  * sn), py + (-hw * sn +   hh  * cs),
                    px + ( hw * cs -   hh  * sn), py + ( hw * sn +   hh  * cs),
                    px + (-hw * cs - (-hh) * sn), py + (-hw * sn + (-hh) * cs),
                    px + ( hw * cs - (-hh) * sn), py + ( hw * sn + (-hh) * cs),
                };
                float u0 = (sp->flip & 1u) ? 1.0f : 0.0f;
                float u1 = (sp->flip & 1u) ? 0.0f : 1.0f;
                float v0 = (sp->flip & 2u) ? 1.0f : 0.0f;
                float v1 = (sp->flip & 2u) ? 0.0f : 1.0f;
                GLfloat suv[8] = { u0, v0, u1, v0, u0, v1, u1, v1 };
                glBindTexture(GL_TEXTURE_2D, sp->tex);
                glUniform1f(unif_alpha, (float)sp->alpha / 255.0f);
                glVertexAttribPointer((GLuint)attr_pos, 2, GL_FLOAT, GL_FALSE, 0, spos);
                glVertexAttribPointer((GLuint)attr_uv, 2, GL_FLOAT, GL_FALSE, 0, suv);
                glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
            }
            glDisable(GL_BLEND);
            glUniform1f(unif_alpha, 1.0f);
        }
        glDisableVertexAttribArray((GLuint)attr_pos);
        glDisableVertexAttribArray((GLuint)attr_uv);

        SDL_GL_SwapWindow(window);
    } else if (renderer && sw_texture) {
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
            if (out_w <= 0) out_w = PM_WIDTH;
            if (out_h <= 0) out_h = PM_HEIGHT;
            if (!sw_video_texture || video_tex_w != vw || video_tex_h != vh) {
                if (sw_video_texture) SDL_DestroyTexture(sw_video_texture);
                sw_video_texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGB565,
                                                     SDL_TEXTUREACCESS_STREAMING, vw, vh);
                video_tex_w = vw;
                video_tex_h = vh;
                last_video_gen = 0;
            }
            if (sw_video_texture && gen != last_video_gen) {
                SDL_UpdateTexture(sw_video_texture, NULL, vp, (int)vw * 2);
                last_video_gen = gen;
            }
            if (!sw_hud_texture) {
                sw_hud_texture = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_ARGB8888,
                                                   SDL_TEXTUREACCESS_STREAMING,
                                                   PM_WIDTH, PM_HEIGHT);
                if (sw_hud_texture) SDL_SetTextureBlendMode(sw_hud_texture, SDL_BLENDMODE_BLEND);
            }
            if (sw_hud_texture &&
                (!hud_tex_valid || memcmp(frame_pixels, prev_hud_pixels, sizeof(frame_pixels)) != 0)) {
                for (int i = 0; i < PM_WIDTH * PM_HEIGHT; i++) {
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
                SDL_UpdateTexture(sw_hud_texture, NULL, hud_argb, PM_WIDTH * 4);
                memcpy(prev_hud_pixels, frame_pixels, sizeof(frame_pixels));
                hud_tex_valid = true;
            }
            SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
            SDL_RenderClear(renderer);
            if (sw_video_texture) {
                int dw = out_w, dh = (int)(((int64_t)out_w * vh) / vw);
                if (dh > out_h) {
                    dh = out_h;
                    dw = (int)(((int64_t)out_h * vw) / vh);
                }
                SDL_Rect dst = {(out_w - dw) / 2, (out_h - dh) / 2, dw, dh};
                SDL_RenderCopy(renderer, sw_video_texture, NULL, &dst);
            }
            if (sw_hud_texture) {
                int hw = out_w, hh = (out_w * PM_HEIGHT) / PM_WIDTH;
                if (hh > out_h) {
                    hh = out_h;
                    hw = (out_h * PM_WIDTH) / PM_HEIGHT;
                }
                SDL_Rect hdst = {(out_w - hw) / 2, (out_h - hh) / 2, hw, hh};
                SDL_RenderCopy(renderer, sw_hud_texture, NULL, &hdst);
            }
            SDL_RenderPresent(renderer);
        } else {
            last_video_gen = 0;
            SDL_RenderSetLogicalSize(renderer, PM_WIDTH, PM_HEIGHT);
            SDL_UpdateTexture(sw_texture, NULL, frame_pixels, PM_WIDTH * (int)sizeof(uint16_t));
            SDL_RenderClear(renderer);
            SDL_RenderCopy(renderer, sw_texture, NULL, NULL);
            SDL_RenderPresent(renderer);
        }
#else
        SDL_UpdateTexture(sw_texture, NULL, frame_pixels, PM_WIDTH * (int)sizeof(uint16_t));
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, sw_texture, NULL, NULL);
        SDL_RenderPresent(renderer);
#endif
    }

    /* Cap at ~60 Hz when running on a driver without VSync throttling. */
    uint32_t now = SDL_GetTicks();
    uint32_t elapsed = now - last_frame_ms;
    if (elapsed < 16u) {
        SDL_Delay(16u - elapsed);
        now = SDL_GetTicks();
    }
    last_frame_ms = now;
}

uint16_t console_input_poll_ex(void) {
    SDL_Event ev;
    while (SDL_PollEvent(&ev)) {
        if (ev.type == SDL_QUIT) {
            quit_requested = true;
        } else if (ev.type == SDL_CONTROLLERDEVICEADDED || ev.type == SDL_CONTROLLERDEVICEREMOVED) {
            refresh_pads();
        }
    }

    uint16_t keys = 0;
    const Uint8 *kb = SDL_GetKeyboardState(NULL);
    if (kb) {
        if ((kb[SDL_SCANCODE_LCTRL] || kb[SDL_SCANCODE_RCTRL]) && kb[SDL_SCANCODE_Q]) {
            quit_requested = true;
        }
        if (kb[SDL_SCANCODE_LEFT] || kb[SDL_SCANCODE_A]) keys |= 1u << HAL_KEY_LEFT;
        if (kb[SDL_SCANCODE_RIGHT] || kb[SDL_SCANCODE_D]) keys |= 1u << HAL_KEY_RIGHT;
        if (kb[SDL_SCANCODE_UP] || kb[SDL_SCANCODE_W]) keys |= 1u << HAL_KEY_UP;
        if (kb[SDL_SCANCODE_DOWN] || kb[SDL_SCANCODE_S]) keys |= 1u << HAL_KEY_DOWN;
        if (kb[SDL_SCANCODE_SPACE] || kb[SDL_SCANCODE_Z] || kb[SDL_SCANCODE_LCTRL]) keys |= 1u << HAL_KEY_FIRE;
        if (kb[SDL_SCANCODE_ESCAPE] || kb[SDL_SCANCODE_X]) keys |= 1u << HAL_KEY_ESC;
        if (kb[SDL_SCANCODE_RETURN] || kb[SDL_SCANCODE_KP_ENTER]) keys |= 1u << HAL_KEY_ENTER;
        if (kb[SDL_SCANCODE_RSHIFT] || kb[SDL_SCANCODE_TAB]) keys |= 1u << HAL_KEY_SELECT;
        if (kb[SDL_SCANCODE_C]) keys |= 1u << HAL_KEY_X;
        if (kb[SDL_SCANCODE_V]) keys |= 1u << HAL_KEY_Y;
        if (kb[SDL_SCANCODE_Q]) keys |= 1u << HAL_KEY_L;
        if (kb[SDL_SCANCODE_E]) keys |= 1u << HAL_KEY_R;
    }

    for (int i = 0; i < PM_MAX_PADS; i++) {
        SDL_GameController *pad = controllers[i];
        if (pad) {
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_BACK) &&
                SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_START)) {
                quit_requested = true;
            }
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
            if (SDL_GameControllerGetButton(pad, SDL_CONTROLLER_BUTTON_BACK)) keys |= 1u << HAL_KEY_SELECT;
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
            if (SDL_JoystickGetButton(joy, 1)) keys |= 1u << HAL_KEY_ESC;
            if (SDL_JoystickGetButton(joy, 2)) keys |= 1u << HAL_KEY_X;
            if (SDL_JoystickGetButton(joy, 3)) keys |= 1u << HAL_KEY_Y;
            if (SDL_JoystickGetButton(joy, 4)) keys |= 1u << HAL_KEY_L;
            if (SDL_JoystickGetButton(joy, 5)) keys |= 1u << HAL_KEY_R;
            if (SDL_JoystickGetButton(joy, 6) || SDL_JoystickGetButton(joy, 8)) keys |= 1u << HAL_KEY_SELECT;
            if (SDL_JoystickGetButton(joy, 7) || SDL_JoystickGetButton(joy, 9)) keys |= 1u << HAL_KEY_ENTER;
        }
    }
    return keys;
}

uint16_t console_input_poll_player(uint8_t player) {
    if (player >= PM_MAX_PADS) return 0;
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
    return (uint16_t)SDL_GetTicks();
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
        PM_WIDTH,
        PM_HEIGHT,
        PM_WIDTH,
        CONSOLE_RGB565
    };
    return canvas;
}
