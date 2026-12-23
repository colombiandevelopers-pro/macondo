/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Super A'Can save storage: cartridges have no battery RAM, so capacity 0
 * makes the shared codec keep save_var values in work RAM. GPL-2.0. */
#include <stddef.h>
#include <stdbool.h>
#include "../common/save.h"
size_t console_storage_capacity(void) { return 0; }
bool console_storage_load(uint8_t* data, size_t size) { (void)data; (void)size; return false; }
bool console_storage_store(const uint8_t* data, size_t size) { (void)data; (void)size; return false; }
