/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Minimal freestanding string routines for the Playdate ARM device build. GPL-2.0. */
#include <stddef.h>

void *memset(void *dst, int value, size_t count) {
    unsigned char *d = (unsigned char *)dst;
    while (count--) *d++ = (unsigned char)value;
    return dst;
}

void *memcpy(void *dst, const void *src, size_t count) {
    unsigned char *d = (unsigned char *)dst;
    const unsigned char *s = (const unsigned char *)src;
    while (count--) *d++ = *s++;
    return dst;
}
