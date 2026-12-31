/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#ifndef BYTECODE_H
#define BYTECODE_H

#ifdef MACONDO_SGDK
#include "../ports/genesis/sgdk_stdint.h"
#else
#include <stdint.h>
#endif

#define PCODE_MAGIC   0x4D434D32 /* "MCM2" */
#if defined(MACONDO_NEOGEO)
#define MAX_CODE_SIZE 2048
#elif defined(MACONDO_PVS) || defined(MACONDO_SGDK) || defined(MACONDO_GBA)
#define MAX_CODE_SIZE 4096
#else
#define MAX_CODE_SIZE 16384
#endif
/* Entity pool size per platform. Consoles are bounded by RAM and by the
   hardware sprite tables (SNES OAM: 128, Genesis SAT: 80). */
#if defined(MACONDO_PVS)
#define MAX_ENTITIES  64
#elif defined(MACONDO_SGDK)
#define MAX_ENTITIES  80
#elif defined(MACONDO_EXPERIMENTAL_CONSOLE)
#define MAX_ENTITIES  128
#elif defined(MACONDO_PS1)
#define MAX_ENTITIES  256
#else
/* Desktop VM pool: large enough for 30k+ sprite stress scenes while keeping
   the script-facing int range (signed 16-bit registers). */
#define MAX_ENTITIES  32767
#endif
#define MAX_TYPES     16
#define NUM_REGS      16
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK)
#ifndef MAX_TEXTURES
#define MAX_TEXTURES 16
#endif
#ifndef MAX_SOUNDS
#define MAX_SOUNDS   8
#endif
#ifndef MAX_TEXT_ENTRIES
#define MAX_TEXT_ENTRIES 8
#endif
#ifndef MAX_VARIABLES
#define MAX_VARIABLES 12
#endif
#else
#ifndef MAX_TEXTURES
#define MAX_TEXTURES 64
#endif
#ifndef MAX_SOUNDS
#define MAX_SOUNDS   32
#endif
#ifndef MAX_TEXT_ENTRIES
#define MAX_TEXT_ENTRIES 64
#endif
#ifndef MAX_VARIABLES
#define MAX_VARIABLES 64
#endif
#endif
#define MAX_ASSETS   (MAX_TEXTURES + MAX_SOUNDS)
#define MAX_RESOURCE_PATH 128
#define MAX_TEXT_LENGTH 128
#define MAX_HUD_ENTRIES 32
#define VAR_INT 1
#define VAR_LONG 2
#define VAR_FLOAT 3
#define VAR_DOUBLE 4
#define VAR_STRING 5
#define VAR_INT_ARRAY 6 /* global int16 cells; metadata in value.integer */

/* Arrays: 4096 cells on desktop and 32-bit/SH4/MIPS console runtimes;
 * keep 8/16-bit native ports within their small RAM budgets. */
#ifndef MACONDO_ARRAY_CELLS
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK) || defined(MACONDO_GBA) || defined(MACONDO_NATIVE_AOT_8BIT)
#define MACONDO_ARRAY_CELLS 0
#elif defined(MACONDO_TARGET_PORT) && (MACONDO_TARGET_PORT >= 12)
#define MACONDO_ARRAY_CELLS 0
#else
#define MACONDO_ARRAY_CELLS 4096
#endif
#endif
#define VAR_GLOBAL 1
#define VAR_LOCAL 2
#define ASSET_SPRITE 1
#define ASSET_SOUND  2
#define ASSET_TILE   3
#define ASSET_TILED  4
#define ASSET_FONT   5
#define ASSET_MUSIC  6
#define ASSET_NATIVE_LIBRARY 7 /* desktop-only external shared library */
#define ASSET_NATIVE_SYMBOL 8  /* library index and exported symbol name */
#define ASSET_VIDEO  9         /* MVID video with synchronized PCM audio */
#define MAX_NATIVE_LIBRARIES 16
#define MAX_NATIVE_SYMBOLS 64

/* Platform-specific compilation and execution. */
#define PCODE_PORT_WINDOWS 0
#define PCODE_PORT_LINUX   1
#define PCODE_PORT_MACOS   2
#define PCODE_PORT_GBA     3
#define PCODE_PORT_GENESIS 4
#define PCODE_PORT_SNES    5
#define PCODE_PORT_PS1     6
/* Append only: existing P-code target IDs must remain stable. */
#define PCODE_PORT_DREAMCAST 7
#define PCODE_PORT_SATURN    8
#define PCODE_PORT_N64       9
#define PCODE_PORT_JAGUAR   10
#define PCODE_PORT_NEOGEO   11
#define PCODE_PORT_GB       12
#define PCODE_PORT_NES      13
#define PCODE_PORT_GBC      14
#define PCODE_PORT_SMS      15
#define PCODE_PORT_GG       16
#define PCODE_PORT_PCE      17
#define PCODE_PORT_SG1000   18
#define PCODE_PORT_COLECO   19
#define PCODE_PORT_MSX      20
#define PCODE_PORT_ATARI8   21
#define PCODE_PORT_ATARI5200 22
#define PCODE_PORT_LYNX     23
#define PCODE_PORT_C64      24
#define PCODE_PORT_WSWAN    25
#define PCODE_PORT_ZX       26
#define PCODE_PORT_CPC      27
#define PCODE_PORT_APPLE2   28
#define PCODE_PORT_BBC      29
#define PCODE_PORT_VIC20    30
#define PCODE_PORT_ATARI7800 31
#define PCODE_PORT_NGPC     32 
#define PCODE_PORT_VECTREX  33 
#define PCODE_PORT_INTV     34 
#define PCODE_PORT_ATARI2600 35
#define PCODE_PORT_MSDOS   36
#define PCODE_PORT_PORTMASTER 37
#define PCODE_PORT_WASM    38
#define PCODE_PORT_GAMECUBE 39
#define PCODE_PORT_WII     40
#define PCODE_PORT_NDS     41
#define PCODE_PORT_3DS     42
#define PCODE_PORT_SWITCH  43
#define PCODE_PORT_PS2     44
#define PCODE_PORT_PSP     45
#define PCODE_PORT_XBOX    46
#define PCODE_PORT_ANDROID 47
#define PCODE_PORT_PCFX    48
#define PCODE_PORT_3DO     49
#define PCODE_PORT_TI99    50
#define PCODE_PORT_ASTROCADE 51
#define PCODE_PORT_LOOPY   52
#define PCODE_PORT_CHANNELF 53
#define PCODE_PORT_ODYSSEY2 54
#define PCODE_PORT_XBOX360 55
#define PCODE_PORT_PC88    56
#define PCODE_PORT_FMTOWNS 57
#define PCODE_PORT_CDI     58
#define PCODE_PORT_POKEMINI 59
#define PCODE_PORT_COCO    60
#define PCODE_PORT_X68000  61
#define PCODE_PORT_AMIGA   62
#define PCODE_PORT_PS3     63
#define PCODE_PORT_NGAGE   64
#define PCODE_PORT_VITA    65
#define PCODE_PORT_VB      66
#define PCODE_PORT_PLAYDATE 67
#define PCODE_PORT_GW_STM32 68
#define PCODE_PORT_NEOGEOCD 69
#define PCODE_PORT_SEGACD   70
#define PCODE_PORT_ATARIST  71
#define PCODE_PORT_SEGA32X  72
#define PCODE_PORT_SVISION  73
#define PCODE_PORT_ARDUBOY  74
#define PCODE_PORT_POCKSTAT 75
#define PCODE_PORT_VMU      76
#define PCODE_PORT_MEGADUCK 77
#define PCODE_PORT_PLUS4    78
#define PCODE_PORT_ORIC     79
#define PCODE_PORT_X16      80
#define PCODE_PORT_DRAGON   81
#define PCODE_PORT_THOMSON  82
#define PCODE_PORT_UZEBOX   83
#define PCODE_PORT_PICO     84
#define PCODE_PORT_C128     85
#define PCODE_PORT_MSX2     86
#define PCODE_PORT_SAMCOUPE 87
#define PCODE_PORT_X1       88
#define PCODE_PORT_ZXNEXT   89
#define PCODE_PORT_MEGA65   90
#define PCODE_PORT_CD32     91
#define PCODE_PORT_ARCHIMEDES 92
#define PCODE_PORT_GP32     93
#define PCODE_PORT_PC98     94
#define PCODE_PORT_SUPRACAN 95
#define PCODE_PORT_VSMILE   96
#define PCODE_PORT_GAMECOM  97
#define PCODE_PORT_PIPPIN   98

typedef struct {
    uint8_t  id;
    uint8_t  type;
    char     path[MAX_RESOURCE_PATH];
} AssetEntry;

typedef enum {
    OP_NOP = 0,
    OP_LOADI,       /* R[A] = imm16 */
    OP_MOV,         /* R[A] = R[B] */
    OP_ADD,         /* R[A] = R[B] + R[C] */
    OP_SUB,         /* R[A] = R[B] - R[C] */
    OP_ADDI,        /* R[A] = R[B] + imm8 */
    OP_SUBI,        /* R[A] = R[B] - imm8 */
    OP_GET_PROP,    /* R[A] = self->props[B] (0:x, 1:y, 2:graph, 3:flip, 4:v0, 5:v1) */
    OP_SET_PROP,    /* self->props[A] = R[B] */
    OP_KEY_DOWN,    /* R[A] = hal_key_down(B) */
    OP_KEY_PRESSED, /* R[A] = hal_key_pressed(B) */
    OP_CMP_LT,      /* R[A] = (R[B] < R[C]) */
    OP_CMP_GT,      /* R[A] = (R[B] > R[C]) */
    OP_CMP_EQ,      /* R[A] = (R[B] == R[C]) */
    OP_JMP,         /* ip = imm16 */
    OP_JMP_FALSE,   /* if (!R[A]) ip = imm16 */
    OP_SPAWN,       /* spawn(type=A, x=R[B], y=R[C]) */
    OP_DESTROY,     /* self->active = false */
    OP_COLLISION,   /* R[A] = check_collision(self, target_type=B) */
    OP_ADD_SCORE,   /* global_score += R[A] */
    OP_PLAY_SOUND,  /* hal_play_sound(sound_id=A) */
    OP_SET_FONT,    /* select font by asset of type font */
    OP_SET_TEXT_COLOR, /* retro text color */
    OP_DRAW_TEXT,   /* literal text at coordinates R[B], R[C] */
    OP_DRAW_SCORE,  /* Draw vm->score at coordinates R[B], R[C]. */
    OP_SET_POSITION, /* self->props[x/y] = R[B]/R[C] */
    OP_INCREMENT_SCORE, /* global_score += R[A] */
    OP_DRAW_SCORE_TEXT, /* draw text + global_score */
    OP_LOAD_VAR,       /* R[A] = variable[B] */
    OP_STORE_VAR,      /* variable[A] = R[B] */
    OP_DRAW_VAR,       /* draw variable[A] at R[B], R[C] */
    OP_MOVE_LEFT,      /* self->props[x] -= imm8 */
    OP_MOVE_RIGHT,     /* self->props[x] += imm8 */
    OP_MOVE_BY_V0,     /* self->props[x] += self->props[v0] */
    OP_RET,         /* End of event */
    OP_PLAY_MUSIC,  /* hal_play_music(track_id=A) */
    OP_DRAW_BACKGROUND,
    OP_SET_FADE_COLOR,
    OP_FADE_IN,
    OP_FADE_OUT,
    OP_SAVE_VAR,
    OP_RESTORE_VAR,
    OP_SET_STRING,
    OP_COPY_VAR,
    OP_RANDOM_PROP,
    OP_RESPAWN_COLLISION, /* retired; keep number reserved for disk ABI */
    OP_DESTROY_ENTITIES, /* destroy all active instances of type A */
    OP_DESTROY_ALL,      /* destroy all entities, including the caller */
    OP_CLEAR_SCENE,      /* destroy others, disable tilemap and background */
    OP_SET_TILEMAP,      /* select declared Tiled asset A */
    OP_CLEAR_TILEMAP,    /* disable the active tilemap */
    OP_CLEAR_BACKGROUND, /* stop drawing the selected background */
    OP_STOP_SOUND_EFFECTS,
    OP_STOP_MUSIC,
    OP_LOAD_RESOURCE,    /* A=id, B=asset type */
    OP_UNLOAD_RESOURCE,  /* A=id, B=asset type */
    OP_RESOURCE_READY,   /* R[A] = loaded, B=asset type, C=id */
    OP_PLAY_SOUND_HANDLE, /* variable[A] = play sound asset B */
    OP_PLAY_MUSIC_HANDLE, /* variable[A] = play music asset B */
    OP_STOP_SOUND_HANDLE, /* control playback stored in variable A */
    OP_PAUSE_SOUND_HANDLE,
    OP_STOP_MUSIC_HANDLE,
    OP_PAUSE_MUSIC_HANDLE,
    OP_BENCHMARK_METRICS, /* integer variables A=fps, B=active entities, C=sprite submissions */
    OP_SET_RENDER_MODE,   /* hal_set_render_mode(R[A]) */
    OP_RENDER_INFO,       /* variable[A] = render info B (RENDER_INFO_*) */
    OP_START_SCROLL,      /* infinite layer: A=asset type, B=asset id, speeds R[C], R[C+1] */
    OP_STOP_SCROLL,
    /* Appended to preserve the numeric values of existing P-code instructions. */
    OP_ARRAY_LOAD,  /* R[A] = array variable B at R[C], or 0 if invalid */
    OP_ARRAY_STORE, /* array variable A at R[B] = R[C], ignored if invalid */
    OP_MUL, OP_DIV, OP_MOD,
    OP_BIT_AND, OP_BIT_OR, OP_BIT_XOR, OP_SHL, OP_SHR,
    OP_CMP_NE, OP_CMP_LE, OP_CMP_GE,
    OP_CALL, /* absolute P-code address; OP_RET returns to caller */
    OP_DRAW_SPRITE, /* sprite id, x, y in registers A, B, C */
    OP_RANDOM_SEED, /* mix a register value into the per-VM PRNG */
    OP_SET_MODE, /* optional screen mode: R[A]=width, R[B]=height; unsupported ports ignore it */
    OP_NATIVE_CALL, /* desktop: R[C] = library A, operation B, arguments R[1], R[2] */
    OP_NATIVE_SYMBOL, /* desktop: R[A] = cached symbol B, arguments R[C], R[C+1] */
    OP_DRAW_BACKGROUND_LAYER, /* A=sprite id, B=parallax layer (0..3) */
    /* Extended collection: integer math and scripted string/tilemap services. */
    OP_MATH,            /* R[A] = math function B(R[C]..); see MATH_* */
    OP_STRING_SUB,      /* string var A = substring of source B, start R[C], count R[C+1] */
    OP_STRING_LEN,      /* integer var A = length of string source B */
    OP_STRING_FIND,     /* integer var A = index of source C inside source B, or -1 */
    OP_STRING_TONUM,    /* integer var A = leading decimal number in source B */
    OP_STRING_TOSTR,    /* string var A = decimal text of R[C] */
    OP_STRING_SPLIT,    /* string var A = field R[C] of source B split by source C-sep */
    OP_STRING_FORMAT,   /* string var A = template B with R[C] (and R[C+1]) substituted */
    OP_DRAW_STRING,     /* draw string var A at R[B], R[C] without the name prefix */
    OP_MAP_CREATE,      /* (R1,R2,R3) width, height, fill tile; enables script map */
    OP_MAP_GENERATE,    /* (R1..R5) width, height, seed, floor tile, wall tile */
    OP_MAP_FILL,        /* R1 tile for every map cell */
    OP_MAP_SET,         /* (R1,R2,R3) cell x, y, tile */
    OP_MAP_SET_SOLID,   /* (R1,R2,R3) cell x, y, solid flag */
    OP_MAP_GET,         /* integer var A = tile at R[B], R[B+1] */
    OP_MAP_INFO,        /* integer var A = map info B (0 width, 1 height) */
    OP_MAP_EVENT_SET,   /* (R1,R2,R3) cell x, y, event id */
    OP_MAP_EVENT_GET,   /* integer var A = event id at cell R[B], R[B+1] */
    OP_MAP_EVENT_AT,    /* integer var A = event id at world pixel R[B], R[B+1] */
    OP_MAP_SOLID_AT,    /* integer var A = solid flag at world pixel R[B], R[B+1] */
    OP_MAP_ENABLE,      /* make the script map active and drawable */
    OP_MAP_DISABLE,     /* hide the script map without clearing its data */
    OP_MAP_CLEAR_EVENTS,/* remove every script map event */
    /* Optional hardware-capability graphics and audio services (appended). */
    OP_SET_VIDEO_MODE,   /* R[A]=VIDEO_MODE_* */
    OP_SET_LAYER_SCROLL, /* R[A]=layer, R[B]=scroll_x, R[C]=scroll_y */
    OP_SET_LAYER_AFFINE, /* R[1]=layer, R[2]=sx, R[3]=sy, R[4]=angle, R[5]=px, R[6]=py */
    OP_SET_HDMA_EFFECT,  /* R[A]=FX_*, R[B]=param1, R[C]=param2 */
    OP_DRAW_SPRITE_EX,   /* R[1]=id, R[2]=x, R[3]=y, R[4]=flip, R[5]=sx, R[6]=sy, R[7]=angle, R[8]=alpha */
    OP_SET_BLEND,        /* R[A]=BLEND_*, R[B]=alpha */
    OP_SET_MOSAIC,       /* R[A]=level (0..15) */
    OP_SET_WINDOW,       /* R[1]=x1, R[2]=y1, R[3]=x2, R[4]=y2 */
    OP_SET_REVERB,       /* R[A]=depth (0..255) */
    OP_SET_AUDIO_PAN,    /* R[A]=handle, R[B]=pan (-100..100) */
    /* Appended video playback controls. A=declared video asset id, B=loop (0=once, 1=loop). */
    OP_PLAY_VIDEO,       /* start selected video from frame 0 (no-op if active); B=loop */
    OP_PAUSE_VIDEO,      /* toggle pause/resume of selected active video */
    OP_STOP_VIDEO,       /* stop selected video (id 0 stops any active video) */
    /* Appended world-space sprite drawing (camera/scroll applied by the renderer). */
    OP_DRAW_SPRITE_WORLD, /* sprite id, world x, world y in registers A, B, C */
    /* Appended opt-in physics mode: R[A] != 0 matches native maco_core.c
       platform_physics() (walls, ceilings, +/-4 px jump/floor probes).
       Native AOT runtimes already use that physics and ignore this opcode. */
    OP_PLATFORM_PHYSICS,
    /* Appended Mode 7 helper opcodes (shared math via common/mode7.h). */
    OP_MODE7_OPTIONS,    /* R[A]=oob_mode (0=checker,1=wrap,2=color), R[B]=fog_strength (0..100), R[C]=fog_rows */
    OP_MODE7_HORIZON,    /* int var A = effective Mode 7 horizon Y */
    OP_MODE7_PROJECT,    /* R[1]=wx, R[2]=wy -> R[3]=sx, R[4]=sy, R[5]=depth, R[6]=vis */
    OP_MODE7_UNPROJECT,  /* R[1]=sx, R[2]=sy -> R[3]=wx, R[4]=wy, R[5]=ok */
    /* Appended framerate-independent timing & Q4 sub-pixel Mode 7 camera hooks. */
    OP_FRAME_DELTA,      /* int var A = elapsed VBlanks/ticks since previous frame (clamped 1..6) */
    OP_MODE7_SUBPX       /* R[A]=cam_x fractional 1/16 px (0..15), R[B]=cam_y fractional 1/16 px (0..15) */
} OpCode;

/* OP_MATH function selectors. Angles are degrees; trig results use x1000. */
#define MATH_SIN   0
#define MATH_COS   1
#define MATH_ATAN2 2
#define MATH_MIN   3
#define MATH_MAX   4
#define MATH_CLAMP 5
#define MATH_FLOOR 6
#define MATH_CEIL  7
#define MATH_ABS   8
#define MATH_LERP  9

#define RENDER_INFO_SPRITE_LIMIT 0
#define RENDER_INFO_CULLED       1
#define RENDER_INFO_MODE         2
#define RENDER_INFO_FREE_ENTITIES 3 /* free_entities(): unused entity slots of the target */

/* 32-bit instruction packing: [OP:8][A:8][B:8][C:8] or [OP:8][A:8][IMM16:16] */
#define ENCODE_ABC(op, a, b, c) (((uint32_t)(op) << 24) | ((uint32_t)(a) << 16) | ((uint32_t)(b) << 8) | (uint32_t)(c))
#define ENCODE_AI(op, a, imm16) (((uint32_t)(op) << 24) | ((uint32_t)(a) << 16) | ((uint16_t)(imm16)))

#define DEC_OP(inst)    ((uint8_t)((inst) >> 24))
#define DEC_A(inst)     ((uint8_t)(((inst) >> 16) & 0xFF))
#define DEC_B(inst)     ((uint8_t)(((inst) >> 8) & 0xFF))
#define DEC_C(inst)     ((uint8_t)((inst) & 0xFF))
#define DEC_IMM16(inst) ((int16_t)((inst) & 0xFFFF))

#pragma pack(push, 1)
typedef struct {
    uint16_t on_create_ip;
    uint16_t on_update_ip;
    uint8_t  defined;
} EntityBlueprint;

typedef struct {
    uint16_t id;
    char text[MAX_TEXT_LENGTH];
} TextEntry;

#define HUD_DRAW_TEXT 1
#define HUD_DRAW_VAR  2
#define HUD_DRAW_STRING 3
typedef struct {
    uint8_t kind;
    uint8_t id;
    int16_t x;
    int16_t y;
} HudEntry;

typedef struct {
    uint16_t id;
    uint8_t scope;
    uint8_t type;
    char name[32];
    union {
        int32_t integer;
        int32_t long_integer;
        float floating;
        double double_value;
        char string[MAX_TEXT_LENGTH];
    } value;
} VariableEntry;

typedef struct {
    uint32_t magic;
    uint16_t code_len;
    uint8_t  port;
    uint8_t  reserved;
    uint16_t entry_ip;
    uint16_t asset_count;
    uint16_t text_count;
    EntityBlueprint blueprints[MAX_TYPES];
    AssetEntry assets[MAX_ASSETS];
    TextEntry texts[MAX_TEXT_ENTRIES];
    uint16_t variable_count;
    VariableEntry variables[MAX_VARIABLES];
    uint16_t hud_count;
    HudEntry hud[MAX_HUD_ENTRIES];
} PCodeHeader;
#pragma pack(pop)

/* Fixed-size layout emitted by the desktop compiler for console P-code files. */
#define PCODE_DISK_MAX_ASSETS 96u
#define PCODE_DISK_MAX_TEXT_ENTRIES 64u
#define PCODE_DISK_MAX_VARIABLES 64u
#define PCODE_DISK_BLUEPRINT_OFFSET 14u
#define PCODE_DISK_ASSET_OFFSET (PCODE_DISK_BLUEPRINT_OFFSET + MAX_TYPES * sizeof(EntityBlueprint))
#define PCODE_DISK_TEXT_OFFSET (PCODE_DISK_ASSET_OFFSET + PCODE_DISK_MAX_ASSETS * sizeof(AssetEntry))
#define PCODE_DISK_VARIABLE_COUNT_OFFSET (PCODE_DISK_TEXT_OFFSET + PCODE_DISK_MAX_TEXT_ENTRIES * sizeof(TextEntry))
#define PCODE_DISK_VARIABLE_OFFSET (PCODE_DISK_VARIABLE_COUNT_OFFSET + sizeof(uint16_t))
#define PCODE_DISK_HUD_COUNT_OFFSET (PCODE_DISK_VARIABLE_OFFSET + PCODE_DISK_MAX_VARIABLES * sizeof(VariableEntry))
#define PCODE_DISK_HUD_OFFSET (PCODE_DISK_HUD_COUNT_OFFSET + sizeof(uint16_t))
#define PCODE_DISK_HEADER_SIZE (PCODE_DISK_HUD_OFFSET + MAX_HUD_ENTRIES * sizeof(HudEntry))

#endif /* BYTECODE_H */
