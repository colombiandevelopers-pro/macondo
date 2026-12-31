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
    "NEOGEOCD", "SEGACD", "ATARIST", "SEGA32X", "SVISION", "ARDUBOY", "POCKSTAT", "VMU", "MEGADUCK", "PLUS4", "ORIC", "X16", "DRAGON", "THOMSON", "UZEBOX",
    "PICO", "C128", "MSX2", "SAMCOUPE", "X1", "ZXNEXT", "MEGA65",
    "CD32", "ARCHIMEDES", "GP32", "PC98",
    "SUPRACAN", "VSMILE", "GAMECOM", "PIPPIN"
};
/* Script-space viewport dimensions for each port (matches MACO_VIEW_W/H). */
static const uint16_t platform_screen_w[] = {
    320, 320, 320, 240, 320, 320, 320, 320,
    320, 320, 320, 320, 160, 256, 160, 256,
    160, 256, 256, 256, 256, 160, 160, 160,
    320, 224, 256, 320, 280, 160, 176, 160,
    160, 320, 320, 320, 320, 320, 320, 320,
    320, 320, 320, 320, 320, 320, 320, 320,
    256, 320, 256, 160, 256, 128, 160, 320,
    640, 320, 320, 96, 160, 320, 320, 320,
    176, 320, 320, 320, 320, 320, 320, 320,
    320, 160, 128, 32, 48, 160, 320, 304,
    320, 256, 320, 224, 320, 320, 256, 256,
    256, 256, 320, 320, 320, 320, 320, 320,
    320, 320, 320,
};
static const uint16_t platform_screen_h[] = {
    240, 240, 240, 160, 224, 240, 240, 240,
    240, 240, 240, 240, 144, 240, 144, 192,
    144, 224, 192, 192, 192, 192, 128, 96,
    200, 144, 192, 200, 192, 192, 176, 64,
    152, 240, 240, 240, 240, 240, 240, 240,
    240, 240, 240, 240, 240, 240, 240, 240,
    240, 240, 192, 102, 224, 64, 200, 240,
    200, 240, 240, 64, 192, 200, 200, 240,
    208, 240, 224, 240, 240, 240, 224, 200,
    224, 160, 64, 32, 32, 144, 200, 200,
    240, 192, 200, 208, 224, 200, 192, 192,
    192, 192, 200, 200, 200, 240, 200, 200,
    240, 240, 240,
};
/* Hardware family of each port (MACONDO_PLATFORM_BITS, MACONDO_8BIT...).
   It is the class of limits the game must respect, which is not always the
   CPU word size: Dreamcast is grouped with the 64-bit generation, Jaguar with
   the 32-bit one, and NGPC with the 8-bit handhelds. Mirrored by the
   "family" of tools/target_profiles.py (checked by test_target_profiles.py). */
static const uint8_t platform_bits[] = {
    64, 64, 64, 32, 16, 16, 32, 64,          /* WINDOWS LINUX MACOS GBA GENESIS SNES PS1 DREAMCAST */
    32, 64, 32, 16, 8, 8, 8, 8, 8, 8, 8, 8,  /* SATURN N64 JAGUAR NEOGEO GB NES GBC SMS GG PCE SG1000 COLECO */
    8, 8, 8, 8, 8, 16,                       /* MSX ATARI8 ATARI5200 LYNX C64 WSWAN */
    8, 8, 8, 8, 8, 8, 8,                     /* ZX CPC APPLE2 BBC VIC20 ATARI7800 NGPC */
    8, 16, 8, 32, 64, 32,                    /* VECTREX INTV ATARI2600 MSDOS PORTMASTER WASM */
    32, 32, 32, 32, 64,                      /* GAMECUBE WII NDS 3DS SWITCH */
    64, 32, 32, 64,                          /* PS2 PSP XBOX ANDROID */
    32, 32, 16, 8, 32, 8, 8,                 /* PCFX 3DO TI99 ASTROCADE LOOPY CHANNELF ODYSSEY2 */
    64, 8, 32, 16,                           /* XBOX360 PC88 FMTOWNS CDI */
    8, 8, 16, 32, 64,                        /* POKEMINI COCO X68000 AMIGA(AGA) PS3 */
    32, 32, 32, 32, 32,                      /* NGAGE VITA VB PLAYDATE GW_STM32 */
    16, 16, 16, 32, 8, 8, 32, 8, 8, 8, 8, 8, 8, 8, 8, /* NEOGEOCD SEGACD ATARIST SEGA32X SVISION ARDUBOY POCKSTAT VMU MEGADUCK PLUS4 ORIC X16 DRAGON THOMSON UZEBOX */
    16, 8, 8, 8, 8, 8, 8,                            /* PICO C128 MSX2 SAMCOUPE X1 ZXNEXT MEGA65 */
    32, 32, 32, 16,                                  /* CD32 ARCHIMEDES GP32 PC98 */
    16, 16, 8, 32                                    /* SUPRACAN VSMILE GAMECOM PIPPIN */
};
_Static_assert(sizeof(platform_bits) == sizeof(platform_names) / sizeof(platform_names[0]),
               "platform_bits must have one entry per platform name");
_Static_assert(sizeof(platform_screen_w) == sizeof(platform_names) / sizeof(platform_names[0]) * sizeof(uint16_t),
               "platform_screen_w must have one entry per platform name");
_Static_assert(sizeof(platform_screen_h) == sizeof(platform_names) / sizeof(platform_names[0]) * sizeof(uint16_t),
               "platform_screen_h must have one entry per platform name");

/* Native export budgets (MACO_MAX_ENTITIES and the array-cell limit passed to
   the AOT translator), mirrored from tools/target_profiles.py; the test
   tools/test_target_profiles.py keeps both tables in sync. 0 = not profiled. */
typedef struct { uint8_t port; uint16_t entities; uint16_t array_cells; uint8_t cam_y; } PlatformBudget;
static const PlatformBudget platform_budgets[] = {
    {0, 32767, 4096, 0}, {1, 32767, 4096, 0}, {2, 32767, 4096, 0},
    {3, 32, 4096, 80},   /* GBA */
    {4, 32, 1024, 16},   /* Genesis */
    {5, 32, 4096, 0},    /* SNES */
    {6, 80, 4096, 0},    /* PS1 */
    {7, 200, 4096, 0},   /* Dreamcast (64-bit; exporter sizes down) */
    {8, 32, 4096, 0},    /* Saturn */
    {9, 200, 4096, 0},   /* N64 (64-bit; exporter sizes down) */
    {10, 32, 4096, 0},   /* Jaguar */
    {11, 32, 512, 0},    /* Neo Geo */
    {12, 16, 64, 96},    /* GB */
    {13, 8, 64, 0},      /* NES */
    {14, 16, 64, 96},    /* GBC */
    {15, 16, 64, 48},    /* SMS */
    {16, 16, 64, 96},    /* GG */
    {17, 16, 64, 16},    /* PCE */
    {18, 8, 64, 48},     /* SG-1000 */
    {19, 8, 64, 48},     /* ColecoVision */
    {20, 8, 512, 48},    /* MSX */
    {25, 16, 1024, 96},  /* WonderSwan */
    {32, 16, 64, 88},    /* NGPC */
    {36, 100, 4096, 0},  /* MS-DOS (32-bit high-res cap; exporter sizes down) */
    {37, 200, 4096, 0},  /* PortMaster (64-bit) */
    {38, 100, 4096, 0},  /* WebAssembly (32-bit) */
    {39, 100, 4096, 0},  /* GameCube (32-bit) */
    {40, 100, 4096, 0},  /* Wii (32-bit) */
    {41, 100, 4096, 0},  /* Nintendo DS (32-bit) */
    {42, 100, 4096, 0},  /* Nintendo 3DS (32-bit) */
    {43, 200, 4096, 0},  /* Switch (64-bit) */
    {44, 200, 4096, 0},  /* PlayStation 2 (64-bit) */
    {45, 100, 4096, 0},  /* PSP (32-bit) */
    {46, 100, 4096, 0},  /* Xbox (32-bit) */
    {47, 200, 4096, 0},  /* Android (64-bit) */
    {55, 200, 4096, 0},  /* Xbox 360 (64-bit) */
    {63, 200, 4096, 0},  /* PlayStation 3 (64-bit) */
    {52, 200, 4096, 16}, /* Loopy (256x224 view, 640x240 map cropped at y=16; Vita capability parity) */
    {77, 16, 64, 96},    /* Mega Duck */
    {84, 32, 1024, 16},  /* Sega Pico (Genesis runtime) */
    {86, 8, 512, 48},    /* MSX2 (MSX runtime) */
};
static const PlatformBudget* platform_budget(uint8_t port) {
    for (unsigned i = 0; i < sizeof(platform_budgets) / sizeof(platform_budgets[0]); i++)
        if (platform_budgets[i].port == port) return &platform_budgets[i];
    return NULL;
}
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
    /* Sega Pico (84) runs the Genesis native runtime unchanged, so its
       capability macros (audio formats, strings, maps, save...) are the
       Genesis ones; only its name, screen and budget entries are its own. */
    const uint8_t own_port = port;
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
    if (port == 84) port = 4;        /* Sega Pico -> Genesis runtime */
    else if (port == 85) port = 24;  /* Commodore 128 -> C64 runtime */
    else if (port == 86) port = 20;  /* MSX2 -> MSX runtime (V9938 Graphic 3) */
    else if (port >= 87 && port <= 89) port = 26;  /* SAM Coupe, Sharp X1, ZX Next -> ZX runtime */
    else if (port == 90) port = 24;  /* MEGA65 -> C64 runtime at 40 MHz */
    else if (port == 91) port = 62;  /* Amiga CD32 -> Amiga native runtime */
    else if (port == 95) port = 62;  /* Super A'Can -> Amiga 4bpp native runtime profile */
    else if (port == 96) port = 33;  /* V.Smile -> Nano interpreter capability profile */
    else if (port == 97) port = 33;  /* Game.com -> Nano interpreter capability profile */
    else if (port == 98) port = 93;  /* Pippin -> GP32 320x240 RGBA5551 native runtime profile */
    /* sega32x (72) reuses the Genesis native runtime on its MD side, so it
       shares the Genesis low-resource/tone-audio profile. */
    builtin("MACONDO_LOW_RESOURCE", port == 3 || port == 4 || port == 5 || port == 10 || (port >= 12 && port < 36) || port == 72 || port == 73 || port == 74 || port == 75 || port == 76 || port == 77 || port == 78 || port == 79 || port == 80 || port == 81 || port == 82 || port == 83);
    builtin("MACONDO_PCM_AUDIO", !(port == 3 || port == 4 || port == 5 || port == 10 || (port >= 12 && port < 36) || port == 72 || port == 77 || port == 78 || port == 79 || port == 80 || port == 81 || port == 82 || port == 83));
    /* Source formats accepted by the export pipeline, not necessarily native
       decoder formats: PS1/Dreamcast/MS-DOS/PortMaster/WASM convert MP3/OGG on the build host. */
    builtin("MACONDO_SOUND_WAV", port <= 2 || port == 5 || port == 6 || port == 7 || port == 8 || port == 9 || port == 11 || (port >= 36 && port != 72 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_SOUND_OGG", port <= 2 || port == 6 || port == 7 || (port >= 36 && port != 72 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_SOUND_MP3", port <= 2 || port == 6 || port == 7 || (port >= 36 && port != 72 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_SOUND_M8T", port <= 5 || port == 10 || (port >= 12 && port < 36) || port == 72 || port == 73 || port == 74 || port == 75 || port == 76 || port == 77 || port == 78 || port == 79 || port == 80 || port == 81 || port == 82 || port == 83);
    /* Runtime capabilities, not hardware guesses: these match the AOT/VM
       feature sets wired in build_port.py and the native runtime. */
    builtin("MACONDO_HAS_STRINGS", port <= 11 || (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_MATH", port <= 32 || port >= 36);
    builtin("MACONDO_HAS_SCRIPT_MAPS",
            port <= 2 || port == 3 /* GBA */ || port == 4 /* Genesis */ ||
            port == 6 /* PS1 */ || port == 7 /* Dreamcast */ ||
            port == 8 /* Saturn */ || port == 9 /* N64 */ ||
            (port >= 36 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83) /* MS-DOS/PortMaster/WASM/GameCube/Wii/NDS/3DS/Switch */);
    builtin("MACONDO_HAS_MAP_OVERLAY",
            port == 12 /* GB */ || port == 13 /* NES */ || port == 14 /* GBC */ ||
            port == 15 /* SMS */ || port == 16 /* GG */ || port == 18 /* SG-1000 */ ||
            port == 19 /* ColecoVision */ || port == 20 /* MSX */ || port == 24 /* C64 */ ||
            port == 25 /* WonderSwan */ || port == 26 /* ZX Spectrum */ || port == 32 /* NGPC */ || port == 77 /* Mega Duck */);
    /* Hardware family: #if MACONDO_8BIT, #if platform_16_bit, or ranges such as
       #if MACONDO_PLATFORM_BITS >= 32. Exactly one family macro is 1. */
    {
        unsigned bits = own_port < sizeof(platform_bits) ? platform_bits[own_port] : 64;
        builtin("MACONDO_PLATFORM_BITS", bits);
        builtin("MACONDO_8BIT", bits == 8);
        builtin("MACONDO_16BIT", bits == 16);
        builtin("MACONDO_32BIT", bits == 32);
        builtin("MACONDO_64BIT", bits == 64);
        builtin("platform_8_bit", bits == 8);
        builtin("platform_16_bit", bits == 16);
        builtin("platform_32_bit", bits == 32);
        builtin("platform_64_bit", bits == 64);
        builtin("platform_bits", bits);
    }
    /* Budget of the native export, so one script can scale itself to the
       target: #if MACONDO_MAX_ENTITIES <= 8 ... (0 means "not profiled"). */
    {
        const PlatformBudget* budget = platform_budget(own_port);
        builtin("MACONDO_MAX_ENTITIES", budget ? budget->entities : 0);
        builtin("MACONDO_ARRAY_BUDGET", budget ? budget->array_cells : 0);
        builtin("MACONDO_CAM_Y", budget ? budget->cam_y : 0);
    }
    /* Same rules as examples/common/platform_caps.maco (MACO_BACKGROUND,
       MACO_SCROLL) and the "save" capability of the native exporters. */
    builtin("MACONDO_HAS_BACKGROUND", port <= 2 || port == 4 || port == 5 || port == 6 || port == 7 || port == 8 ||
            port == 9 || port == 11 || (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_SCROLL", port <= 2 || port == 7 || port == 8 || port == 9 || port == 11 ||
            (port >= 36 && port != 53 && port != 54 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    /* Genesis (4), GB (12), GBC (14), Arduboy (74) and Uzebox (83) now provide
       battery-backed SRAM or internal MCU EEPROM persistence. */
    builtin("MACONDO_HAS_SAVE", port <= 9 || port == 11 || port == 12 || port == 14 ||
            own_port == 74 || own_port == 83 ||
            (port >= 36 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    /* Cross-platform virtual button constants (match HalKey order).
       P1: 0..11, P2: 12..23, P3: 24..35, P4: 36..47 (stride = 12). */
    builtin("BUTTON_PLAYER_STRIDE", 12);
    builtin("BUTTON_MAX_PLAYERS",   4);
    builtin("BUTTON_LEFT",      0);
    builtin("BUTTON_RIGHT",     1);
    builtin("BUTTON_UP",        2);
    builtin("BUTTON_DOWN",      3);
    builtin("BUTTON_A",         4);
    builtin("BUTTON_B",         5);
    builtin("BUTTON_START",     6);
    builtin("BUTTON_SELECT",    7);
    builtin("BUTTON_X",         8);
    builtin("BUTTON_Y",         9);
    builtin("BUTTON_L",         10);
    builtin("BUTTON_R",         11);
    /* Player 2 */
    builtin("BUTTON_LEFT_P2",   12);
    builtin("BUTTON_RIGHT_P2",  13);
    builtin("BUTTON_UP_P2",     14);
    builtin("BUTTON_DOWN_P2",   15);
    builtin("BUTTON_A_P2",      16);
    builtin("BUTTON_B_P2",      17);
    builtin("BUTTON_START_P2",  18);
    builtin("BUTTON_SELECT_P2", 19);
    builtin("BUTTON_X_P2",      20);
    builtin("BUTTON_Y_P2",      21);
    builtin("BUTTON_L_P2",      22);
    builtin("BUTTON_R_P2",      23);
    /* Player 3 */
    builtin("BUTTON_LEFT_P3",   24);
    builtin("BUTTON_RIGHT_P3",  25);
    builtin("BUTTON_UP_P3",     26);
    builtin("BUTTON_DOWN_P3",   27);
    builtin("BUTTON_A_P3",      28);
    builtin("BUTTON_B_P3",      29);
    builtin("BUTTON_START_P3",  30);
    builtin("BUTTON_SELECT_P3", 31);
    builtin("BUTTON_X_P3",      32);
    builtin("BUTTON_Y_P3",      33);
    builtin("BUTTON_L_P3",      34);
    builtin("BUTTON_R_P3",      35);
    /* Player 4 */
    builtin("BUTTON_LEFT_P4",   36);
    builtin("BUTTON_RIGHT_P4",  37);
    builtin("BUTTON_UP_P4",     38);
    builtin("BUTTON_DOWN_P4",   39);
    builtin("BUTTON_A_P4",      40);
    builtin("BUTTON_B_P4",      41);
    builtin("BUTTON_START_P4",  42);
    builtin("BUTTON_SELECT_P4", 43);
    builtin("BUTTON_X_P4",      44);
    builtin("BUTTON_Y_P4",      45);
    builtin("BUTTON_L_P4",      46);
    builtin("BUTTON_R_P4",      47);

    /* Hardware capability flags for optional advanced graphics/audio builtins.
       Scripts guard calls with #if MACONDO_HAS_* so the same source runs cleanly
       on consoles that do not expose a given hardware feature. */
    builtin("MACONDO_HAS_VIDEO_MODES",
            port <= 10 || (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_AFFINE_BG",
            port <= 10 || port == 71 ||
            (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    /* True on targets with built-in Mode 7 perspective rendering:
       Desktop, GBA (Mode 4 8bpp mipmapped), SNES (PPU Mode 7 + HDMA),
       Genesis (68k Mode 7), Sega CD (ASIC), Sega 32X (Dual SH-2 256-color),
       PS1 (GPU POLY_FT4 strips), Jaguar (10), Neo Geo / CD (11, 69 LSPC2
       2x2 dictionary strips), PC-FX (48), FM Towns (57), CD-i (58),
       X68000 (61), Amiga / CD32 (62, 91), Virtual Boy (66),
       Game & Watch STM32H7 (68), Sega Pico (84), Archimedes (92),
       PC-98 (94), Super A'Can (95), and 32/64-bit native consoles. */
    builtin("MACONDO_MODE7",
            port <= 2 || port == 3 || port == 4 || port == 5 || port == 6 || port == 7 || port == 8 || port == 9 || port == 10 || port == 11 ||
            (port >= 36 && port <= 49) || port == 52 || port == 55 || port == 57 || port == 58 ||
            port == 61 || port == 62 || port == 63 || port == 64 || port == 65 || port == 66 || port == 68 || port == 69 ||
            port == 70 || port == 72 || port == 84 || port == 91 || port == 92 || port == 93 || port == 94 || port == 95 || port == 98);
    builtin("MACONDO_HAS_HDMA_EFFECTS",
            port <= 9 || port == 11 || port == 12 || port == 13 || port == 14 ||
            port == 15 || port == 16 || port == 17 || port == 77 ||
            (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_SPRITE_EX",
            port <= 9 || port == 11 || port == 23 ||
            (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_BLEND",
            port <= 9 || port == 13 ||
            (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_MOSAIC",
            port <= 3 || port == 5 ||
            (port >= 36 && port != 72 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_WINDOW",
            port <= 5 || port == 12 || port == 14 || port == 25 || port == 32 ||
            (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_REVERB",
            port <= 2 || port == 5 || port == 6 || port == 7 || port == 8 || port == 49 ||
            (port >= 36 && port != 72 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));
    builtin("MACONDO_HAS_AUDIO_PAN",
            port <= 9 || port == 12 || port == 14 || port == 16 || port == 17 || port == 25 || port == 32 ||
            (port >= 36 && port != 73 && port != 74 && port != 75 && port != 76 && port != 77 && port != 78 && port != 79 && port != 80 && port != 81 && port != 82 && port != 83));

    /* Symbolic constants for common hardware video modes, blending and effects. */
    builtin("VIDEO_MODE_TILE",        0);
    builtin("VIDEO_MODE_PARALLAX",    1);
    builtin("VIDEO_MODE_AFFINE",      2);
    builtin("VIDEO_MODE_HIRES",       3);
    builtin("VIDEO_MODE_BITMAP",      4);
    builtin("VIDEO_MODE_256C",        5);
    builtin("VIDEO_MODE_OFFSET_TILE", 6);
    builtin("VIDEO_MODE_MODE7",       7);

    builtin("BLEND_NONE",             0);
    builtin("BLEND_ALPHA",            1);
    builtin("BLEND_ADD",              2);
    builtin("BLEND_SUB",              3);
    builtin("BLEND_SHADOW",           4);

    builtin("FX_NONE",                0);
    builtin("FX_RASTER_WAVE",         1);
    builtin("FX_MODE7_ROAD",          2);
    builtin("FX_SKY_GRADIENT",        3);
    builtin("FX_SPLIT_SCROLL",        4);

    builtin("M7_OOB_CHECKER",         0);
    builtin("M7_OOB_WRAP",            1);
    builtin("M7_OOB_COLOR",           2);
    builtin("MACONDO_HAS_MODE7_API",  1);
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
static long expr_add(IfExpr* e);
static long expr_mul(IfExpr* e) {
    long v = expr_unary(e);
    for (;;) {
        if (expr_token(e, "*")) { long r = expr_unary(e); v *= r; }
        else if (expr_token(e, "/")) {
            long r = expr_unary(e);
            if (!r) { e->ok = false; return 0; }
            v /= r;
        } else if (expr_token(e, "%")) {
            long r = expr_unary(e);
            if (!r) { e->ok = false; return 0; }
            v %= r;
        } else return v;
        if (!e->ok) return 0;
    }
}
static long expr_add(IfExpr* e) {
    long v = expr_mul(e);
    for (;;) {
        if (expr_token(e, "+")) { long r = expr_mul(e); v += r; }
        else if (expr_token(e, "-")) { long r = expr_mul(e); v -= r; }
        else return v;
        if (!e->ok) return 0;
    }
}
static long expr_compare(IfExpr* e) {
    long v = expr_add(e);
    for (;;) {
        if (expr_token(e, "==")) { long r = expr_add(e); v = v == r; }
        else if (expr_token(e, "!=")) { long r = expr_add(e); v = v != r; }
        else if (expr_token(e, "<=")) { long r = expr_add(e); v = v <= r; }
        else if (expr_token(e, ">=")) { long r = expr_add(e); v = v >= r; }
        else if (expr_token(e, "<")) { long r = expr_add(e); v = v < r; }
        else if (expr_token(e, ">")) { long r = expr_add(e); v = v > r; }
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
