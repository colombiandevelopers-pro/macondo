/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#ifndef PCODE_MEMORY_H
#define PCODE_MEMORY_H
#include "vm.h"

/* Decode the little-endian desktop P-code layout on any CPU byte order. */
bool vm_load_pcode_memory(MacondoVM* vm, const uint8_t* data, uint32_t size);
#endif
