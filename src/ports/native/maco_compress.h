/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Tiny LZSS decoder shared by the native console ports.
 *
 * The build tool emits independent blocks (at most 256 output bytes each), so
 * a platform layer can expand one block into a small static buffer and then
 * upload it to VRAM without reserving a full copy of the resource in RAM.
 */
#ifndef MACO_COMPRESS_H
#define MACO_COMPRESS_H

#include <stdint.h>

typedef struct { uint16_t offset, packed, out; } MacoRomChunk;

#ifdef MACO_LZ_NEEDED
static void maco_lz_decompress(const uint8_t *src, uint16_t src_len,
                               uint8_t *dst, uint16_t out_len) {
    const uint8_t *end = src + src_len;
    uint8_t *out = dst;
    while (src < end && out_len) {
        uint8_t control = *src++;
        if (control & 0x80u) {
            uint16_t length = (uint16_t)(control & 0x7fu) + 3u;
            uint8_t offset;
            const uint8_t *from;
            if (src >= end) break;
            offset = *src++;
            if (!offset) break;
            if (length > out_len) length = out_len;
            from = out - offset;
            while (length--) {
                *out++ = *from++;
                --out_len;
            }
        } else {
            uint16_t length = (uint16_t)control + 1u;
            if (length > out_len) length = out_len;
            while (length--) {
                *out++ = *src++;
                --out_len;
            }
        }
    }
}

#ifndef MACO_COMPRESS_NO_EXPAND
static void maco_lz_expand(const uint8_t *src, const MacoRomChunk *chunks,
                           uint8_t count, uint8_t *dst) {
    uint8_t index;
    for (index = 0; index < count; ++index) {
        maco_lz_decompress(src + chunks[index].offset, chunks[index].packed,
                           dst, chunks[index].out);
        dst += chunks[index].out;
    }
}
#endif
#endif /* MACO_LZ_NEEDED */

#endif
