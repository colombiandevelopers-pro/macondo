/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Virtual Boy save storage in battery-backed cartridge SRAM. GPL-2.0.
 *
 * Cartridge RAM is mapped at 0x06000000 on an 8-bit bus: one byte per even
 * address. The 64 KiB WRAM cannot hold the two 2 KiB buffers of the shared
 * MCS3 codec (common/save.c), so this port stores integer variables directly
 * in SRAM, without a RAM copy:
 *
 *   bytes 0..3   "MCV1"
 *   bytes 4..7   MACONDO_SAVE_ID (little endian)
 *   then 62 records of 8 bytes: name hash (FNV-1a, as save.c), int32 value;
 *   hash 0 or 0xFFFFFFFF = free record.
 *
 * Like save.c, the driver never formats foreign data: it writes only when the
 * header is erased (all 0x00 or all 0xFF) or already belongs to this game.
 * String variables are not persisted on this port. */
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include "../common/save.h"
#include "game_console_save.h"

#define VB_SRAM ((volatile uint8_t *)0x06000000u)
#define VB_RECORDS 62u
#define VB_HEADER 8u

static uint8_t sram_get(unsigned i) { return VB_SRAM[i * 2u]; }
static void sram_put(unsigned i, uint8_t v) { VB_SRAM[i * 2u] = v; }
static uint32_t sram_get32(unsigned i) {
    return sram_get(i) | (uint32_t)sram_get(i + 1) << 8 |
           (uint32_t)sram_get(i + 2) << 16 | (uint32_t)sram_get(i + 3) << 24;
}
static void sram_put32(unsigned i, uint32_t v) {
    sram_put(i, (uint8_t)v); sram_put(i + 1, (uint8_t)(v >> 8));
    sram_put(i + 2, (uint8_t)(v >> 16)); sram_put(i + 3, (uint8_t)(v >> 24));
}

static uint32_t name_hash(const char *name) {
    uint32_t hash = 2166136261u;
    for (unsigned i = 0; i < 32 && name[i]; i++) hash = (hash ^ (uint8_t)name[i]) * 16777619u;
    return hash;
}

static bool header_ours(void) {
    return sram_get(0) == 'M' && sram_get(1) == 'C' && sram_get(2) == 'V' && sram_get(3) == '1' &&
           sram_get32(4) == MACONDO_SAVE_ID;
}

static bool header_erased(void) {
    bool zero = true, ones = true;
    for (unsigned i = 0; i < VB_HEADER; i++) {
        uint8_t b = sram_get(i);
        zero &= b == 0;
        ones &= b == 0xFF;
    }
    return zero || ones;
}

static unsigned find_record(uint32_t key) {
    for (unsigned r = 0; r < VB_RECORDS; r++)
        if (sram_get32(VB_HEADER + r * 8u) == key) return r;
    return VB_RECORDS;
}

/* The generic device interface is unused: this port has its own record store. */
size_t console_storage_capacity(void) { return 0; }
bool console_storage_load(uint8_t *data, size_t size) { (void)data; (void)size; return false; }
bool console_storage_store(const uint8_t *data, size_t size) { (void)data; (void)size; return false; }

bool console_save_variable(const VariableEntry *variable) {
    uint32_t key;
    unsigned r;
    if (!variable || !variable->name[0]) return false;
    if (variable->type != VAR_INT && variable->type != VAR_LONG) return false;
    if (!header_ours()) {
        if (!header_erased()) return false;          /* foreign data: never overwrite */
        for (unsigned i = VB_HEADER; i < VB_HEADER + VB_RECORDS * 8u; i++) sram_put(i, 0);
        sram_put(0, 'M'); sram_put(1, 'C'); sram_put(2, 'V'); sram_put(3, '1');
        sram_put32(4, MACONDO_SAVE_ID);
    }
    key = name_hash(variable->name);
    if (!key || key == 0xFFFFFFFFu) key ^= 1u;
    r = find_record(key);
    if (r == VB_RECORDS) r = find_record(0);
    if (r == VB_RECORDS) return false;
    if (sram_get32(VB_HEADER + r * 8u + 4u) != (uint32_t)variable->value.integer)
        sram_put32(VB_HEADER + r * 8u + 4u, (uint32_t)variable->value.integer);
    sram_put32(VB_HEADER + r * 8u, key);
    return true;
}

bool console_restore_variable(VariableEntry *variable) {
    uint32_t key;
    unsigned r;
    if (!variable || !variable->name[0] || !header_ours()) return false;
    if (variable->type != VAR_INT && variable->type != VAR_LONG) return false;
    key = name_hash(variable->name);
    if (!key || key == 0xFFFFFFFFu) key ^= 1u;
    r = find_record(key);
    if (r == VB_RECORDS) return false;
    variable->value.integer = (int32_t)sram_get32(VB_HEADER + r * 8u + 4u);
    return true;
}
