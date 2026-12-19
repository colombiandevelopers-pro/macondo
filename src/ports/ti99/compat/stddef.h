/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
#ifndef MACONDO_TI99_STDDEF_H
#define MACONDO_TI99_STDDEF_H
typedef unsigned short size_t;
typedef short ptrdiff_t;
#ifndef NULL
#define NULL ((void*)0)
#endif
#define offsetof(type, member) __builtin_offsetof(type, member)
#endif
