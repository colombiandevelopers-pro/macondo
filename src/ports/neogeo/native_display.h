/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Neo Geo display shadow. GPL-2.0.
 * Never hide/rebuild visible strips during active scanout. Prepare in RAM,
 * upload changed tile lists and positions at VBlank, and cache the fixed layer.
 * 64 strips cover a 21-strip viewport plus the 32-entity AOT pool. */
#include <string.h>
#define NATIVE_STRIPS 64
static uint16_t native_tiles[NATIVE_STRIPS][64], native_control[NATIVE_STRIPS][3];
typedef struct {
    const ConsoleImage *image;
    uint16_t sx, sy, palette;
    uint8_t flip, rows;
} NativeTileKey;
static NativeTileKey native_tile_key[NATIVE_STRIPS], native_tile_uploaded[NATIVE_STRIPS];
static uint8_t native_rows[NATIVE_STRIPS];

static uint8_t native_tile_key_equal(const NativeTileKey *a, const NativeTileKey *b) {
    return a->image == b->image && a->sx == b->sx && a->sy == b->sy &&
           a->palette == b->palette && a->flip == b->flip && a->rows == b->rows;
}
static uint16_t native_fixed[1280], native_fixed_last[1280];
static uint16_t native_palette[4096];
static uint8_t native_fixed_force = 1, native_palette_dirty;

static void native_display_begin(void) {
    for (unsigned i = 0; i < 1280; i++) native_fixed[i] = 255;
}
static void native_display_text(const char *s, int16_t x, int16_t y) {
    unsigned column = x / 8, row = 2 + y * 28 / 240;
    while (*s && column < 40) native_fixed[(column++ << 5) + row] = (unsigned char)*s++;
}
static void native_display_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
        uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip, uint16_t *next) {
    unsigned columns = (width + 15) / 16, rows = (height + 15) / 16, stride = (image->height + 15) / 16;
    if (flip & 1) x -= columns * 16 - width;
    if (flip & 2) y -= rows * 16 - height;
    if (rows > 32) rows = 32;
    for (unsigned col = 0; col < columns && *next < NATIVE_STRIPS; col++) {
        unsigned source_col = flip & 1 ? columns - 1 - col : col;
        int px = x + col * 16;
        if (px <= -16 || px >= 320) continue;
        unsigned sprite = (*next)++;
        uint16_t source_x = (uint16_t)(sx / 16 + source_col);
        uint16_t source_y = (uint16_t)(sy / 16);
        native_tile_key[sprite].image = image;
        native_tile_key[sprite].sx = source_x;
        native_tile_key[sprite].sy = source_y;
        native_tile_key[sprite].palette = image->native_palette;
        native_tile_key[sprite].flip = flip & 3;
        native_tile_key[sprite].rows = (uint8_t)rows;
        native_rows[sprite] = rows;
        for (unsigned row = 0; row < rows; row++) {
            unsigned source_row = (flip & 2) ? rows - 1 - row : row;
            native_tiles[sprite][row * 2] = console_image_tile(
                    image, source_x * stride + source_y + source_row);
            native_tiles[sprite][row * 2 + 1] = (image->native_palette << 8) | (flip & 3);
        }
        native_control[sprite][0] = 0x0fff;
        native_control[sprite][1] = (((512 - y) & 511) << 7) | rows;
        native_control[sprite][2] = (px & 511) << 7;
    }
}
static void native_display_commit(uint16_t next, uint16_t previous, uint8_t fixed_changed) {
    uint16_t sr;
    __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(sr) : : "memory");
    VRAM_INCREMENT = 1;
    VRAM_ADDRESS = 0x8200; VRAM_DATA = 1;
    for (unsigned sprite = 1; sprite < next; sprite++) {
        if (!native_tile_key_equal(&native_tile_key[sprite], &native_tile_uploaded[sprite])) {
            VRAM_ADDRESS = sprite * 64;
            for (unsigned word = 0; word < native_rows[sprite] * 2; word++) VRAM_DATA = native_tiles[sprite][word];
            native_tile_uploaded[sprite] = native_tile_key[sprite];
        }
        VRAM_ADDRESS = 0x8000 + sprite; VRAM_DATA = native_control[sprite][0];
        VRAM_ADDRESS = 0x8200 + sprite; VRAM_DATA = native_control[sprite][1];
        VRAM_ADDRESS = 0x8400 + sprite; VRAM_DATA = native_control[sprite][2];
    }
    if (next < previous) {
        VRAM_ADDRESS = 0x8200 + next;
        for (unsigned i = next; i < previous; i++) VRAM_DATA = 1;
    }
    if (fixed_changed) {
        for (unsigned i = 0; i < 1280; i++) if (native_fixed_force || native_fixed[i] != native_fixed_last[i]) {
            VRAM_ADDRESS = 0x7000 + i; VRAM_DATA = native_fixed[i];
            native_fixed_last[i] = native_fixed[i];
        }
        native_fixed_force = 0;
    }
    if (native_palette_dirty) {
        volatile uint16_t *palette = (volatile uint16_t *)0x400000;
        for (unsigned i = 0; i < (CONSOLE_IMAGE_COUNT + 1) * 16; i++) palette[i] = native_palette[i];
        palette[4095] = native_palette[4095]; native_palette_dirty = 0;
    }
    __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "memory");
}
