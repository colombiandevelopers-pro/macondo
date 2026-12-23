/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Sharp X68000 save storage in the battery-backed system SRAM. GPL-2.0.
 *
 * SRAM is 16 KiB at 0xED0000. The first 256 bytes hold the system settings
 * (memory size, boot device, ...); the rest is free unless SRAM-resident
 * programs or an SRAMDISK are installed. The runtime uses the last 2 KiB
 * (0xED3800..0xED3FFF) for one MCS3 packet. The shared codec (common/save.c)
 * only writes into that window when it is erased (all 0x00 or 0xFF) or
 * already holds this game's packet, so foreign SRAM contents are never
 * overwritten. Writes are enabled through the system port write-protect
 * register (0xE8E00D: 0x31 = writable, any other value = protected). */
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include "../common/save.h"

#define X68_SRAM_SAVE ((volatile uint8_t *)0x00ED3800u)
#define X68_SRAM_WP (*(volatile uint8_t *)0x00E8E00Du)
#define X68_SRAM_SAVE_SIZE 2048u

size_t console_storage_capacity(void) {
    return X68_SRAM_SAVE_SIZE < CONSOLE_SAVE_MAX ? X68_SRAM_SAVE_SIZE : CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    if (!data || !size || size > console_storage_capacity()) return false;
    for (size_t i = 0; i < size; i++) data[i] = X68_SRAM_SAVE[i];
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    bool same = true;
    if (!data || !size || size > console_storage_capacity()) return false;
    X68_SRAM_WP = 0x31;
    for (size_t i = 0; i < size; i++) X68_SRAM_SAVE[i] = data[i];
    X68_SRAM_WP = 0x00;
    for (size_t i = 0; i < size; i++) same &= X68_SRAM_SAVE[i] == data[i];
    return same;
}
