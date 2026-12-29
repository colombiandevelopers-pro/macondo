/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Android backend: NativeActivity + EGL/OpenGL ES 2.0, OpenSL ES
 * stereo PCM and Android key/gamepad input. The shared 320x240 RGB565
 * staging canvas is uploaded as a nearest-neighbour texture. GPL-2.0. */
#include <android/log.h>
#include <android_native_app_glue.h>
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <SLES/OpenSLES.h>
#include <SLES/OpenSLES_Android.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif

#define ANDROID_W 320
#define ANDROID_H 240
#define ANDROID_AUDIO_RATE 44100
#define ANDROID_AUDIO_FRAMES 1024
#define ANDROID_AUDIO_BUFFERS 4
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "Macondo", __VA_ARGS__)

static uint16_t frame_pixels[ANDROID_W * ANDROID_H];
static uint16_t prev_hud_pixels[ANDROID_W * ANDROID_H];
static bool hud_tex_valid;
static bool egl_ready;
static EGLDisplay display = EGL_NO_DISPLAY;
static EGLSurface surface = EGL_NO_SURFACE;
static EGLContext context = EGL_NO_CONTEXT;
static GLuint texture;
#ifdef MACONDO_HAS_VIDEO
static GLuint video_texture;
static uint16_t video_tex_w, video_tex_h;
static uint32_t last_video_gen;
#endif
static GLuint program;
static GLint attr_pos = -1, attr_uv = -1, unif_tex = -1, unif_colorkey = -1, unif_alpha = -1;

typedef struct {
    const void *src;
    GLuint tex;
    uint16_t w, h;
} AndroidGlTexCache;
typedef struct {
    GLuint tex;
    int16_t cx, cy, sx, sy, angle;
    uint16_t w, h;
    uint8_t flip, alpha;
} AndroidHwSpr;
#define ANDROID_HW_SPR_CAP 32
static AndroidGlTexCache android_tex_cache[ANDROID_HW_SPR_CAP];
static AndroidHwSpr android_hw_spr[ANDROID_HW_SPR_CAP];
static uint8_t android_hw_spr_count;

void console_hw_begin_sprites(void) { android_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!egl_ready || !program || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 128 || image->height > 128) return 0;
    if (android_hw_spr_count >= ANDROID_HW_SPR_CAP) return 0;
    GLuint tx = 0;
    int slot = -1;
    for (int k = 0; k < ANDROID_HW_SPR_CAP; k++) {
        if (android_tex_cache[k].src == image->pixels &&
            android_tex_cache[k].w == image->width &&
            android_tex_cache[k].h == image->height) {
            tx = android_tex_cache[k].tex;
            break;
        }
        if (slot < 0 && !android_tex_cache[k].tex) slot = k;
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
        android_tex_cache[slot].src = image->pixels;
        android_tex_cache[slot].tex = tx;
        android_tex_cache[slot].w = image->width;
        android_tex_cache[slot].h = image->height;
    }
    AndroidHwSpr *sp = &android_hw_spr[android_hw_spr_count++];
    sp->tex = tx; sp->cx = cx; sp->cy = cy;
    sp->sx = sx ? sx : 100; sp->sy = sy ? sy : 100;
    sp->angle = angle; sp->w = image->width; sp->h = image->height;
    sp->flip = flip; sp->alpha = alpha;
    return 1;
}
void console_hw_end_sprites(void) {}

static SLObjectItf engine_object;
static SLEngineItf engine;
static SLObjectItf output_mix_object;
static SLObjectItf player_object;
static SLPlayItf player;
static SLAndroidSimpleBufferQueueItf queue;
static int16_t audio_buffers[ANDROID_AUDIO_BUFFERS][ANDROID_AUDIO_FRAMES * 2];
static volatile int released_buffers;
static int next_buffer;
static bool audio_ready;

static uint16_t android_keys;
static struct android_app *android_app;

static uint32_t now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint32_t)(ts.tv_sec * 1000u + ts.tv_nsec / 1000000u);
}

static GLuint shader(GLenum type, const char *source) {
    GLuint object = glCreateShader(type);
    glShaderSource(object, 1, &source, NULL);
    glCompileShader(object);
    GLint ok = 0;
    glGetShaderiv(object, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        glDeleteShader(object);
        return 0;
    }
    return object;
}

static bool init_gles(void) {
    static const char *vs =
        "attribute vec2 a_pos; attribute vec2 a_uv; varying vec2 v_uv;\n"
        "void main(void) { v_uv = a_uv; gl_Position = vec4(a_pos, 0.0, 1.0); }\n";
    static const char *fs =
        "precision mediump float; varying vec2 v_uv; uniform sampler2D u_tex; uniform float u_colorkey; uniform float u_alpha;\n"
        "void main(void) {\n"
        "  vec4 c = texture2D(u_tex, v_uv);\n"
        "  if (u_colorkey > 0.5 && (c.r + c.g + c.b) < 0.004) discard;\n"
        "  gl_FragColor = vec4(c.rgb, c.a * u_alpha);\n"
        "}\n";
    GLuint v = shader(GL_VERTEX_SHADER, vs);
    GLuint f = shader(GL_FRAGMENT_SHADER, fs);
    if (!v || !f) return false;
    program = glCreateProgram();
    glAttachShader(program, v);
    glAttachShader(program, f);
    glLinkProgram(program);
    glDeleteShader(v);
    glDeleteShader(f);
    GLint linked = 0;
    glGetProgramiv(program, GL_LINK_STATUS, &linked);
    if (!linked) return false;
    attr_pos = glGetAttribLocation(program, "a_pos");
    attr_uv = glGetAttribLocation(program, "a_uv");
    unif_tex = glGetUniformLocation(program, "u_tex");
    unif_colorkey = glGetUniformLocation(program, "u_colorkey");
    unif_alpha = glGetUniformLocation(program, "u_alpha");
    glGenTextures(1, &texture);
    glBindTexture(GL_TEXTURE_2D, texture);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 2);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, ANDROID_W, ANDROID_H, 0,
                 GL_RGB, GL_UNSIGNED_SHORT_5_6_5, frame_pixels);
    return true;
}

static bool init_egl(void) {
    EGLint attributes[] = {
        EGL_SURFACE_TYPE, EGL_WINDOW_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
        EGL_ALPHA_SIZE, 8, EGL_NONE,
    };
    EGLConfig config;
    EGLint count = 0;
    EGLint context_attributes[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
    display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    if (display == EGL_NO_DISPLAY || !eglInitialize(display, NULL, NULL)) return false;
    if (!eglChooseConfig(display, attributes, &config, 1, &count) || count < 1) return false;
    surface = eglCreateWindowSurface(display, config, android_app->window, NULL);
    context = eglCreateContext(display, config, EGL_NO_CONTEXT, context_attributes);
    if (surface == EGL_NO_SURFACE || context == EGL_NO_CONTEXT) return false;
    if (!eglMakeCurrent(display, surface, surface, context)) return false;
    eglSwapInterval(display, 1);
    if (!init_gles()) return false;
    egl_ready = true;
    return true;
}

static void shutdown_egl(void) {
    if (display != EGL_NO_DISPLAY) {
        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (context != EGL_NO_CONTEXT) eglDestroyContext(display, context);
        if (surface != EGL_NO_SURFACE) eglDestroySurface(display, surface);
        eglTerminate(display);
    }
    display = EGL_NO_DISPLAY;
    surface = EGL_NO_SURFACE;
    context = EGL_NO_CONTEXT;
#ifdef MACONDO_HAS_VIDEO
    video_texture = 0;
    video_tex_w = 0;
    video_tex_h = 0;
    last_video_gen = 0;
#endif
    hud_tex_valid = false;
    egl_ready = false;
}

static void sl_buffer_queue_callback(SLAndroidSimpleBufferQueueItf queue_itf, void *context) {
    (void)queue_itf;
    (void)context;
    __atomic_fetch_add(&released_buffers, 1, __ATOMIC_RELEASE);
}

bool console_audio_platform_init(void) {
    SLDataLocator_AndroidSimpleBufferQueue locator = {
        SL_DATALOCATOR_ANDROIDSIMPLEBUFFERQUEUE, ANDROID_AUDIO_BUFFERS,
    };
    SLDataFormat_PCM format = {
        SL_DATAFORMAT_PCM, 2, SL_SAMPLINGRATE_44_1, SL_PCMSAMPLEFORMAT_FIXED_16,
        SL_PCMSAMPLEFORMAT_FIXED_16, SL_SPEAKER_FRONT_LEFT | SL_SPEAKER_FRONT_RIGHT,
        SL_BYTEORDER_LITTLEENDIAN,
    };
    SLDataSource source = {&locator, &format};
    const SLInterfaceID ids[] = {SL_IID_ANDROIDSIMPLEBUFFERQUEUE, SL_IID_VOLUME};
    const SLboolean required[] = {SL_BOOLEAN_TRUE, SL_BOOLEAN_FALSE};
    SLresult rc;
    rc = slCreateEngine(&engine_object, 0, NULL, 0, NULL, NULL);
    if (rc != SL_RESULT_SUCCESS) { LOGI("slCreateEngine failed: %d", (int)rc); return false; }
    rc = (*engine_object)->Realize(engine_object, SL_BOOLEAN_FALSE);
    if (rc != SL_RESULT_SUCCESS) { LOGI("engine Realize failed: %d", (int)rc); return false; }
    rc = (*engine_object)->GetInterface(engine_object, SL_IID_ENGINE, &engine);
    if (rc != SL_RESULT_SUCCESS) { LOGI("engine GetInterface failed: %d", (int)rc); return false; }
    rc = (*engine)->CreateOutputMix(engine, &output_mix_object, 0, NULL, NULL);
    if (rc != SL_RESULT_SUCCESS) { LOGI("CreateOutputMix failed: %d", (int)rc); return false; }
    rc = (*output_mix_object)->Realize(output_mix_object, SL_BOOLEAN_FALSE);
    if (rc != SL_RESULT_SUCCESS) { LOGI("outputMix Realize failed: %d", (int)rc); return false; }
    /* Build sink_locator after CreateOutputMix so outputMix is non-NULL. */
    SLDataLocator_OutputMix sink_locator = {SL_DATALOCATOR_OUTPUTMIX, output_mix_object};
    SLDataSink sink = {&sink_locator, NULL};
    rc = (*engine)->CreateAudioPlayer(engine, &player_object, &source, &sink, 2, ids, required);
    if (rc != SL_RESULT_SUCCESS) { LOGI("CreateAudioPlayer failed: %d", (int)rc); return false; }
    rc = (*player_object)->Realize(player_object, SL_BOOLEAN_FALSE);
    if (rc != SL_RESULT_SUCCESS) { LOGI("player Realize failed: %d", (int)rc); return false; }
    rc = (*player_object)->GetInterface(player_object, SL_IID_PLAY, &player);
    if (rc != SL_RESULT_SUCCESS) { LOGI("player GetInterface PLAY failed: %d", (int)rc); return false; }
    rc = (*player_object)->GetInterface(player_object, SL_IID_ANDROIDSIMPLEBUFFERQUEUE, &queue);
    if (rc != SL_RESULT_SUCCESS) { LOGI("player GetInterface BQ failed: %d", (int)rc); return false; }
    rc = (*queue)->RegisterCallback(queue, sl_buffer_queue_callback, NULL);
    if (rc != SL_RESULT_SUCCESS) { LOGI("queue RegisterCallback failed: %d", (int)rc); return false; }
    memset(audio_buffers, 0, sizeof(audio_buffers));
    __atomic_store_n(&released_buffers, ANDROID_AUDIO_BUFFERS, __ATOMIC_RELEASE);
    next_buffer = 0;
    audio_ready = true;
    for (int i = 0; i < ANDROID_AUDIO_BUFFERS; i++) console_audio_platform_pump();
    rc = (*player)->SetPlayState(player, SL_PLAYSTATE_PLAYING);
    if (rc != SL_RESULT_SUCCESS) { LOGI("SetPlayState PLAYING failed: %d", (int)rc); return false; }
    LOGI("OpenSL ES audio ready (%d Hz, %d bufs)", ANDROID_AUDIO_RATE, ANDROID_AUDIO_BUFFERS);
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    (*player)->SetPlayState(player, SL_PLAYSTATE_STOPPED);
    (*player_object)->Destroy(player_object);
    (*output_mix_object)->Destroy(output_mix_object);
    (*engine_object)->Destroy(engine_object);
    player_object = output_mix_object = engine_object = NULL;
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    if (!audio_ready) return;
    while (__atomic_load_n(&released_buffers, __ATOMIC_ACQUIRE) > 0) {
        __atomic_fetch_sub(&released_buffers, 1, __ATOMIC_RELAXED);
        int16_t *buffer = audio_buffers[next_buffer];
        next_buffer = (next_buffer + 1) % ANDROID_AUDIO_BUFFERS;
        console_audio_mix(buffer, ANDROID_AUDIO_FRAMES, ANDROID_AUDIO_RATE);
        (*queue)->Enqueue(queue, buffer, ANDROID_AUDIO_FRAMES * 2 * sizeof(int16_t));
    }
}

void android_storage_init(struct android_app *state) {
    extern void console_storage_set_dir(const char *dir);
    if (state && state->activity && state->activity->internalDataPath)
        console_storage_set_dir(state->activity->internalDataPath);
}

void console_video_init(void) {
    if (!egl_ready) init_egl();
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    shutdown_egl();
}

void console_video_begin(void) {
    memset(frame_pixels, 0, sizeof(frame_pixels));
    android_hw_spr_count = 0;
}

void console_video_present(void) {
    if (!egl_ready) return;
    EGLint width = 0, height = 0;
    eglQuerySurface(display, surface, EGL_WIDTH, &width);
    eglQuerySurface(display, surface, EGL_HEIGHT, &height);
    if (width <= 0 || height <= 0) return;
    static const GLfloat positions[] = {-1.0f, 1.0f, 1.0f, 1.0f, -1.0f, -1.0f, 1.0f, -1.0f};
    static const GLfloat uvs[] = {0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 1.0f, 1.0f, 1.0f};
    glViewport(0, 0, width, height);
    glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    glUseProgram(program);
    glActiveTexture(GL_TEXTURE0);
    glUniform1i(unif_tex, 0);
    glEnableVertexAttribArray((GLuint)attr_pos);
    glEnableVertexAttribArray((GLuint)attr_uv);
    glVertexAttribPointer((GLuint)attr_pos, 2, GL_FLOAT, GL_FALSE, 0, positions);
    glVertexAttribPointer((GLuint)attr_uv, 2, GL_FLOAT, GL_FALSE, 0, uvs);
    bool hud_overlay = false;
#ifdef MACONDO_HAS_VIDEO
    const uint16_t *vp = NULL;
    uint16_t vw = 0, vh = 0;
    uint8_t vfmt = 0;
    if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
        vfmt == CONSOLE_RGB565 && vw && vh) {
        uint32_t gen = macondo_video_get_frame_gen();
        if (!video_texture) {
            glGenTextures(1, &video_texture);
            glBindTexture(GL_TEXTURE_2D, video_texture);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
            glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
            video_tex_w = 0;
            video_tex_h = 0;
            last_video_gen = 0;
        } else {
            glBindTexture(GL_TEXTURE_2D, video_texture);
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
        int vvp_w = width, vvp_h = (int)(((int64_t)width * vh) / vw);
        if (vvp_h > height) {
            vvp_h = height;
            vvp_w = (int)(((int64_t)height * vw) / vh);
        }
        glViewport((width - vvp_w) / 2, (height - vvp_h) / 2, vvp_w, vvp_h);
        glUniform1f(unif_colorkey, 0.0f);
        glUniform1f(unif_alpha, 1.0f);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        hud_overlay = true;
    } else {
        last_video_gen = 0;
    }
#endif
    int vp_w = width, vp_h = (width * ANDROID_H) / ANDROID_W;
    if (vp_h > height) {
        vp_h = height;
        vp_w = (height * ANDROID_W) / ANDROID_H;
    }
    glViewport((width - vp_w) / 2, (height - vp_h) / 2, vp_w, vp_h);
    glBindTexture(GL_TEXTURE_2D, texture);
    if (!hud_tex_valid || memcmp(frame_pixels, prev_hud_pixels, sizeof(frame_pixels)) != 0) {
        glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, ANDROID_W, ANDROID_H,
                        GL_RGB, GL_UNSIGNED_SHORT_5_6_5, frame_pixels);
        memcpy(prev_hud_pixels, frame_pixels, sizeof(frame_pixels));
        hud_tex_valid = true;
    }
    glUniform1f(unif_colorkey, hud_overlay ? 1.0f : 0.0f);
    glUniform1f(unif_alpha, 1.0f);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    /* Hardware GLES2 sprite quads (colorkey, alpha blend, scale, flip, 360-deg rot). */
    if (android_hw_spr_count) {
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
        glUniform1f(unif_colorkey, 1.0f);
        for (uint8_t i = 0; i < android_hw_spr_count; i++) {
            const AndroidHwSpr *sp = &android_hw_spr[i];
            float hw = ((float)sp->w * (float)(sp->sx < 0 ? -sp->sx : sp->sx)) * (0.01f / (float)ANDROID_W);
            float hh = ((float)sp->h * (float)(sp->sy < 0 ? -sp->sy : sp->sy)) * (0.01f / (float)ANDROID_H);
            float px = ((float)sp->cx / ((float)ANDROID_W * 0.5f)) - 1.0f;
            float py = 1.0f - ((float)sp->cy / ((float)ANDROID_H * 0.5f));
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
    eglSwapBuffers(display, surface);
}

static int32_t input_event(struct android_app *app, AInputEvent *event) {
    (void)app;
    if (AInputEvent_getType(event) == AINPUT_EVENT_TYPE_KEY) {
        int32_t code = AKeyEvent_getKeyCode(event);
        int32_t action = AKeyEvent_getAction(event);
        uint16_t bit = 0;
        switch (code) {
            case AKEYCODE_DPAD_LEFT: bit = 1u << HAL_KEY_LEFT; break;
            case AKEYCODE_DPAD_RIGHT: bit = 1u << HAL_KEY_RIGHT; break;
            case AKEYCODE_DPAD_UP: bit = 1u << HAL_KEY_UP; break;
            case AKEYCODE_DPAD_DOWN: bit = 1u << HAL_KEY_DOWN; break;
            case AKEYCODE_BUTTON_A: case AKEYCODE_SPACE: bit = 1u << HAL_KEY_FIRE; break;
            case AKEYCODE_BUTTON_B: case AKEYCODE_BACK: case AKEYCODE_X: bit = 1u << HAL_KEY_ESC; break;
            case AKEYCODE_BUTTON_START: case AKEYCODE_ENTER: bit = 1u << HAL_KEY_ENTER; break;
            case AKEYCODE_BUTTON_SELECT: bit = 1u << HAL_KEY_SELECT; break;
            case AKEYCODE_BUTTON_X: bit = 1u << HAL_KEY_X; break;
            case AKEYCODE_BUTTON_Y: bit = 1u << HAL_KEY_Y; break;
            case AKEYCODE_BUTTON_L1: bit = 1u << HAL_KEY_L; break;
            case AKEYCODE_BUTTON_R1: bit = 1u << HAL_KEY_R; break;
            default: break;
        }
        if (bit) {
            if (action == AKEY_EVENT_ACTION_DOWN) android_keys |= bit;
            else if (action == AKEY_EVENT_ACTION_UP) android_keys &= (uint16_t)~bit;
            return 1;
        }
    } else if (AInputEvent_getType(event) == AINPUT_EVENT_TYPE_MOTION) {
        int32_t action = AMotionEvent_getAction(event);
        uint16_t bit = 1u << HAL_KEY_FIRE;
        if ((action & AMOTION_EVENT_ACTION_MASK) == AMOTION_EVENT_ACTION_DOWN) android_keys |= bit;
        else if ((action & AMOTION_EVENT_ACTION_MASK) == AMOTION_EVENT_ACTION_UP) android_keys &= (uint16_t)~bit;
        return 1;
    }
    return 0;
}

uint16_t console_input_poll_ex(void) {
    return android_keys;
}

uint8_t console_input_poll(void) {
    return (uint8_t)android_keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)now_ms();
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {frame_pixels, ANDROID_W, ANDROID_H, ANDROID_W, CONSOLE_RGB565};
    return canvas;
}

bool macondo_android_should_quit(void) {
    return !android_app || android_app->destroyRequested;
}

void android_set_app(struct android_app *state) {
    android_app = state;
    state->onInputEvent = input_event;
}

void android_app_cmd(struct android_app *state, int32_t command) {
    if (command == APP_CMD_INIT_WINDOW) {
        if (state->window && !egl_ready) init_egl();
    } else if (command == APP_CMD_TERM_WINDOW) {
        shutdown_egl();
    }
}
