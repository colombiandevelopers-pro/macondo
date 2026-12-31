/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Funtech Super A'Can native backend (68000 @ 10.74 MHz, UM6618 VDP).
 *
 * The 320x200 game viewport is centred in the 320x224 display and built from
 * two VDP scroll layers instead of a full software frame:
 *
 *  - Layer 1 (behind) shows the level map in hardware: the asset compiler
 *    cuts every pre-rendered 640x240 map into deduplicated 8x8 4bpp tiles
 *    (bank 1, VRAM 0x08000) and a 128x32 cell map (VRAM 0x12000). A level
 *    change uploads them once; scrolling only rewrites the layer's X scroll
 *    register. Maps that do not fit in one tile bank fall back to drawing
 *    the visible window into the overlay canvas.
 *  - Layer 0 (front, 64x32 cells at VRAM 0x10000) is a transparent overlay:
 *    1000 unique tiles (bank 0) whose cell map is column-major, tile
 *    (tx, ty) = 2 + tx * 25 + ty. The RAM canvas uses exactly the same tile
 *    order (32 bytes per 8x8 tile, one 8-pixel column of the viewport is
 *    800 contiguous bytes), so sprites, text and images are drawn straight
 *    into tile format. Each primitive marks the 8x8 cells it touches in a
 *    per-column bitmask; begin() clears the previous frame's cells and
 *    present() sends every run of dirty cells to VRAM with one VDP DMA
 *    (a fully dirty canvas is a single 16000-word transfer).
 *
 * The 4bpp pixels use the VDP order (leftmost pixel in the high nibble).
 * Palette RAM entries 0-15 hold the game palette (xBGR555, fades rewrite
 * them in vblank); entry 0x80 is the black backdrop. Frames are paced by the
 * VDP vertical-blank interrupt (level 7, non-maskable, counted in crt0.S).
 * Pads are read through the sound CPU's shift-register I/O page at
 * 0xE80400. GPL-2.0. */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define SC_W 320
#define SC_H 200
#define SC_VIEW_Y MACO_CAM_Y
#define SC_TOP 20                       /* first display line of the viewport */
#define SC_COLS (SC_W / 8)
#define SC_ROWS (SC_H / 8)
#define SC_COL_BYTES (SC_H * 4)         /* one 8-pixel column, tile order */
#define SC_SCREEN_BYTES (SC_COLS * SC_COL_BYTES)
#define SC_ALL_ROWS ((1ul << SC_ROWS) - 1ul)

#define VREG(off) (*(volatile uint16_t *)(0x00F00000u + (off)))
#define PALRAM ((volatile uint16_t *)0x00F00200u)
#define VRAM_BASE 0x00F40000u
#define VRAM16(off) (*(volatile uint16_t *)(VRAM_BASE + (off)))
#define SNDIO8(off) (*(volatile uint8_t *)(0x00E80000u + (off)))

#define CANVAS_TILE0 2u                  /* tile 0 empty, tile 1 spare */
#define CANVAS_VRAM (CANVAS_TILE0 * 32u)
#define MAPTILE_VRAM 0x08000u            /* bank 1 = tiles 0x400..0x7FF */
#define TM0_VRAM 0x10000u                /* 64x32 cells */
#define TM1_VRAM 0x12000u                /* 128x32 cells */
#define SPR_TILE_BASE 0x600u             /* sprite tiles 0x600..0x7FF (VRAM 0xC000) */
#define SPR_TILE_VRAM (SPR_TILE_BASE * 32u)
#define SPR_SLOTS 128                    /* cached 16x16 images (4 tiles each) */
#define SPR_TABLE_VRAM 0x16000u          /* sprite attribute table */
#define SPR_LIST_VRAM 0x17000u           /* 4-word tile list per cached image */
#define MAX_HW_SPRITES 64
#define VIDEO_BASE_FLAGS 0x0188u         /* 320 wide, layer 0, sprites */

static uint8_t canvas[SC_SCREEN_BYTES] __attribute__((aligned(4)));
static uint32_t text_mask[256];
static uint16_t palette_target[16];
static uint8_t palette_dirty;
static uint32_t dirty[2][SC_COLS];      /* bit ty set = cell (tx, ty) touched */
static uint8_t cur;
static const ConsoleImage *loaded_map;
static int loaded_map_slot = -1;
static int16_t map_scroll;
static uint8_t map_visible, map_was_visible;
static uint16_t last_vblank;
extern volatile uint16_t sc_vblank_count;
/* 4bpp glyph rows (one 32-bit canvas word per row) for printable ASCII */
static uint32_t glyph_words[96][8];
/* hardware sprites */
static const void *sprite_cache[SPR_SLOTS];
static uint8_t sprite_slots_used;
static uint16_t sprite_table[MAX_HW_SPRITES * 4] __attribute__((aligned(4)));
static uint8_t sprite_count, sprite_count_shown;

/* ---------------------------------------------------------------- */
static void use_palette(void) {
    for (unsigned i = 0; i < 16; i++) palette_target[i] = console_supracan_palette[i];
    palette_dirty = 1;
}

static inline uint8_t *pixel_byte(unsigned x, unsigned y) {
    return canvas + (x >> 3) * SC_COL_BYTES + y * 4u + ((x >> 1) & 3u);
}

static void mark(int x, int y, int w, int h) {
    int x0 = x < 0 ? 0 : x, y0 = y < 0 ? 0 : y;
    int x1 = x + w > SC_W ? SC_W : x + w, y1 = y + h > SC_H ? SC_H : y + h;
    if (x0 >= x1 || y0 >= y1) return;
    uint32_t rows = (uint32_t)(((1ul << (((y1 - 1) >> 3) + 1)) - 1ul) & ~((1ul << (y0 >> 3)) - 1ul));
    uint32_t *d = dirty[cur];
    for (int tx = x0 >> 3; tx <= (x1 - 1) >> 3; tx++) d[tx] |= rows;
}

static void mark_all(void) {
    for (unsigned tx = 0; tx < SC_COLS; tx++) dirty[cur][tx] = SC_ALL_ROWS;
}

/* One VDP DMA (the sprite-DMA engine): `words` RAM words into VRAM. */
static void dma_to_vram(const void *source, uint32_t vram_offset, uint32_t words) {
    uint32_t src = (uint32_t)(uintptr_t)source;
    uint32_t dst = VRAM_BASE + vram_offset;
    VREG(0x10) = (uint16_t)(words - 1u);
    VREG(0x12) = (uint16_t)(dst >> 16);
    VREG(0x14) = (uint16_t)dst;
    VREG(0x16) = 1;
    VREG(0x18) = (uint16_t)(src >> 16);
    VREG(0x1A) = (uint16_t)src;
    VREG(0x1C) = 1;
    VREG(0x1E) = 0x8000;
}

static inline void dma_copy(uint32_t canvas_offset, uint32_t words) {
    dma_to_vram(canvas + canvas_offset, CANVAS_VRAM + canvas_offset, words);
}

/* Upload a 16x16 4bpp image once as four VDP tiles plus its tile list. */
static int sprite_slot(const ConsoleImage *image) {
    for (unsigned i = 0; i < sprite_slots_used; i++)
        if (sprite_cache[i] == (const void *)image->pixels) return (int)i;
    if (sprite_slots_used >= SPR_SLOTS) return -1;
    unsigned slot = sprite_slots_used++;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    for (unsigned k = 0; k < 4; k++) {
        unsigned tx = k & 1u, ty = k >> 1;
        uint32_t base = SPR_TILE_VRAM + (slot * 4u + k) * 32u;
        for (unsigned r = 0; r < 8; r++) {
            const uint8_t *row = src + (ty * 8u + r) * 8u + tx * 4u;
            VRAM16(base + r * 4u) = (uint16_t)((row[0] << 8) | row[1]);
            VRAM16(base + r * 4u + 2u) = (uint16_t)((row[2] << 8) | row[3]);
        }
        VRAM16(SPR_LIST_VRAM + slot * 8u + k * 2u) = (uint16_t)(slot * 4u + k);
    }
    sprite_cache[slot] = (const void *)image->pixels;
    return (int)slot;
}

static void vram_fill(uint32_t offset, uint32_t bytes) {
    for (uint32_t i = 0; i < bytes; i += 2) VRAM16(offset + i) = 0;
}

/* ---------------------------------------------------------------- */
void console_video_init(void) {
    for (unsigned bits = 0; bits < 256; bits++) {
        uint32_t mask = 0;
        for (unsigned col = 0; col < 8; col++) {
            if (bits & (0x80u >> col)) {
                unsigned byte = col >> 1;
                unsigned shift = (3u - byte) * 8u + ((col & 1u) ? 0u : 4u);
                mask |= (uint32_t)0x0Fu << shift;
            }
        }
        text_mask[bits] = mask;
    }
    for (unsigned c = 0; c < 96; c++)
        for (unsigned row = 0; row < 8; row++)
            glyph_words[c][row] = text_mask[console_font[c + 32][row]];
    VREG(0x08) = 0x0100;                       /* 320 wide, all layers off */
    VREG(0x1F0) = 0;
    memset(canvas, 0, sizeof(canvas));
    vram_fill(0, 0x14000);
    for (unsigned ty = 0; ty < SC_ROWS; ty++)
        for (unsigned tx = 0; tx < SC_COLS; tx++)
            VRAM16(TM0_VRAM + (ty * 64u + tx) * 2u) = (uint16_t)(CANVAS_TILE0 + tx * SC_ROWS + ty);
    VREG(0x100) = 0x0620;                      /* 64x32, wrap, priority 0 */
    VREG(0x104) = 0;
    VREG(0x106) = (uint16_t)(-(SC_TOP));
    VREG(0x108) = (uint16_t)((TM0_VRAM / 2u) >> 1);
    VREG(0x10A) = 0x0000;                      /* 4bpp, tile bank 0 */
    VREG(0x120) = 0x2A20;                      /* 128x32, wrap, priority 1 */
    VREG(0x124) = 0;
    VREG(0x126) = (uint16_t)(-(SC_TOP));
    VREG(0x128) = (uint16_t)((TM1_VRAM / 2u) >> 1);
    VREG(0x12A) = 0x2000;                      /* 4bpp, tile bank 1 */
    /* hardware sprites: 4bpp, table at SPR_TABLE_VRAM, one disabled entry */
    VREG(0x20) = (uint16_t)(SPR_TABLE_VRAM >> 2);
    VREG(0x26) = 0;
    VREG(0x22) = 0;
    sprite_slots_used = 0;
    sprite_count = sprite_count_shown = 0;
    for (unsigned i = 0; i < 256; i++) PALRAM[i] = 0;
    use_palette();
    for (unsigned i = 1; i < 16; i++) PALRAM[i] = palette_target[i];
    palette_dirty = 0;
    memset(dirty, 0, sizeof(dirty));
    cur = 0;
    loaded_map = NULL;
    loaded_map_slot = -1;
    map_visible = map_was_visible = 0;
    sc_vblank_count = 0;
    last_vblank = 0;
    /* Vertical blank interrupt on. It arrives on level 7, which the 68000
     * cannot mask, so SR stays at 0x2700 and the per-line HBL (level 3)
     * and raster (level 5) interrupts never cost any time. */
    VREG(0x1F0) = 1;
    VREG(0x08) = VIDEO_BASE_FLAGS;             /* overlay layer + sprites on */
}

void console_video_shutdown(void) {
    VREG(0x1F0) = 0;
    VREG(0x08) = 0x0100;
}

void console_video_begin(void) {
    use_palette();
    const uint32_t *prev = dirty[cur ^ 1u];
    for (unsigned tx = 0; tx < SC_COLS; tx++) {
        uint32_t bits = prev[tx];
        if (!bits) continue;
        uint32_t *col = (uint32_t *)(void *)(canvas + tx * SC_COL_BYTES);
        if (bits == SC_ALL_ROWS) {
            for (unsigned i = 0; i < SC_COL_BYTES / 4u; i += 8) {
                col[i] = 0; col[i + 1] = 0; col[i + 2] = 0; col[i + 3] = 0;
                col[i + 4] = 0; col[i + 5] = 0; col[i + 6] = 0; col[i + 7] = 0;
            }
            continue;
        }
        for (unsigned ty = 0; bits; ty++, bits >>= 1) {
            if (!(bits & 1u)) continue;
            uint32_t *t = col + ty * 8u;
            t[0] = 0; t[1] = 0; t[2] = 0; t[3] = 0; t[4] = 0; t[5] = 0; t[6] = 0; t[7] = 0;
        }
    }
    memset(dirty[cur], 0, sizeof(dirty[cur]));
    map_visible = 0;
    sprite_count = 0;
}

/* console_images is a per-translation-unit static array, so the image passed
 * by plat_console.c is matched by size and a pixel signature (FNV-1a of every
 * 16th packed byte, computed the same way by the asset compiler). */
static int map_slot(const ConsoleImage *image) {
    const uint8_t *bytes = (const uint8_t *)(const void *)image->pixels;
    uint32_t size = (uint32_t)((image->width + 1u) >> 1) * image->height;
    uint32_t signature = 2166136261u;
    for (uint32_t i = 0; i < size; i += 16) signature = (signature ^ bytes[i]) * 16777619u;
    for (unsigned i = 0; i < SUPRACAN_MAP_TILESETS; i++) {
        const SupracanMapTiles *t = &supracan_map_tiles[i];
        if (t->tiles && t->signature == signature &&
            t->cols * 8u == image->width && t->rows * 8u == image->height) return (int)i;
    }
    return -1;
}

static void upload_map(int slot) {
    const SupracanMapTiles *t = &supracan_map_tiles[slot];
    const uint16_t *src = (const uint16_t *)(const void *)t->pixels;
    VREG(0x08) = VIDEO_BASE_FLAGS;             /* map layer off while loading */
    map_was_visible = 0;
    for (uint32_t i = 0; i < (uint32_t)t->tiles * 16u; i++) VRAM16(MAPTILE_VRAM + i * 2u) = src[i];
    unsigned first_row = SC_VIEW_Y / 8u;
    for (unsigned row = 0; row < 32; row++) {
        unsigned map_row = first_row + row;
        for (unsigned col = 0; col < 128; col++) {
            uint16_t cell = 0;
            if (row < SC_ROWS && map_row < t->rows && col < t->cols)
                cell = t->cells[map_row * t->cols + col];
            VRAM16(TM1_VRAM + (row * 128u + col) * 2u) = cell;
        }
    }
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < SC_W) return;
    int s = scroll;
    if (s < 0) s = 0;
    if (s > (int)image->width - SC_W) s = (int)image->width - SC_W;
    if (image != loaded_map) {
        loaded_map = image;
        loaded_map_slot = map_slot(image);
        if (loaded_map_slot >= 0) upload_map(loaded_map_slot);
    }
    if (loaded_map_slot >= 0) {
        map_scroll = (int16_t)s;
        map_visible = 1;
        return;
    }
    /* software fallback: copy the visible window into the overlay canvas */
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    for (unsigned row = 0; row < SC_H; row++) {
        int sy = (int)SC_VIEW_Y + (int)row;
        uint8_t *dst = canvas + row * 4u;
        if (sy < 0 || sy >= (int)image->height) {
            for (unsigned tx = 0; tx < SC_COLS; tx++) *(uint32_t *)(void *)(dst + tx * SC_COL_BYTES) = 0;
            continue;
        }
        const uint8_t *sp = src + (unsigned)sy * stride + (unsigned)(s >> 1);
        for (unsigned tx = 0; tx < SC_COLS; tx++, sp += 4, dst += SC_COL_BYTES) {
            if ((s & 1) == 0) {
                dst[0] = sp[0]; dst[1] = sp[1]; dst[2] = sp[2]; dst[3] = sp[3];
            } else {
                dst[0] = (uint8_t)((sp[0] << 4) | (sp[1] >> 4));
                dst[1] = (uint8_t)((sp[1] << 4) | (sp[2] >> 4));
                dst[2] = (uint8_t)((sp[2] << 4) | (sp[3] >> 4));
                dst[3] = (uint8_t)((sp[3] << 4) | (sp[4] >> 4));
            }
        }
    }
    mark_all();
}

static inline void put_pixel(unsigned x, unsigned y, uint8_t color) {
    uint8_t *cell = pixel_byte(x, y);
    if (x & 1u) *cell = (uint8_t)((*cell & 0xF0u) | color);
    else *cell = (uint8_t)((*cell & 0x0Fu) | (color << 4));
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    int left = x < 0 ? -x : 0;
    int top = y < 0 ? -y : 0;
    int right = (int)x + (int)width > SC_W ? SC_W - x : (int)width;
    int bottom = (int)y + (int)height > SC_H ? SC_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    /* Whole 16x16 images fully inside the viewport rows become hardware
     * sprites (priority 1: above the map layer, below the text overlay). */
    if (image->width == 16 && image->height == 16 && sx == 0 && sy == 0 &&
        width == 16 && height == 16 && y >= 0 && y <= SC_H - 16 && x > -16 &&
        sprite_count < MAX_HW_SPRITES) {
        int slot = sprite_slot(image);
        if (slot >= 0) {
            uint16_t *e = &sprite_table[sprite_count++ * 4u];
            e[0] = (uint16_t)(0x4000u | (1u << 9) | ((unsigned)(y + SC_TOP) & 0x1FFu));
            e[1] = (uint16_t)(((SPR_TILE_BASE / 0x200u) << 12) | ((flip & 1u) ? 0x0800u : 0u) |
                              ((flip & 2u) ? 0x0400u : 0u) | 1u);
            e[2] = (uint16_t)((1u << 9) | ((unsigned)x & 0x1FFu));
            e[3] = (uint16_t)((SPR_LIST_VRAM + (unsigned)slot * 8u) >> 2);
            return;
        }
    }
    mark(x + left, y + top, right - left, bottom - top);
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    if (flip == 0 && (x & 1) == 0 && (sx & 1) == 0 && ((right - left) & 1) == 0) {
        unsigned dx0 = (unsigned)(x + left);
        unsigned phase0 = (dx0 >> 1) & 3u;
        int pairs = (right - left) >> 1;
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride + ((sx + left) >> 1);
            uint8_t *d = pixel_byte(dx0, (unsigned)(y + dy));
            unsigned phase = phase0;
            for (int k = 0; k < pairs; k++) {
                uint8_t value = srow[k];
                if (value) {
                    uint8_t mask = (uint8_t)(((value & 0x0Fu) ? 0x0Fu : 0u) | ((value & 0xF0u) ? 0xF0u : 0u));
                    *d = (uint8_t)((*d & (uint8_t)~mask) | (value & mask));
                }
                if (++phase == 4u) { phase = 0; d += SC_COL_BYTES - 3u; }
                else d++;
            }
        }
    } else {
        /* General case (odd x or flipped): walk source nibbles and destination
         * nibbles with running pointers, no per-pixel address arithmetic. */
        unsigned dx0 = (unsigned)(x + left);
        int count = right - left;
        int backward = (flip & 1u) != 0;
        unsigned first_src = sx + (backward ? (unsigned)(width - 1 - left) : (unsigned)left);
        for (int dy = top; dy < bottom; dy++) {
            unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
            const uint8_t *sp = src + (uint32_t)(sy + py) * stride + (first_src >> 1);
            unsigned slo = first_src & 1u;
            uint8_t *d = pixel_byte(dx0, (unsigned)(y + dy));
            unsigned dphase = (dx0 >> 1) & 3u, dlo = dx0 & 1u;
            for (int n = 0; n < count; n++) {
                uint8_t c = slo ? (uint8_t)(*sp & 0x0Fu) : (uint8_t)(*sp >> 4);
                if (backward) { if (slo) slo = 0; else { slo = 1; sp--; } }
                else { if (slo) { slo = 0; sp++; } else slo = 1; }
                if (c) {
                    if (dlo) *d = (uint8_t)((*d & 0xF0u) | c);
                    else *d = (uint8_t)((*d & 0x0Fu) | (c << 4));
                }
                if (dlo) {
                    dlo = 0;
                    if (++dphase == 4u) { dphase = 0; d += SC_COL_BYTES - 3u; }
                    else d++;
                } else dlo = 1;
            }
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    if (!alpha) { use_palette(); return; }
    unsigned tr = ((unsigned)red * 31u + 127u) / 255u;
    unsigned tg = ((unsigned)green * 31u + 127u) / 255u;
    unsigned tb = ((unsigned)blue * 31u + 127u) / 255u;
    unsigned keep = 255u - alpha;
    for (unsigned i = 0; i < 16; i++) {
        unsigned word = console_supracan_palette[i];
        unsigned r = word & 31u, g = (word >> 5) & 31u, b = (word >> 10) & 31u;
        r = (r * keep + tr * alpha + 127u) / 255u;
        g = (g * keep + tg * alpha + 127u) / 255u;
        b = (b * keep + tb * alpha + 127u) / 255u;
        palette_target[i] = (uint16_t)((b << 10) | (g << 5) | r);
    }
    palette_dirty = 1;
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    int16_t start = x;
    while (*text && x < SC_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127];
        unsigned ch = (unsigned char)text[-1] & 127u;
        if ((x & 7) == 0 && x >= 0 && x + 8 <= SC_W && y >= 0 && y + 8 <= SC_H) {
            /* column-major canvas: the 8 glyph rows are 8 consecutive words
             * whatever the y alignment */
            if (ch > 32u) {
                uint32_t *word = (uint32_t *)(void *)(canvas + ((unsigned)x >> 3) * SC_COL_BYTES + (unsigned)y * 4u);
                const uint32_t *g = glyph_words[ch - 32u];
                word[0] |= g[0]; word[1] |= g[1]; word[2] |= g[2]; word[3] |= g[3];
                word[4] |= g[4]; word[5] |= g[5]; word[6] |= g[6]; word[7] |= g[7];
            }
        } else {
            for (int row = 0; row < 8; row++) {
                int py = y + row;
                if (py < 0 || py >= SC_H) continue;
                uint8_t bits = glyph[row];
                if (!bits) continue;
                for (int col = 0; col < 8; col++) {
                    int px = x + col;
                    if (px >= 0 && px < SC_W && (bits & (0x80u >> col))) put_pixel((unsigned)px, (unsigned)py, 15);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
    mark(start, y, x - start, 8);
}

void console_video_present(void) {
    while (sc_vblank_count == last_vblank) { }
    last_vblank = sc_vblank_count;
    if (palette_dirty) {
        for (unsigned i = 1; i < 16; i++) PALRAM[i] = palette_target[i];
        palette_dirty = 0;
    }
    const uint32_t *now = dirty[cur], *prev = dirty[cur ^ 1u];
    unsigned full = 1;
    for (unsigned tx = 0; tx < SC_COLS; tx++)
        if ((now[tx] | prev[tx]) != SC_ALL_ROWS) { full = 0; break; }
    if (full) {
        dma_copy(0, SC_SCREEN_BYTES / 2u);
    } else {
        for (unsigned tx = 0; tx < SC_COLS; tx++) {
            uint32_t bits = now[tx] | prev[tx];
            unsigned ty = 0;
            while (bits) {
                while (!(bits & 1u)) { bits >>= 1; ty++; }
                unsigned start = ty;
                while (bits & 1u) { bits >>= 1; ty++; }
                dma_copy(tx * SC_COL_BYTES + start * 32u, (ty - start) * 16u);
            }
        }
    }
    if (sprite_count) {
        dma_to_vram(sprite_table, SPR_TABLE_VRAM, sprite_count * 4u);
        VREG(0x22) = (uint16_t)(sprite_count - 1u);
    } else if (sprite_count_shown) {
        VRAM16(SPR_TABLE_VRAM) = 0;            /* single disabled entry */
        VREG(0x22) = 0;
    }
    sprite_count_shown = sprite_count;
    if (map_visible) VREG(0x124) = (uint16_t)map_scroll;
    if (map_visible != map_was_visible) {
        VREG(0x08) = (uint16_t)(VIDEO_BASE_FLAGS | (map_visible ? 0x40u : 0u));
        map_was_visible = map_visible;
    }
    cur ^= 1u;
}

/* Pad 1 through the shift registers: lower bit 0 of 0x407 to latch the
 * buttons and bit 4 to clear the shift register, then 16 falling edges on
 * bit 2 shift the active-low button word out MSB first. */
static uint16_t read_pad(void) {
    SNDIO8(0x407) = 0x3F;
    SNDIO8(0x407) = 0x2E;
    SNDIO8(0x407) = 0x3F;
    uint16_t value = 0;
    for (unsigned half = 0; half < 2; half++) {
        for (unsigned i = 0; i < 8; i++) { SNDIO8(0x407) = 0x3B; SNDIO8(0x407) = 0x3F; }
        value = (uint16_t)((value << 8) | SNDIO8(0x402));
    }
    return (uint16_t)~value;
}

uint16_t console_input_poll_ex(void) {
    uint16_t pad = read_pad();
    uint16_t keys = 0;
    if (pad & 0x0800u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (pad & 0x0400u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (pad & 0x0200u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (pad & 0x0100u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad & 0xC000u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* A, B */
    if (pad & 0x2000u) keys |= (uint16_t)(1u << HAL_KEY_ENTER);  /* START */
    if (pad & 0x1000u) keys |= (uint16_t)(1u << HAL_KEY_SELECT); /* SELECT */
    if (pad & 0x00C0u) keys |= (uint16_t)(1u << HAL_KEY_ESC);    /* X, Y */
    if (pad & 0x0080u) keys |= (uint16_t)(1u << HAL_KEY_X);      /* X */
    if (pad & 0x0040u) keys |= (uint16_t)(1u << HAL_KEY_Y);      /* Y */
    if (pad & 0x0020u) keys |= (uint16_t)(1u << HAL_KEY_L);      /* L */
    if (pad & 0x0010u) keys |= (uint16_t)(1u << HAL_KEY_R);      /* R */
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return sc_vblank_count; }
uint16_t console_clock_hz(void) { return 60; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas_info = {NULL, 0, 0, 0, CONSOLE_RGBA5551};
    return canvas_info;
}

#include "../common/mode7_4bpp.h"

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    unsigned tx;
    map_visible = 0;
    m7_4bpp_render_supracan(canvas, SC_W, SC_H, floor_img, sky_img,
                            cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy);
    for (tx = 0; tx < SC_COLS; tx++) dirty[cur][tx] = SC_ALL_ROWS;
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    unsigned tx;
    m7_4bpp_sprite_ex_supracan(canvas, SC_W, SC_H, image, cx, cy, flip,
                               sx_pct, sy_pct, angle_deg, alpha);
    for (tx = 0; tx < SC_COLS; tx++) dirty[cur][tx] = SC_ALL_ROWS;
}
