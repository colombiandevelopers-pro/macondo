/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Microware Ultra C stdlib compatibility for the CD-i port. GPL-2.0. */
#ifndef MACONDO_CDI_STDLIB_H
#define MACONDO_CDI_STDLIB_H
#include <stddef.h>
void *malloc(size_t size);
void free(void *pointer);
void exit(int status);
#endif
