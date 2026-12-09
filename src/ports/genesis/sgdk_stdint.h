/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#ifndef MACONDO_SGDK_STDINT_H
#define MACONDO_SGDK_STDINT_H
/* SGDK's bundled freestanding compiler does not provide <stdint.h>. */
#include <genesis.h>
typedef s8 int8_t;
typedef u8 uint8_t;
typedef s16 int16_t;
typedef u16 uint16_t;
typedef s32 int32_t;
typedef u32 uint32_t;
typedef signed long long int64_t;
typedef unsigned long long uint64_t;
#endif
