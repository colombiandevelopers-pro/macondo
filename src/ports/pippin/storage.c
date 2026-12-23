/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Pippin save placeholder: the boot medium is a CD and the save flash
 * (Pippin "@WORLD" PRAM/flash) is not driven yet, so save_var keeps values in
 * RAM for the session. GPL-2.0. */
#include <stddef.h>
#include <stdbool.h>
#include "../common/save.h"
size_t console_storage_capacity(void) { return 0; }
bool console_storage_load(uint8_t *data, size_t size) { (void)data; (void)size; return false; }
bool console_storage_store(const uint8_t *data, size_t size) { (void)data; (void)size; return false; }
