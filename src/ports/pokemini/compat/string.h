/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
#ifndef _MACO_POKEMINI_STRING_H
#define _MACO_POKEMINI_STRING_H
#include <stddef.h>
void *memset(void *dst, int value, size_t count);
void *memcpy(void *dst, const void *src, size_t count);
void *memmove(void *dst, const void *src, size_t count);
size_t strlen(const char *text);
int strcmp(const char *a, const char *b);
char *strcpy(char *dst, const char *src);
#endif
