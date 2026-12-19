/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Target flags and integer #if expressions for Macondo. GPL-2.0. */
#ifndef MACONDO_PLATFORM_PREPROCESSOR_H
#define MACONDO_PLATFORM_PREPROCESSOR_H
#include <stdint.h>

static const char* const platform_names[] = {
    "WINDOWS", "LINUX", "MACOS", "GBA", "GENESIS", "SNES", "PS1", "DREAMCAST",
    "SATURN", "N64", "JAGUAR", "NEOGEO", "GB", "NES", "GBC", "SMS", "GG", "PCE", "SG1000", "COLECO",
    "MSX", "ATARI8", "ATARI5200", "LYNX", "C64", "WSWAN",
    "ZX", "CPC", "APPLE2", "BBC", "VIC20", "ATARI7800", "NGPC",
    "VECTREX", "INTV", "ATARI2600", "MSDOS", "PORTMASTER", "WASM",
    "GAMECUBE", "WII", "NDS", "3DS", "SWITCH",
    "PS2", "PSP", "XBOX", "ANDROID",
    "PCFX", "3DO", "TI99", "ASTROCADE", "LOOPY", "CHANNELF", "ODYSSEY2",
    "XBOX360", "PC88", "FMTOWNS", "CDI",
    "POKEMINI", "COCO", "X68000", "AMIGA", "PS3",
    "NGAGE", "VITA", "VB", "PLAYDATE", "GW_STM32",
    "NEOGEOCD", "SEGACD", "ATARIST", "SEGA32X"
};
/* Script-space viewport dimensions for each port (matches MACO_VIEW_W/H). */
static const uint16_t platform_screen_w[] = {
    320, 320, 320, 240, 320, 320, 320, 320,
    320, 320, 320, 320, 160, 256, 160, 256, 160, 256, 256, 256,
    256, 160, 160, 160, 320, 224,
    256, 320, 280, 160, 176, 160, 160,
    320, 320, 320, 320, 320, 320,
    320, 320, 320, 320, 320,
    320, 320, 320, 320,
    320, 320, 256, 160, 256, 128, 160,
    320, 320, 320, 320,
    96, 160, 320, 320, 320,
    176, 320, 384, 400, 320,
    320, 320, 320, 320
};
static const uint16_t platform_screen_h[] = {
    240, 240, 240, 160, 224, 240, 240, 240,
    240, 240, 240, 224, 144, 240, 144, 192, 144, 224, 192, 192,
    192, 192, 128, 96, 200, 144,
    192, 200, 192, 192, 176, 64, 152,
    240, 240, 240, 240, 240, 240,
    240, 240, 240, 240, 240,
    240, 240, 240, 240,
    240, 240, 192, 102, 224, 64, 200,
    240, 200, 240, 240,
    64, 192, 240, 200, 240,
    208, 240, 224, 240, 240,
    224, 224, 200, 224
};
static int macro_index(const char* name) {
    for (int i = 0; i < macro_count; i++) if (!strcmp(macros[i].name, name)) return i;
    return -1;
}
static void builtin(const char* name, unsigned value) {
    Macro* m = &macros[macro_count++];
    snprintf(m->name, sizeof(m->name), "%s", name);
    snprintf(m->value, sizeof(m->value), "%u", value);
}
static void platform_macros(uint8_t port) {
    char name[64];
    for (unsigned i = 0; i < sizeof(platform_names) / sizeof(platform_names[0]); i++) {
        snprintf(name, sizeof(name), "MACONDO_PLATFORM_%s", platform_names[i]); builtin(name, i);
        snprintf(name, sizeof(name), "%s_os", platform_names[i]);
        for (char* p = name; *p; p++) *p = (char)tolower((unsigned char)*p);
        builtin(name, i);
    }
    if (port < sizeof(platform_names) / sizeof(platform_names[0])) {
        snprintf(name, sizeof(name), "MACONDO_%s", platform_names[port]); builtin(name, 1);
        builtin("MACONDO_SCREEN_W", platform_screen_w[port]);
        builtin("MACONDO_SCREEN_H", platform_screen_h[port]);
    } else {
        builtin("MACONDO_SCREEN_W", 320);
        builtin("MACONDO_SCREEN_H", 240);
    }
    if (port == 0) builtin("MACONDO_WIN", 1);
    if (port == 19) builtin("MACONDO_COLECOVISION", 1);
    builtin("MACONDO_PLATFORM", port);
    builtin("current_platform", port);
    builtin("MACONDO_DESKTOP", port <= 2);
    /* sega32x (72) reuses the Genesis native runtime on its MD side, so it
       shares the Genesis low-resource/tone-audio profile. */
    builtin("MACONDO_LOW_RESOURCE", port == 3 || port == 4 || port == 5 || port == 10 || (port >= 12 && port < 36) || port == 72);
    builtin("MACONDO_PCM_AUDIO", !(port == 3 || port == 4 || port == 5 || port == 10 || (port >= 12 && port < 36) || port == 72));
    /* Source formats accepted by the export pipeline, not necessarily native
       decoder formats: PS1/Dreamcast/MS-DOS/PortMaster/WASM convert MP3/OGG on the build host. */
    builtin("MACONDO_SOUND_WAV", port <= 2 || port == 5 || port == 6 || port == 7 || port == 8 || port == 9 || port == 11 || (port >= 36 && port != 72));
    builtin("MACONDO_SOUND_OGG", port <= 2 || port == 6 || port == 7 || (port >= 36 && port != 72));
    builtin("MACONDO_SOUND_MP3", port <= 2 || port == 6 || port == 7 || (port >= 36 && port != 72));
    builtin("MACONDO_SOUND_M8T", port <= 5 || port == 10 || (port >= 12 && port < 36) || port == 72);
    /* Runtime capabilities, not hardware guesses: these match the AOT/VM
       feature sets wired in build_port.py and the native runtime. */
    builtin("MACONDO_HAS_STRINGS", port <= 11 || port >= 36);
    builtin("MACONDO_HAS_MATH", port <= 32 || port >= 36);
    builtin("MACONDO_HAS_SCRIPT_MAPS",
            port <= 2 || port == 3 /* GBA */ || port == 4 /* Genesis */ ||
            port == 6 /* PS1 */ || port == 7 /* Dreamcast */ ||
            port == 8 /* Saturn */ || port == 9 /* N64 */ ||
            port >= 36 /* MS-DOS/PortMaster/WASM/GameCube/Wii/NDS/3DS/Switch */);
    builtin("MACONDO_HAS_MAP_OVERLAY",
            port == 12 /* GB */ || port == 13 /* NES */ || port == 14 /* GBC */ ||
            port == 15 /* SMS */ || port == 16 /* GG */ || port == 18 /* SG-1000 */ ||
            port == 19 /* ColecoVision */ || port == 20 /* MSX */ || port == 24 /* C64 */ ||
            port == 25 /* WonderSwan */ || port == 26 /* ZX Spectrum */ || port == 32 /* NGPC */);
}

typedef struct { const char* p; bool ok; unsigned depth; } IfExpr;
static long expr_or(IfExpr* e);
static bool expr_token(IfExpr* e, const char* token) {
    e->p = skip_space(e->p);
    size_t n = strlen(token);
    if (!strncmp(e->p, token, n)) { e->p += n; return true; }
    return false;
}
static bool expr_name(IfExpr* e, char name[64]) {
    e->p = skip_space(e->p);
    const char* start = e->p;
    if (!isalpha((unsigned char)*e->p) && *e->p != '_') return false;
    while (isalnum((unsigned char)*e->p) || *e->p == '_') e->p++;
    size_t n = (size_t)(e->p - start);
    if (n >= 64) { e->ok = false; return false; }
    memcpy(name, start, n); name[n] = 0; return true;
}
static long expr_primary(IfExpr* e) {
    if (++e->depth > 32) { e->ok = false; e->depth--; return 0; }
    long value = 0;
    if (expr_token(e, "(")) {
        value = expr_or(e); if (!expr_token(e, ")")) e->ok = false;
    } else {
        char name[64];
        if (expr_name(e, name)) {
            if (!strcmp(name, "defined")) {
                bool paren = expr_token(e, "(");
                if (!expr_name(e, name)) e->ok = false;
                else value = macro_index(name) >= 0;
                if (paren && !expr_token(e, ")")) e->ok = false;
            } else {
                int id = macro_index(name);
                if (id >= 0) {
                    IfExpr nested = {macros[id].value, true, e->depth};
                    value = expr_or(&nested);
                    if (!nested.ok || *skip_space(nested.p)) e->ok = false;
                } /* Undefined identifiers evaluate to zero, like C #if. */
            }
        } else {
            char* end; value = strtol(e->p, &end, 0);
            if (end == e->p) e->ok = false;
            else e->p = end;
        }
    }
    e->depth--; return value;
}
static long expr_unary(IfExpr* e) {
    if (++e->depth > 32) { e->ok = false; e->depth--; return 0; }
    long v;
    if (expr_token(e, "!")) v = !expr_unary(e);
    else if (expr_token(e, "-")) v = -expr_unary(e);
    else if (expr_token(e, "+")) v = expr_unary(e);
    else v = expr_primary(e);
    e->depth--; return v;
}
static long expr_compare(IfExpr* e) {
    long v = expr_unary(e);
    for (;;) {
        if (expr_token(e, "==")) { long r = expr_unary(e); v = v == r; }
        else if (expr_token(e, "!=")) { long r = expr_unary(e); v = v != r; }
        else if (expr_token(e, "<=")) { long r = expr_unary(e); v = v <= r; }
        else if (expr_token(e, ">=")) { long r = expr_unary(e); v = v >= r; }
        else if (expr_token(e, "<")) { long r = expr_unary(e); v = v < r; }
        else if (expr_token(e, ">")) { long r = expr_unary(e); v = v > r; }
        else return v;
        if (!e->ok) return 0;
    }
}
static long expr_and(IfExpr* e) {
    long v = expr_compare(e);
    while (e->ok && expr_token(e, "&&")) { long r = expr_compare(e); v = v && r; }
    return v;
}
static long expr_or(IfExpr* e) {
    long v = expr_and(e);
    while (e->ok && expr_token(e, "||")) { long r = expr_and(e); v = v || r; }
    return v;
}
static bool if_value(const char* text, bool* value) {
    IfExpr e = {text, true, 0};
    long v = expr_or(&e);
    *value = v != 0;
    return e.ok && !*skip_space(e.p);
}
#endif
