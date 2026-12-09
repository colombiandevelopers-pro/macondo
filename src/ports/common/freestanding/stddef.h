/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GPL-2.0. */
#ifndef MACONDO_FREESTANDING_STDDEF_H
#define MACONDO_FREESTANDING_STDDEF_H
typedef __SIZE_TYPE__ size_t;
typedef __PTRDIFF_TYPE__ ptrdiff_t;
#define NULL ((void*)0)
#define offsetof(type, member) __builtin_offsetof(type, member)
#endif
