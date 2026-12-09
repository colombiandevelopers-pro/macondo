/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Freestanding memory/string routines; compile with -ffreestanding. GPL-2.0. */
#include <stdint.h>
#include <string.h>
void* memcpy(void* dst, const void* src, size_t count) {
    unsigned char* d = dst; const unsigned char* s = src;
    if (count >= 8 && (((uintptr_t)d & 3u) == ((uintptr_t)s & 3u))) {
        while (((uintptr_t)d & 3u) != 0u) { *d++ = *s++; count--; }
        uint32_t* d32 = (uint32_t*)d;
        const uint32_t* s32 = (const uint32_t*)s;
        while (count >= 4) { *d32++ = *s32++; count -= 4; }
        d = (unsigned char*)d32; s = (const unsigned char*)s32;
    } else if (count >= 4 && (((uintptr_t)d & 1u) == ((uintptr_t)s & 1u))) {
        if ((uintptr_t)d & 1u) { *d++ = *s++; count--; }
        uint16_t* d16 = (uint16_t*)d;
        const uint16_t* s16 = (const uint16_t*)s;
        while (count >= 2) { *d16++ = *s16++; count -= 2; }
        d = (unsigned char*)d16; s = (const unsigned char*)s16;
    }
    while (count--) *d++ = *s++;
    return dst;
}
void* memmove(void* dst, const void* src, size_t count) {
    unsigned char* d = dst; const unsigned char* s = src;
    if ((size_t)d > (size_t)s) { d += count; s += count; while (count--) *--d = *--s; }
    else return memcpy(dst, src, count);
    return dst;
}
void* memset(void* dst, int value, size_t count) {
    unsigned char* d = dst;
    unsigned char byte = (unsigned char)value;
    if (count >= 8) {
        while (((uintptr_t)d & 3u) != 0u) { *d++ = byte; count--; }
        uint32_t fill = (uint32_t)byte;
        fill |= fill << 8;
        fill |= fill << 16;
        uint32_t* d32 = (uint32_t*)d;
        while (count >= 4) { *d32++ = fill; count -= 4; }
        d = (unsigned char*)d32;
    }
    while (count--) *d++ = byte;
    return dst;
}
int memcmp(const void* a, const void* b, size_t count) {
    const unsigned char *x = a, *y = b;
    if (count >= 8 && (((uintptr_t)x & 3u) == 0u) && (((uintptr_t)y & 3u) == 0u)) {
        const uint32_t *x32 = (const uint32_t*)x, *y32 = (const uint32_t*)y;
        while (count >= 4 && *x32 == *y32) { x32++; y32++; count -= 4; }
        x = (const unsigned char*)x32; y = (const unsigned char*)y32;
    }
    while (count--) { if (*x != *y) return (int)*x - (int)*y; x++; y++; }
    return 0;
}
size_t strlen(const char* text) { const char* end = text; while (*end) end++; return (size_t)(end - text); }
int strcmp(const char* a, const char* b) {
    while (*a && *a == *b) { a++; b++; }
    return (unsigned char)*a - (unsigned char)*b;
}
char* strncpy(char* dst, const char* src, size_t count) {
    char* result = dst;
    while (count && *src) { *dst++ = *src++; count--; }
    while (count--) *dst++ = 0;
    return result;
}
