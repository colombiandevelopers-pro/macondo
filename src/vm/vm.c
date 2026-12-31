/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#include "vm.h"
#include "../hal/hal_gfx.h"
#if !defined(MACONDO_PVS) && !defined(MACONDO_PS1) && (!defined(MACONDO_DISABLE_PERSISTENCE) || !defined(MACONDO_DISABLE_FILE_PCODE))
#include <stdio.h>
#endif
#ifndef MACONDO_SGDK
#include <string.h>
#include <stdlib.h>
#endif

static char vm_render_text[160];

#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
void hal_raycast_event(uint8_t effect_type, int16_t p1, int16_t p2,
                       int16_t* array_cells, int32_t max_cells);
void hal_raycast_present(void);
#endif

#if VM_HAS_PROFILE
#include <stdio.h>
#include <stdarg.h>
#include <ctype.h>

static const char* const vm_warn_names[VM_WARN_COUNT] = {
    "spawn rechazado", "presupuesto de arrays", "indice de array fuera de rango",
    "entidad fuera de la vista", "sprites por linea", "sprites por frame",
    "funcion de cadena", "draw_background", "start_scroll", "mapa por script",
    "guardado persistente", "set_mode", "evento cortado", "coste de CPU por frame"
};

/* Count every occurrence but print only the first one of each kind, so a
   bullet hitting the entity cap 60 times per second does not flood the IDE. */
static bool vm_profile_warn(MacondoVM* vm, unsigned id, const char* format, ...) {
    VmProfile* profile = &vm->profile;
    va_list args;
    if (!profile->enabled || id >= VM_WARN_COUNT) return false;
    profile->warning_count[id]++;
    if (profile->warned & (1u << id)) return false;
    profile->warned |= 1u << id;
    printf("[Perfil %s] frame %lu: ", profile->name, (unsigned long)profile->frame);
    va_start(args, format); vprintf(format, args); va_end(args);
    printf("\n");
    fflush(stdout);
    return true;
}

static uint16_t vm_profile_feature_bit(const char* name, size_t length) {
    static const struct { const char* name; uint16_t bit; } table[] = {
        {"strings", VM_FEATURE_STRINGS}, {"background", VM_FEATURE_BACKGROUND},
        {"scroll", VM_FEATURE_SCROLL}, {"script_map", VM_FEATURE_SCRIPT_MAP},
        {"map_overlay", VM_FEATURE_MAP_OVERLAY}, {"save", VM_FEATURE_SAVE},
        {"mode", VM_FEATURE_MODE}
    };
    size_t i;
    for (i = 0; i < sizeof(table) / sizeof(table[0]); i++)
        if (strlen(table[i].name) == length && !strncmp(table[i].name, name, length)) return table[i].bit;
    return 0; /* text, tilemap, audio... are available everywhere */
}

bool vm_profile_configure(MacondoVM* vm, const char* spec) {
    VmProfile* profile = &vm->profile;
    const char* p = spec;
    memset(profile, 0, sizeof(*profile));
    snprintf(profile->name, sizeof(profile->name), "custom");
    profile->max_entities = MAX_ENTITIES;
    profile->array_cells = MACONDO_ARRAY_CELLS;
    profile->view_w = 320; profile->view_h = 240;
    profile->hz = 60;
    profile->features = VM_FEATURE_ALL;
    while (p && *p) {
        const char* end = strchr(p, ';');
        const char* eq = strchr(p, '=');
        size_t length = end ? (size_t)(end - p) : strlen(p);
        if (!eq || (end && eq > end)) return false;
        size_t key = (size_t)(eq - p);
        const char* value = eq + 1;
        size_t value_length = length - key - 1;
        long number = strtol(value, NULL, 10);
#define VM_KEY(text) (key == sizeof(text) - 1 && !strncmp(p, text, key))
        if (VM_KEY("name")) {
            size_t n = value_length < sizeof(profile->name) - 1 ? value_length : sizeof(profile->name) - 1;
            memcpy(profile->name, value, n); profile->name[n] = '\0';
        } else if (VM_KEY("entities")) {
            if (number < 1) return false;
            profile->max_entities = (uint16_t)(number > MAX_ENTITIES ? MAX_ENTITIES : number);
        } else if (VM_KEY("arrays")) {
            if (number < 0) return false;
            profile->array_cells = (uint16_t)(number > 65535 ? 65535 : number);
        } else if (VM_KEY("view")) {
            char* x = NULL;
            long w = strtol(value, &x, 10);
            long h = (x && (*x == 'x' || *x == 'X')) ? strtol(x + 1, NULL, 10) : 0;
            if (w < 64 || h < 32 || w > 1280 || h > 960) return false;
            profile->view_w = (int16_t)w; profile->view_h = (int16_t)h;
        } else if (VM_KEY("cam_y")) {
            if (number < 0 || number > 240) return false;
            profile->cam_y = (int16_t)number;
        } else if (VM_KEY("hz")) {
            if (number < 24 || number > 120) return false;
            profile->hz = (uint8_t)number;
        } else if (VM_KEY("spl")) {
            profile->sprites_per_line = (uint8_t)(number < 0 ? 0 : number > 255 ? 255 : number);
        } else if (VM_KEY("sprites")) {
            profile->sprites_per_frame = (uint16_t)(number < 0 ? 0 : number);
        } else if (VM_KEY("ops")) {
            profile->ops_budget = (uint32_t)(number < 0 ? 0 : number);
        } else if (VM_KEY("features")) {
            const char* f = value;
            const char* stop = value + value_length;
            profile->features = 0;
            while (f < stop) {
                const char* comma = f;
                while (comma < stop && *comma != ',') comma++;
                profile->features |= vm_profile_feature_bit(f, (size_t)(comma - f));
                f = comma < stop ? comma + 1 : stop;
            }
        } else {
            return false;
        }
#undef VM_KEY
        p = end ? end + 1 : NULL;
    }
    profile->enabled = true;
    return true;
}

void vm_profile_check_program(MacondoVM* vm) {
    VmProfile* profile = &vm->profile;
    uint32_t required = 0;
    uint16_t i, types = 0;
    if (!profile->enabled) return;
    for (i = 0; i < vm->header.variable_count && i < MAX_VARIABLES; i++) {
        const VariableEntry* variable = &vm->header.variables[i];
        if (variable->type == VAR_INT_ARRAY) {
            uint32_t metadata = (uint32_t)variable->value.integer;
            uint32_t end = (metadata & 0xffffu) + (metadata >> 16);
            if (end > required) required = end;
        }
    }
    for (i = 0; i < MAX_TYPES; i++) if (vm->header.blueprints[i].defined) types++;
    printf("[Perfil %s] simulando destino: %u entidades, %u celdas de array, vista %dx%d, "
           "camara y=%d, %u Hz, sprites/linea=%u\n", profile->name, profile->max_entities,
           profile->array_cells, profile->view_w, profile->view_h, profile->cam_y, profile->hz,
           profile->sprites_per_line);
    printf("[Perfil %s] el juego declara %u tipos de entidad y usa %lu celdas de array\n",
           profile->name, types, (unsigned long)required);
    if (required > profile->array_cells)
        vm_profile_warn(vm, VM_WARN_ARRAY_BUDGET,
                        "los arrays necesitan %lu celdas y el destino solo tiene %u: la exportacion fallara",
                        (unsigned long)required, profile->array_cells);
    fflush(stdout);
}

void vm_profile_report(const MacondoVM* vm) {
    const VmProfile* profile = &vm->profile;
    unsigned i;
    if (!profile->enabled) return;
    printf("[Perfil %s] resumen tras %lu frames: pico de entidades %u/%u, spawns rechazados %lu, "
           "pico de sprites por linea %u (limite %u), pico de sprites por frame %u (limite %u), "
           "pico de instrucciones por frame %lu (referencia %lu)\n",
           profile->name, (unsigned long)profile->frame, profile->peak_entities, profile->max_entities,
           (unsigned long)profile->rejected_spawns, profile->peak_line_sprites, profile->sprites_per_line,
           profile->peak_frame_sprites, profile->sprites_per_frame,
           (unsigned long)profile->peak_frame_ops, (unsigned long)profile->ops_budget);
    for (i = 0; i < VM_WARN_COUNT; i++)
        if (profile->warning_count[i])
            printf("[Perfil %s]   %-32s %lu veces\n", profile->name, vm_warn_names[i],
                   (unsigned long)profile->warning_count[i]);
    if (!profile->warned)
        printf("[Perfil %s]   sin diferencias detectadas con el destino\n", profile->name);
    fflush(stdout);
}

/* Features the exporter rejects: the game keeps running so the rest can be
   tested, but the user learns now that the export will fail. */
static void vm_profile_rejected(MacondoVM* vm, uint16_t feature, unsigned warn, const char* what) {
    if (!vm->profile.enabled || (vm->profile.features & feature)) return;
    vm_profile_warn(vm, warn, "%s no existe en este destino: la exportacion AOT lo rechazara "
                    "(protegelo con #if)", what);
}
/* Features the console silently degrades: returns true when the VM must
   behave like the console (for example, keep saves in RAM only). */
static bool vm_profile_degraded(MacondoVM* vm, uint16_t feature, unsigned warn, const char* what) {
    if (!vm->profile.enabled || (vm->profile.features & feature)) return false;
    vm_profile_warn(vm, warn, "%s", what);
    return true;
}
#define VM_PROFILE_REJECTED(vm, feature, warn, what) vm_profile_rejected((vm), (feature), (warn), (what))
#define VM_PROFILE_DEGRADED(vm, feature, warn, what) vm_profile_degraded((vm), (feature), (warn), (what))
#else
#define VM_PROFILE_REJECTED(vm, feature, warn, what) ((void)0)
#define VM_PROFILE_DEGRADED(vm, feature, warn, what) false
#endif

#ifdef MACONDO_PVS
#pragma pack(push, 1)
typedef struct {
    uint8_t type;
    uint8_t name_length;
    uint16_t value_length;
    char name[32];
    unsigned char value[MAX_TEXT_LENGTH];
} SnesSavedVariable;

typedef struct {
    char magic[8];
    uint16_t version;
    uint16_t checksum;
    SnesSavedVariable variables[MAX_VARIABLES];
} SnesSaveData;
#pragma pack(pop)

#define SNES_SAVE_VERSION 1u
#define SNES_SAVE_MAGIC "MCSRAM01"
static SnesSaveData snes_save_data;

static uint16_t variable_value_size(uint8_t type) {
    switch (type) {
        case VAR_INT: return sizeof(int32_t);
        case VAR_LONG: return sizeof(int32_t);
        case VAR_FLOAT: return sizeof(float);
        case VAR_DOUBLE: return sizeof(double);
        case VAR_STRING: return MAX_TEXT_LENGTH;
        default: return 0;
    }
}

static uint16_t snes_save_checksum(void) {
    const uint8_t* bytes = (const uint8_t*)snes_save_data.variables;
    uint16_t checksum = 0x6D2Bu;
    uint16_t i;
    for (i = 0; i < sizeof(snes_save_data.variables); i++)
        checksum = (uint16_t)((checksum << 5) | (checksum >> 11)) ^ bytes[i];
    return checksum;
}

static bool snes_load_save_data(void) {
    consoleLoadSram((u8*)&snes_save_data, (u16)sizeof(snes_save_data));
    if (memcmp(snes_save_data.magic, SNES_SAVE_MAGIC, 8) == 0 &&
        snes_save_data.version == SNES_SAVE_VERSION &&
        snes_save_data.checksum == snes_save_checksum())
        return true;

    memset(&snes_save_data, 0, sizeof(snes_save_data));
    memcpy(snes_save_data.magic, SNES_SAVE_MAGIC, 8);
    snes_save_data.version = SNES_SAVE_VERSION;
    return false;
}

void vm_set_save_path(const char* path) { (void)path; }

static void vm_save_variable(MacondoVM* vm, uint16_t id) {
    VariableEntry* variable;
    SnesSavedVariable* saved;
    uint16_t value_size;
    size_t name_length;
    if (id >= vm->header.variable_count || id >= MAX_VARIABLES) return;
    snes_load_save_data();
    variable = &vm->header.variables[id];
    value_size = variable_value_size(variable->type);
    name_length = strlen(variable->name);
    saved = &snes_save_data.variables[id];
    if (!value_size || value_size > MAX_TEXT_LENGTH || !name_length || name_length >= sizeof(saved->name)) return;
    memset(saved, 0, sizeof(*saved));
    saved->type = variable->type;
    saved->name_length = (uint8_t)name_length;
    saved->value_length = value_size;
    memcpy(saved->name, variable->name, name_length);
    memcpy(saved->value, &variable->value, value_size);
    snes_save_data.checksum = snes_save_checksum();
    consoleCopySram((u8*)&snes_save_data, (u16)sizeof(snes_save_data));
}

static void vm_restore_variable(MacondoVM* vm, uint16_t id) {
    VariableEntry* variable;
    SnesSavedVariable* saved;
    uint16_t expected_size;
    size_t name_length;
    if (id >= vm->header.variable_count || id >= MAX_VARIABLES) return;
    if (!snes_load_save_data()) return;
    variable = &vm->header.variables[id];
    saved = &snes_save_data.variables[id];
    expected_size = variable_value_size(variable->type);
    name_length = strlen(variable->name);
    if (!expected_size || saved->type != variable->type || saved->value_length != expected_size ||
        saved->name_length != name_length || memcmp(saved->name, variable->name, name_length) != 0)
        return;
    memcpy(&variable->value, saved->value, expected_size);
    if (variable->type == VAR_STRING)
        variable->value.string[MAX_TEXT_LENGTH - 1] = '\0';
}

#elif defined(MACONDO_PS1)
void vm_set_save_path(const char* path) { (void)path; }
static void vm_save_variable(MacondoVM* vm, uint16_t id) {
    (void)vm;
    (void)id;
}
static void vm_restore_variable(MacondoVM* vm, uint16_t id) {
    (void)vm;
    (void)id;
}
#elif defined(MACONDO_CONSOLE_SAVE)
#include "../ports/common/save.h"
void vm_set_save_path(const char* path) { (void)path; }
static void vm_save_variable(MacondoVM* vm, uint16_t id) {
    if (id < vm->header.variable_count && id < MAX_VARIABLES)
        (void)console_save_variable(&vm->header.variables[id]);
}
static void vm_restore_variable(MacondoVM* vm, uint16_t id) {
    if (id < vm->header.variable_count && id < MAX_VARIABLES)
        (void)console_restore_variable(&vm->header.variables[id]);
}
#elif !defined(MACONDO_DISABLE_PERSISTENCE)
static char persistent_save_path[512] = "macondo.sav";

void vm_set_save_path(const char* path) {
    if (!path || !*path || strlen(path) >= sizeof(persistent_save_path)) return;
    strcpy(persistent_save_path, path);
}

typedef struct {
    uint8_t type;
    uint8_t name_length;
    uint16_t value_length;
    char name[32];
    unsigned char value[MAX_TEXT_LENGTH];
} SavedVariable;

static uint16_t variable_value_size(uint8_t type) {
    switch (type) {
        case VAR_INT: return sizeof(int32_t);
        case VAR_LONG: return sizeof(int32_t);
        case VAR_FLOAT: return sizeof(float);
        case VAR_DOUBLE: return sizeof(double);
        case VAR_STRING: return MAX_TEXT_LENGTH;
        default: return 0;
    }
}

static uint16_t read_u16(FILE* file, uint16_t* value) {
    unsigned char b[2];
    if (fread(b, 1, sizeof(b), file) != sizeof(b)) return 0;
    *value = (uint16_t)(b[0] | ((uint16_t)b[1] << 8));
    return 1;
}

static void write_u16(FILE* file, uint16_t value) {
    unsigned char b[2] = {(unsigned char)value, (unsigned char)(value >> 8)};
    fwrite(b, 1, sizeof(b), file);
}

static uint16_t load_saved_variables(SavedVariable* records) {
    FILE* file = fopen(persistent_save_path, "rb");
    if (!file) return 0;
    unsigned char magic[8];
    uint16_t count = 0;
    if (fread(magic, 1, sizeof(magic), file) != sizeof(magic) ||
        memcmp(magic, "MCSAVE01", 8) != 0 || !read_u16(file, &count) || count > MAX_VARIABLES) {
        fclose(file);
        return 0;
    }
    uint16_t loaded = 0;
    for (uint16_t i = 0; i < count; i++) {
        unsigned char header[2];
        uint16_t value_length;
        if (fread(header, 1, sizeof(header), file) != sizeof(header) ||
            !read_u16(file, &value_length) || header[1] >= sizeof(records[loaded].name) ||
            value_length > MAX_TEXT_LENGTH) break;
        SavedVariable* record = &records[loaded];
        record->type = header[0];
        record->name_length = header[1];
        record->value_length = value_length;
        if (fread(record->name, 1, record->name_length, file) != record->name_length ||
            fread(record->value, 1, value_length, file) != value_length) break;
        record->name[record->name_length] = '\0';
        loaded++;
    }
    fclose(file);
    return loaded;
}

static void vm_save_variable(MacondoVM* vm, uint16_t id) {
    if (id >= vm->header.variable_count) return;
    VariableEntry* variable = &vm->header.variables[id];
    uint16_t value_length = variable_value_size(variable->type);
    size_t name_length = strlen(variable->name);
    if (!value_length || name_length == 0 || name_length >= sizeof(variable->name)) return;

    SavedVariable records[MAX_VARIABLES];
    memset(records, 0, sizeof(records));
    uint16_t count = load_saved_variables(records);
    uint16_t slot = count;
    for (uint16_t i = 0; i < count; i++) {
        if (strcmp(records[i].name, variable->name) == 0) { slot = i; break; }
    }
    if (slot == count && count >= MAX_VARIABLES) return;
    SavedVariable* record = &records[slot];
    memset(record, 0, sizeof(*record));
    record->type = variable->type;
    record->name_length = (uint8_t)name_length;
    record->value_length = value_length;
    strcpy(record->name, variable->name);
    memcpy(record->value, &variable->value, value_length);
    if (slot == count) count++;

    char temporary[600];
    if (snprintf(temporary, sizeof(temporary), "%s.tmp", persistent_save_path) >= (int)sizeof(temporary))
        return;
    FILE* file = fopen(temporary, "wb");
    if (!file) return;
    fwrite("MCSAVE01", 1, 8, file);
    write_u16(file, count);
    for (uint16_t i = 0; i < count; i++) {
        fwrite(&records[i].type, 1, 1, file);
        fwrite(&records[i].name_length, 1, 1, file);
        write_u16(file, records[i].value_length);
        fwrite(records[i].name, 1, records[i].name_length, file);
        fwrite(records[i].value, 1, records[i].value_length, file);
    }
    bool ok = !ferror(file);
    if (fclose(file) != 0) ok = false;
    if (!ok) { remove(temporary); return; }
    remove(persistent_save_path);
    rename(temporary, persistent_save_path);
}

static void vm_restore_variable(MacondoVM* vm, uint16_t id) {
    if (id >= vm->header.variable_count) return;
    VariableEntry* variable = &vm->header.variables[id];
    uint16_t expected_size = variable_value_size(variable->type);
    if (!expected_size) return;
    SavedVariable records[MAX_VARIABLES];
    memset(records, 0, sizeof(records));
    uint16_t count = load_saved_variables(records);
    for (uint16_t i = 0; i < count; i++) {
        if (records[i].type == variable->type &&
            strcmp(records[i].name, variable->name) == 0 &&
            records[i].value_length == expected_size) {
            memcpy(&variable->value, records[i].value, expected_size);
            if (variable->type == VAR_STRING)
                variable->value.string[MAX_TEXT_LENGTH - 1] = '\0';
            return;
        }
    }
}
#else
void vm_set_save_path(const char* path) { (void)path; }
static void vm_save_variable(MacondoVM* vm, uint16_t id) { (void)vm; (void)id; }
static void vm_restore_variable(MacondoVM* vm, uint16_t id) { (void)vm; (void)id; }
#endif

static void queue_frame_draw(MacondoVM* vm, uint8_t kind, uint8_t id, int16_t x, int16_t y) {
    if (vm->frame_draw_count >= MAX_FRAME_DRAWS) return;
    VmFrameDraw* draw = &vm->frame_draws[vm->frame_draw_count++];
    draw->kind = kind;
    draw->id = id;
    draw->x = x;
    draw->y = y;
    draw->snapshot = 0;
    draw->has_snapshot = 0;
    draw->world = 0;
}

void vm_init(MacondoVM* vm) {
#ifdef MACONDO_PVS
    memset(vm->pool, 0, sizeof(vm->pool));
    memset(vm->shared_regs, 0, sizeof(vm->shared_regs));
    vm->score = 0;
    vm->world_started = false;
    vm->spawn_depth = 0;
    vm->platform_level = 0;
    vm->platform_native_physics = false;
    vm->resources_prepared = false;
    memset(vm->resource_loaded, 0, sizeof(vm->resource_loaded));
    vm->background_id = 0;
    for (int layer = 0; layer < VM_BACKGROUND_LAYERS; layer++) vm->background_ids[layer] = 0;
    vm->background_count = 0;
    vm->frame_draw_count = 0;
    vm->benchmark_started = false;
    vm->benchmark_start_tick = 0;
    vm->benchmark_frames = 0;
    vm->benchmark_fps = 0;
    vm->benchmark_draw_calls = 0;
    vm->culled_sprites = 0;
    vm->scroll_active = false;
    vm->scroll_type = 0;
#else
    memset(vm, 0, sizeof(MacondoVM));
#endif
    /* Legacy games with Tiled assets draw their first map by default. */
    vm->tilemap_enabled = true;
    vm->pool_count = 0;
    vm->sprite_ready_dirty = true;
    vm->has_tiled_dirty = true;
    /* Same 16-bit xorshift and seed as src/ports/native/maco_core.c, so a
       script produces the same random sequence on desktop and on consoles. */
    vm->random_state = 0x79F5u;
#if VM_HAS_PROFILE
    vm->overlay.count = 0;
    vm->overlay.active = true;
#endif
}

static int32_t vm_random_range(MacondoVM* vm, int32_t minimum, int32_t maximum) {
    uint16_t state = (uint16_t)vm->random_state;
    uint16_t span;
    int16_t low = (int16_t)minimum, high = (int16_t)maximum;
    /* Native semantics: an empty or reversed range returns the lower bound
       argument without advancing the generator. */
    if (high <= low) return low;
    state ^= (uint16_t)(state << 7);
    state ^= (uint16_t)(state >> 9);
    state ^= (uint16_t)(state << 8);
    vm->random_state = state;
    span = (uint16_t)(high - low + 1);
    if ((span & (uint16_t)(span - 1u)) == 0u)
        return (int16_t)(low + (int16_t)(state & (uint16_t)(span - 1u)));
    return (int16_t)(low + (int16_t)(state % span));
}

static void append_text(char* output, size_t capacity, size_t* length, const char* text) {
    while (*text && *length + 1 < capacity) output[(*length)++] = *text++;
    output[*length] = '\0';
}

static void append_integer(char* output, size_t capacity, size_t* length, int32_t value) {
    char digits[12];
    uint8_t count = 0;
    uint32_t magnitude;
    if (value < 0) {
        append_text(output, capacity, length, "-");
        magnitude = (uint32_t)(-(value + 1)) + 1u;
    } else magnitude = (uint32_t)value;
    do {
        digits[count++] = (char)('0' + magnitude % 10u);
        magnitude /= 10u;
    } while (magnitude && count < sizeof(digits));
    while (count && *length + 1 < capacity) output[(*length)++] = digits[--count];
    output[*length] = '\0';
}

static void format_variable(char* output, size_t capacity, const VariableEntry* variable) {
    size_t length = 0;
    if (!capacity) return;
    output[0] = '\0';
    /* draw_var renders the value only, matching the native console HUD
       (maco_draw_int).  Labels belong in a separate draw_text call. */
    if (variable->type == VAR_INT) append_integer(output, capacity, &length, variable->value.integer);
    else if (variable->type == VAR_LONG) append_integer(output, capacity, &length, variable->value.long_integer);
    else if (variable->type == VAR_STRING) append_text(output, capacity, &length, variable->value.string);
    else {
#ifdef MACONDO_PVS
        append_text(output, capacity, &length, "[NUM]");
#else
        double value = variable->type == VAR_FLOAT ? variable->value.floating : variable->value.double_value;
        int32_t scaled = (int32_t)(value * 100.0);
        int32_t whole = scaled / 100;
        int32_t fraction = scaled % 100;
        if (fraction < 0) fraction = -fraction;
        append_integer(output, capacity, &length, whole);
        append_text(output, capacity, &length, ".");
        if (fraction < 10) append_text(output, capacity, &length, "0");
        append_integer(output, capacity, &length, fraction);
#endif
    }
}

static void format_score(char* output, size_t capacity, const char* label, int32_t score) {
    size_t length = 0;
    if (!capacity) return;
    output[0] = '\0';
    append_text(output, capacity, &length, label);
    append_integer(output, capacity, &length, score);
}

/* Keep these temporary buffers out of the 65816 event interpreter's stack frame. */
static void vm_draw_score(int32_t score, int16_t x, int16_t y) {
    char text[64];
    format_score(text, sizeof(text), "SCORE: ", score);
    hal_draw_text(text, x, y, 0);
}

#ifndef MACONDO_DISABLE_FILE_PCODE
bool vm_load_pcode(MacondoVM* vm, const char* filename) {
    FILE* f = fopen(filename, "rb");
    if (!f) {
        printf("[VM] Error: Could not open '%s'\n", filename);
        return false;
    }

    if (fread(&vm->header, sizeof(PCodeHeader), 1, f) != 1) {
        fclose(f);
        return false;
    }

    if (vm->header.magic != PCODE_MAGIC || vm->header.code_len > MAX_CODE_SIZE) {
        printf("[VM] Error: Invalid or corrupted pcode file.\n");
        fclose(f);
        return false;
    }

    if (fread(vm->code, sizeof(uint32_t), vm->header.code_len, f) != vm->header.code_len) {
        fclose(f);
        return false;
    }

    fclose(f);
#if MACONDO_ARRAY_CELLS > 0
    memset(vm->array_cells, 0, sizeof(vm->array_cells));
#endif
    return true;
}
#else
bool vm_load_pcode(MacondoVM* vm, const char* filename) {
    (void)vm;
    (void)filename;
    return false;
}
#endif

static bool vm_has_tiled_assets(MacondoVM* vm);

static int16_t vm_resource_index(MacondoVM* vm, uint8_t id, uint8_t type) {
    uint16_t i;
    for (i = 0; i < vm->header.asset_count && i < MAX_ASSETS; i++)
        if (vm->header.assets[i].id == id && vm->header.assets[i].type == type) return (int16_t)i;
    return -1;
}

static bool vm_resource_ready(MacondoVM* vm, uint8_t id, uint8_t type) {
    int16_t index = vm_resource_index(vm, id, type);
    /* Preserve legacy fallback rendering for IDs without an asset declaration. */
    if (index < 0) return true;
    return (vm->resource_loaded[index >> 3] & (1u << (index & 7))) != 0;
}

static void vm_prepare_resources(MacondoVM* vm) {
    uint8_t managed[(MAX_ASSETS + 7) / 8];
    uint16_t i;
    memset(managed, 0, sizeof(managed));
    for (i = 0; i < vm->header.code_len; i++) {
        uint32_t inst = vm->code[i];
        if (DEC_OP(inst) == OP_LOAD_RESOURCE) {
            int16_t index = vm_resource_index(vm, DEC_A(inst), DEC_B(inst));
            if (index >= 0) managed[index >> 3] |= (uint8_t)(1u << (index & 7));
        }
    }
    for (i = 0; i < vm->header.asset_count && i < MAX_ASSETS; i++) {
        const AssetEntry* asset = &vm->header.assets[i];
        if (asset->type != ASSET_NATIVE_LIBRARY && asset->type != ASSET_NATIVE_SYMBOL &&
            !(managed[i >> 3] & (1u << (i & 7))) &&
            hal_load_resource(asset->id, asset->type, asset->path))
            vm->resource_loaded[i >> 3] |= (uint8_t)(1u << (i & 7));
    }
    vm->resources_prepared = true;
    vm->sprite_ready_dirty = true;
    vm->has_tiled_dirty = true;
}

static void vm_audio_play_handle(MacondoVM* vm, uint8_t op, uint8_t variable, uint8_t asset) {
    if (variable < vm->header.variable_count && variable < MAX_VARIABLES &&
        (vm->header.variables[variable].type == VAR_INT || vm->header.variables[variable].type == VAR_LONG)) {
        int16_t handle = -1;
        uint8_t type = op == OP_PLAY_SOUND_HANDLE ? ASSET_SOUND : ASSET_MUSIC;
        if (vm_resource_ready(vm, asset, type))
            handle = op == OP_PLAY_SOUND_HANDLE ? hal_play_sound_handle(asset) : hal_play_music_handle(asset);
        if (vm->header.variables[variable].type == VAR_INT) vm->header.variables[variable].value.integer = handle;
        else vm->header.variables[variable].value.long_integer = handle;
    }
}

static void vm_audio_control_handle(MacondoVM* vm, uint8_t op, uint8_t variable) {
    if (variable < vm->header.variable_count && variable < MAX_VARIABLES &&
        (vm->header.variables[variable].type == VAR_INT || vm->header.variables[variable].type == VAR_LONG)) {
        int32_t handle = vm->header.variables[variable].type == VAR_INT ?
            vm->header.variables[variable].value.integer : vm->header.variables[variable].value.long_integer;
        if (handle > 0 && handle <= 32767) {
            if (op == OP_STOP_SOUND_HANDLE) hal_stop_sound_handle((int16_t)handle);
            else if (op == OP_PAUSE_SOUND_HANDLE) hal_pause_sound_handle((int16_t)handle);
            else if (op == OP_STOP_MUSIC_HANDLE) hal_stop_music_handle((int16_t)handle);
            else hal_pause_music_handle((int16_t)handle);
        }
    }
}

static void vm_benchmark_metrics(MacondoVM* vm, uint8_t a, uint8_t b, uint8_t c) {
    uint8_t ids[3];
    int32_t values[3];
    uint16_t now = hal_benchmark_clock();
    uint16_t frequency = hal_benchmark_clock_hz();
    int i;
    ids[0] = a; ids[1] = b; ids[2] = c;
    if (!vm->benchmark_started) {
        vm->benchmark_started = true;
        vm->benchmark_start_tick = now;
        vm->benchmark_frames = 0;
    } else if (frequency) {
        uint16_t elapsed = (uint16_t)(now - vm->benchmark_start_tick);
        if (vm->benchmark_frames < 65535u) vm->benchmark_frames++;
        if (elapsed >= frequency) {
            uint32_t fps = (uint32_t)vm->benchmark_frames * frequency / elapsed;
            vm->benchmark_fps = (uint16_t)(fps > 32767u ? 32767u : fps);
            vm->benchmark_frames = 0;
            vm->benchmark_start_tick = now;
        }
    }
    values[0] = frequency ? (int32_t)vm->benchmark_fps : -1L;
    values[1] = 0;
    for (i = 0; i < vm->pool_count; i++) if (vm->pool[i].active) values[1]++;
    values[2] = vm->benchmark_draw_calls;
    for (i = 0; i < 3; i++) {
        if (ids[i] >= vm->header.variable_count || ids[i] >= MAX_VARIABLES) continue;
        if (vm->header.variables[ids[i]].type == VAR_INT) vm->header.variables[ids[i]].value.integer = values[i];
        else if (vm->header.variables[ids[i]].type == VAR_LONG) vm->header.variables[ids[i]].value.long_integer = values[i];
    }
}

static void vm_store_integer(MacondoVM* vm, uint8_t id, int32_t value) {
    if (id >= vm->header.variable_count || id >= MAX_VARIABLES) return;
    if (vm->header.variables[id].type == VAR_INT) vm->header.variables[id].value.integer = value;
    else if (vm->header.variables[id].type == VAR_LONG) vm->header.variables[id].value.long_integer = value;
}

/* Tiled assets are addressed by declaration order in the HAL map tables. */
static int16_t vm_tiled_map_index(MacondoVM* vm, uint8_t id) {
    uint16_t i;
    int16_t map_index = 0;
    for (i = 0; i < vm->header.asset_count; i++) {
        if (vm->header.assets[i].type != ASSET_TILED) continue;
        if (vm->header.assets[i].id == id) return map_index;
        map_index++;
    }
    return -1;
}

static uint16_t vm_sprite_limit(void) {
    uint16_t limit = hal_max_sprites();
    return limit < MAX_ENTITIES ? limit : MAX_ENTITIES;
}

#if MACONDO_ARRAY_CELLS > 0
static int vm_array_index(const MacondoVM* vm, uint8_t id, int16_t index) {
    uint32_t metadata, base, length;
    if (id >= vm->header.variable_count || id >= MAX_VARIABLES || index < 0 ||
        vm->header.variables[id].type != VAR_INT_ARRAY) return -1;
    metadata = (uint32_t)vm->header.variables[id].value.integer;
    base = metadata & 0xffffu;
    length = metadata >> 16;
    if ((uint32_t)index >= length || base >= MACONDO_ARRAY_CELLS ||
        (uint32_t)index >= MACONDO_ARRAY_CELLS - base) return -1;
    return (int)(base + (uint32_t)index);
}
#endif

/* -------------------------------------------------------------------------
 * Extended integer math. Angles are degrees; trigonometric results are x1000.
 * The table and the integer atan2 keep the VM free of libm on tiny targets.
 * ---------------------------------------------------------------------- */
static const int16_t vm_sin_table[91] = {
    0, 17, 35, 52, 70, 87, 105, 122, 139, 156, 174, 191, 208, 225, 242, 259,
    276, 292, 309, 326, 342, 358, 375, 391, 407, 423, 438, 454, 469, 485, 500,
    515, 530, 545, 559, 574, 588, 602, 616, 629, 643, 656, 669, 682, 695, 707,
    719, 731, 743, 755, 766, 777, 788, 799, 809, 819, 829, 839, 848, 857, 866,
    875, 883, 891, 899, 906, 914, 921, 927, 934, 940, 946, 951, 956, 961, 966,
    970, 974, 978, 982, 985, 988, 990, 993, 995, 996, 998, 999, 999, 1000, 1000
};
static const uint8_t vm_atan_table[21] = {
    0, 3, 6, 9, 11, 14, 17, 19, 22, 24, 27, 29, 31, 33, 35, 37, 39, 40, 42, 44, 45
};

static int16_t vm_sin_deg(int16_t degrees) {
    int d = degrees % 360;
    if (d < 0) d += 360;
    if (d <= 90) return vm_sin_table[d];
    if (d <= 180) return vm_sin_table[180 - d];
    if (d <= 270) return (int16_t)-vm_sin_table[d - 180];
    return (int16_t)-vm_sin_table[360 - d];
}

static int16_t vm_cos_deg(int16_t degrees) {
    return vm_sin_deg((int16_t)(degrees + 90));
}

static int16_t vm_atan2_deg(int16_t y, int16_t x) {
    int ax = x < 0 ? -x : x;
    int ay = y < 0 ? -y : y;
    int index, angle;
    if (!ax && !ay) return 0;
    /* Bit-exact copy of the native maco_atan2 (tools/native_aot.py): both
       operands are scaled below 256 so every product fits 16 bits on 8-bit
       CPUs. The desktop must round the same way or angles drift by a degree. */
    while (ax > 255 || ay > 255) { ax >>= 1; ay >>= 1; }
    if (!ax) return (int16_t)(y < 0 ? -90 : 90);
    if (ax >= ay) {
        index = ((ay * 100) / ax + 2) / 5;
        if (index > 20) index = 20;
        angle = vm_atan_table[index];
    } else {
        index = ((ax * 100) / ay + 2) / 5;
        if (index > 20) index = 20;
        angle = 90 - vm_atan_table[index];
    }
    if (x < 0) angle = 180 - angle;
    if (y < 0) angle = -angle;
    return (int16_t)angle;
}

static int16_t vm_math_apply(uint8_t function, int16_t first, int16_t second, int16_t third) {
    switch (function) {
        case MATH_SIN: return vm_sin_deg(first);
        case MATH_COS: return vm_cos_deg(first);
        case MATH_ATAN2: return vm_atan2_deg(first, second);
        case MATH_MIN: return first < second ? first : second;
        case MATH_MAX: return first > second ? first : second;
        case MATH_CLAMP:
            if (first < second) return second;
            return first > third ? third : first;
        case MATH_FLOOR: {
            int32_t whole = first / 100;
            if ((first % 100) && first < 0) whole--;
            return (int16_t)(whole * 100);
        }
        case MATH_CEIL: {
            int32_t whole = first / 100;
            if ((first % 100) && first > 0) whole++;
            return (int16_t)(whole * 100);
        }
        case MATH_ABS: return (int16_t)(first < 0 ? -first : first);
        case MATH_LERP: {
            /* Same 16-bit split as the native maco_lerp. */
            int16_t delta = (int16_t)(second - first);
            int16_t whole = (int16_t)(delta / 100);
            int16_t fraction = (int16_t)(delta % 100);
            return (int16_t)(first + (int16_t)(whole * third) + (int16_t)(fraction * third) / 100);
        }
        default: return 0;
    }
}

/* -------------------------------------------------------------------------
 * Scripted strings. Variables are fixed-size; the VM never allocates.
 * ---------------------------------------------------------------------- */
static const char* vm_string_source(MacondoVM* vm, uint8_t token) {
    if (token & 0x80) {
        uint8_t id = (uint8_t)(token & 0x7f);
        if (id < vm->header.text_count) return vm->header.texts[id].text;
        return "";
    }
    if (token < vm->header.variable_count && token < MAX_VARIABLES &&
        vm->header.variables[token].type == VAR_STRING)
        return vm->header.variables[token].value.string;
    return "";
}

static char* vm_string_destination(MacondoVM* vm, uint8_t id) {
    id = (uint8_t)(id & 0x7f);
    if (id < vm->header.variable_count && id < MAX_VARIABLES &&
        vm->header.variables[id].type == VAR_STRING)
        return vm->header.variables[id].value.string;
    return NULL;
}

static void vm_store_string(char* destination, const char* source, size_t count) {
    size_t length;
    if (!destination) return;
    if (!source) source = "";
    length = strlen(source);
    if (count > length) count = length;
    if (count >= MAX_TEXT_LENGTH) count = MAX_TEXT_LENGTH - 1;
    memcpy(destination, source, count);
    destination[count] = '\0';
}

static int16_t vm_parse_decimal(const char* text) {
    int32_t value = 0;
    int negative = 0;
    if (!text) return 0;
    while (*text == ' ' || *text == '\t') text++;
    if (*text == '+' || *text == '-') { negative = *text == '-'; text++; }
    while (*text >= '0' && *text <= '9') {
        value = value * 10 + (*text - '0');
        if (value > 32767) value = 32767;
        text++;
    }
    return (int16_t)(negative ? -value : value);
}

static int vm_find_text(const char* haystack, const char* needle) {
    size_t needle_length;
    if (!haystack || !needle) return -1;
    needle_length = strlen(needle);
    if (!needle_length) return 0;
    for (int i = 0; haystack[i]; i++) {
        size_t j = 0;
        while (j < needle_length && haystack[i + j] == needle[j]) j++;
        if (j == needle_length) return i;
    }
    return -1;
}

static void vm_format_value(char* output, size_t capacity, const char* template_text,
                            int16_t first, int16_t second, int two_values) {
    size_t used = 0;
    int substitutions = 0;
    if (!capacity) return;
    output[0] = '\0';
    while (*template_text && used + 1 < capacity) {
        if ((template_text[0] == '{' && template_text[1] == '}') ||
            (template_text[0] == '%' && template_text[1] == 'd')) {
            char number[12];
            size_t length = 0;
            int32_t value = (two_values && substitutions) ? second : first;
            append_integer(number, sizeof(number), &length, value);
            for (size_t i = 0; i < length && used + 1 < capacity; i++) output[used++] = number[i];
            template_text += 2;
            substitutions++;
            continue;
        }
        output[used++] = *template_text++;
    }
    output[used] = '\0';
}

/* -------------------------------------------------------------------------
 * Scripted tilemap. Cells are 16x16; the desktop HAL renders them.
 * ---------------------------------------------------------------------- */
#if VM_HAS_SCRIPT_MAPS
static uint32_t vm_map_hash(int x, int y, uint32_t seed) {
    uint32_t value = seed ^ ((uint32_t)x * 374761393u) ^ ((uint32_t)y * 668265263u);
    value = (value ^ (value >> 13)) * 1274126177u;
    return value ^ (value >> 16);
}

static int vm_map_index(MacondoVM* vm, int x, int y) {
    if (!vm->map_active || x < 0 || y < 0 || x >= vm->map_width || y >= vm->map_height) return -1;
    return y * vm->map_width + x;
}

static void vm_map_create(MacondoVM* vm, int width, int height, int fill) {
    int i, cells;
    if (width < 1) width = 1;
    if (height < 1) height = 1;
    if (width > VM_SCRIPT_MAP_W) width = VM_SCRIPT_MAP_W;
    if (height > VM_SCRIPT_MAP_H) height = VM_SCRIPT_MAP_H;
    vm->map_width = (uint8_t)width;
    vm->map_height = (uint8_t)height;
    vm->map_active = true;
    vm->tilemap_enabled = true;
    vm->has_tiled_dirty = true;
    cells = width * height;
    for (i = 0; i < cells; i++) {
        vm->map_cells[i] = (uint16_t)(fill & 0xffff);
        vm->map_solid[i] = 0;
        vm->map_events[i] = 0;
    }
}

static void vm_map_generate(MacondoVM* vm, int width, int height, int seed,
                            int floor_tile, int wall_tile) {
    int heights[VM_SCRIPT_MAP_W];
    int pits[VM_SCRIPT_MAP_W];
    int x, y, i;
    if (width < 4) width = 4;
    if (height < 8) height = 8;
    if (width > VM_SCRIPT_MAP_W) width = VM_SCRIPT_MAP_W;
    if (height > VM_SCRIPT_MAP_H) height = VM_SCRIPT_MAP_H;
    /* Bit-exact copy of maco_map_generate (src/ports/native/maco_core.c):
       the same seed must build the same cavern on desktop and consoles. */
    uint32_t map_seed = (uint32_t)(uint16_t)seed;
    vm_map_create(vm, width, height, 0);
    for (x = 0; x < width; x++) {
        heights[x] = 8 + (int)(vm_map_hash(x, 1, map_seed) % 5u);
        pits[x] = 0;
    }
    for (x = 1; x + 1 < width; x++)
        heights[x] = (heights[x - 1] + heights[x] * 2 + heights[x + 1]) / 4;
    for (x = 0; x < 5 && x < width; x++) heights[x] = 10;
    /* Deterministic pits and floating platforms. */
    for (x = 9; x + 3 < width; ) {
        int step = 7 + (int)(vm_map_hash(x, 2, map_seed) % 8u);
        if (vm_map_hash(x, 3, map_seed) % 3u == 0u) {
            int pit_width = 2 + (int)(vm_map_hash(x, 4, map_seed) % 2u);
            for (i = 0; i < pit_width && x + i < width; i++) pits[x + i] = 1;
        }
        x += step;
    }
    for (x = 0; x < width; x++) {
        if (pits[x]) continue;
        for (y = heights[x]; y < height; y++) {
            int index = y * width + x;
            vm->map_cells[index] = (uint16_t)(y == heights[x] ? floor_tile : wall_tile);
            vm->map_solid[index] = 1;
        }
    }
    for (x = 6; x + 2 < width; x += 8) {
        int row = heights[x] - 4;
        if (row < 2) row = 2;
        for (i = 0; i < 3 && x + i < width; i++) {
            int index = row * width + x + i;
            vm->map_cells[index] = (uint16_t)floor_tile;
            vm->map_solid[index] = 1;
        }
    }
    /* Event markers sit on the walkable surface. The controller turns them
       into entities and clears the cell when the player touches it. */
    for (x = 6; x + 2 < width; x += 5) {
        if (pits[x]) continue;
        y = heights[x] - 1;
        if (y >= 0 && y < height)
            vm->map_events[y * width + x] = (uint8_t)(1 + (vm_map_hash(x, 5, map_seed) % 2u));
    }
    if (width > 6) {
        x = width - 3;
        if (!pits[x] && heights[x] > 0)
            vm->map_events[(heights[x] - 1) * width + x] = 3;
    }
}
#endif

/* World bounds applied on every position write. The native runtime clamps on
   write (maco_clamp_x/maco_clamp_y), so a script that moves an entity past the
   edge and tests it in the same event must see the same value here. */
/* Width in pixels of the active Tiled level: 640 (the 40-column console grid)
   unless the desktop runs without a target profile and the map is wider. */
static int16_t vm_world_width(MacondoVM* vm) {
#if VM_HAS_PROFILE
    if (!vm->profile.enabled && vm->hooks.map_width_px) {
        int16_t width = vm->hooks.map_width_px(vm->platform_level);
        if (width > 640) return width;
    }
#endif
    (void)vm;
    return 640;
}

static int16_t vm_clamp_x(MacondoVM* vm, int16_t x) {
    /* maco_clamp_x: 640 with an active map, 320 otherwise. Desktop script maps
       may be wider than the 40-column console grid; only then extend the edge. */
    int16_t max_x = vm_has_tiled_assets(vm) ? vm_world_width(vm) : 320;
    if (vm->map_active && vm->map_width * 16 > max_x) max_x = (int16_t)(vm->map_width * 16);
    if (x < 0) return 0;
    return x > max_x ? max_x : x;
}

static int16_t vm_clamp_y(int16_t y) {
    if (y < 0) return 0;
    return y > 240 ? 240 : y;
}

/* Overlay of the active Tiled level (see VmMapOverlay). field: 0 tile,
   1 solid, 2 event. Mirrors maco_patch_get/maco_map_set in maco_core.c. */
#if VM_HAS_PROFILE
static int vm_overlay_find(const MacondoVM* vm, int16_t tx, int16_t ty) {
    uint8_t i;
    for (i = 0; i < vm->overlay.count; i++)
        if (vm->overlay.x[i] == (uint8_t)tx && vm->overlay.y[i] == (uint8_t)ty) return i;
    return -1;
}

/* Native ports patch a 40x15 grid with 64 cells; the plain desktop run also
   accepts wider Tiled levels and more patches. */
static int16_t vm_overlay_columns(MacondoVM* vm) {
    return (int16_t)(vm_world_width(vm) / 16);
}

static void vm_overlay_set(MacondoVM* vm, int16_t tx, int16_t ty, int field, int16_t value) {
    int i;
    int limit = vm->profile.enabled ? VM_OVERLAY_PATCHES : VM_OVERLAY_CAPACITY;
    if (tx < 0 || ty < 0 || tx >= vm_overlay_columns(vm) || ty >= 15) return;
    i = vm_overlay_find(vm, tx, ty);
    if (i < 0) {
        if (vm->overlay.count >= limit) {
            vm_profile_warn(vm, VM_WARN_SCRIPT_MAP,
                            "mas de %d celdas editadas sobre el mapa Tiled: el destino ignora el resto",
                            limit);
            return;
        }
        i = vm->overlay.count++;
        vm->overlay.x[i] = (uint8_t)tx; vm->overlay.y[i] = (uint8_t)ty;
        vm->overlay.tile[i] = 0xFF; vm->overlay.solid[i] = 0xFF; vm->overlay.event[i] = 0;
    }
    if (field == 0) {
        vm->overlay.tile[i] = (uint8_t)(value & 0xFF);
        if (vm->hooks.overlay_tile) vm->hooks.overlay_tile(tx, ty, (int16_t)(value & 0xFF));
    } else if (field == 1) {
        vm->overlay.solid[i] = value ? 1 : 0;
    } else {
        vm->overlay.event[i] = (uint8_t)(value & 0xFF);
    }
}

static int16_t vm_overlay_get(MacondoVM* vm, int16_t tx, int16_t ty, int field) {
    int i;
    if (tx < 0 || ty < 0 || tx >= vm_overlay_columns(vm) || ty >= 15) return 0;
    i = vm_overlay_find(vm, tx, ty);
    if (field == 2) return i >= 0 ? vm->overlay.event[i] : 0;
    if (vm->overlay.active && i >= 0 && vm->overlay.tile[i] != 0xFF) return vm->overlay.tile[i];
    return vm->hooks.base_tile ? vm->hooks.base_tile(vm->platform_level, tx, ty) : 0;
}

static void vm_overlay_clear(MacondoVM* vm) {
    vm->overlay.count = 0;
    vm->overlay.active = true;
    if (vm->hooks.overlay_tile) vm->hooks.overlay_tile(0, 0, -1);
}

/* plat_solid() of the overlay ports: patched solid flag first, then the level. */
static bool vm_platform_solid(MacondoVM* vm, int16_t x, int16_t y) {
    if (!vm->map_active && vm->overlay.active && x >= 0 && y >= 0 && x < vm_world_width(vm) && y < 240) {
        int i = vm_overlay_find(vm, (int16_t)(x >> 4), (int16_t)(y >> 4));
        if (i >= 0 && vm->overlay.solid[i] != 0xFF) return vm->overlay.solid[i] != 0;
    }
    return hal_platform_solid(vm->platform_level, x, y);
}
#else
#if VM_HAS_SCRIPT_MAPS
static void vm_overlay_set(MacondoVM* vm, int16_t tx, int16_t ty, int field, int16_t value) {
    (void)vm; (void)tx; (void)ty; (void)field; (void)value;
}
static int16_t vm_overlay_get(MacondoVM* vm, int16_t tx, int16_t ty, int field) {
    (void)vm; (void)tx; (void)ty; (void)field; return 0;
}
#endif
static void vm_overlay_clear(MacondoVM* vm) { (void)vm; }
static bool vm_platform_solid(MacondoVM* vm, int16_t x, int16_t y) {
    return hal_platform_solid(vm->platform_level, x, y);
}
#endif

static void vm_exec_event(MacondoVM* vm, Entity* self, uint16_t start_ip) {
    if (start_ip == 0xFFFF || start_ip >= vm->header.code_len) return;

    uint16_t ip = start_ip;
    int16_t* R = vm->shared_regs;
    int safety = 0;
    /* Source functions do not depend on array support (Dreamcast has no
     * script arrays, but must execute explicit game functions). */
    uint16_t call_stack[16];
    uint8_t call_depth = 0;
    int i;
    uint16_t generation = self ? self->generation : 0;

    /* Bounded work per event; long-running script computations must be split
       across frames because execution does not resume after this limit.
       Native exports have no such limit, so the profile simulation runs much
       longer events (like the console would) and both modes report the cut. */
    int budget = 40000;
#if VM_HAS_PROFILE
    if (vm->profile.enabled) budget = 4000000;
#endif
    while (ip < vm->header.code_len && safety++ < budget) {
#if VM_HAS_PROFILE
        vm->profile.frame_ops++;
#endif
#ifdef MACONDO_TEST_EVENT_BUDGET
        extern unsigned test_vm_event_peak;
        if ((unsigned)safety > test_vm_event_peak) test_vm_event_peak = (unsigned)safety;
#endif
        /* A nested spawn/scene change can destroy or reuse the caller's slot. */
        if (self && (!self->active || self->generation != generation)) return;
        uint32_t inst = vm->code[ip++];
        uint8_t op = DEC_OP(inst);
        uint8_t a  = DEC_A(inst);
        uint8_t b  = DEC_B(inst);
        uint8_t c  = DEC_C(inst);
        int16_t imm = DEC_IMM16(inst);

        switch (op) {
            case OP_NOP: break;
            case OP_LOADI: R[a] = imm; break;
            case OP_MOV:   R[a] = R[b]; break;
            case OP_ADD:   R[a] = R[b] + R[c]; break;
            case OP_SUB:   R[a] = R[b] - R[c]; break;
            case OP_ADDI:  R[a] = R[b] + (int8_t)c; break;
            case OP_SUBI:  R[a] = R[b] - (int8_t)c; break;

            case OP_GET_PROP:
                if (self && a < NUM_REGS && b < PROP_COUNT) R[a] = self->props[b];
                break;
            case OP_SET_PROP:
                if (self && a < PROP_COUNT && b < NUM_REGS) {
                    self->props[a] = R[b];
                    if (a == PROP_X) self->props[a] = vm_clamp_x(vm, self->props[a]);
                    if (a == PROP_Y) self->props[a] = vm_clamp_y(self->props[a]);
                }
                break;

            case OP_KEY_DOWN:
                if (a >= NUM_REGS) break;
                R[a] = (b < HAL_KEY_TOTAL) && hal_key_down((HalKey)b) ? 1 : 0;
                break;
            case OP_KEY_PRESSED:
                if (a >= NUM_REGS) break;
                R[a] = (b < HAL_KEY_TOTAL) && hal_key_pressed((HalKey)b) ? 1 : 0;
                break;

            case OP_ARRAY_LOAD:
#if MACONDO_ARRAY_CELLS > 0
                if (a < NUM_REGS && c < NUM_REGS) {
                    int index = vm_array_index(vm, b, R[c]);
                    R[a] = index < 0 ? 0 : vm->array_cells[index];
#if VM_HAS_PROFILE
                    if (index < 0 && vm->profile.enabled) {
                        vm->profile.array_faults++;
                        vm_profile_warn(vm, VM_WARN_ARRAY_RANGE,
                                        "lectura de %s[%d] fuera de rango devuelve 0 (en todas las plataformas)",
                                        b < vm->header.variable_count ? vm->header.variables[b].name : "?", R[c]);
                    }
#endif
                }
#endif
                break;
            case OP_ARRAY_STORE:
#if MACONDO_ARRAY_CELLS > 0
                if (b < NUM_REGS && c < NUM_REGS) {
                    int index = vm_array_index(vm, a, R[b]);
                    if (index >= 0) vm->array_cells[index] = R[c];
#if VM_HAS_PROFILE
                    else if (vm->profile.enabled) {
                        vm->profile.array_faults++;
                        vm_profile_warn(vm, VM_WARN_ARRAY_RANGE,
                                        "escritura en %s[%d] fuera de rango se descarta (en todas las plataformas)",
                                        a < vm->header.variable_count ? vm->header.variables[a].name : "?", R[b]);
                    }
#endif
                }
#endif
                break;
            case OP_MUL: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = (int16_t)((int32_t)R[b] * R[c]); break;
            case OP_DIV: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[c] ? (int16_t)((int32_t)R[b] / R[c]) : 0; break;
            case OP_MOD: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[c] ? (int16_t)((int32_t)R[b] % R[c]) : 0; break;
            case OP_BIT_AND: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[b] & R[c]; break;
            case OP_BIT_OR: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[b] | R[c]; break;
            case OP_BIT_XOR: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[b] ^ R[c]; break;
            case OP_SHL: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = (R[c] >= 0 && R[c] < 16) ? (int16_t)((uint16_t)R[b] << R[c]) : 0; break;
            case OP_SHR: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = (R[c] >= 0 && R[c] < 16) ? (int16_t)((uint16_t)R[b] >> R[c]) : 0; break;
            case OP_CMP_NE: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[b] != R[c]; break;
            case OP_CMP_LE: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[b] <= R[c]; break;
            case OP_CMP_GE: if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS) R[a] = R[b] >= R[c]; break;

            case OP_CMP_LT: R[a] = (R[b] < R[c]) ? 1 : 0; break;
            case OP_CMP_GT: R[a] = (R[b] > R[c]) ? 1 : 0; break;
            case OP_CMP_EQ: R[a] = (R[b] == R[c]) ? 1 : 0; break;

            case OP_JMP:
                if ((uint16_t)imm < vm->header.code_len) ip = (uint16_t)imm;
                break;
            case OP_JMP_FALSE:
                if (a < NUM_REGS && R[a] == 0 && (uint16_t)imm < vm->header.code_len) ip = (uint16_t)imm;
                break;

            case OP_SPAWN:
                /* Spawn runs once per call to avoid recursion from invalid scripts. */
                if (vm->header.entry_ip != 0xFFFF) vm_spawn(vm, a, R[b], R[c]);
                break;

            case OP_DESTROY:
                if (self) self->active = false;
                return;

            case OP_DESTROY_ENTITIES: {
                bool destroy_self = self && self->active && self->type_id == a;
                for (i = 0; i < vm->pool_count; i++)
                    if (vm->pool[i].active && vm->pool[i].type_id == a)
                        vm->pool[i].active = false;
                if (destroy_self) return;
                break;
            }

            case OP_DESTROY_ALL:
                for (i = 0; i < vm->pool_count; i++) vm->pool[i].active = false;
                vm->pool_count = 0;
                if (self) return;
                break;

            case OP_CLEAR_SCENE:
                for (i = 0; i < vm->pool_count; i++)
                    if (&vm->pool[i] != self) vm->pool[i].active = false;
                vm->tilemap_enabled = false;
                vm->platform_level = 0;
                vm->map_active = false;
                vm->has_tiled_dirty = true;
                vm_overlay_clear(vm); /* maco_clear_scene -> maco_overlay_clear */
                vm->background_id = 0;
                for (i = 0; i < VM_BACKGROUND_LAYERS; i++) vm->background_ids[i] = 0;
                vm->background_count = 0;
                vm->frame_draw_count = 0;
#if MACONDO_ARRAY_CELLS > 0
                vm->frame_sprite_count = 0;
#endif
                vm->frame_sprite_ex_count = 0;
                if (vm->scroll_active) hal_scroll_stop();
                vm->scroll_active = false;
                vm->scroll_type = 0;
                hal_clear_background();
#ifdef MACONDO_HAS_VIDEO
                hal_stop_video(0);
#endif
                hal_stop_sound_effects();
                break;

            case OP_SET_TILEMAP: {
                uint8_t map_index = 0;
                for (i = 0; i < vm->header.asset_count; i++) {
                    const AssetEntry* asset = &vm->header.assets[i];
                    if (asset->type != ASSET_TILED) continue;
                    if (asset->id == a && vm_resource_ready(vm, a, ASSET_TILED)) {
                        vm->platform_level = map_index;
                        vm->tilemap_enabled = true;
                        vm->has_tiled_dirty = true;
                        break;
                    }
                    map_index++;
                }
                break;
            }
            case OP_CLEAR_TILEMAP:
                vm->tilemap_enabled = false;
                vm->platform_level = 0;
                vm->has_tiled_dirty = true;
                break;
            case OP_CLEAR_BACKGROUND:
                vm->background_id = 0;
                for (i = 0; i < VM_BACKGROUND_LAYERS; i++) vm->background_ids[i] = 0;
                vm->background_count = 0;
                hal_clear_background();
                break;
            case OP_STOP_SOUND_EFFECTS:
                hal_stop_sound_effects();
                break;
            case OP_STOP_MUSIC:
                hal_stop_music();
                break;
            case OP_LOAD_RESOURCE: {
                int16_t index = vm_resource_index(vm, a, b);
                if (index >= 0 && !(vm->resource_loaded[index >> 3] & (1u << (index & 7)))) {
                    const AssetEntry* asset = &vm->header.assets[index];
                    if (hal_load_resource(a, b, asset->path)) {
                        vm->resource_loaded[index >> 3] |= (uint8_t)(1u << (index & 7));
                        if (b == ASSET_SPRITE) vm->sprite_ready_dirty = true;
                        if (b == ASSET_TILED) vm->has_tiled_dirty = true;
                    }
                }
                break;
            }
            case OP_RESOURCE_READY: {
                int16_t index = vm_resource_index(vm, c, b);
                if (a < NUM_REGS)
                    R[a] = index >= 0 && (vm->resource_loaded[index >> 3] & (1u << (index & 7))) ? 1 : 0;
                break;
            }
            case OP_UNLOAD_RESOURCE: {
                int16_t index = vm_resource_index(vm, a, b);
                if (index >= 0 && (vm->resource_loaded[index >> 3] & (1u << (index & 7)))) {
                    hal_unload_resource(a, b);
                    vm->resource_loaded[index >> 3] &= (uint8_t)~(1u << (index & 7));
                    if (b == ASSET_SPRITE) vm->sprite_ready_dirty = true;
                    if (b == ASSET_TILED) vm->has_tiled_dirty = true;
                    if (b == ASSET_SPRITE && vm->background_id == a) {
                        vm->background_id = 0;
                        for (int layer = 0; layer < VM_BACKGROUND_LAYERS; layer++)
                            if (vm->background_ids[layer] == a) vm->background_ids[layer] = 0;
                        hal_clear_background();
                    }
                    if (vm->scroll_active && vm->scroll_type == b) {
                        hal_scroll_stop();
                        vm->scroll_active = false;
                    }
                }
                break;
            }

            case OP_COLLISION: {
                R[a] = 0;
                if (self) {
                    int16_t sx = self->props[PROP_X];
                    int16_t sy = self->props[PROP_Y];
                    for (i = 0; i < vm->pool_count; i++) {
                        Entity* other = &vm->pool[i];
                        if (other->active && other->type_id == b && other != self) {
                            if ((uint16_t)(int16_t)(sx - other->props[PROP_X] + 13) < 27u &&
                                (uint16_t)(int16_t)(sy - other->props[PROP_Y] + 13) < 27u) {
                                R[a] = 1;
                                break;
                            }
                        }
                    }
                }
                break;
            }

            case OP_ADD_SCORE:
                vm->score += R[a];
                break;

            case OP_PLAY_SOUND:
                if (vm_resource_ready(vm, a, ASSET_SOUND)) hal_play_sound(a);
                break;

            case OP_PLAY_MUSIC:
                if (vm_resource_ready(vm, a, ASSET_MUSIC)) hal_play_music(a);
                break;

            case OP_PLAY_VIDEO:
#ifdef MACONDO_HAS_VIDEO
                if (vm_resource_ready(vm, a, ASSET_VIDEO)) hal_play_video(a, b);
#endif
                break;

            case OP_PAUSE_VIDEO:
#ifdef MACONDO_HAS_VIDEO
                if (vm_resource_ready(vm, a, ASSET_VIDEO)) hal_pause_video(a);
#endif
                break;

            case OP_STOP_VIDEO:
#ifdef MACONDO_HAS_VIDEO
                hal_stop_video(a);
#endif
                break;

            case OP_PLAY_SOUND_HANDLE:
            case OP_PLAY_MUSIC_HANDLE:
                vm_audio_play_handle(vm, op, a, b);
                break;

            case OP_STOP_SOUND_HANDLE:
            case OP_PAUSE_SOUND_HANDLE:
            case OP_STOP_MUSIC_HANDLE:
            case OP_PAUSE_MUSIC_HANDLE:
                vm_audio_control_handle(vm, op, a);
                break;

            case OP_BENCHMARK_METRICS:
                vm_benchmark_metrics(vm, a, b, c);
                break;

            case OP_SET_RENDER_MODE:
                if (a < NUM_REGS) hal_set_render_mode((uint8_t)R[a]);
                break;

            case OP_RENDER_INFO:
                if (b == RENDER_INFO_SPRITE_LIMIT) vm_store_integer(vm, a, vm_sprite_limit());
                else if (b == RENDER_INFO_CULLED) vm_store_integer(vm, a, vm->culled_sprites);
                else if (b == RENDER_INFO_MODE) vm_store_integer(vm, a, hal_render_mode());
                else if (b == RENDER_INFO_FREE_ENTITIES) {
                    /* Slots spawn can still fill: MACO_MAX_ENTITIES of the
                       simulated target, the whole pool on desktop. */
                    int32_t limit = MAX_ENTITIES, used = 0;
                    uint16_t k;
#if VM_HAS_PROFILE
                    if (vm->profile.enabled && vm->profile.max_entities < limit) limit = vm->profile.max_entities;
#endif
                    for (k = 0; k < vm->pool_count; k++) if (vm->pool[k].active) used++;
                    vm_store_integer(vm, a, limit > used ? limit - used : 0);
                }
                break;

            case OP_START_SCROLL:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_SCROLL, VM_WARN_SCROLL, "start_scroll");
                if (c + 1 < NUM_REGS && vm_resource_ready(vm, b, a)) {
                    int16_t source = -1;
                    if (a == ASSET_SPRITE) source = b;
                    else if (a == ASSET_TILED) source = vm_tiled_map_index(vm, b);
                    if (source >= 0) {
                        hal_scroll_start(a, (uint16_t)source, R[c], R[c + 1]);
                        vm->scroll_active = true;
                        vm->scroll_type = a;
                    }
                }
                break;

            case OP_STOP_SCROLL:
                if (vm->scroll_active) hal_scroll_stop();
                vm->scroll_active = false;
                vm->scroll_type = 0;
                break;

            case OP_DRAW_BACKGROUND:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_BACKGROUND, VM_WARN_BACKGROUND, "draw_background");
                vm->background_id = a;
                vm->background_ids[0] = a;
                if (vm->background_count < 1) vm->background_count = 1;
                break;

            case OP_DRAW_BACKGROUND_LAYER:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_BACKGROUND, VM_WARN_BACKGROUND, "draw_background_layer");
                if (b < VM_BACKGROUND_LAYERS) {
                    vm->background_ids[b] = a;
                    if ((uint8_t)(b + 1) > vm->background_count)
                        vm->background_count = (uint8_t)(b + 1);
                    if (!b) vm->background_id = a;
                }
                break;

            case OP_SET_FADE_COLOR:
                hal_set_fade_color((uint8_t)R[a], (uint8_t)R[b], (uint8_t)R[c]);
                break;

            case OP_FADE_IN:
                hal_fade_in((uint16_t)imm);
                break;

            case OP_FADE_OUT:
                hal_fade_out((uint16_t)imm);
                break;

            case OP_SAVE_VAR:
                /* Consoles without persistence compile save/restore to no-ops:
                   the value only lives in RAM until power-off. */
                if (VM_PROFILE_DEGRADED(vm, VM_FEATURE_SAVE, VM_WARN_SAVE,
                        "save_var no persiste en este destino (solo RAM): el record se pierde al apagar"))
                    break;
                vm_save_variable(vm, a);
                break;

            case OP_RESTORE_VAR:
                if (VM_PROFILE_DEGRADED(vm, VM_FEATURE_SAVE, VM_WARN_SAVE,
                        "restore_var no lee nada en este destino (solo RAM): el record se pierde al apagar"))
                    break;
                vm_restore_variable(vm, a);
                break;

            case OP_SET_STRING:
                if (a < vm->header.variable_count && b < vm->header.text_count &&
                    vm->header.variables[a].type == VAR_STRING) {
                    strncpy(vm->header.variables[a].value.string, vm->header.texts[b].text,
                            MAX_TEXT_LENGTH - 1);
                    vm->header.variables[a].value.string[MAX_TEXT_LENGTH - 1] = '\0';
                }
                break;

            case OP_COPY_VAR:
                if (a < vm->header.variable_count && b < vm->header.variable_count &&
                    vm->header.variables[a].type == vm->header.variables[b].type)
                    memcpy(&vm->header.variables[a].value, &vm->header.variables[b].value,
                           sizeof(vm->header.variables[a].value));
                break;

            case OP_RANDOM_SEED:
                if (a < NUM_REGS) {
                    vm->random_state = (uint16_t)((uint16_t)vm->random_state ^ (uint16_t)((uint16_t)R[a] * 0x9E37u));
                    if (!vm->random_state) vm->random_state = 1;
                }
                break;

            case OP_RANDOM_PROP:
                if (self && a < PROP_COUNT) {
                    self->props[a] = (int16_t)vm_random_range(vm, R[b], R[c]);
                }
                break;

            case OP_RESPAWN_COLLISION:
                /* Retired opcode: rebuild old games. Collision/respawn logic
                 * must be an explicit script function, not VM game behaviour. */
                return;

            case OP_SET_FONT:
                if (vm_resource_ready(vm, a, ASSET_FONT)) hal_set_font(a);
                break;

            case OP_SET_TEXT_COLOR:
                hal_set_text_color(a);
                break;

            case OP_DRAW_TEXT:
                queue_frame_draw(vm, HUD_DRAW_TEXT, a, R[b], R[c]);
                break;
            case OP_DRAW_SPRITE:
            case OP_DRAW_SPRITE_WORLD:
#if MACONDO_ARRAY_CELLS > 0
                if (a < NUM_REGS && b < NUM_REGS && c < NUM_REGS &&
                    R[a] > 0 && R[a] <= 255 && vm->frame_sprite_count < MAX_FRAME_DRAWS) {
                    VmFrameDraw* draw = &vm->frame_sprites[vm->frame_sprite_count++];
                    draw->id = (uint8_t)R[a]; draw->x = R[b]; draw->y = R[c];
                    draw->world = (uint8_t)(op == OP_DRAW_SPRITE_WORLD);
                }
#endif
                break;

            case OP_INCREMENT_SCORE:
                vm->score += R[a];
                break;

            case OP_LOAD_VAR:
                if (b < vm->header.variable_count) {
                    VariableEntry* var = &vm->header.variables[b];
                    if (var->type == VAR_INT) R[a] = (int16_t)var->value.integer;
                    else if (var->type == VAR_LONG) R[a] = (int16_t)var->value.long_integer;
#ifndef MACONDO_PVS
                    else if (var->type == VAR_FLOAT) R[a] = (int16_t)(var->value.floating * 100.0f);
                    else if (var->type == VAR_DOUBLE) R[a] = (int16_t)(var->value.double_value * 100.0);
#endif
                }
                break;

            case OP_STORE_VAR:
                if (a < vm->header.variable_count) {
                    VariableEntry* var = &vm->header.variables[a];
                    if (var->type == VAR_INT) var->value.integer = R[b];
                    else if (var->type == VAR_LONG) var->value.long_integer = R[b];
#ifndef MACONDO_PVS
                    else if (var->type == VAR_FLOAT) var->value.floating = (float)R[b] / 100.0f;
                    else if (var->type == VAR_DOUBLE) var->value.double_value = (double)R[b] / 100.0;
#endif
                }
                break;

            case OP_DRAW_VAR: {
                queue_frame_draw(vm, HUD_DRAW_VAR, a, R[b], R[c]);
                if (vm->frame_draw_count > 0 && a < vm->header.variable_count) {
                    VariableEntry* var = &vm->header.variables[a];
                    VmFrameDraw* draw = &vm->frame_draws[vm->frame_draw_count - 1];
                    if (var->type == VAR_INT) {
                        draw->snapshot = var->value.integer;
                        draw->has_snapshot = 1;
                    } else if (var->type == VAR_LONG) {
                        draw->snapshot = (int32_t)var->value.long_integer;
                        draw->has_snapshot = 1;
                    }
                }
                break;
            }

            case OP_DRAW_SCORE_TEXT:
            case OP_DRAW_SCORE:
                vm_draw_score(vm->score, R[b], R[c]);
                break;

            case OP_MOVE_LEFT:
                if (self && hal_key_down((HalKey)b))
                    self->props[PROP_X] = vm_clamp_x(vm, (int16_t)(self->props[PROP_X] - (int8_t)c));
                break;

            case OP_MOVE_RIGHT:
                if (self && hal_key_down((HalKey)b))
                    self->props[PROP_X] = vm_clamp_x(vm, (int16_t)(self->props[PROP_X] + (int8_t)c));
                break;

            case OP_MOVE_BY_V0:
                if (self) self->props[PROP_X] = vm_clamp_x(vm, (int16_t)(self->props[PROP_X] + self->props[PROP_V0]));
                break;

            case OP_SET_POSITION:
                if (self && b < NUM_REGS && c < NUM_REGS) {
                    self->props[PROP_X] = vm_clamp_x(vm, R[b]);
                    self->props[PROP_Y] = vm_clamp_y(R[c]);
                }
                break;

#ifdef MACONDO_NATIVE_PLUGINS
            case OP_NATIVE_SYMBOL:
                if (a < NUM_REGS && b < MAX_NATIVE_SYMBOLS && c < NUM_REGS - 1 && vm->native_symbols[b].call) {
                    VmNativeSymbol* symbol = &vm->native_symbols[b];
                    R[a] = symbol->call(symbol->state, R[c], R[c + 1]);
                }
                break;
            case OP_NATIVE_CALL:
                if (a < MAX_NATIVE_LIBRARIES && c < NUM_REGS && vm->native_libraries[a].api) {
                    VmNativeLibrary* lib = &vm->native_libraries[a];
                    R[c] = lib->api->call(lib->state, b, R[1], R[2]);
                }
                break;
#endif
            case OP_MATH:
                if (a < NUM_REGS && c < NUM_REGS) {
                    int16_t second = c + 1 < NUM_REGS ? R[c + 1] : 0;
                    int16_t third = c + 2 < NUM_REGS ? R[c + 2] : 0;
                    R[a] = vm_math_apply(b, R[c], second, third);
                }
                break;

            case OP_STRING_SUB:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_sub");
                if (c + 1 < NUM_REGS) {
                    const char* source = vm_string_source(vm, b);
                    size_t length = strlen(source);
                    size_t start = R[c] > 0 ? (size_t)R[c] : 0;
                    if (start > length) start = length;
                    vm_store_string(vm_string_destination(vm, a), source + start,
                                    (size_t)(R[c + 1] > 0 ? R[c + 1] : 0));
                }
                break;

            case OP_STRING_LEN: {
                const char* text = vm_string_source(vm, b);
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_len");
                vm_store_integer(vm, a, (int32_t)strlen(text));
                break;
            }

            case OP_STRING_FIND:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_find");
                vm_store_integer(vm, a, vm_find_text(vm_string_source(vm, b), vm_string_source(vm, c)));
                break;

            case OP_STRING_TONUM:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_tonum");
                vm_store_integer(vm, a, vm_parse_decimal(vm_string_source(vm, b)));
                break;

            case OP_STRING_TOSTR: {
                char* destination = vm_string_destination(vm, a);
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_tostr");
                if (destination && c < NUM_REGS) {
                    size_t length = 0;
                    destination[0] = '\0';
                    append_integer(destination, MAX_TEXT_LENGTH, &length, R[c]);
                }
                break;
            }

            case OP_STRING_SPLIT: {
                const char* text = vm_string_source(vm, b);
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_split");
                const char* separator = vm_string_source(vm, c);
                char* destination = vm_string_destination(vm, a);
                int wanted = R[1];
                int field;
                size_t separator_length = separator ? strlen(separator) : 0;
                const char* start = text;
                int end;
                if (!destination) break;
                if (!separator_length) { vm_store_string(destination, text, MAX_TEXT_LENGTH); break; }
                for (field = 0; field < wanted; field++) {
                    int found = vm_find_text(start, separator);
                    if (found < 0) { start += strlen(start); break; }
                    start += found + separator_length;
                }
                end = vm_find_text(start, separator);
                vm_store_string(destination, start, end < 0 ? MAX_TEXT_LENGTH : (size_t)end);
                break;
            }

            case OP_STRING_FORMAT: {
                char* destination = vm_string_destination(vm, a);
                VM_PROFILE_REJECTED(vm, VM_FEATURE_STRINGS, VM_WARN_STRINGS, "str_format");
                if (destination && c < NUM_REGS)
                    vm_format_value(destination, MAX_TEXT_LENGTH, vm_string_source(vm, b), R[c],
                                    c + 1 < NUM_REGS ? R[c + 1] : 0, (a & 0x80) != 0);
                break;
            }

#if VM_HAS_SCRIPT_MAPS
            case OP_MAP_CREATE:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_SCRIPT_MAP, VM_WARN_SCRIPT_MAP, "map_create");
                vm_map_create(vm, R[1], R[2], R[3]);
                break;
            case OP_MAP_GENERATE:
                VM_PROFILE_REJECTED(vm, VM_FEATURE_SCRIPT_MAP, VM_WARN_SCRIPT_MAP, "map_generate");
                vm_map_generate(vm, R[1], R[2], R[3], R[4], R[5]);
                break;
            case OP_MAP_FILL:
                if (vm->map_active) {
                    int cell;
                    for (cell = 0; cell < vm->map_width * vm->map_height; cell++)
                        vm->map_cells[cell] = (uint16_t)(R[1] & 0xffff);
                }
                break;
            /* Without map_create() the edits patch the active Tiled level, as
               the native overlay runtime of the 8-bit ports does. */
            case OP_MAP_SET: {
                if (!vm->map_width) { vm_overlay_set(vm, R[1], R[2], 0, R[3]); break; }
                int index = vm_map_index(vm, R[1], R[2]);
                if (index >= 0) vm->map_cells[index] = (uint16_t)(R[3] & 0xffff);
                break;
            }
            case OP_MAP_SET_SOLID: {
                if (!vm->map_width) { vm_overlay_set(vm, R[1], R[2], 1, R[3]); break; }
                int index = vm_map_index(vm, R[1], R[2]);
                if (index >= 0) vm->map_solid[index] = R[3] ? 1 : 0;
                break;
            }
            case OP_MAP_GET: {
                if (b + 1 >= NUM_REGS) break;
                if (!vm->map_width) { vm_store_integer(vm, a, vm_overlay_get(vm, R[b], R[b + 1], 0)); break; }
                int index = vm_map_index(vm, R[b], R[b + 1]);
                vm_store_integer(vm, a, index < 0 ? 0 : vm->map_cells[index]);
                break;
            }
            case OP_MAP_INFO:
                if (!vm->map_width) { vm_store_integer(vm, a, b == 0 ? 40 : 15); break; }
                vm_store_integer(vm, a, b == 0 ? vm->map_width : vm->map_height);
                break;
            case OP_MAP_EVENT_SET: {
                if (!vm->map_width) { vm_overlay_set(vm, R[1], R[2], 2, R[3]); break; }
                int index = vm_map_index(vm, R[1], R[2]);
                if (index >= 0) vm->map_events[index] = (uint8_t)(R[3] & 0xff);
                break;
            }
            case OP_MAP_EVENT_GET: {
                if (b + 1 >= NUM_REGS) break;
                if (!vm->map_width) { vm_store_integer(vm, a, vm_overlay_get(vm, R[b], R[b + 1], 2)); break; }
                int index = vm_map_index(vm, R[b], R[b + 1]);
                vm_store_integer(vm, a, index < 0 ? 0 : vm->map_events[index]);
                break;
            }
            case OP_MAP_EVENT_AT: {
                if (b + 1 >= NUM_REGS) break;
                if (!vm->map_width) {
                    vm_store_integer(vm, a, vm_overlay_get(vm, (int16_t)(R[b] / 16), (int16_t)(R[b + 1] / 16), 2));
                    break;
                }
                int index = vm_map_index(vm, R[b] / 16, R[b + 1] / 16);
                vm_store_integer(vm, a, index < 0 ? 0 : vm->map_events[index]);
                break;
            }
            case OP_MAP_SOLID_AT: {
                if (b + 1 >= NUM_REGS) break;
                if (vm->map_active) {
                    int index = vm_map_index(vm, R[b] / 16, R[b + 1] / 16);
                    vm_store_integer(vm, a, index < 0 ? 1 : vm->map_solid[index]);
                } else {
                    /* Native maco_map_solid_at: overlay patch, then a read-only
                       query of the active Tiled level (platform solid table). */
                    vm_store_integer(vm, a, vm_platform_solid(vm, R[b], R[b + 1]) ? 1 : 0);
                }
                break;
            }
            case OP_MAP_ENABLE:
                if (!vm->map_width) {   /* overlay mode: show the patches */
#if VM_HAS_PROFILE
                    vm->overlay.active = true;
#endif
                    vm->tilemap_enabled = true;
                    vm->has_tiled_dirty = true;
                    break;
                }
                vm->map_active = true;
                vm->tilemap_enabled = true;
                vm->has_tiled_dirty = true;
                break;
            case OP_MAP_DISABLE:
                /* Native maco_map_disable hides the script map (or the overlay
                   patches) but keeps the Tiled level enabled. */
                if (!vm->map_width) {
#if VM_HAS_PROFILE
                    vm->overlay.active = false;
#endif
                    break;
                }
                vm->map_active = false;
                vm->has_tiled_dirty = true;
                break;
            case OP_MAP_CLEAR_EVENTS: {
                int cell;
#if VM_HAS_PROFILE
                for (cell = 0; cell < vm->overlay.count; cell++) vm->overlay.event[cell] = 0;
#endif
                for (cell = 0; cell < vm->map_width * vm->map_height; cell++)
                    vm->map_events[cell] = 0;
                break;
            }
#endif

            case OP_DRAW_STRING:
                queue_frame_draw(vm, HUD_DRAW_STRING, a, R[b], R[c]);
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                if (vm->frame_draw_count > 0 && a < vm->header.variable_count &&
                    vm->header.variables[a].type == VAR_STRING) {
                    VmFrameDraw* draw = &vm->frame_draws[vm->frame_draw_count - 1];
                    strncpy(draw->text_snapshot, vm->header.variables[a].value.string, sizeof(draw->text_snapshot) - 1);
                    draw->text_snapshot[sizeof(draw->text_snapshot) - 1] = '\0';
                    draw->has_snapshot = 1;
                }
#endif
                break;

            case OP_SET_MODE:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                /* The profile fixes the console resolution; set_mode is ignored
                   by targets without the "mode" capability. */
                if (VM_PROFILE_DEGRADED(vm, VM_FEATURE_MODE, VM_WARN_MODE,
                        "set_mode se ignora en este destino: la resolucion es fija"))
                    break;
                if (vm->profile.enabled) break; /* keep the simulated view size */
                if (a < NUM_REGS && b < NUM_REGS) hal_set_mode(R[a], R[b]);
#endif
                break;

            case OP_PLATFORM_PHYSICS:
                vm->platform_native_physics = R[a] != 0;
                break;
            case OP_SET_VIDEO_MODE:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_video_mode((int16_t)R[a]);
#endif
                break;
            case OP_SET_LAYER_SCROLL:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_layer_scroll((uint8_t)R[a], (int16_t)R[b], (int16_t)R[c]);
#endif
                break;
            case OP_SET_LAYER_AFFINE:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_layer_affine((uint8_t)R[1], (int16_t)R[2], (int16_t)R[3],
                                     (int16_t)R[4], (int16_t)R[5], (int16_t)R[6]);
#endif
                break;
            case OP_SET_HDMA_EFFECT:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                if ((uint8_t)R[a] >= 5 && (uint8_t)R[a] <= 7) {
#if MACONDO_ARRAY_CELLS > 0
                    hal_raycast_event((uint8_t)R[a], (int16_t)R[b], (int16_t)R[c],
                                      vm->array_cells, MACONDO_ARRAY_CELLS);
#else
                    hal_raycast_event((uint8_t)R[a], (int16_t)R[b], (int16_t)R[c],
                                      NULL, 0);
#endif
                } else {
                    hal_set_hdma_effect((uint8_t)R[a], (int16_t)R[b], (int16_t)R[c]);
                }
#endif
                break;
            case OP_DRAW_SPRITE_EX:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                /* Events run before hal_begin_frame(); queue the call so it is
                   replayed inside the rendered frame (same as draw_text). */
                if (vm->frame_sprite_ex_count < MAX_FRAME_DRAWS && R[1] > 0) {
                    VmFrameSpriteEx* draw =
                        &vm->frame_sprites_ex[vm->frame_sprite_ex_count++];
                    draw->id = (uint16_t)R[1];
                    draw->x = (int16_t)R[2];
                    draw->y = (int16_t)R[3];
                    draw->flip = (uint8_t)R[4];
                    draw->sx = (int16_t)R[5];
                    draw->sy = (int16_t)R[6];
                    draw->angle = (int16_t)R[7];
                    draw->alpha = (uint8_t)R[8];
                }
#endif
                break;
            case OP_SET_BLEND:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_blend((uint8_t)R[a], (uint8_t)R[b]);
#endif
                break;
            case OP_SET_MOSAIC:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_mosaic((uint8_t)R[a]);
#endif
                break;
            case OP_SET_WINDOW:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_window((int16_t)R[1], (int16_t)R[2], (int16_t)R[3], (int16_t)R[4]);
#endif
                break;
            case OP_SET_REVERB:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_reverb((uint8_t)R[a]);
#endif
                break;
            case OP_SET_AUDIO_PAN:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_set_audio_pan((int16_t)R[a], (int16_t)R[b]);
#endif
                break;
            case OP_MODE7_OPTIONS:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                hal_mode7_set_options((uint8_t)R[a], (uint8_t)R[b], (uint8_t)R[c]);
#endif
                break;
            case OP_MODE7_HORIZON:
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                vm_store_integer(vm, a, hal_mode7_horizon());
#else
                vm_store_integer(vm, a, 84);
#endif
                break;
            case OP_MODE7_PROJECT: {
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                int16_t m7_sx = 0, m7_sy = 0, m7_depth = 0, m7_vis = 0;
                hal_mode7_project((int16_t)R[1], (int16_t)R[2],
                                  &m7_sx, &m7_sy, &m7_depth, &m7_vis);
                R[3] = m7_sx; R[4] = m7_sy; R[5] = m7_depth; R[6] = m7_vis;
#else
                R[3] = 0; R[4] = 0; R[5] = 0; R[6] = 0;
#endif
                break;
            }
            case OP_MODE7_UNPROJECT: {
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
                int16_t m7_wx = 0, m7_wy = 0;
                R[5] = hal_mode7_unproject((int16_t)R[1], (int16_t)R[2], &m7_wx, &m7_wy);
                R[3] = m7_wx; R[4] = m7_wy;
#else
                R[3] = 0; R[4] = 0; R[5] = 0;
#endif
                break;
            }
            case OP_FRAME_DELTA:
                vm_store_integer(vm, a, 1);
                break;
            case OP_MODE7_SUBPX:
                break;

            case OP_CALL:
                if (call_depth >= 16 || (uint16_t)imm >= vm->header.code_len) return;
                call_stack[call_depth++] = ip;
                ip = (uint16_t)imm;
                break;
            case OP_RET:
                if (call_depth) { ip = call_stack[--call_depth]; break; }
                return;
        }
    }
#if VM_HAS_PROFILE
    if (safety > budget) {
        if (vm->profile.enabled) {
            vm_profile_warn(vm, VM_WARN_EVENT_CUT,
                            "un evento supero %d instrucciones y se corto; en consola seguiria ejecutandose "
                            "(y tardaria muchos frames): reparte el trabajo entre frames", budget);
        } else {
            static bool reported;
            if (!reported) {
                reported = true;
                fprintf(stderr, "[VM] Warning: an event exceeded %d instructions and was stopped; "
                        "native console exports do not stop it, so gameplay can differ. "
                        "Split the work across frames.\n", budget);
            }
        }
    }
#endif
}

int16_t vm_spawn(MacondoVM* vm, uint8_t type_id, int16_t x, int16_t y) {
    int i;
    int limit = MAX_ENTITIES;
    if (type_id >= MAX_TYPES || !vm->header.blueprints[type_id].defined) return -1;
#if VM_HAS_PROFILE
    /* Native exports have MACO_MAX_ENTITIES slots and search them in order. */
    if (vm->profile.enabled && vm->profile.max_entities < limit) limit = vm->profile.max_entities;
#endif

    for (i = 0; i < limit; i++) {
        if (!vm->pool[i].active) {
            Entity* e = &vm->pool[i];
            uint16_t generation = (uint16_t)(e->generation + 1u);
            memset(e, 0, sizeof(Entity));
            e->generation = generation;
            e->type_id = type_id;
            e->active = true;
            if ((uint16_t)(i + 1) > vm->pool_count) vm->pool_count = (uint16_t)(i + 1);
            /* Same bounds as maco_spawn: ON_CREATE already sees clamped values. */
            e->props[PROP_X] = vm_clamp_x(vm, x);
            e->props[PROP_Y] = vm_clamp_y(y);
#if VM_HAS_PROFILE
            if (vm->profile.enabled) {
                uint16_t active = 0, k;
                for (k = 0; k < vm->pool_count; k++) if (vm->pool[k].active) active++;
                if (active > vm->profile.peak_entities) vm->profile.peak_entities = active;
            }
#endif
            if (e->props[PROP_GRAPH] == 11 && e->props[PROP_V0] == 0) {
                e->props[PROP_V0] = 1;
            }

            if (vm->spawn_depth < 8) {
                vm->spawn_depth++;
                vm_exec_event(vm, e, vm->header.blueprints[type_id].on_create_ip);
                vm->spawn_depth--;
            }
            return (e->active && e->generation == generation) ? (int16_t)i : -1;
        }
    }
#if VM_HAS_PROFILE
    if (vm->profile.enabled) {
        vm->profile.rejected_spawns++;
        vm_profile_warn(vm, VM_WARN_SPAWN_FULL,
                        "spawn del tipo %u ignorado: las %u entidades del destino estan ocupadas "
                        "(controladores, efectos y balas tambien cuentan)", type_id, limit);
    }
#endif
    return -1;
}

void vm_step_frame(MacondoVM* vm) {
    int i;
#if VM_HAS_PROFILE
    if (vm->profile.enabled) {
        VmProfile* profile = &vm->profile;
        /* Close the previous frame's cost estimate (WORLD counts as frame 1). */
        if (profile->frame_ops > profile->peak_frame_ops) profile->peak_frame_ops = profile->frame_ops;
        if (profile->ops_budget && profile->frame_ops > profile->ops_budget)
            vm_profile_warn(vm, VM_WARN_CPU,
                            "%lu instrucciones de script en un frame (referencia del destino ~%lu): "
                            "en la consola el juego puede ir mas lento que en el escritorio",
                            (unsigned long)profile->frame_ops, (unsigned long)profile->ops_budget);
        profile->frame_ops = 0;
        profile->frame++;
    }
#endif
    vm->frame_draw_count = 0;
#if MACONDO_ARRAY_CELLS > 0
    vm->frame_sprite_count = 0;
#endif
    vm->frame_sprite_ex_count = 0;
    if (!vm->resources_prepared) vm_prepare_resources(vm);
    /* Run the world entry point once before the first frame. */
    if (!vm->world_started) {
        vm->world_started = true;
        vm_exec_event(vm, NULL, vm->header.entry_ip);
    }

    /* Drop trailing inactive slots so every loop scans only live entities. */
    while (vm->pool_count && !vm->pool[vm->pool_count - 1].active) vm->pool_count--;

    bool platform_mode = vm_has_tiled_assets(vm);

    Entity* player = NULL;
    for (i = 0; i < vm->pool_count; i++) {
        if (vm->pool[i].active && vm->pool[i].type_id == 0) {
            player = &vm->pool[i];
            break;
        }
    }

    if (platform_mode && player) {
        int16_t right_edge = vm->map_active ? (int16_t)(vm->map_width * 16 - 8)
                                            : (int16_t)(vm_world_width(vm) - 8);
        if (vm->platform_native_physics) {
            /* Mirrors platform_physics() in src/ports/native/maco_core.c:
               side blocking at x +/- 6, jump/floor probes at x +/- 4 and
               ceiling collision (snap below the tile and cancel vy). */
            int16_t x = player->props[PROP_X];
            int16_t y = player->props[PROP_Y];
            int16_t next_x = x, next_y, vy = player->velocity_y;
            if (hal_key_down(HAL_KEY_LEFT)) next_x = (int16_t)(next_x - 2);
            if (hal_key_down(HAL_KEY_RIGHT)) next_x = (int16_t)(next_x + 2);
            if (next_x < 8) next_x = 8;
            if (next_x > right_edge) next_x = right_edge;
            if (next_x > x && vm_platform_solid(vm, (int16_t)(next_x + 6), y)) next_x = x;
            if (next_x < x && vm_platform_solid(vm, (int16_t)(next_x - 6), y)) next_x = x;
            x = next_x;
            player->props[PROP_X] = x;

            if (hal_key_pressed(HAL_KEY_FIRE) &&
                (vm_platform_solid(vm, (int16_t)(x - 4), (int16_t)(y + 9)) ||
                 vm_platform_solid(vm, (int16_t)(x + 4), (int16_t)(y + 9))))
                vy = -10;
            if (vy < 8) vy++;
            next_y = (int16_t)(y + vy);
            if (vy < 0 &&
                (vm_platform_solid(vm, (int16_t)(x - 4), (int16_t)(next_y - 8)) ||
                 vm_platform_solid(vm, (int16_t)(x + 4), (int16_t)(next_y - 8)))) {
                next_y = (int16_t)(((next_y - 8) & ~15) + 24);
                vy = 0;
            } else if (vy >= 0 &&
                       (vm_platform_solid(vm, (int16_t)(x - 4), (int16_t)(next_y + 8)) ||
                        vm_platform_solid(vm, (int16_t)(x + 4), (int16_t)(next_y + 8)))) {
                next_y = (int16_t)(((next_y + 8) & ~15) - 8);
                vy = 0;
            }
            player->velocity_y = vy;
            player->props[PROP_Y] = next_y;
            if (next_y > 240) {
                player->props[PROP_X] = 32;
                player->props[PROP_Y] = 200;
                player->velocity_y = 0;
            }
        } else {
#ifdef MACONDO_PVS
            if (hal_key_down(HAL_KEY_LEFT)) player->props[PROP_X] -= 4;
            if (hal_key_down(HAL_KEY_RIGHT)) player->props[PROP_X] += 4;
#else
            if (hal_key_down(HAL_KEY_LEFT)) player->props[PROP_X] -= 2;
            if (hal_key_down(HAL_KEY_RIGHT)) player->props[PROP_X] += 2;
#endif
            if (player->props[PROP_X] < 8) player->props[PROP_X] = 8;
            if (player->props[PROP_X] > right_edge) player->props[PROP_X] = right_edge;

            if (hal_key_pressed(HAL_KEY_FIRE) &&
                vm_platform_solid(vm, player->props[PROP_X], (int16_t)(player->props[PROP_Y] + 9)))
                player->velocity_y = -10;
            if (player->velocity_y < 8) player->velocity_y++;

            int16_t next_y = (int16_t)(player->props[PROP_Y] + player->velocity_y);
            if (player->velocity_y >= 0 &&
                (vm_platform_solid(vm, (int16_t)(player->props[PROP_X] - 4), (int16_t)(next_y + 8)) ||
                 vm_platform_solid(vm, (int16_t)(player->props[PROP_X] + 4), (int16_t)(next_y + 8)))) {
                next_y = (int16_t)(((next_y + 8) / 16) * 16 - 8);
                player->velocity_y = 0;
            }
            player->props[PROP_Y] = next_y;
            if (player->props[PROP_Y] > 240) {
                player->props[PROP_X] = 32;
                player->props[PROP_Y] = 200;
                player->velocity_y = 0;
            }
        }

        if ((vm->platform_native_physics || !vm->map_active) &&
            player->props[PROP_X] >= right_edge) {
            /* Same as the native change_level(): wrap at the number of
               declared Tiled maps (MACO_MAP_COUNT), not at a fixed two. */
            uint16_t k, map_count = 0;
            for (k = 0; k < vm->header.asset_count && k < MAX_ASSETS; k++)
                if (vm->header.assets[k].type == ASSET_TILED) map_count++;
            vm->platform_level = (uint8_t)(vm->platform_level + 1u);
            if (vm->platform_level >= map_count) vm->platform_level = 0;
            vm->has_tiled_dirty = true;
            player->props[PROP_X] = 32;
            player->props[PROP_Y] = 200;
            player->velocity_y = 0;
            int enemy_slot = 0, coin_slot;
            static const int16_t enemy_positions[2][2] = {{190, 420}, {160, 430}};
            static const int16_t coin_positions[2][3][2] = {
                {{112,200},{300,136},{520,200}},
                {{96,200},{256,120},{500,136}}
            };
            for (i = 0; i < vm->pool_count; i++) {
                Entity* e = &vm->pool[i];
                if (!e->active || e == player) continue;
                if (e->type_id == 1) {
                    int slot = enemy_slot++ % 2;
                    e->props[PROP_X] = enemy_positions[vm->platform_level][slot];
                    e->props[PROP_Y] = 200;
                    e->props[PROP_V0] = slot ? -1 : 1;
                } else if (e->type_id == 2) {
                    e->active = false;
                }
            }
            /* Collected coins are inactive, so recreate all three on the new level. */
            for (coin_slot = 0; coin_slot < 3; coin_slot++)
                vm_spawn(vm, 2, coin_positions[vm->platform_level][coin_slot][0],
                         coin_positions[vm->platform_level][coin_slot][1]);
        }

        for (i = 0; i < vm->pool_count; i++) {
            Entity* e = &vm->pool[i];
            if (!e->active || e == player) continue;
            if (e->type_id == 1) {
                if (!e->props[PROP_V0]) e->props[PROP_V0] = 1;
#ifdef MACONDO_PVS
                e->props[PROP_X] += e->props[PROP_V0] * (vm->platform_native_physics ? 1 : 2);
#else
                e->props[PROP_X] += e->props[PROP_V0];
#endif
                if (e->props[PROP_X] < 48) e->props[PROP_V0] = 1;
                if (e->props[PROP_X] > 600) e->props[PROP_V0] = -1;
                /* Player scripts handle collision and game-over state. */
            } else if (e->type_id == 2) {
                uint16_t update_ip = vm->header.blueprints[e->type_id].on_update_ip;
                vm_exec_event(vm, e, update_ip);
            }
        }
    }

    for (i = 0; i < vm->pool_count; i++) {
        Entity* e = &vm->pool[i];
        if (e->active) {
            /* Positions are clamped on every write (spawn, SET_PROP,
               SET_POSITION, MOVE_*), exactly like the native runtime. A
               per-frame clamp here used the map state from the start of the
               frame and cut entities spawned right after set_tilemap() to the
               320-pixel screen, which the consoles never do. */

            /* Platform movement/collision stays in the controller above, while
               player and enemy scripts still run for visual animation/state. Coins
               already execute their script in the platform collision loop. */
            if (!(platform_mode && vm->tilemap_enabled && player && player->active &&
                  player->type_id == 0 && e->type_id == 2)) {
                uint16_t upd_ip = vm->header.blueprints[e->type_id].on_update_ip;
                vm_exec_event(vm, e, upd_ip);
            }
        }
    }
}

static bool vm_has_tiled_assets(MacondoVM* vm) {
    uint16_t i;
    uint8_t map_index = 0;
    if (!vm->has_tiled_dirty) return vm->has_tiled_cached;
    vm->has_tiled_dirty = false;
    if (!vm->tilemap_enabled) { vm->has_tiled_cached = false; return false; }
    if (vm->map_active) { vm->has_tiled_cached = true; return true; }
    for (i = 0; i < vm->header.asset_count; i++) {
        if (vm->header.assets[i].type != ASSET_TILED) continue;
        if (map_index++ == vm->platform_level) {
            vm->has_tiled_cached = vm_resource_ready(vm, vm->header.assets[i].id, ASSET_TILED);
            return vm->has_tiled_cached;
        }
    }
    vm->has_tiled_cached = false;
    return false;
}

/* Logical viewport: 320x240 on desktop, MACO_VIEW_W/H of the simulated target. */
static int16_t vm_view_w(const MacondoVM* vm) {
#if VM_HAS_PROFILE
    if (vm->profile.enabled) return vm->profile.view_w;
#else
    (void)vm;
#endif
    return 320;
}

static int16_t vm_view_h(const MacondoVM* vm) {
#if VM_HAS_PROFILE
    if (vm->profile.enabled) return vm->profile.view_h;
#else
    (void)vm;
#endif
    return 240;
}

static int16_t vm_cam_y(const MacondoVM* vm) {
#if VM_HAS_PROFILE
    if (vm->profile.enabled) return vm->profile.cam_y;
#else
    (void)vm;
#endif
    return 0;
}

static int16_t vm_get_scroll_x(MacondoVM* vm) {
    int i;
    int16_t view_w = vm_view_w(vm);
    for (i = 0; i < vm->pool_count; i++) {
        Entity* entity = &vm->pool[i];
        if (entity->active && entity->type_id == 0) {
            int16_t scroll = (int16_t)(entity->props[PROP_X] - view_w / 2);
            /* Same camera as the native render_frame: the 640-pixel world
               scrolls by the target's own view width. */
            int16_t maximum = vm->map_active ? (int16_t)(vm->map_width * 16 - view_w) : (int16_t)(vm_world_width(vm) - view_w);
            if (maximum < 0) maximum = 0;
            if (scroll < 0) scroll = 0;
            if (scroll > maximum) scroll = maximum;
            return scroll;
        }
    }
    return 0;
}

/* Screen-space culling bounds: sprites are centred, so allow half of the
   largest supported sprite (64 px) outside the 320x240 virtual screen. */
#define VM_CULL_MARGIN 32
#define VM_SCREEN_WIDTH 320
#define VM_SCREEN_HEIGHT 240

/* Resolve resource readiness only when resource state changes instead of
   scanning the asset table for every entity or every frame. */
static void vm_cache_sprite_ready(MacondoVM* vm) {
    uint8_t declared[32];
    uint16_t i;
    if (!vm->sprite_ready_dirty) return;
    vm->sprite_ready_dirty = false;
    memset(declared, 0, sizeof(declared));
    memset(vm->sprite_ready, 0, sizeof(vm->sprite_ready));
    for (i = 0; i < vm->header.asset_count && i < MAX_ASSETS; i++) {
        const AssetEntry* asset = &vm->header.assets[i];
        if (asset->type != ASSET_SPRITE) continue;
        declared[asset->id >> 3] |= (uint8_t)(1u << (asset->id & 7));
        if (vm->resource_loaded[i >> 3] & (1u << (i & 7)))
            vm->sprite_ready[asset->id >> 3] |= (uint8_t)(1u << (asset->id & 7));
    }
    /* Undeclared IDs keep the legacy fallback rendering. */
    for (i = 0; i < 32; i++) vm->sprite_ready[i] |= (uint8_t)~declared[i];
}

#if VM_HAS_PROFILE
/* Scanline sprite budget. Sprites are 16x16 and centred on (x, y); a line is
   counted once per sprite covering it. Hardware drops or flickers the extra
   sprites, so the simulation only reports the overflow. */
static uint8_t vm_profile_line_counts[480];
static uint16_t vm_profile_frame_sprites;

static void vm_profile_begin_sprites(void) {
    memset(vm_profile_line_counts, 0, sizeof(vm_profile_line_counts));
    vm_profile_frame_sprites = 0;
}

static void vm_profile_count_sprite(MacondoVM* vm, int16_t y) {
    VmProfile* profile = &vm->profile;
    int line, top = y - 8, bottom = y + 8;
    vm_profile_frame_sprites++;
    if (vm_profile_frame_sprites > profile->peak_frame_sprites)
        profile->peak_frame_sprites = vm_profile_frame_sprites;
    if (profile->sprites_per_frame && vm_profile_frame_sprites == profile->sprites_per_frame + 1u)
        vm_profile_warn(vm, VM_WARN_SPRITES_FRAME, "%u sprites en un frame; el hardware admite %u",
                        vm_profile_frame_sprites, profile->sprites_per_frame);
    if (top < 0) top = 0;
    if (bottom > profile->view_h) bottom = profile->view_h;
    if (bottom > (int)sizeof(vm_profile_line_counts)) bottom = (int)sizeof(vm_profile_line_counts);
    for (line = top; line < bottom; line++) {
        uint8_t count = ++vm_profile_line_counts[line];
        if (count > profile->peak_line_sprites) profile->peak_line_sprites = count;
        if (profile->sprites_per_line && count == profile->sprites_per_line + 1u)
            vm_profile_warn(vm, VM_WARN_SPRITES_LINE,
                            "%u sprites en la linea %d; el hardware muestra %u (los demas parpadean o desaparecen)",
                            count, line, profile->sprites_per_line);
    }
}
#endif

static uint16_t vm_draw_entities(MacondoVM* vm, bool has_tiled, int16_t scroll_x) {
    int i;
    uint16_t limit = hal_max_sprites();
    uint16_t submitted = 0;
    int16_t view_w = vm_view_w(vm), view_h = vm_view_h(vm);
#if VM_HAS_PROFILE
    /* Native render_frame submits at most MACO_MAX_ENTITIES entity sprites. */
    if (vm->profile.enabled) {
        vm_profile_begin_sprites();
        if (vm->profile.max_entities < limit) limit = vm->profile.max_entities;
    }
#endif
    vm_cache_sprite_ready(vm);
    vm->culled_sprites = 0;
    for (i = 0; i < vm->pool_count; i++) {
        Entity* entity = &vm->pool[i];
        int16_t graph;
        int16_t x;
        int16_t y;
        if (!entity->active) continue;
        graph = entity->props[PROP_GRAPH];
        if (graph <= 0 || graph > 255 ||
            !(vm->sprite_ready[graph >> 3] & (1u << (graph & 7)))) continue;
        x = entity->props[PROP_X];
        y = entity->props[PROP_Y];
        if (has_tiled) {
            x -= scroll_x;
            y = (int16_t)(y - vm_cam_y(vm));
        }
        /* Camera culling: never submit sprites the viewport cannot show. */
        if (x < -VM_CULL_MARGIN || x > view_w + VM_CULL_MARGIN ||
            y < -VM_CULL_MARGIN || y > view_h + VM_CULL_MARGIN) {
            vm->culled_sprites++;
            continue;
        }
#if VM_HAS_PROFILE
        if (vm->profile.enabled && !has_tiled && (x >= view_w || y >= view_h) &&
            x < VM_SCREEN_WIDTH && y < VM_SCREEN_HEIGHT) {
            vm_profile_warn(vm, VM_WARN_OFFSCREEN,
                            "una entidad tipo %u en (%d,%d) se ve en la pantalla 320x240 del escritorio "
                            "pero queda fuera de la vista %dx%d del destino; usa MACONDO_SCREEN_W/H",
                            entity->type_id, x, y, view_w, view_h);
        }
#endif
        if (submitted >= limit) {
            vm->culled_sprites++;
            continue;
        }
#if VM_HAS_PROFILE
        if (vm->profile.enabled) vm_profile_count_sprite(vm, y);
#endif
#ifdef MACONDO_PVS
        /* OAM uses a top-left origin; VM actors use their sprite centre. */
        if (has_tiled && (entity->type_id < 2 || entity->type_id == 2))
            y -= 8;
#endif
        hal_draw_sprite((uint16_t)graph, x, y, (uint8_t)entity->props[PROP_FLIP]);
        submitted++;
        if (vm->benchmark_started && vm->benchmark_draw_calls < 65535u) vm->benchmark_draw_calls++;
    }
    return submitted;
}

static void vm_draw_script_sprites_ex(MacondoVM* vm) {
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
    uint8_t i;
    for (i = 0; i < vm->frame_sprite_ex_count; i++) {
        const VmFrameSpriteEx* draw = &vm->frame_sprites_ex[i];
        hal_draw_sprite_ex(draw->id, draw->x, draw->y, draw->flip,
                           draw->sx, draw->sy, draw->angle, draw->alpha);
        if (vm->benchmark_started && vm->benchmark_draw_calls < 65535u)
            vm->benchmark_draw_calls++;
    }
#else
    (void)vm;
#endif
}

#if MACONDO_ARRAY_CELLS > 0
static void vm_draw_script_sprites(MacondoVM* vm, uint16_t submitted, bool has_tiled,
                                   int16_t scroll_x) {
    uint8_t i;
    uint16_t limit = hal_max_sprites();
    for (i=0; i<vm->frame_sprite_count; i++) {
        VmFrameDraw* draw=&vm->frame_sprites[i];
        int16_t x = draw->x;
        int16_t y = draw->y;
        if (!(vm->sprite_ready[draw->id >> 3] & (1u << (draw->id & 7)))) continue;
        if (draw->world && has_tiled) {
            x = (int16_t)(x - scroll_x);
            y = (int16_t)(y - vm_cam_y(vm));
        }
        if (x < -VM_CULL_MARGIN || x > vm_view_w(vm) + VM_CULL_MARGIN ||
            y < -VM_CULL_MARGIN || y > vm_view_h(vm) + VM_CULL_MARGIN || submitted >= limit) {
            vm->culled_sprites++;
            continue;
        }
#if VM_HAS_PROFILE
        if (vm->profile.enabled) vm_profile_count_sprite(vm, y);
#endif
        hal_draw_sprite(draw->id, x, y, 0);
        submitted++;
        if (vm->benchmark_started && vm->benchmark_draw_calls < 65535u) vm->benchmark_draw_calls++;
    }
}
#endif

static void vm_draw_hud(MacondoVM* vm) {
    uint16_t i;
    for (i = 0; i < vm->header.hud_count; i++) {
        HudEntry* hud = &vm->header.hud[i];
        if (hud->kind == HUD_DRAW_TEXT && hud->id < vm->header.text_count)
            hal_draw_text(vm->header.texts[hud->id].text, hud->x, hud->y, 0);
        else if (hud->kind == HUD_DRAW_VAR && hud->id < vm->header.variable_count) {
            format_variable(vm_render_text, sizeof(vm_render_text), &vm->header.variables[hud->id]);
            hal_draw_text(vm_render_text, hud->x, hud->y, 0);
        } else if (hud->kind == HUD_DRAW_STRING && hud->id < vm->header.variable_count &&
                   vm->header.variables[hud->id].type == VAR_STRING)
            hal_draw_text(vm->header.variables[hud->id].value.string, hud->x, hud->y, 0);
    }
}

static void vm_draw_frame_text(MacondoVM* vm) {
    uint8_t i;
    for (i = 0; i < vm->frame_draw_count; i++) {
        VmFrameDraw* draw = &vm->frame_draws[i];
        if (draw->kind == HUD_DRAW_TEXT && draw->id < vm->header.text_count)
            hal_draw_text(vm->header.texts[draw->id].text, draw->x, draw->y, 0);
        else if (draw->kind == HUD_DRAW_VAR && draw->id < vm->header.variable_count) {
            if (draw->has_snapshot) {
                VariableEntry temp = vm->header.variables[draw->id];
                temp.type = VAR_INT;
                temp.value.integer = (int16_t)draw->snapshot;
                format_variable(vm_render_text, sizeof(vm_render_text), &temp);
            } else {
                format_variable(vm_render_text, sizeof(vm_render_text), &vm->header.variables[draw->id]);
            }
            hal_draw_text(vm_render_text, draw->x, draw->y, 0);
        } else if (draw->kind == HUD_DRAW_STRING && draw->id < vm->header.variable_count &&
                   vm->header.variables[draw->id].type == VAR_STRING) {
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
            hal_draw_text(draw->has_snapshot ? draw->text_snapshot : vm->header.variables[draw->id].value.string,
                          draw->x, draw->y, 0);
#else
            hal_draw_text(vm->header.variables[draw->id].value.string, draw->x, draw->y, 0);
#endif
        }
    }
}

#ifdef MACONDO_PVS
static int32_t vm_named_integer(MacondoVM* vm, const char* name) {
    uint16_t i;
    for (i = 0; i < vm->header.variable_count; i++) {
        VariableEntry* variable = &vm->header.variables[i];
        if (strcmp(variable->name, name) != 0) continue;
        if (variable->type == VAR_INT) return variable->value.integer;
        if (variable->type == VAR_LONG) return variable->value.long_integer;
        return 0;
    }
    return 0;
}

static void vm_draw_snes_text(uint8_t column, uint8_t row, const char* text) {
    int16_t x = (int16_t)column * 10;
    int16_t y = (int16_t)(((uint16_t)row * 120u + 13u) / 14u);
    hal_draw_text(text, x, y, 1);
}

static void vm_draw_snes_overlay(MacondoVM* vm) {
    int16_t state = (int16_t)vm_named_integer(vm, "game_state");
    if (state == 0) {
        vm_draw_snes_text(7, 8, "MACONDO PLATFORMER");
        vm_draw_snes_text(6, 14, "PRESS ENTER TO START");
        vm_draw_snes_text(4, 22, "ARROWS: MOVE  SPACE: JUMP");
    } else if (state == 1) {
        /* The controller's dynamic score variables are drawn through the VM HUD. */
    } else if (state == 2) {
        vm_draw_snes_text(11, 10, "GAME OVER");
        vm_draw_snes_text(7, 15, "PRESS ENTER TO RETURN");
    }
}
#endif

void vm_render_frame(MacondoVM* vm) {
    bool has_tiled;
    int16_t scroll_x;
    hal_begin_frame();
    vm->benchmark_draw_calls = 0;
    /* Bitmap backgrounds (and up to four parallax strips) are selected by the
       script. A bitmap scroll layer replaces the static background everywhere. */
    if (!(vm->scroll_active && vm->scroll_type == ASSET_SPRITE)) {
        uint8_t layer;
        for (layer = 0; layer < vm->background_count && layer < VM_BACKGROUND_LAYERS; ++layer) {
            uint16_t id = vm->background_ids[layer];
            if (id && vm_resource_ready(vm, (uint8_t)id, ASSET_SPRITE))
                hal_draw_background_layer(id, layer);
        }
    }
    if (vm->scroll_active) hal_scroll_draw();
    has_tiled = vm_has_tiled_assets(vm);
    scroll_x = has_tiled ? vm_get_scroll_x(vm) : 0;
#if VM_HAS_SCRIPT_MAPS
    if (vm->map_active)
        hal_script_map_bind(vm->map_cells, vm->map_solid, vm->map_width, vm->map_height);
    else
        hal_script_map_clear();
#else
    hal_script_map_clear();
#endif
#ifdef MACONDO_PVS
    /* SNES OAM priority follows entry order for sprites sharing a priority.
       Write actors first so platform OAM tiles cannot cover their pixels. */
    vm_draw_entities(vm, has_tiled, scroll_x);
    if (has_tiled) hal_draw_tilemap(scroll_x, vm->platform_level);
#else
    if (has_tiled) hal_draw_tilemap(scroll_x, vm->platform_level);
#if MACONDO_ARRAY_CELLS > 0
    vm_draw_script_sprites(vm, vm_draw_entities(vm, has_tiled, scroll_x), has_tiled, scroll_x);
#else
    vm_draw_entities(vm, has_tiled, scroll_x);
#endif
#endif
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
    hal_raycast_present();
#endif
    vm_draw_script_sprites_ex(vm);
    vm_draw_hud(vm);
    vm_draw_frame_text(vm);
#ifdef MACONDO_PVS
    vm_draw_snes_overlay(vm);
#endif
    hal_end_frame();
}
