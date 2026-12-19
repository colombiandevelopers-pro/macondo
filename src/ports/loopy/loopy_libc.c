/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Minimal freestanding libc helpers for the SH7021 bootloader-less runtime. */
#include <stddef.h>
#include <stdint.h>

void *memset(void *dst, int value, size_t count)
{
    uint8_t *p = (uint8_t *)dst;
    uint8_t v = (uint8_t)value;
    uint32_t word;
    while (count && ((uintptr_t)p & 3u)) {
        *p++ = v;
        count--;
    }
    word = (uint32_t)v;
    word |= word << 8;
    word |= word << 16;
    while (count >= 4u) {
        *(uint32_t *)(void *)p = word;
        p += 4;
        count -= 4u;
    }
    while (count--) *p++ = v;
    return dst;
}

void *memcpy(void *dst, const void *src, size_t count)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    if ((((uintptr_t)d | (uintptr_t)s) & 3u) == 0u) {
        while (count >= 4u) {
            *(uint32_t *)(void *)d = *(const uint32_t *)(const void *)s;
            d += 4;
            s += 4;
            count -= 4u;
        }
    }
    while (count--) *d++ = *s++;
    return dst;
}

void *memmove(void *dst, const void *src, size_t count)
{
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    if (d <= s) return memcpy(dst, src, count);
    d += count;
    s += count;
    while (count--) *--d = *--s;
    return dst;
}

size_t strlen(const char *text)
{
    size_t n = 0;
    while (text[n]) n++;
    return n;
}

int memcmp(const void *a, const void *b, size_t count)
{
    const uint8_t *x = (const uint8_t *)a;
    const uint8_t *y = (const uint8_t *)b;
    while (count--) {
        if (*x != *y) return (int)*x - (int)*y;
        x++;
        y++;
    }
    return 0;
}

int strcmp(const char *a, const char *b)
{
    while (*a && *a == *b) {
        a++;
        b++;
    }
    return (int)(uint8_t)*a - (int)(uint8_t)*b;
}

char *strcpy(char *dst, const char *src)
{
    char *d = dst;
    while ((*d++ = *src++) != '\0') {}
    return dst;
}
