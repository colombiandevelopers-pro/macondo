/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Casio Loopy battery-backed cartridge SRAM storage (8 KiB @ 0x02000000). GPL-2.0.
 * Matches the SRAM window declared in crt0.s (0x02000000..0x02001FFF). */
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include "../common/save.h"

#define LOOPY_SRAM_BASE ((volatile uint8_t *)(uintptr_t)0x02000000u)
#define LOOPY_SRAM_SIZE 8192u

size_t console_storage_capacity(void)
{
    return CONSOLE_SAVE_MAX < LOOPY_SRAM_SIZE ? CONSOLE_SAVE_MAX : LOOPY_SRAM_SIZE;
}

bool console_storage_load(uint8_t *data, size_t size)
{
    size_t i;
    if (!data || !size || size > console_storage_capacity()) return false;
    for (i = 0; i < size; i++)
        data[i] = LOOPY_SRAM_BASE[i];
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size)
{
    size_t i;
    if (!data || !size || size > console_storage_capacity()) return false;
    for (i = 0; i < size; i++)
        LOOPY_SRAM_BASE[i] = data[i];
    return true;
}

bool console_save_variable(const VariableEntry *variable)
{
    (void)variable;
    return false;
}

bool console_restore_variable(VariableEntry *variable)
{
    (void)variable;
    return false;
}
