/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Patched from the linked ELF's .intvectors by tools/n64_compat.py.
 * Keeping this fixed-size section in the first link avoids relocating any
 * vector addresses when generating the flat ROM. GPL-2.0. */
#include <stdint.h>
const uint8_t maco_intvectors_copy[512] __attribute__((aligned(32))) = {0};
