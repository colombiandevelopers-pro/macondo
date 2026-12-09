/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Bounded typed save records, shared by native save-device drivers. GPL-2.0. */
#ifndef MACONDO_CONSOLE_SAVE_H
#define MACONDO_CONSOLE_SAVE_H
#include "../../vm/bytecode.h"
#include <stdbool.h>
#include <stddef.h>
#define CONSOLE_SAVE_MAX 2048u
/* Drivers return zero when absent/unusable; never format devices implicitly.
 * load returns erased bytes for a nonexistent file on a usable device. */
size_t console_storage_capacity(void);
bool console_storage_load(uint8_t* data, size_t size);
bool console_storage_store(const uint8_t* data, size_t size);
bool console_save_variable(const VariableEntry* variable);
bool console_restore_variable(VariableEntry* variable);
#endif
