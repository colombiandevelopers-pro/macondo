/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Hardware-rendering libretro headless harness (WGL + OpenGL FBO).
 *
 * GPU-only cores (such as flycast for Dreamcast) negotiate hardware rendering
 * via RETRO_ENVIRONMENT_SET_HW_RENDER. This harness creates a hidden WGL
 * OpenGL context + FBO, preserves and invokes the core's context_reset() /
 * context_destroy() callbacks, and reads back the rendered FBO + stereo audio.
 *
 * Usage: console_hw_headless core.dll game output.ppm [frames] [audio.wav] [system_dir]
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdarg.h>

#include <GL/gl.h>
#include <GL/wglext.h>

/* ---- minimal libretro ABI types ---- */
struct game_info { const char* path; const void* data; size_t size; const char* meta; };
struct system_info { const char* name; const char* version; const char* extensions; bool fullpath; bool block_extract; };
struct variable { const char* key; const char* value; };
struct geometry { unsigned width, height, max_width, max_height; float aspect; };
struct av_info { struct geometry geometry; double fps, sample_rate; };

enum {
    RETRO_ENVIRONMENT_SET_ROTATION = 1,
    RETRO_ENVIRONMENT_SET_CAN_DUPE = 3,
    RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL = 8,
    RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY = 9,
    RETRO_ENVIRONMENT_SET_PIXEL_FORMAT = 10,
    RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS = 11,
    RETRO_ENVIRONMENT_SET_HW_RENDER = 14,
    RETRO_ENVIRONMENT_GET_VARIABLE = 15,
    RETRO_ENVIRONMENT_SET_VARIABLES = 16,
    RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE = 17,
    RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME = 18,
    RETRO_ENVIRONMENT_GET_LOG_INTERFACE = 27,
    RETRO_ENVIRONMENT_GET_PERF_INTERFACE = 28,
    RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY = 30,
    RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY = 31,
    RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO = 32,
    RETRO_ENVIRONMENT_SET_CONTROLLER_INFO = 35,
    RETRO_ENVIRONMENT_SET_GEOMETRY = 37,
    RETRO_ENVIRONMENT_GET_USERNAME = 38,
    RETRO_ENVIRONMENT_GET_LANGUAGE = 39,
    RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS = 42,
    RETRO_ENVIRONMENT_GET_LED_INTERFACE = 47,
    RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE = 48,
    RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE = 50,
    RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION = 52,
    RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION = 59,
    RETRO_ENVIRONMENT_GET_INPUT_MAX_USERS = 61,
};

#define SYMBOL(handle, name) GetProcAddress(handle, name)

enum {
    RETRO_HW_CONTEXT_NONE = 0,
    RETRO_HW_CONTEXT_OPENGL = 1,
    RETRO_HW_CONTEXT_OPENGLES2 = 2,
    RETRO_HW_CONTEXT_OPENGL_CORE = 3,
    RETRO_HW_CONTEXT_OPENGLES3 = 5,
};

#define RETRO_HW_FRAME_BUFFER_VALID ((void*)(intptr_t)-1)

typedef void (*retro_proc_address_t)(void);
typedef void (*hw_context_reset_t)(void);
typedef void (*hw_context_destroy_t)(void);
typedef uintptr_t (*hw_get_current_framebuffer_t)(void);
typedef retro_proc_address_t (*hw_get_proc_address_t)(const char*);

struct retro_hw_render_callback {
    unsigned context_type;
    hw_context_reset_t context_reset;
    hw_get_current_framebuffer_t get_current_framebuffer;
    hw_get_proc_address_t get_proc_address;
    bool depth;
    bool stencil;
    bool bottom_left_origin;
    unsigned version_major;
    unsigned version_minor;
    bool cache_context;
    hw_context_destroy_t context_destroy;
    bool debug_context;
};

/* ---- minimal GL FBO function pointers ---- */
#define GL_FRAMEBUFFER 0x8D40
#define GL_RENDERBUFFER 0x8D41
#define GL_COLOR_ATTACHMENT0 0x8CE0
#define GL_DEPTH_ATTACHMENT 0x8D00
#define GL_DEPTH24_STENCIL8 0x88F0
#define GL_DEPTH_STENCIL_ATTACHMENT 0x821A
#define GL_FRAMEBUFFER_COMPLETE 0x8CD5
#define GL_RGBA8 0x8058

typedef void (APIENTRY *PFNGLGENFRAMEBUFFERSPROC)(GLsizei, GLuint*);
typedef void (APIENTRY *PFNGLBINDFRAMEBUFFERPROC)(GLenum, GLuint);
typedef void (APIENTRY *PFNGLFRAMEBUFFERTEXTURE2DPROC)(GLenum, GLenum, GLenum, GLuint, GLint);
typedef void (APIENTRY *PFNGLGENRENDERBUFFERSPROC)(GLsizei, GLuint*);
typedef void (APIENTRY *PFNGLBINDRENDERBUFFERPROC)(GLenum, GLuint);
typedef void (APIENTRY *PFNGLRENDERBUFFERSTORAGEPROC)(GLenum, GLenum, GLsizei, GLsizei);
typedef void (APIENTRY *PFNGLFRAMEBUFFERRENDERBUFFERPROC)(GLenum, GLenum, GLenum, GLuint);
typedef GLenum (APIENTRY *PFNGLCHECKFRAMEBUFFERSTATUSPROC)(GLenum);

static PFNGLGENFRAMEBUFFERSPROC pglGenFramebuffers;
static PFNGLBINDFRAMEBUFFERPROC pglBindFramebuffer;
static PFNGLFRAMEBUFFERTEXTURE2DPROC pglFramebufferTexture2D;
static PFNGLGENRENDERBUFFERSPROC pglGenRenderbuffers;
static PFNGLBINDRENDERBUFFERPROC pglBindRenderbuffer;
static PFNGLRENDERBUFFERSTORAGEPROC pglRenderbufferStorage;
static PFNGLFRAMEBUFFERRENDERBUFFERPROC pglFramebufferRenderbuffer;
static PFNGLCHECKFRAMEBUFFERSTATUSPROC pglCheckFramebufferStatus;

/* ---- global state ---- */
static HDC hdc;
static HGLRC hglrc;
static HWND hwnd;
static GLuint fbo = 0, fbo_tex = 0, fbo_rbo = 0;
static unsigned fbo_w = 640, fbo_h = 480;
static unsigned framebuffer_width = 640, framebuffer_height = 480;
static bool bottom_left_origin = true;
static hw_context_reset_t core_context_reset;
static hw_context_destroy_t core_context_destroy;
static unsigned long long audio_nonzero;
static int audio_peak;
static char directory[8192];
static int16_t audio_buf[2 * 48000 * 12];
static size_t audio_count = 0;
static double audio_rate = 44100.0;
static unsigned char* captured_pixels = NULL;
static unsigned captured_w = 0, captured_h = 0;

typedef struct { char key[96]; char def[96]; } CoreOption;
static CoreOption core_options[256];
static int core_option_count = 0;

static void logger(int level, const char* text, ...) {
    (void)level;
    va_list args; va_start(args, text); vfprintf(stderr, text, args); va_end(args);
}

static uintptr_t hw_get_current_framebuffer(void) { return (uintptr_t)fbo; }

static retro_proc_address_t hw_get_proc_address(const char* sym) {
    void* addr = (void*)wglGetProcAddress(sym);
    if (!addr) addr = (void*)GetProcAddress(GetModuleHandleA("opengl32.dll"), sym);
    return (retro_proc_address_t)addr;
}

static bool init_gl_context(unsigned ctx_type, unsigned major, unsigned minor) {
    if (hglrc) return true;
    WNDCLASSA wc = {0};
    wc.style = CS_OWNDC;
    wc.lpfnWndProc = DefWindowProcA;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "macondo_hw";
    RegisterClassA(&wc);
    hwnd = CreateWindowExA(0, wc.lpszClassName, "macondo", WS_POPUP, 0, 0,
                           (int)fbo_w, (int)fbo_h, NULL, NULL, wc.hInstance, NULL);
    if (!hwnd) { fprintf(stderr, "Cannot create hidden GL window\n"); return false; }
    hdc = GetDC(hwnd);
    PIXELFORMATDESCRIPTOR pfd = {0};
    pfd.nSize = sizeof(pfd); pfd.nVersion = 1;
    pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    pfd.iPixelType = PFD_TYPE_RGBA; pfd.cColorBits = 32; pfd.cDepthBits = 24; pfd.cStencilBits = 8;
    int pf = ChoosePixelFormat(hdc, &pfd);
    if (!pf || !SetPixelFormat(hdc, pf, &pfd)) { fprintf(stderr, "SetPixelFormat failed\n"); return false; }
    HGLRC temp = wglCreateContext(hdc);
    if (!temp) { fprintf(stderr, "wglCreateContext failed\n"); return false; }
    wglMakeCurrent(hdc, temp);
    PFNWGLCREATECONTEXTATTRIBSARBPROC create_attribs =
        (PFNWGLCREATECONTEXTATTRIBSARBPROC)wglGetProcAddress("wglCreateContextAttribsARB");
    if (create_attribs && ctx_type == RETRO_HW_CONTEXT_OPENGL_CORE) {
        int maj = major ? (int)major : 3;
        int min = major ? (int)minor : 3;
        const int attribs[] = {
            0x2091, maj,
            0x2092, min,
            0x9126, 1, /* CORE */
            0
        };
        hglrc = create_attribs(hdc, NULL, attribs);
        if (hglrc) { wglMakeCurrent(hdc, hglrc); wglDeleteContext(temp); }
        else hglrc = temp;
    } else {
        hglrc = temp;
    }
    fprintf(stderr, "GL: %s %s\n", (const char*)glGetString(GL_VENDOR), (const char*)glGetString(GL_VERSION));

    pglGenFramebuffers = (PFNGLGENFRAMEBUFFERSPROC)hw_get_proc_address("glGenFramebuffers");
    pglBindFramebuffer = (PFNGLBINDFRAMEBUFFERPROC)hw_get_proc_address("glBindFramebuffer");
    pglFramebufferTexture2D = (PFNGLFRAMEBUFFERTEXTURE2DPROC)hw_get_proc_address("glFramebufferTexture2D");
    pglGenRenderbuffers = (PFNGLGENRENDERBUFFERSPROC)hw_get_proc_address("glGenRenderbuffers");
    pglBindRenderbuffer = (PFNGLBINDRENDERBUFFERPROC)hw_get_proc_address("glBindRenderbuffer");
    pglRenderbufferStorage = (PFNGLRENDERBUFFERSTORAGEPROC)hw_get_proc_address("glRenderbufferStorage");
    pglFramebufferRenderbuffer = (PFNGLFRAMEBUFFERRENDERBUFFERPROC)hw_get_proc_address("glFramebufferRenderbuffer");
    pglCheckFramebufferStatus = (PFNGLCHECKFRAMEBUFFERSTATUSPROC)hw_get_proc_address("glCheckFramebufferStatus");

    if (pglGenFramebuffers && pglBindFramebuffer && pglFramebufferTexture2D &&
        pglGenRenderbuffers && pglBindRenderbuffer && pglRenderbufferStorage &&
        pglFramebufferRenderbuffer && pglCheckFramebufferStatus) {
        pglGenFramebuffers(1, &fbo);
        pglBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glGenTextures(1, &fbo_tex);
        glBindTexture(GL_TEXTURE_2D, fbo_tex);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)fbo_w, (GLsizei)fbo_h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        pglFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, fbo_tex, 0);
        pglGenRenderbuffers(1, &fbo_rbo);
        pglBindRenderbuffer(GL_RENDERBUFFER, fbo_rbo);
        pglRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, (GLsizei)fbo_w, (GLsizei)fbo_h);
        pglFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT, GL_RENDERBUFFER, fbo_rbo);
        if (pglCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
            fprintf(stderr, "FBO incomplete, falling back to default framebuffer\n");
            fbo = 0;
        }
        pglBindFramebuffer(GL_FRAMEBUFFER, fbo);
    }
    return true;
}

static void resize_fbo(unsigned w, unsigned h) {
    if (!fbo || !w || !h || (w <= fbo_w && h <= fbo_h)) return;
    fbo_w = w; fbo_h = h;
    glBindTexture(GL_TEXTURE_2D, fbo_tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, (GLsizei)fbo_w, (GLsizei)fbo_h, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
    pglBindRenderbuffer(GL_RENDERBUFFER, fbo_rbo);
    pglRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8, (GLsizei)fbo_w, (GLsizei)fbo_h);
}

static bool environment(unsigned command, void* data) {
    switch (command) {
    case RETRO_ENVIRONMENT_SET_ROTATION: return true;
    case RETRO_ENVIRONMENT_SET_CAN_DUPE: *(bool*)data = true; return true;
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_SUPPORT_NO_GAME:
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_GEOMETRY:
    case RETRO_ENVIRONMENT_SET_SUPPORT_ACHIEVEMENTS:
        return true;
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_CORE_ASSETS_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        *(const char**)data = directory;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT: {
        unsigned fmt = *(unsigned*)data;
        return fmt == 0 || fmt == 1 || fmt == 2;
    }
    case RETRO_ENVIRONMENT_SET_HW_RENDER: {
        struct retro_hw_render_callback* cb = (struct retro_hw_render_callback*)data;
        if (cb->context_type != RETRO_HW_CONTEXT_OPENGL &&
            cb->context_type != RETRO_HW_CONTEXT_OPENGL_CORE &&
            cb->context_type != RETRO_HW_CONTEXT_OPENGLES2 &&
            cb->context_type != RETRO_HW_CONTEXT_OPENGLES3) {
            return false;
        }
        core_context_reset = cb->context_reset;
        core_context_destroy = cb->context_destroy;
        bottom_left_origin = cb->bottom_left_origin;
        if (!init_gl_context(cb->context_type, cb->version_major, cb->version_minor))
            return false;
        cb->get_current_framebuffer = hw_get_current_framebuffer;
        cb->get_proc_address = hw_get_proc_address;
        return true;
    }
    case RETRO_ENVIRONMENT_SET_VARIABLES: {
        const struct variable* vars = (const struct variable*)data;
        while (vars && vars->key && core_option_count < 256) {
            CoreOption* opt = &core_options[core_option_count++];
            snprintf(opt->key, sizeof(opt->key), "%s", vars->key);
            opt->def[0] = '\0';
            if (vars->value) {
                const char* semi = strchr(vars->value, ';');
                if (semi) {
                    semi++;
                    while (*semi == ' ') semi++;
                    const char* bar = strchr(semi, '|');
                    size_t n = bar ? (size_t)(bar - semi) : strlen(semi);
                    if (n >= sizeof(opt->def)) n = sizeof(opt->def) - 1;
                    memcpy(opt->def, semi, n);
                    opt->def[n] = '\0';
                }
            }
            vars++;
        }
        return true;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct variable* var = (struct variable*)data;
        var->value = NULL;
        if (!strcmp(var->key, "reicast_threaded_rendering")) var->value = "disabled";
        else if (!strcmp(var->key, "reicast_emulate_framebuffer")) var->value = "enabled";
        else if (!strcmp(var->key, "reicast_enable_rttb")) var->value = "enabled";
        else if (!strcmp(var->key, "reicast_internal_resolution")) var->value = "640x480";
        else if (!strcmp(var->key, "reicast_boot_to_bios")) var->value = "disabled";
        else if (!strcmp(var->key, "reicast_hle_bios")) var->value = "disabled";
        else if (!strcmp(var->key, "reicast_cpu_mode")) var->value = "interpreter";
        /* OSD messages would show up in the captured frame even if the game
           itself is still black. */
        else if (!strcmp(var->key, "dolphin_osd_enabled")) var->value = "disabled";
        else {
            for (int i = 0; i < core_option_count; i++) {
                if (!strcmp(core_options[i].key, var->key)) {
                    var->value = core_options[i].def;
                    break;
                }
            }
        }
        return var->value != NULL;
    }
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE: *(bool*)data = false; return true;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE: *(void (**)(int, const char*, ...))data = logger; return true;
    case RETRO_ENVIRONMENT_GET_PERF_INTERFACE: return false;
    case RETRO_ENVIRONMENT_GET_LANGUAGE: *(unsigned*)data = 0; return true;
    case RETRO_ENVIRONMENT_GET_USERNAME: *(const char**)data = "macondo"; return true;
    case RETRO_ENVIRONMENT_GET_LED_INTERFACE: *(int*)data = 0; return true;
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE: *(int*)data = 3; return true;
    case RETRO_ENVIRONMENT_GET_TARGET_REFRESH_RATE: *(float*)data = 60.0f; return true;
    case RETRO_ENVIRONMENT_GET_CORE_OPTIONS_VERSION: *(unsigned*)data = 0; return true;
    case RETRO_ENVIRONMENT_GET_MESSAGE_INTERFACE_VERSION: *(unsigned*)data = 0; return true;
    case RETRO_ENVIRONMENT_GET_INPUT_MAX_USERS: *(unsigned*)data = 1; return true;
    default: return false;
    }
}

static bool have_frame;
static void video(const void* data, unsigned w, unsigned h, size_t pitch) {
    (void)pitch;
    if (data == RETRO_HW_FRAME_BUFFER_VALID) {
        if (w && h) { framebuffer_width = w; framebuffer_height = h; resize_fbo(w, h); }
        have_frame = true;
    } else if (data && w && h) {
        framebuffer_width = w; framebuffer_height = h;
    }
}

static void record_sample(int16_t s) {
    int a = s < 0 ? -(int)s : (int)s;
    if (a > audio_peak) audio_peak = a;
    if (s) audio_nonzero++;
}

static void audio(int16_t left, int16_t right) {
    if (audio_count + 2 <= sizeof(audio_buf) / sizeof(audio_buf[0])) {
        audio_buf[audio_count++] = left;
        audio_buf[audio_count++] = right;
    }
    record_sample(left);
    record_sample(right);
}

static size_t audio_batch(const int16_t* data, size_t frames) {
    for (size_t i = 0; i < frames; i++) {
        int16_t l = data[i * 2], r = data[i * 2 + 1];
        if (audio_count + 2 <= sizeof(audio_buf) / sizeof(audio_buf[0])) {
            audio_buf[audio_count++] = l;
            audio_buf[audio_count++] = r;
        }
        record_sample(l);
        record_sample(r);
    }
    return frames;
}

static void input_poll(void) {}
static int16_t input_state(unsigned port, unsigned device, unsigned index, unsigned id) {
    (void)port; (void)device; (void)index; (void)id; return 0;
}

#define LOAD(name, signature) signature = (void*)SYMBOL(core, #name); if (!name) { fprintf(stderr, "Missing %s\n", #name); return 2; }

int main(int argc, char** argv) {
    setvbuf(stderr, NULL, _IONBF, 0);
    if (argc < 4) {
        fprintf(stderr, "Usage: %s core game output.ppm [frames] [audio.wav] [system_dir]\n", argv[0]);
        return 2;
    }
    GetFullPathNameA(argv[3], sizeof(directory), directory, NULL);
    char* slash = strrchr(directory, '/');
    char* back = strrchr(directory, '\\');
    if (!slash || (back && back > slash)) slash = back;
    if (slash) *slash = 0; else strcpy(directory, ".");
    if (argc > 6 && argv[6][0]) {
        GetFullPathNameA(argv[6], sizeof(directory), directory, NULL);
    }

    HMODULE core = LoadLibraryA(argv[1]);
    if (!core) { fprintf(stderr, "Cannot load core: %s\n", argv[1]); return 2; }
    LOAD(retro_set_environment, void (*retro_set_environment)(bool (*)(unsigned, void*)))
    LOAD(retro_set_video_refresh, void (*retro_set_video_refresh)(void (*)(const void*, unsigned, unsigned, size_t)))
    LOAD(retro_set_audio_sample, void (*retro_set_audio_sample)(void (*)(int16_t, int16_t)))
    LOAD(retro_set_audio_sample_batch, void (*retro_set_audio_sample_batch)(size_t (*)(const int16_t*, size_t)))
    LOAD(retro_set_input_poll, void (*retro_set_input_poll)(void (*)(void)))
    LOAD(retro_set_input_state, void (*retro_set_input_state)(int16_t (*)(unsigned, unsigned, unsigned, unsigned)))
    LOAD(retro_get_system_info, void (*retro_get_system_info)(struct system_info*))
    LOAD(retro_get_system_av_info, void (*retro_get_system_av_info)(struct av_info*))
    LOAD(retro_init, void (*retro_init)(void))
    LOAD(retro_load_game, bool (*retro_load_game)(const struct game_info*))
    LOAD(retro_run, void (*retro_run)(void))
    LOAD(retro_unload_game, void (*retro_unload_game)(void))
    LOAD(retro_deinit, void (*retro_deinit)(void))

    retro_set_environment(environment);
    retro_set_video_refresh(video);
    retro_set_audio_sample(audio);
    retro_set_audio_sample_batch(audio_batch);
    retro_set_input_poll(input_poll);
    retro_set_input_state(input_state);

    struct system_info info = {0};
    retro_get_system_info(&info);
    fprintf(stderr, "Core: %s %s\n", info.name ? info.name : "?", info.version ? info.version : "");

    retro_init();
    struct game_info game = {argv[2], NULL, 0, NULL};
    if (!retro_load_game(&game)) {
        fprintf(stderr, "Core refused game: %s\n", argv[2]);
        retro_deinit();
        return 3;
    }

    struct av_info av = {0};
    retro_get_system_av_info(&av);
    if (av.sample_rate > 0) audio_rate = av.sample_rate;
    if (av.geometry.width && av.geometry.height) {
        framebuffer_width = av.geometry.width;
        framebuffer_height = av.geometry.height;
        resize_fbo(av.geometry.max_width ? av.geometry.max_width : framebuffer_width,
                   av.geometry.max_height ? av.geometry.max_height : framebuffer_height);
    }

    if (hglrc) wglMakeCurrent(hdc, hglrc);
    if (core_context_reset) core_context_reset();

    unsigned frames = argc > 4 ? (unsigned)atoi(argv[4]) : 420;
    for (unsigned frame = 0; frame < frames; frame++) {
        have_frame = false;
        if (hglrc) wglMakeCurrent(hdc, hglrc);
        if (pglBindFramebuffer) pglBindFramebuffer(GL_FRAMEBUFFER, fbo);
        retro_run();
        if (have_frame && (frame + 1 >= frames || frame % 60 == 59)) {
            if (pglBindFramebuffer) pglBindFramebuffer(GL_FRAMEBUFFER, fbo);
            if (captured_w != framebuffer_width || captured_h != framebuffer_height) {
                free(captured_pixels);
                captured_pixels = (unsigned char*)malloc((size_t)framebuffer_width * framebuffer_height * 4);
                captured_w = framebuffer_width;
                captured_h = framebuffer_height;
            }
            if (captured_pixels) {
                glFinish();
                glPixelStorei(GL_PACK_ALIGNMENT, 1);
                glReadPixels(0, 0, (GLsizei)captured_w, (GLsizei)captured_h, GL_RGBA, GL_UNSIGNED_BYTE, captured_pixels);
            }
        }
    }

    if (core_context_destroy) core_context_destroy();
    retro_unload_game();
    retro_deinit();

    unsigned w = captured_w ? captured_w : framebuffer_width;
    unsigned h = captured_h ? captured_h : framebuffer_height;
    FILE* out = fopen(argv[3], "wb");
    if (!out) return 2;
    fprintf(out, "P6\n%u %u\n255\n", w, h);
    unsigned nonblack = 0;
    for (unsigned y = 0; y < h; y++) {
        unsigned src_y = bottom_left_origin ? (h - 1 - y) : y;
        for (unsigned x = 0; x < w; x++) {
            size_t idx = ((size_t)src_y * w + x) * 4;
            unsigned char rgb[3] = {
                captured_pixels ? captured_pixels[idx] : 0,
                captured_pixels ? captured_pixels[idx + 1] : 0,
                captured_pixels ? captured_pixels[idx + 2] : 0
            };
            if (rgb[0] || rgb[1] || rgb[2]) nonblack++;
            fwrite(rgb, 1, 3, out);
        }
    }
    fclose(out);

    if (argc > 5 && argv[5][0]) {
        FILE* wf = fopen(argv[5], "wb");
        if (wf) {
            uint32_t rate = (uint32_t)(audio_rate + 0.5);
            if (!rate) rate = 44100;
            uint16_t ch = 2, bps = 16;
            uint32_t data_size = (uint32_t)(audio_count * 2);
            uint32_t byte_rate = rate * ch * bps / 8;
            uint16_t block = (uint16_t)(ch * bps / 8);
            uint32_t riff = 36 + data_size;
            uint32_t fmt_size = 16;
            uint16_t tag = 1;
            fwrite("RIFF", 1, 4, wf); fwrite(&riff, 4, 1, wf);
            fwrite("WAVEfmt ", 1, 8, wf); fwrite(&fmt_size, 4, 1, wf);
            fwrite(&tag, 2, 1, wf); fwrite(&ch, 2, 1, wf);
            fwrite(&rate, 4, 1, wf); fwrite(&byte_rate, 4, 1, wf);
            fwrite(&block, 2, 1, wf); fwrite(&bps, 2, 1, wf);
            fwrite("data", 1, 4, wf); fwrite(&data_size, 4, 1, wf);
            if (audio_count) fwrite(audio_buf, 2, audio_count, wf);
            fclose(wf);
        }
    }
    printf("%s: %ux%u, non-black pixels %u\n", argv[3], w, h, nonblack);
    if (argc > 5 && argv[5][0]) printf("%s: audio peak %d\n", argv[5], audio_peak);
    free(captured_pixels);
    return (nonblack > 0 && audio_peak > 0) ? 0 : 5;
}
