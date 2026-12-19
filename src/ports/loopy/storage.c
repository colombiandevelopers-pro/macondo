/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Casio Loopy save storage placeholder. GPL-2.0.
 * Raw cartridges have no persistent filesystem mapping; capacity 0 keeps the
 * shared save codec disabled. */
#include <stddef.h>
#include <stdbool.h>
#include "../common/save.h"

size_t console_storage_capacity(void) { return 0; }
bool console_storage_load(uint8_t *data, size_t size) {
    (void)data; (void)size; return false;
}
bool console_storage_store(const uint8_t *data, size_t size) {
    (void)data; (void)size; return false;
}
bool console_save_variable(const VariableEntry *variable) {
    (void)variable; return false;
}
bool console_restore_variable(VariableEntry *variable) {
    (void)variable; return false;
}
