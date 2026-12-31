/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Copyright 2021 (c) Colombian Developers. GPL-2.0. */
#if !defined(_WIN32)
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <stdlib.h>
#include <ctype.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <unistd.h>
#include <sys/wait.h>
#ifdef __APPLE__
#include <mach-o/dyld.h>
#endif
#endif
#include "../vm/bytecode.h"

bool preprocess_for_port(const char* filepath, FILE* out, uint8_t port);
void preprocessor_set_strict(bool strict);
unsigned preprocessor_warning_count(void);
bool compile_preprocessed(FILE* in, const char* out_pcode, uint8_t port);

#define PATH_CAP 8192

static uint8_t host_port(void) {
#if defined(_WIN32)
    return PCODE_PORT_WINDOWS;
#elif defined(__APPLE__)
    return PCODE_PORT_MACOS;
#else
    return PCODE_PORT_LINUX;
#endif
}

static const char* host_name(void) {
#if defined(_WIN32)
    return "windows";
#elif defined(__APPLE__)
    return "macos";
#else
    return "linux";
#endif
}

static bool parse_port(const char* name, uint8_t* port) {
    if (!strcmp(name, "windows")) *port = PCODE_PORT_WINDOWS;
    else if (!strcmp(name, "linux")) *port = PCODE_PORT_LINUX;
    else if (!strcmp(name, "macos")) *port = PCODE_PORT_MACOS;
    else if (!strcmp(name, "gba")) *port = PCODE_PORT_GBA;
    else if (!strcmp(name, "genesis")) *port = PCODE_PORT_GENESIS;
    else if (!strcmp(name, "snes")) *port = PCODE_PORT_SNES;
    else if (!strcmp(name, "ps1")) *port = PCODE_PORT_PS1;
    else if (!strcmp(name, "dreamcast")) *port = PCODE_PORT_DREAMCAST;
    else if (!strcmp(name, "saturn")) *port = PCODE_PORT_SATURN;
    else if (!strcmp(name, "n64")) *port = PCODE_PORT_N64;
    else if (!strcmp(name, "jaguar")) *port = PCODE_PORT_JAGUAR;
    else if (!strcmp(name, "neogeo")) *port = PCODE_PORT_NEOGEO;
    else if (!strcmp(name, "gb")) *port = PCODE_PORT_GB;
    else if (!strcmp(name, "nes")) *port = PCODE_PORT_NES;
    else if (!strcmp(name, "gbc")) *port = PCODE_PORT_GBC;
    else if (!strcmp(name, "sms")) *port = PCODE_PORT_SMS;
    else if (!strcmp(name, "gg")) *port = PCODE_PORT_GG;
    else if (!strcmp(name, "pce")) *port = PCODE_PORT_PCE;
    else if (!strcmp(name, "sg1000")) *port = PCODE_PORT_SG1000;
    else if (!strcmp(name, "coleco")) *port = PCODE_PORT_COLECO;
    else if (!strcmp(name, "msx")) *port = PCODE_PORT_MSX;
    else if (!strcmp(name, "atari8")) *port = PCODE_PORT_ATARI8;
    else if (!strcmp(name, "atari5200")) *port = PCODE_PORT_ATARI5200;
    else if (!strcmp(name, "lynx")) *port = PCODE_PORT_LYNX;
    else if (!strcmp(name, "c64")) *port = PCODE_PORT_C64;
    else if (!strcmp(name, "wswan")) *port = PCODE_PORT_WSWAN;
    else if (!strcmp(name, "zx")) *port = PCODE_PORT_ZX;
    else if (!strcmp(name, "cpc")) *port = PCODE_PORT_CPC;
    else if (!strcmp(name, "apple2")) *port = PCODE_PORT_APPLE2;
    else if (!strcmp(name, "bbc")) *port = PCODE_PORT_BBC;
    else if (!strcmp(name, "vic20")) *port = PCODE_PORT_VIC20;
    else if (!strcmp(name, "atari7800")) *port = PCODE_PORT_ATARI7800;
    else if (!strcmp(name, "ngpc") || !strcmp(name, "ngp")) *port = PCODE_PORT_NGPC;
    else if (!strcmp(name, "vectrex")) *port = PCODE_PORT_VECTREX;
    else if (!strcmp(name, "intv") || !strcmp(name, "intellivision")) *port = PCODE_PORT_INTV;
    else if (!strcmp(name, "atari2600") || !strcmp(name, "vcs")) *port = PCODE_PORT_ATARI2600;
    else if (!strcmp(name, "msdos") || !strcmp(name, "dos")) *port = PCODE_PORT_MSDOS;
    else if (!strcmp(name, "portmaster")) *port = PCODE_PORT_PORTMASTER;
    else if (!strcmp(name, "wasm") || !strcmp(name, "web") || !strcmp(name, "emscripten")) *port = PCODE_PORT_WASM;
    else if (!strcmp(name, "gamecube") || !strcmp(name, "gc") || !strcmp(name, "ngc")) *port = PCODE_PORT_GAMECUBE;
    else if (!strcmp(name, "wii")) *port = PCODE_PORT_WII;
    else if (!strcmp(name, "nds") || !strcmp(name, "ds")) *port = PCODE_PORT_NDS;
    else if (!strcmp(name, "3ds") || !strcmp(name, "3dsx")) *port = PCODE_PORT_3DS;
    else if (!strcmp(name, "switch") || !strcmp(name, "nx")) *port = PCODE_PORT_SWITCH;
    else if (!strcmp(name, "ps2")) *port = PCODE_PORT_PS2;
    else if (!strcmp(name, "psp")) *port = PCODE_PORT_PSP;
    else if (!strcmp(name, "xbox")) *port = PCODE_PORT_XBOX;
    else if (!strcmp(name, "android") || !strcmp(name, "apk")) *port = PCODE_PORT_ANDROID;
    else if (!strcmp(name, "pcfx") || !strcmp(name, "pc-fx")) *port = PCODE_PORT_PCFX;
    else if (!strcmp(name, "3do") || !strcmp(name, "opera")) *port = PCODE_PORT_3DO;
    else if (!strcmp(name, "ti99") || !strcmp(name, "ti-99") || !strcmp(name, "ti994a")) *port = PCODE_PORT_TI99;
    else if (!strcmp(name, "astrocade") || !strcmp(name, "bally")) *port = PCODE_PORT_ASTROCADE;
    else if (!strcmp(name, "loopy") || !strcmp(name, "casio-loopy")) *port = PCODE_PORT_LOOPY;
    else if (!strcmp(name, "channelf") || !strcmp(name, "channel-f") || !strcmp(name, "ves")) *port = PCODE_PORT_CHANNELF;
    else if (!strcmp(name, "odyssey2") || !strcmp(name, "videopac") || !strcmp(name, "o2")) *port = PCODE_PORT_ODYSSEY2;
    else if (!strcmp(name, "xbox360") || !strcmp(name, "360") || !strcmp(name, "xenon")) *port = PCODE_PORT_XBOX360;
    else if (!strcmp(name, "pc88") || !strcmp(name, "pc-88")) *port = PCODE_PORT_PC88;
    else if (!strcmp(name, "fmtowns") || !strcmp(name, "fm-towns") || !strcmp(name, "towns")) *port = PCODE_PORT_FMTOWNS;
    else if (!strcmp(name, "cdi") || !strcmp(name, "cd-i")) *port = PCODE_PORT_CDI;
    else if (!strcmp(name, "pokemini") || !strcmp(name, "pm")) *port = PCODE_PORT_POKEMINI;
    else if (!strcmp(name, "coco") || !strcmp(name, "trs80")) *port = PCODE_PORT_COCO;
    else if (!strcmp(name, "x68000") || !strcmp(name, "x68k")) *port = PCODE_PORT_X68000;
    else if (!strcmp(name, "amiga") || !strcmp(name, "aga")) *port = PCODE_PORT_AMIGA;
    else if (!strcmp(name, "ps3")) *port = PCODE_PORT_PS3;
    else if (!strcmp(name, "ngage") || !strcmp(name, "n-gage")) *port = PCODE_PORT_NGAGE;
    else if (!strcmp(name, "vita") || !strcmp(name, "psvita")) *port = PCODE_PORT_VITA;
    else if (!strcmp(name, "vb") || !strcmp(name, "virtualboy")) *port = PCODE_PORT_VB;
    else if (!strcmp(name, "playdate") || !strcmp(name, "pd")) *port = PCODE_PORT_PLAYDATE;
    else if (!strcmp(name, "gw_stm32") || !strcmp(name, "gw-stm32") || !strcmp(name, "gameandwatch")) *port = PCODE_PORT_GW_STM32;
    else if (!strcmp(name, "neogeocd") || !strcmp(name, "ngcd")) *port = PCODE_PORT_NEOGEOCD;
    else if (!strcmp(name, "segacd") || !strcmp(name, "megacd")) *port = PCODE_PORT_SEGACD;
    else if (!strcmp(name, "atarist") || !strcmp(name, "st") || !strcmp(name, "ste")) *port = PCODE_PORT_ATARIST;
    else if (!strcmp(name, "sega32x") || !strcmp(name, "32x")) *port = PCODE_PORT_SEGA32X;
    else if (!strcmp(name, "svision") || !strcmp(name, "sv") || !strcmp(name, "supervision") || !strcmp(name, "watara")) *port = PCODE_PORT_SVISION;
    else if (!strcmp(name, "arduboy") || !strcmp(name, "ab")) *port = PCODE_PORT_ARDUBOY;
    else if (!strcmp(name, "pockstat") || !strcmp(name, "pocketstation") || !strcmp(name, "pks")) *port = PCODE_PORT_POCKSTAT;
    else if (!strcmp(name, "vmu") || !strcmp(name, "svmu") || !strcmp(name, "dcvmu")) *port = PCODE_PORT_VMU;
    else if (!strcmp(name, "megaduck") || !strcmp(name, "duck") || !strcmp(name, "cougarboy")) *port = PCODE_PORT_MEGADUCK;
    else if (!strcmp(name, "plus4") || !strcmp(name, "c16") || !strcmp(name, "ted")) *port = PCODE_PORT_PLUS4;
    else if (!strcmp(name, "oric") || !strcmp(name, "atmos") || !strcmp(name, "oric1")) *port = PCODE_PORT_ORIC;
    else if (!strcmp(name, "x16") || !strcmp(name, "cx16") || !strcmp(name, "commanderx16")) *port = PCODE_PORT_X16;
    else if (!strcmp(name, "dragon") || !strcmp(name, "dragon32") || !strcmp(name, "dragon64") || !strcmp(name, "d32")) *port = PCODE_PORT_DRAGON;
    else if (!strcmp(name, "thomson") || !strcmp(name, "mo5") || !strcmp(name, "to7")) *port = PCODE_PORT_THOMSON;
    else if (!strcmp(name, "uzebox") || !strcmp(name, "uze")) *port = PCODE_PORT_UZEBOX;
    else if (!strcmp(name, "pico") || !strcmp(name, "segapico")) *port = PCODE_PORT_PICO;
    else if (!strcmp(name, "c128") || !strcmp(name, "commodore128")) *port = PCODE_PORT_C128;
    else if (!strcmp(name, "msx2")) *port = PCODE_PORT_MSX2;
    else if (!strcmp(name, "samcoupe") || !strcmp(name, "sam")) *port = PCODE_PORT_SAMCOUPE;
    else if (!strcmp(name, "x1") || !strcmp(name, "sharpx1")) *port = PCODE_PORT_X1;
    else if (!strcmp(name, "zxnext") || !strcmp(name, "next")) *port = PCODE_PORT_ZXNEXT;
    else if (!strcmp(name, "mega65") || !strcmp(name, "m65")) *port = PCODE_PORT_MEGA65;
    else if (!strcmp(name, "cd32") || !strcmp(name, "amigacd32")) *port = PCODE_PORT_CD32;
    else if (!strcmp(name, "archimedes") || !strcmp(name, "arc") || !strcmp(name, "riscos")) *port = PCODE_PORT_ARCHIMEDES;
    else if (!strcmp(name, "gp32")) *port = PCODE_PORT_GP32;
    else if (!strcmp(name, "pc98") || !strcmp(name, "pc-98") || !strcmp(name, "pc9801")) *port = PCODE_PORT_PC98;
    else if (!strcmp(name, "supracan") || !strcmp(name, "acan") || !strcmp(name, "superacan")) *port = PCODE_PORT_SUPRACAN;
    else if (!strcmp(name, "vsmile") || !strcmp(name, "v.smile")) *port = PCODE_PORT_VSMILE;
    else if (!strcmp(name, "gamecom") || !strcmp(name, "game.com")) *port = PCODE_PORT_GAMECOM;
    else if (!strcmp(name, "pippin") || !strcmp(name, "atmark")) *port = PCODE_PORT_PIPPIN;
    else return false;
    return true;
}

static bool executable_directory(char* dir, size_t size) {
#ifdef _WIN32
    DWORD n = GetModuleFileNameA(NULL, dir, (DWORD)size);
    if (!n || n >= size) return false;
#elif defined(__APPLE__)
    uint32_t n = (uint32_t)size;
    if (_NSGetExecutablePath(dir, &n) != 0) return false;
#else
    ssize_t n = readlink("/proc/self/exe", dir, size - 1);
    if (n <= 0 || (size_t)n >= size - 1) return false;
    dir[n] = '\0';
#endif
    char* slash = strrchr(dir, '/');
#ifdef _WIN32
    char* backslash = strrchr(dir, '\\');
    if (!slash || (backslash && backslash > slash)) slash = backslash;
#endif
    if (!slash) return false;
    if (slash == dir) slash[1] = '\0'; else *slash = '\0';
    return true;
}

static char* trim(char* s) {
    while (isspace((unsigned char)*s)) s++;
    char* end = s + strlen(s);
    while (end > s && isspace((unsigned char)end[-1])) *--end = '\0';
    return s;
}

/* Bootstrap only: the Python build driver reads and validates the full config. */
static bool read_python(const char* config, const char* dir, char* result, size_t size) {
    FILE* file = fopen(config, "r");
    char common[PATH_CAP] = "", host[PATH_CAP] = "", section[64] = "", line[PATH_CAP];
    if (file) {
        while (fgets(line, sizeof(line), file)) {
            char* s = trim(line);
            if (*s == '#' || *s == ';' || !*s) continue;
            if (*s == '[') {
                char* end = strchr(s + 1, ']');
                if (end) { *end = '\0'; snprintf(section, sizeof(section), "%s", trim(s + 1)); }
            } else {
                char* equal = strchr(s, '=');
                if (!equal) continue;
                *equal++ = '\0';
                if (strcmp(trim(s), "python")) continue;
                if (!strcmp(section, "common")) snprintf(common, sizeof(common), "%s", trim(equal));
                if (!strcmp(section, host_name())) snprintf(host, sizeof(host), "%s", trim(equal));
            }
        }
        fclose(file);
    }
    const char* value = *host ? host : common;
    if (!*value) value = getenv("MACO_PYTHON");
    if (!value || !*value) value = "python3";
    bool absolute = value[0] == '/' || value[0] == '\\';
#ifdef _WIN32
    absolute = absolute || (isalpha((unsigned char)value[0]) && value[1] == ':');
#endif
    bool path = strchr(value, '/') || strchr(value, '\\');
    int n = (!absolute && path) ? snprintf(result, size, "%s/%s", dir, value) : snprintf(result, size, "%s", value);
    return n >= 0 && (size_t)n < size;
}

static bool run_process(const char* const* args) {
#ifdef _WIN32
    /* Quote each argument according to the Windows C runtime parsing rules. */
    char command[32768]; size_t pos = 0;
    for (size_t i = 0; args[i]; i++) {
        if (pos + 3 >= sizeof(command)) return false;
        if (i) command[pos++] = ' ';
        command[pos++] = '"';
        const char* p = args[i];
        while (*p) {
            size_t slashes = 0;
            while (*p == '\\') { slashes++; p++; }
            size_t count = (*p == '"' || !*p) ? slashes * 2 : slashes;
            if (pos + count + 3 >= sizeof(command)) return false;
            while (count--) command[pos++] = '\\';
            if (*p == '"') command[pos++] = '\\';
            if (*p) command[pos++] = *p++;
        }
        command[pos++] = '"';
    }
    command[pos] = '\0';
    STARTUPINFOA startup; PROCESS_INFORMATION process;
    memset(&startup, 0, sizeof(startup)); memset(&process, 0, sizeof(process)); startup.cb = sizeof(startup);
    if (!CreateProcessA(NULL, command, NULL, NULL, TRUE, 0, NULL, NULL, &startup, &process)) {
        fprintf(stderr, "Error: cannot start Python '%s' (Windows error %lu). Install Python 3.9+ or set python in maco.config.\n", args[0], (unsigned long)GetLastError());
        return false;
    }
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD status = 1; GetExitCodeProcess(process.hProcess, &status);
    CloseHandle(process.hThread); CloseHandle(process.hProcess);
    return status == 0;
#else
    pid_t pid = fork();
    if (pid < 0) { perror("Error starting Python"); return false; }
    if (!pid) {
        execvp(args[0], (char* const*)args);
        fprintf(stderr, "Error: cannot start Python '%s'. Install Python 3.9+ or set python in maco.config.\n", args[0]);
        _exit(127);
    }
    int status;
    if (waitpid(pid, &status, 0) < 0) { perror("Error waiting for Python"); return false; }
    return WIFEXITED(status) && WEXITSTATUS(status) == 0;
#endif
}

static bool temporary_path(char* path, size_t size) {
#ifdef _WIN32
    char dir[MAX_PATH], name[MAX_PATH];
    DWORD n = GetTempPathA(MAX_PATH, dir);
    if (!n || n >= MAX_PATH || !GetTempFileNameA(dir, "mco", 0, name)) return false;
    return snprintf(path, size, "%s", name) >= 0 && strlen(name) < size;
#else
    const char* dir = getenv("TMPDIR");
    if (!dir || !*dir) dir = "/tmp";
    int n = snprintf(path, size, "%s/maco-XXXXXX", dir);
    if (n < 0 || (size_t)n >= size) return false;
    int fd = mkstemp(path);
    if (fd < 0) return false;
    close(fd); return true;
#endif
}

static bool ends_with(const char* value, const char* suffix) {
    size_t a = strlen(value), b = strlen(suffix);
    return a >= b && !strcmp(value + a - b, suffix);
}

int main(int argc, char** argv) {
    const char *input = NULL, *output = NULL, *port_name = host_name();
    uint8_t port = host_port(); bool explicit_port = false, preprocess_only = false;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--port")) {
            if (++i >= argc || !parse_port(argv[i], &port)) {
                fprintf(stderr, "Error: --port must be windows, linux, macos, gba, genesis, snes, ps1, dreamcast, saturn, n64, jaguar, neogeo, gb, nes, gbc, sms, gg, pce, sg1000, coleco, msx, atari8, atari5200, lynx, c64, wswan, zx, cpc, apple2, bbc, vic20, atari7800, ngpc, vectrex, intv, atari2600, msdos, portmaster, wasm, gamecube, wii, nds, 3ds, switch, ps2, psp, xbox, android, pcfx, 3do, ti99, astrocade, loopy, channelf, odyssey2, xbox360, pc88, fmtowns, cdi, pokemini, coco, x68000, amiga, ps3, ngage, vita, vb, playdate, gw_stm32, neogeocd, segacd, atarist, sega32x, svision, arduboy, pockstat, vmu, megaduck, plus4, oric, x16, dragon, thomson, uzebox, pico, c128, msx2, samcoupe, x1, zxnext, mega65, cd32, archimedes, gp32, pc98, supracan, vsmile, gamecom, or pippin.\n"); return 1;
            }
            port_name = argv[i]; explicit_port = true;
        } else if (!strcmp(argv[i], "--preprocess")) preprocess_only = true;
        else if (!strcmp(argv[i], "--strict")) preprocessor_set_strict(true);
        else if (!input) input = argv[i];
        else if (!output) output = argv[i];
        else { fprintf(stderr, "Error: too many arguments.\n"); return 1; }
    }
    if (!input) {
        fprintf(stderr, "Usage: %s [--port windows|linux|macos|gba|genesis|snes|ps1|dreamcast|saturn|n64|jaguar|neogeo|gb|nes|gbc|sms|gg|pce|sg1000|coleco|msx|atari8|atari5200|lynx|c64|wswan|zx|cpc|apple2|bbc|vic20|atari7800|ngpc|vectrex|intv|atari2600|msdos|portmaster|wasm|gamecube|wii|nds|3ds|switch|ps2|psp|xbox|android|pcfx|3do|ti99|astrocade|loopy|channelf|odyssey2|xbox360|pc88|fmtowns|cdi|pokemini|coco|x68000|amiga|ps3|ngage|vita|vb|playdate|gw_stm32|neogeocd|segacd|atarist|sega32x|svision|arduboy|pockstat|vmu|megaduck|plus4|oric|x16|dragon|thomson|uzebox|pico|c128|msx2|samcoupe|x1|zxnext|mega65|cd32|archimedes|gp32|pc98|supracan|vsmile|gamecom|pippin] <input.maco> [output]\n"
                        "Without an output path, P-code is saved next to the input as <name>.pcode.\n"
                        "--strict turns #warning diagnostics (for example a portable fallback build) into errors.\n", argv[0]); return 1;
    }
    char default_output[PATH_CAP];
    if (!output) {
        const char* slash = strrchr(input, '/');
        const char* backslash = strrchr(input, '\\');
        if (!slash || (backslash && backslash > slash)) slash = backslash;
        const char* dot = strrchr(input, '.');
        size_t length = dot && (!slash || dot > slash + 1) ? (size_t)(dot - input) : strlen(input);
        if (length + sizeof(".pcode") > sizeof(default_output)) {
            fprintf(stderr, "Error: default P-code output path is too long.\n"); return 1;
        }
        memcpy(default_output, input, length);
        strcpy(default_output + length, ".pcode");
        output = default_output;
    }
    bool pcode_only = preprocess_only || !explicit_port || ends_with(output, ".pcode");
    if (!pcode_only && ((port == PCODE_PORT_SNES && !ends_with(output, ".sfc")) ||
                        (port == PCODE_PORT_PS1 && !ends_with(output, ".cue")) ||
                        (port == PCODE_PORT_GB && !ends_with(output, ".gb")) ||
                        (port == PCODE_PORT_NES && !ends_with(output, ".nes")) ||
                        (port == PCODE_PORT_GBC && !ends_with(output, ".gbc")) ||
                        (port == PCODE_PORT_SMS && !ends_with(output, ".sms")) ||
                        (port == PCODE_PORT_GG && !ends_with(output, ".gg")) ||
                        (port == PCODE_PORT_PCE && !ends_with(output, ".pce")) ||
                        (port == PCODE_PORT_SG1000 && !ends_with(output, ".sg")) ||
                        (port == PCODE_PORT_COLECO && !ends_with(output, ".col")) ||
                        (port == PCODE_PORT_MSX && !ends_with(output, ".rom")) ||
                        (port == PCODE_PORT_ATARI8 && !ends_with(output, ".xex")) ||
                        (port == PCODE_PORT_ATARI5200 && !ends_with(output, ".a52")) ||
                        (port == PCODE_PORT_LYNX && !ends_with(output, ".lnx")) ||
                        (port == PCODE_PORT_C64 && !ends_with(output, ".prg")) ||
                        (port == PCODE_PORT_WSWAN && !ends_with(output, ".ws")) ||
                        (port == PCODE_PORT_ZX && !ends_with(output, ".tap")) ||
                        (port == PCODE_PORT_CPC && !ends_with(output, ".dsk")) ||
                        (port == PCODE_PORT_APPLE2 && !ends_with(output, ".dsk")) ||
                        (port == PCODE_PORT_BBC && !ends_with(output, ".ssd")) ||
                        (port == PCODE_PORT_VIC20 && !ends_with(output, ".prg")) ||
                        (port == PCODE_PORT_ATARI7800 && !ends_with(output, ".a78")) ||
                        (port == PCODE_PORT_NGPC && !ends_with(output, ".ngc")) ||
                        (port == PCODE_PORT_VECTREX && !ends_with(output, ".vec")) ||
                        (port == PCODE_PORT_INTV && !ends_with(output, ".int")) ||
                        (port == PCODE_PORT_ATARI2600 && !ends_with(output, ".a26")) ||
                        (port == PCODE_PORT_MSDOS && !ends_with(output, ".exe") && !ends_with(output, ".EXE")) ||
                        (port == PCODE_PORT_PORTMASTER && !ends_with(output, ".zip")) ||
                        (port == PCODE_PORT_WASM && !ends_with(output, ".html")) ||
                        ((port == PCODE_PORT_GAMECUBE || port == PCODE_PORT_WII) && !ends_with(output, ".dol") && !ends_with(output, ".iso")) ||
                        (port == PCODE_PORT_NDS && !ends_with(output, ".nds")) ||
                        (port == PCODE_PORT_3DS && !ends_with(output, ".3dsx")) ||
                        (port == PCODE_PORT_SWITCH && !ends_with(output, ".nro")) ||
                        (port == PCODE_PORT_PS2 && !ends_with(output, ".iso")) ||
                        (port == PCODE_PORT_PSP && !ends_with(output, ".pbp")) ||
                        (port == PCODE_PORT_XBOX && !ends_with(output, ".xbe")) ||
                        (port == PCODE_PORT_ANDROID && !ends_with(output, ".apk")) ||
                        (port == PCODE_PORT_PCFX && !ends_with(output, ".cue")) ||
                        (port == PCODE_PORT_3DO && !ends_with(output, ".iso")) ||
                        ((port == PCODE_PORT_TI99 || port == PCODE_PORT_ASTROCADE ||
                          port == PCODE_PORT_LOOPY || port == PCODE_PORT_CHANNELF ||
                          port == PCODE_PORT_ODYSSEY2) && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_XBOX360 && !ends_with(output, ".xex") && !ends_with(output, ".iso")) ||
                        (port == PCODE_PORT_PC88 && !ends_with(output, ".d88")) ||
                        (port == PCODE_PORT_FMTOWNS && !ends_with(output, ".iso")) ||
                        (port == PCODE_PORT_CDI && !ends_with(output, ".cue")) ||
                        (port == PCODE_PORT_POKEMINI && !ends_with(output, ".min")) ||
                        (port == PCODE_PORT_COCO && !ends_with(output, ".ccc")) ||
                        (port == PCODE_PORT_X68000 && !ends_with(output, ".xdf")) ||
                        (port == PCODE_PORT_AMIGA && !ends_with(output, ".adf")) ||
                        (port == PCODE_PORT_PS3 && !ends_with(output, ".self") && !ends_with(output, ".pkg")) ||
                        (port == PCODE_PORT_NGAGE && !ends_with(output, ".sis")) ||
                        (port == PCODE_PORT_VITA && !ends_with(output, ".vpk")) ||
                        (port == PCODE_PORT_VB && !ends_with(output, ".vb")) ||
                        (port == PCODE_PORT_PLAYDATE && !ends_with(output, ".pdx")) ||
                        (port == PCODE_PORT_GW_STM32 && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_NEOGEOCD && !ends_with(output, ".cue")) ||
                        (port == PCODE_PORT_SEGACD && !ends_with(output, ".cue")) ||
                        (port == PCODE_PORT_ATARIST && !ends_with(output, ".st")) ||
                        (port == PCODE_PORT_SEGA32X && !ends_with(output, ".32x")) ||
                        (port == PCODE_PORT_SVISION && !ends_with(output, ".sv")) ||
                        (port == PCODE_PORT_ARDUBOY && !ends_with(output, ".hex")) ||
                        (port == PCODE_PORT_POCKSTAT && !ends_with(output, ".gme")) ||
                        (port == PCODE_PORT_VMU && !ends_with(output, ".vms")) ||
                        (port == PCODE_PORT_MEGADUCK && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_PLUS4 && !ends_with(output, ".prg")) ||
                        (port == PCODE_PORT_ORIC && !ends_with(output, ".tap")) ||
                        (port == PCODE_PORT_X16 && !ends_with(output, ".prg")) ||
                        (port == PCODE_PORT_DRAGON && !ends_with(output, ".cas")) ||
                        (port == PCODE_PORT_THOMSON && !ends_with(output, ".k7")) ||
                        (port == PCODE_PORT_UZEBOX && !ends_with(output, ".uze")) ||
                        (port == PCODE_PORT_PICO && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_C128 && !ends_with(output, ".prg")) ||
                        (port == PCODE_PORT_MSX2 && !ends_with(output, ".rom")) ||
                        (port == PCODE_PORT_SAMCOUPE && !ends_with(output, ".mgt")) ||
                        (port == PCODE_PORT_X1 && !ends_with(output, ".d88")) ||
                        (port == PCODE_PORT_ZXNEXT && !ends_with(output, ".nex")) ||
                        (port == PCODE_PORT_MEGA65 && !ends_with(output, ".prg")) ||
                        (port == PCODE_PORT_CD32 && !ends_with(output, ".iso")) ||
                        (port == PCODE_PORT_ARCHIMEDES && !ends_with(output, ".img")) ||
                        (port == PCODE_PORT_GP32 && !ends_with(output, ".fxe")) ||
                        (port == PCODE_PORT_PC98 && !ends_with(output, ".hdm")) ||
                        (port == PCODE_PORT_SUPRACAN && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_VSMILE && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_GAMECOM && !ends_with(output, ".bin")) ||
                        (port == PCODE_PORT_PIPPIN && !ends_with(output, ".iso")))) {
        const char* extension = port == PCODE_PORT_SNES ? ".sfc" : port == PCODE_PORT_PS1 ? ".cue" : port == PCODE_PORT_GB ? ".gb" :
                                port == PCODE_PORT_NES ? ".nes" : port == PCODE_PORT_GBC ? ".gbc" : port == PCODE_PORT_SMS ? ".sms" :
                                port == PCODE_PORT_GG ? ".gg" : port == PCODE_PORT_SG1000 ? ".sg" :
                                port == PCODE_PORT_COLECO ? ".col" : port == PCODE_PORT_MSX ? ".rom" :
                                port == PCODE_PORT_ATARI8 ? ".xex" : port == PCODE_PORT_ATARI5200 ? ".a52" :
                                port == PCODE_PORT_LYNX ? ".lnx" : port == PCODE_PORT_C64 ? ".prg" :
                                port == PCODE_PORT_WSWAN ? ".ws" : port == PCODE_PORT_ZX ? ".tap" :
                                port == PCODE_PORT_CPC ? ".dsk" : port == PCODE_PORT_APPLE2 ? ".dsk" :
                                port == PCODE_PORT_BBC ? ".ssd" : port == PCODE_PORT_VIC20 ? ".prg" :
                                port == PCODE_PORT_ATARI7800 ? ".a78" : port == PCODE_PORT_NGPC ? ".ngc" :
                                port == PCODE_PORT_VECTREX ? ".vec" : port == PCODE_PORT_INTV ? ".int" :
                                port == PCODE_PORT_ATARI2600 ? ".a26" : port == PCODE_PORT_MSDOS ? ".exe" :
                                port == PCODE_PORT_PORTMASTER ? ".zip" : port == PCODE_PORT_WASM ? ".html" :
                                port == PCODE_PORT_GAMECUBE || port == PCODE_PORT_WII ? ".dol or .iso" :
                                port == PCODE_PORT_NDS ? ".nds" : port == PCODE_PORT_3DS ? ".3dsx" :
                                port == PCODE_PORT_SWITCH ? ".nro" : port == PCODE_PORT_PS2 ? ".iso" :
                                port == PCODE_PORT_PSP ? ".pbp" : port == PCODE_PORT_XBOX ? ".xbe" :
                                port == PCODE_PORT_ANDROID ? ".apk" :
                                port == PCODE_PORT_PCFX ? ".cue" : port == PCODE_PORT_3DO ? ".iso" :
                                (port == PCODE_PORT_TI99 || port == PCODE_PORT_ASTROCADE ||
                                 port == PCODE_PORT_LOOPY || port == PCODE_PORT_CHANNELF ||
                                 port == PCODE_PORT_ODYSSEY2) ? ".bin" :
                                port == PCODE_PORT_XBOX360 ? ".xex or .iso" :
                                port == PCODE_PORT_PC88 ? ".d88" :
                                port == PCODE_PORT_FMTOWNS ? ".iso" :
                                port == PCODE_PORT_CDI ? ".cue" :
                                port == PCODE_PORT_POKEMINI ? ".min" :
                                port == PCODE_PORT_COCO ? ".ccc" :
                                port == PCODE_PORT_X68000 ? ".xdf" :
                                port == PCODE_PORT_AMIGA ? ".adf" :
                                port == PCODE_PORT_PS3 ? ".self or .pkg" :
                                port == PCODE_PORT_NGAGE ? ".sis" :
                                port == PCODE_PORT_VITA ? ".vpk" :
                                port == PCODE_PORT_VB ? ".vb" :
                                port == PCODE_PORT_PLAYDATE ? ".pdx" :
                                port == PCODE_PORT_GW_STM32 ? ".bin" :
                                port == PCODE_PORT_NEOGEOCD ? ".cue" :
                                port == PCODE_PORT_SEGACD ? ".cue" :
                                port == PCODE_PORT_ATARIST ? ".st" :
                                port == PCODE_PORT_SEGA32X ? ".32x" :
                                port == PCODE_PORT_SVISION ? ".sv" :
                                port == PCODE_PORT_ARDUBOY ? ".hex" :
                                port == PCODE_PORT_POCKSTAT ? ".gme" :
                                port == PCODE_PORT_VMU ? ".vms" :
                                port == PCODE_PORT_MEGADUCK ? ".bin" :
                                port == PCODE_PORT_PLUS4 ? ".prg" :
                                port == PCODE_PORT_ORIC ? ".tap" :
                                port == PCODE_PORT_X16 ? ".prg" :
                                port == PCODE_PORT_DRAGON ? ".cas" :
                                port == PCODE_PORT_THOMSON ? ".k7" :
                                port == PCODE_PORT_UZEBOX ? ".uze" :
                                port == PCODE_PORT_PICO ? ".bin" :
                                port == PCODE_PORT_C128 ? ".prg" :
                                port == PCODE_PORT_MSX2 ? ".rom" :
                                port == PCODE_PORT_SAMCOUPE ? ".mgt" :
                                port == PCODE_PORT_X1 ? ".d88" :
                                port == PCODE_PORT_ZXNEXT ? ".nex" :
                                port == PCODE_PORT_MEGA65 ? ".prg" :
                                port == PCODE_PORT_CD32 ? ".iso" :
                                port == PCODE_PORT_ARCHIMEDES ? ".img" :
                                port == PCODE_PORT_GP32 ? ".fxe" :
                                port == PCODE_PORT_PC98 ? ".hdm" :
                                port == PCODE_PORT_SUPRACAN ? ".bin" :
                                port == PCODE_PORT_VSMILE ? ".bin" :
                                port == PCODE_PORT_GAMECOM ? ".bin" :
                                port == PCODE_PORT_PIPPIN ? ".iso" : ".pce";
        fprintf(stderr, "Error: %s output must be %s or .pcode.\n", port_name, extension); return 1;
    }
    char temporary[PATH_CAP]; const char* pcode = output;
    if (!pcode_only) {
        if (!temporary_path(temporary, sizeof(temporary))) { fprintf(stderr, "Error: cannot create temporary P-code file.\n"); return 1; }
        pcode = temporary;
    }
    char preprocessed[PATH_CAP];
    if (!temporary_path(preprocessed, sizeof(preprocessed))) {
        fprintf(stderr, "Error: cannot create temporary preprocessed file.\n");
        if (!pcode_only) remove(temporary);
        return 1;
    }
    FILE* tmp = fopen(preprocessed, "w+b");
    if (!tmp || !preprocess_for_port(input, tmp, port)) {
        if (!tmp) fprintf(stderr, "Error: cannot open temporary preprocessed file: %s\n", preprocessed);
        if (tmp) fclose(tmp);
        remove(preprocessed);
        if (!pcode_only) remove(temporary);
        return 1;
    }
    rewind(tmp);
    bool ok;
    if (preprocess_only) {
        FILE* destination = fopen(output, "wb");
        ok = destination != NULL;
        if (destination) {
            char buffer[4096]; size_t size;
            while ((size = fread(buffer, 1, sizeof(buffer), tmp)))
                if (fwrite(buffer, 1, size, destination) != size) { ok = false; break; }
            if (ferror(tmp)) ok = false;
            if (fclose(destination)) ok = false;
        }
        if (!ok) fprintf(stderr, "Error: cannot write preprocessed source: %s\n", output);
    } else ok = compile_preprocessed(tmp, pcode, port);
    fclose(tmp);
    remove(preprocessed);
    if (ok && preprocessor_warning_count())
        fprintf(stderr, "[Compiler] %u warning(s) for %s; use --strict to reject them.\n",
                preprocessor_warning_count(), port_name);
    if (!ok) { if (!pcode_only) remove(temporary); return 1; }
    if (pcode_only) return 0;

    char dir[PATH_CAP], config[PATH_CAP], script[PATH_CAP], python[PATH_CAP];
    if (!executable_directory(dir, sizeof(dir)) ||
        snprintf(config, sizeof(config), "%s/maco.config", dir) >= (int)sizeof(config) ||
        snprintf(script, sizeof(script), "%s/tools/build_port.py", dir) >= (int)sizeof(script) ||
        !read_python(config, dir, python, sizeof(python))) {
        fprintf(stderr, "Error: cannot locate macoc configuration or build tools.\n"); remove(temporary); return 1;
    }
    const char* args[] = {python, script, "--config", config, port_name, input, pcode, output, NULL};
    ok = run_process(args);
    remove(temporary);
    return ok ? 0 : 1;
}
