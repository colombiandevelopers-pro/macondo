/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Game & Watch STM32H7B0 save storage placeholder. GPL-2.0.
 * External flash save storage is not wired up yet; capacity 0 makes the
 * shared save codec report persistence as unavailable. */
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
