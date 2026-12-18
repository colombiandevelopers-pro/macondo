/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* ARM SDT (C90) stddef compatibility for the 3DO port. GPL-2.0. */
#ifndef MACONDO_3DO_STDDEF_H
#define MACONDO_3DO_STDDEF_H
#ifndef __size_t
#define __size_t 1
typedef unsigned int size_t;
#endif
typedef int ptrdiff_t;
#ifndef NULL
#define NULL ((void *)0)
#endif
#ifndef offsetof
#define offsetof(type, member) ((size_t)&(((type *)0)->member))
#endif
#endif
