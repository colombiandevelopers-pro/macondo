/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Playdate save storage placeholder. GPL-2.0.
 * The simulator/device file API is available, but the shared save codec is
 * left disabled (capacity 0) until a persistent-data test is required. */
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
