/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GPL-2.0. */
#ifndef MACONDO_FREESTANDING_STRING_H
#define MACONDO_FREESTANDING_STRING_H
#include <stddef.h>
void* memcpy(void* dst, const void* src, size_t count);
void* memmove(void* dst, const void* src, size_t count);
void* memset(void* dst, int value, size_t count);
int memcmp(const void* a, const void* b, size_t count);
size_t strlen(const char* text);
int strcmp(const char* a, const char* b);
char* strncpy(char* dst, const char* src, size_t count);
#endif
