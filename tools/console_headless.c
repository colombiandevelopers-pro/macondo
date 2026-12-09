/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Minimal software-video libretro regression runner. GPL-2.0.
 * Usage: console_headless core.dll game output.ppm [frames]
 * No commercial BIOS, video window or audio device is needed for N64/Jaguar.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdarg.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
#define OPEN(path) LoadLibraryA(path)
#define SYMBOL(handle, name) GetProcAddress(handle, name)
#else
#include <dlfcn.h>
#define OPEN(path) dlopen(path, RTLD_NOW)
#define SYMBOL(handle, name) dlsym(handle, name)
#endif
struct game_info { const char* path; const void* data; size_t size; const char* meta; };
struct system_info { const char* name; const char* version; const char* extensions; bool fullpath; bool block_extract; };
struct variable { const char* key; const char* value; };
struct geometry { unsigned width, height, max_width, max_height; float aspect; };
struct av_info { struct geometry geometry; double fps, sample_rate; };
static unsigned format, frame_number, width, height;
static unsigned char* last_video;
static size_t last_size, last_pitch;
static char directory[8192];
static bool hardware_video;
static bool jaguar_scroll_input;
static bool jaguar_gameplay_input;
static unsigned long long audio_nonzero;
static void logger(int level, const char* text, ...) {
    (void)level;
    va_list args; va_start(args, text); vfprintf(stderr, text, args); va_end(args);
}
static bool environment(unsigned command, void* data) {
    switch (command & 0xffff) {
    case 3: *(bool*)data = true; return true;
    case 8: case 11: case 16: case 18: case 32: case 35: case 37: case 42: return true;
    case 9: case 30: case 31: *(const char**)data = directory; return true;
    case 10: format = *(unsigned*)data; return format <= 2;
    case 15: {
        struct variable* var = data;
        var->value = NULL;
        if (!strcmp(var->key, "parallel-n64-gfxplugin")) var->value = "angrylion";
        if (!strcmp(var->key, "parallel-n64-rspplugin")) var->value = "cxd4";
        if (!strcmp(var->key, "parallel-n64-cpucore")) var->value = "cached_interpreter";
        if (!strcmp(var->key, "virtualjaguar_usebios")) var->value = "disabled";
        if (!strcmp(var->key, "virtualjaguar_usefastblitter")) var->value = "enabled";
        if (!strcmp(var->key, "pcsx_rearmed_bios")) var->value = "HLE";
        return var->value != NULL;
    }
    case 17: *(bool*)data = false; return true;
    case 27: *(void (**)(int, const char*, ...))data = logger; return true;
    case 39: *(unsigned*)data = 0; return true;
    case 47: *(int*)data = 3; return true;
    case 52: *(unsigned*)data = 0; return true;
    default: return false;
    }
}
static void video(const void* data, unsigned w, unsigned h, size_t pitch) {
    if (!data) return;
    if (data == (void*)(intptr_t)-1) { hardware_video = true; return; }
    size_t size = pitch*h;
    if (size > 64*1024*1024 || w > 4096 || h > 4096) return;
    if (size > last_size) {
        void* next = realloc(last_video, size);
        if (!next) return;
        last_video = next; last_size = size;
    }
    memcpy(last_video, data, size);
    width = w; height = h; last_pitch = pitch;
}
static void audio(int16_t left, int16_t right) { if (left || right) audio_nonzero++; }
static size_t audio_batch(const int16_t* data, size_t frames) {
    for (size_t i = 0; i < frames; i++) if (data[i*2] || data[i*2+1]) audio_nonzero++;
    return frames;
}
static void input_poll(void) {}
static int16_t input_state(unsigned port, unsigned device, unsigned index, unsigned id) {
    (void)device; (void)index;
    /* Libretro START=3; Virtual Jaguar's P1 start maps to SELECT=2 here. */
    if (port != 0) return 0;
    if ((id == 3 || ((jaguar_scroll_input || jaguar_gameplay_input) && id == 2)) &&
        frame_number >= 600 && frame_number < 640) return 1;
    return jaguar_scroll_input && id == 7 && frame_number >= 700;
}
#define LOAD(name, signature) signature = (void*)SYMBOL(core, #name); if (!name) { fprintf(stderr, "Missing %s\n", #name); return 2; }
int main(int argc, char** argv) {
    if (argc < 4) { fprintf(stderr, "Usage: %s core game output.ppm [frames]\n", argv[0]); return 2; }
    jaguar_scroll_input = getenv("MACO_HEADLESS_SCROLL") != NULL;
    jaguar_gameplay_input = getenv("MACO_HEADLESS_GAMEPLAY") != NULL;
#ifdef _WIN32
    GetFullPathNameA(argv[3], sizeof(directory), directory, NULL);
#else
    snprintf(directory, sizeof(directory), "%s", argv[3]);
#endif
    char* slash = strrchr(directory, '/');
    char* back = strrchr(directory, '\\');
    if (!slash || (back && back > slash)) slash = back;
    if (slash) *slash = 0; else strcpy(directory, ".");
    void* core = OPEN(argv[1]);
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
    LOAD(retro_get_memory_data, void* (*retro_get_memory_data)(unsigned))
    LOAD(retro_get_memory_size, size_t (*retro_get_memory_size)(unsigned))
    LOAD(retro_set_controller_port_device, void (*retro_set_controller_port_device)(unsigned, unsigned))
    retro_set_environment(environment); retro_set_video_refresh(video);
    retro_set_audio_sample(audio); retro_set_audio_sample_batch(audio_batch);
    retro_set_input_poll(input_poll); retro_set_input_state(input_state);
    struct system_info info; retro_get_system_info(&info);
    fprintf(stderr, "Core: %s %s\n", info.name, info.version);
    FILE* file = fopen(argv[2], "rb");
    if (!file) return 2;
    fseek(file, 0, SEEK_END); long length = ftell(file); rewind(file);
    if (length <= 0 || length > 64*1024*1024) return 2;
    void* bytes = malloc((size_t)length);
    if (!bytes || fread(bytes, 1, (size_t)length, file) != (size_t)length) return 2;
    fclose(file);
    retro_init();
    struct game_info game = {argv[2], bytes, (size_t)length, NULL};
    if (!retro_load_game(&game)) { fprintf(stderr, "Core refused game\n"); return 3; }
    struct av_info av; retro_get_system_av_info(&av);
    retro_set_controller_port_device(0, 1);
    void* save_ram=retro_get_memory_data(0);
    size_t save_size=retro_get_memory_size(0);
    if (argc>5) {
        if (!save_ram || !save_size || save_size>2*1024*1024) { fprintf(stderr,"No usable save RAM\n"); return 6; }
        file=fopen(argv[5],"rb");
        if (file) {
            fseek(file,0,SEEK_END); long saved_length=ftell(file); rewind(file);
            if (saved_length!=(long)save_size || fread(save_ram,1,save_size,file)!=save_size) {
                fclose(file); fprintf(stderr,"Save RAM size mismatch\n"); return 6;
            }
            fclose(file);
        }
    }
    unsigned frames = argc > 4 ? (unsigned)atoi(argv[4]) : 240;
    clock_t started = clock();
    for (frame_number = 0; frame_number < frames; frame_number++) retro_run();
    double elapsed = (double)(clock() - started) / CLOCKS_PER_SEC;
    if (argc>5) {
        save_ram=retro_get_memory_data(0); save_size=retro_get_memory_size(0);
        file=fopen(argv[5],"wb");
        if (!file || fwrite(save_ram,1,save_size,file)!=save_size) { fprintf(stderr,"Cannot write save RAM\n"); return 6; }
        fclose(file);
        printf("save_bytes=%zu save=%s\n",save_size,argv[5]);
    }
    char ram_path[8192];
    snprintf(ram_path, sizeof(ram_path), "%s.ram", argv[3]);
    void* ram = retro_get_memory_data(2);
    size_t ram_size = retro_get_memory_size(2);
    if (ram && ram_size && ram_size <= 16*1024*1024) {
        file = fopen(ram_path, "wb");
        if (file) { fwrite(ram, 1, ram_size, file); fclose(file); }
    }
    if (hardware_video || !last_video) { fprintf(stderr, "No software framebuffer\n"); return 4; }
    file = fopen(argv[3], "wb");
    if (!file) return 2;
    fprintf(file, "P6\n%u %u\n255\n", width, height);
    unsigned nonblack = 0;
    for (unsigned y = 0; y < height; y++) for (unsigned x = 0; x < width; x++) {
        uint32_t p; unsigned char rgb[3];
        if (format == 1) {
            memcpy(&p, last_video+y*last_pitch+x*4, 4);
            rgb[0] = p >> 16; rgb[1] = p >> 8; rgb[2] = p;
        } else {
            uint16_t s; memcpy(&s, last_video+y*last_pitch+x*2, 2);
            rgb[0] = ((s >> (format == 2 ? 11 : 10)) & 31)*255/31;
            rgb[1] = ((s >> 5) & (format == 2 ? 63 : 31))*255/(format == 2 ? 63 : 31);
            rgb[2] = (s & 31)*255/31;
        }
        if (rgb[0] || rgb[1] || rgb[2]) nonblack++;
        fwrite(rgb, 1, 3, file);
    }
    fclose(file);
    printf("frames=%u elapsed_seconds=%.3f fps=%.2f gameplay_input=%u scroll_input=%u width=%u height=%u nonblack=%u audio_nonzero=%llu output=%s\n",
           frames, elapsed, elapsed > 0.0 ? frames / elapsed : 0.0,
           jaguar_gameplay_input ? 1u : 0u, jaguar_scroll_input ? 1u : 0u,
           width, height, nonblack, audio_nonzero, argv[3]);
    retro_unload_game(); retro_deinit(); free(bytes); free(last_video);
    return nonblack ? 0 : 5;
}
