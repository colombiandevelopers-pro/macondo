/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Microware Ultra C string.h compatibility for the CD-i port. GPL-2.0. */
#ifndef MACONDO_CDI_STRING_H
#define MACONDO_CDI_STRING_H
#include <stddef.h>
void *memcpy(void *dst, const void *src, size_t count);
void *memmove(void *dst, const void *src, size_t count);
void *memset(void *dst, int value, size_t count);
int memcmp(const void *a, const void *b, size_t count);
size_t strlen(const char *text);
int strcmp(const char *a, const char *b);
char *strncpy(char *dst, const char *src, size_t count);
char *strcpy(char *dst, const char *src);
#endif
