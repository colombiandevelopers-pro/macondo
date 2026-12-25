/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native ROM asset ABI. All numeric values use target endianness. GPL-2.0. */
#ifndef MACONDO_CONSOLE_ASSETS_H
#define MACONDO_CONSOLE_ASSETS_H
#include <stddef.h>
#include "console_backend.h"
typedef struct {
    uint16_t width, height;
#ifdef MACONDO_NATIVE_PC88
    const uint8_t* pixels; /* PC-88 3bpp planar rows expanded 2x horizontally */
#elif defined(MACONDO_NATIVE_LOOPY)
    const uint8_t* pixels; /* Casio Loopy 8-bit palette indices (0 transparent) */
#elif defined(MACONDO_NATIVE_COCO)
    const uint8_t* pixels; /* CoCo 3 2bpp packed pixels, MSB field = leftmost pixel */
#elif defined(MACONDO_NATIVE_POKEMINI)
    const uint8_t* pixels; /* Pokemon Mini 1bpp row-packed images / map block IDs */
#else
    const uint16_t* pixels; /* RGBA5551, alpha=0 transparent */
#endif
    uint32_t native_tile;
    uint16_t native_palette;
    const uint16_t* native_tile_map; /* optional per-16x16 C-ROM tile remap */
} ConsoleImage;

#ifdef MACONDO_NEOGEO
static inline uint16_t console_image_tile(const ConsoleImage* image, uint16_t index) {
    return image->native_tile_map ? image->native_tile_map[index]
                                  : (uint16_t)(image->native_tile + index);
}
#endif
typedef struct {
    uint16_t id;
    uint8_t type;
    uint16_t image;
    const uint8_t* advances; /* 95 printable ASCII advances, font only */
} ConsoleAsset;
typedef struct {
    uint16_t id, width, height, tile_width, tile_height;
    uint8_t layers;
    const uint32_t* cells; /* image index+1 in low 24 bits; Tiled flags high */
    const uint8_t* solid;
} ConsoleMap;
/* Lite compressed video resource generated from a .macovideo intermediate. */
typedef struct {
    uint8_t id;
    uint8_t external;      /* load from CD/DVD path instead of data */
    uint16_t reserved;
    uint32_t size;
    const uint8_t* data;
    const char* path;
} ConsoleVideo;
/* Source rectangles allow fonts and tiles to share native textures. */
void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip);
void console_video_overlay(uint8_t r, uint8_t g, uint8_t b, uint8_t alpha);
#if defined(MACONDO_NATIVE_ATARIST) || defined(MACONDO_NATIVE_AMIGA) || defined(MACONDO_NATIVE_X68000) || defined(MACONDO_NATIVE_PC88) || defined(MACONDO_NATIVE_VB) || defined(MACONDO_NATIVE_PCFX) || defined(MACONDO_NATIVE_3DO) || defined(MACONDO_NATIVE_CDI) || defined(MACONDO_NATIVE_PLAYDATE) || defined(MACONDO_NATIVE_NGAGE) || defined(MACONDO_NATIVE_ASTROCADE) || defined(MACONDO_NATIVE_LOOPY) || defined(MACONDO_NATIVE_COCO) || defined(MACONDO_NATIVE_POKEMINI) || defined(MACONDO_NATIVE_TI99)
void console_video_map(const ConsoleImage* image, int16_t scroll);
#endif
#ifdef MACONDO_NATIVE_TI99
void console_video_map_level(uint8_t level, int16_t scroll);
#endif
#endif
