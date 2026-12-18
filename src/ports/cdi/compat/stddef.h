/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Microware Ultra C stddef compatibility for the CD-i port. GPL-2.0. */
#ifndef MACONDO_CDI_STDDEF_H
#define MACONDO_CDI_STDDEF_H
#ifndef _size_t
#define _size_t 1
typedef unsigned int size_t;
#endif
#ifndef __size_t
#define __size_t 1
#endif
typedef int ptrdiff_t;
#ifndef NULL
#define NULL ((void *)0)
#endif
#ifndef offsetof
#define offsetof(type, member) ((size_t)&(((type *)0)->member))
#endif
#endif
