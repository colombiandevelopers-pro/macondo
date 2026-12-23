/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Freestanding C runtime for the Norcroft Archimedes build (no SharedCLib):
 * memory helpers used by the shared engine, the RAM-only save placeholder
 * and the entry symbol referenced by the AOT core. GPL-2.0. */
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include "../common/save.h"

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    if ((((uintptr_t)d | (uintptr_t)s | n) & 3u) == 0) {
        uint32_t *dw = (uint32_t *)dst;
        const uint32_t *sw = (const uint32_t *)src;
        n >>= 2;
        while (n--) *dw++ = *sw++;
        return dst;
    }
    while (n--) *d++ = *s++;
    return dst;
}

void *memmove(void *dst, const void *src, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    if (d == s || !n) return dst;
    if (d < s) { while (n--) *d++ = *s++; }
    else { d += n; s += n; while (n--) *--d = *--s; }
    return dst;
}

void *memset(void *dst, int value, size_t n) {
    uint8_t *d = (uint8_t *)dst;
    while (n--) *d++ = (uint8_t)value;
    return dst;
}

int memcmp(const void *a, const void *b, size_t n) {
    const uint8_t *x = (const uint8_t *)a, *y = (const uint8_t *)b;
    while (n--) { if (*x != *y) return *x - *y; x++; y++; }
    return 0;
}

size_t strlen(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

int strcmp(const char *a, const char *b) {
    while (*a && *a == *b) { a++; b++; }
    return (unsigned char)*a - (unsigned char)*b;
}

size_t console_storage_capacity(void) { return 0; }
bool console_storage_load(uint8_t *data, size_t size) { (void)data; (void)size; return false; }
bool console_storage_store(const uint8_t *data, size_t size) { (void)data; (void)size; return false; }
bool console_save_variable(const VariableEntry *variable) { (void)variable; return false; }
bool console_restore_variable(VariableEntry *variable) { (void)variable; return false; }
