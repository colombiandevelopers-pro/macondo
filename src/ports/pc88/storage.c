/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PC-88 save storage placeholder. GPL-2.0.
 * The bootable .d88 image has no writable filesystem path yet; capacity 0
 * makes the shared save codec report persistence as unavailable. */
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

/* Minimal save codec stubs: keep the 4 KiB shared save buffers out of the
 * 64 KiB PC-88 address space while satisfying the console runtime ABI. */
bool console_save_variable(const VariableEntry *variable) {
    (void)variable; return false;
}
bool console_restore_variable(VariableEntry *variable) {
    (void)variable; return false;
}
