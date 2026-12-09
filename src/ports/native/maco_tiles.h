/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* RAM tile caches for software-bitmap ports with LZ-compressed ROM graphics. */
#ifndef MACO_TILES_H
#define MACO_TILES_H

#include "maco_compress.h"

#ifdef MACO_BG_TILES_COMPRESSED
static uint8_t maco_bg_tiles_ram[(MACO_BG_TILE_COUNT ? MACO_BG_TILE_COUNT : 1) *
                                 MACO_BG_TILE_BYTES];
#define MACO_BG_TILES maco_bg_tiles_ram
#else
#define MACO_BG_TILES maco_bg_tiles
#endif

#ifdef MACO_SPRITE_TILES_COMPRESSED
static uint8_t maco_sprite_tiles_ram[(MACO_SPRITE_TILE_COUNT ? MACO_SPRITE_TILE_COUNT : 1) *
                                     MACO_SPRITE_TILE_BYTES];
#define MACO_SPRITE_TILES maco_sprite_tiles_ram
#else
#define MACO_SPRITE_TILES maco_sprite_tiles
#endif

static void maco_prepare_tiles(void) {
#ifdef MACO_BG_TILES_COMPRESSED
    maco_lz_expand(maco_bg_tiles_lz, maco_bg_tiles_chunks,
                   MACO_BG_TILES_CHUNKS, maco_bg_tiles_ram);
#endif
#ifdef MACO_SPRITE_TILES_COMPRESSED
    maco_lz_expand(maco_sprite_tiles_lz, maco_sprite_tiles_chunks,
                   MACO_SPRITE_TILES_CHUNKS, maco_sprite_tiles_ram);
#endif
}
#endif
