/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Commodore 64: VIC-II hires character mode, hardware sprites and SID tones.
 *
 * The 640x240 world is streamed one 8-pixel column at a time into a 40x23
 * character playfield under a two-row HUD. Per-cell colours come from the
 * shared asset generator, so identical maps/columns are stored once. The VIC-II
 * runs in 38-column mode so $D016 supplies pixel-exact horizontal fine scroll
 * (7 - phase); every eighth pixel the playfield character and colour columns
 * are shifted in place. A raster interrupt switches the HUD rows back to the
 * aligned fine-scroll value; sprites are native VIC-II objects and do not touch
 * the character screen. Program/charset/sprites live below the KERNAL ROM
 * window; the playfield uses $C000, the charset $C800 and 32 sprite patterns
 * $D000.
 */
#include <6502.h>
#include <cbm.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"

/* Commodore 128 (MACO_C128): the same VIC-IIe/SID/CIA hardware in 40-column
 * mode, built with the cc65 c128 target. Differences handled here:
 *  - the MMU maps the KERNAL/editor ROM over $C000-$FFFF (cc65 runs in
 *    MMU_CFG_CC65 = $0E), so CPU reads of the screen at $C000 need RAM:
 *    the column shifters switch to $3E (bank 0 RAM + I/O) while they run;
 *  - an IRQ during $3E reads its vector from RAM, so plat_init copies the
 *    KERNAL's MMU-independent top page ($FF05-$FFFF) into RAM bank 0;
 *  - the 8502 port at $01 is not the C64 BASIC/KERNAL banking port;
 *  - GRAPHM ($D8) = $FF keeps the screen editor from rewriting $D011/$D018;
 *  - FAST mode ($D030 bit 0, 2 MHz) is enabled in the vertical border by the
 *    raster split and dropped before the playfield, which the VIC-IIe would
 *    otherwise blank. */
#ifdef MACO_C128
#define MMU_CR (*(volatile uint8_t *)0xFF00)
#define C128_RAM_ON() (MMU_CR = 0x3E)
#define C128_RAM_OFF() (MMU_CR = 0x0E)
#define C128_FAST (*(volatile uint8_t *)0xD030)
#else
#define C128_RAM_ON() ((void)0)
#define C128_RAM_OFF() ((void)0)
#endif

#define M_SYS_SCREEN ((volatile uint8_t *)0xC000)
#define M_SYS_COLORS  ((volatile uint8_t *)0xD800)
#define M_SYS_VIC   ((volatile uint8_t *)0xD000)
#define M_SYS_SID   ((volatile uint8_t *)0xD400)
#define M_SYS_CIA2    ((volatile uint8_t *)0xDD00)

#define CELL_W 40
#define CELL_H 25
#define LEVEL_ROW0 2
#define LEVEL_ROWS (CELL_H - LEVEL_ROW0)

#define maps maco_level_maps
static const uint16_t row40[25] = {
    0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560,
    600, 640, 680, 720, 760, 800, 840, 880, 920, 960
};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t level_phase;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t sprite_count, sprite_mask, sprite_enable;
static uint8_t sprite_x[8], sprite_y[8], sprite_color[8], sprite_ptr[8];
static uint8_t irq_sprite_count, irq_sprite_mask, irq_sprite_enable;
static uint8_t irq_sprite_x[8], irq_sprite_y[8], irq_sprite_color[8], irq_sprite_ptr[8];
static uint8_t sprite_pending, raster_next = 67;

static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

#define MAX_TEXTS 10
typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, length; } Text;
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t text_count, shown_count;
static uint8_t irq_stack[128];

#ifndef MACO_DIRECT_KEYS
static uint8_t key_mask(uint8_t key) {
    switch (key) {
        case 0: return 0x04;
        case 1: return 0x08;
        case 2: return 0x01;
        case 3: return 0x02;
        default: return 0x10;
    }
}
#endif

static void apply_sprites_irq(void) {
    uint8_t n;
    for (n = 0; n < irq_sprite_count; ++n) {
        M_SYS_VIC[n * 2] = irq_sprite_x[n];
        M_SYS_VIC[n * 2 + 1] = irq_sprite_y[n];
        M_SYS_VIC[0x27 + n] = irq_sprite_color[n];
        M_SYS_SCREEN[0x3F8 + n] = irq_sprite_ptr[n];
    }
    M_SYS_VIC[0x10] = irq_sprite_mask;
    M_SYS_VIC[0x15] = irq_sprite_enable;
}

static uint8_t raster_irq(void) {
    if (M_SYS_VIC[0x19] & 0x01) {
        M_SYS_VIC[0x19] = 0x01;
#ifdef MACO_C128
        if (raster_next == 48) {
            /* Top border ends at line 51: back to 1 MHz so the VIC-IIe
               fetches the HUD rows and the playfield. */
            C128_FAST = 0;
            M_SYS_VIC[0x12] = raster_next = 67;
            return IRQ_HANDLED;
        }
#endif
        if (raster_next == 67) {
            /* First playfield character row: apply the fine-scroll phase. */
            M_SYS_VIC[0x16] = level_phase;
            raster_next = 251;
        } else {
            /* End of playfield: align the HUD and commit queued sprites. */
            M_SYS_VIC[0x16] = 7;
            if (sprite_pending) {
                apply_sprites_irq();
                sprite_pending = 0;
            }
#ifdef MACO_C128
            /* Lower/upper border: run the CPU at 2 MHz until line 48. */
            C128_FAST = 1;
            raster_next = 48;
#else
            raster_next = 67;
#endif
        }
        
        M_SYS_VIC[0x12] = raster_next;
        return IRQ_HANDLED;
    }
    return IRQ_NOT_HANDLED;
}

static void wait_raster(uint8_t line) {
    if (M_SYS_VIC[0x12] > line) {
        while (M_SYS_VIC[0x12] > line) { }
    }
    while (M_SYS_VIC[0x12] < line) { }
}

static uint8_t color_at(uint8_t palette) {
    return (uint8_t)maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE + palette * 4 + 1];
}

static void put_cell(uint8_t col, uint8_t row, uint8_t tile, uint8_t color) {
    uint16_t at = row40[row] + col;
    M_SYS_SCREEN[at] = tile;
    M_SYS_COLORS[at] = color;
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row, col_x, col_lo;
    const uint8_t *map;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row)
            put_cell(screen_col, LEVEL_ROW0 + row, 0, color_at(MACO_FONT_PALETTE));
        return;
    }
    map = maps[loaded_level & 1];
    col_x = (uint8_t)(wc >> 1);
    col_lo = (uint8_t)(wc & 1);
    for (row = 0; row < LEVEL_ROWS; ++row) {
        uint8_t wr = (uint8_t)((30 - MACO_COL_ROWS) + row);
        uint8_t meta = map[row40[wr >> 1] + col_x];
        uint16_t q = ((uint16_t)meta << 2) + ((wr & 1) << 1) + col_lo;
        put_cell(screen_col, LEVEL_ROW0 + row, maco_meta_tile[q], color_at(maco_meta_pal[q]));
    }
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < CELL_W; ++col) write_column(first + col, col);
    loaded_col = first;
}

/* Shift the 23x40 playfield character and colour matrices one column.
   Left shifts move the contiguous playfield block forward one byte; right
   shifts walk rows top-to-bottom and columns right-to-left so both variants
   write in raster order behind the current frame's beam (the entering column
   is written afterwards by write_column). */
static void shift_view_left(void) {
    C128_RAM_ON();
    __asm__(
        "    ldx #0\n"
        "c64_sl0:\n"
        "    lda 49233,x\n"
        "    sta 49232,x\n"
        "    lda 55377,x\n"
        "    sta 55376,x\n"
        "    lda 49234,x\n"
        "    sta 49233,x\n"
        "    lda 55378,x\n"
        "    sta 55377,x\n"
        "    lda 49235,x\n"
        "    sta 49234,x\n"
        "    lda 55379,x\n"
        "    sta 55378,x\n"
        "    lda 49236,x\n"
        "    sta 49235,x\n"
        "    lda 55380,x\n"
        "    sta 55379,x\n"
        "    lda 49237,x\n"
        "    sta 49236,x\n"
        "    lda 55381,x\n"
        "    sta 55380,x\n"
        "    lda 49238,x\n"
        "    sta 49237,x\n"
        "    lda 55382,x\n"
        "    sta 55381,x\n"
        "    lda 49239,x\n"
        "    sta 49238,x\n"
        "    lda 55383,x\n"
        "    sta 55382,x\n"
        "    lda 49240,x\n"
        "    sta 49239,x\n"
        "    lda 55384,x\n"
        "    sta 55383,x\n"
        "    lda 49241,x\n"
        "    sta 49240,x\n"
        "    lda 55385,x\n"
        "    sta 55384,x\n"
        "    lda 49242,x\n"
        "    sta 49241,x\n"
        "    lda 55386,x\n"
        "    sta 55385,x\n"
        "    lda 49243,x\n"
        "    sta 49242,x\n"
        "    lda 55387,x\n"
        "    sta 55386,x\n"
        "    lda 49244,x\n"
        "    sta 49243,x\n"
        "    lda 55388,x\n"
        "    sta 55387,x\n"
        "    lda 49245,x\n"
        "    sta 49244,x\n"
        "    lda 55389,x\n"
        "    sta 55388,x\n"
        "    lda 49246,x\n"
        "    sta 49245,x\n"
        "    lda 55390,x\n"
        "    sta 55389,x\n"
        "    lda 49247,x\n"
        "    sta 49246,x\n"
        "    lda 55391,x\n"
        "    sta 55390,x\n"
        "    lda 49248,x\n"
        "    sta 49247,x\n"
        "    lda 55392,x\n"
        "    sta 55391,x\n"
        "    txa\n"
        "    clc\n"
        "    adc #16\n"
        "    tax\n"
        "    bne c64_sl0\n"
        "    ldx #0\n"
        "c64_sl1:\n"
        "    lda 49489,x\n"
        "    sta 49488,x\n"
        "    lda 55633,x\n"
        "    sta 55632,x\n"
        "    lda 49490,x\n"
        "    sta 49489,x\n"
        "    lda 55634,x\n"
        "    sta 55633,x\n"
        "    lda 49491,x\n"
        "    sta 49490,x\n"
        "    lda 55635,x\n"
        "    sta 55634,x\n"
        "    lda 49492,x\n"
        "    sta 49491,x\n"
        "    lda 55636,x\n"
        "    sta 55635,x\n"
        "    lda 49493,x\n"
        "    sta 49492,x\n"
        "    lda 55637,x\n"
        "    sta 55636,x\n"
        "    lda 49494,x\n"
        "    sta 49493,x\n"
        "    lda 55638,x\n"
        "    sta 55637,x\n"
        "    lda 49495,x\n"
        "    sta 49494,x\n"
        "    lda 55639,x\n"
        "    sta 55638,x\n"
        "    lda 49496,x\n"
        "    sta 49495,x\n"
        "    lda 55640,x\n"
        "    sta 55639,x\n"
        "    lda 49497,x\n"
        "    sta 49496,x\n"
        "    lda 55641,x\n"
        "    sta 55640,x\n"
        "    lda 49498,x\n"
        "    sta 49497,x\n"
        "    lda 55642,x\n"
        "    sta 55641,x\n"
        "    lda 49499,x\n"
        "    sta 49498,x\n"
        "    lda 55643,x\n"
        "    sta 55642,x\n"
        "    lda 49500,x\n"
        "    sta 49499,x\n"
        "    lda 55644,x\n"
        "    sta 55643,x\n"
        "    lda 49501,x\n"
        "    sta 49500,x\n"
        "    lda 55645,x\n"
        "    sta 55644,x\n"
        "    lda 49502,x\n"
        "    sta 49501,x\n"
        "    lda 55646,x\n"
        "    sta 55645,x\n"
        "    lda 49503,x\n"
        "    sta 49502,x\n"
        "    lda 55647,x\n"
        "    sta 55646,x\n"
        "    lda 49504,x\n"
        "    sta 49503,x\n"
        "    lda 55648,x\n"
        "    sta 55647,x\n"
        "    txa\n"
        "    clc\n"
        "    adc #16\n"
        "    tax\n"
        "    bne c64_sl1\n"
        "    ldx #0\n"
        "c64_sl2:\n"
        "    lda 49745,x\n"
        "    sta 49744,x\n"
        "    lda 55889,x\n"
        "    sta 55888,x\n"
        "    lda 49746,x\n"
        "    sta 49745,x\n"
        "    lda 55890,x\n"
        "    sta 55889,x\n"
        "    lda 49747,x\n"
        "    sta 49746,x\n"
        "    lda 55891,x\n"
        "    sta 55890,x\n"
        "    lda 49748,x\n"
        "    sta 49747,x\n"
        "    lda 55892,x\n"
        "    sta 55891,x\n"
        "    lda 49749,x\n"
        "    sta 49748,x\n"
        "    lda 55893,x\n"
        "    sta 55892,x\n"
        "    lda 49750,x\n"
        "    sta 49749,x\n"
        "    lda 55894,x\n"
        "    sta 55893,x\n"
        "    lda 49751,x\n"
        "    sta 49750,x\n"
        "    lda 55895,x\n"
        "    sta 55894,x\n"
        "    lda 49752,x\n"
        "    sta 49751,x\n"
        "    lda 55896,x\n"
        "    sta 55895,x\n"
        "    lda 49753,x\n"
        "    sta 49752,x\n"
        "    lda 55897,x\n"
        "    sta 55896,x\n"
        "    lda 49754,x\n"
        "    sta 49753,x\n"
        "    lda 55898,x\n"
        "    sta 55897,x\n"
        "    lda 49755,x\n"
        "    sta 49754,x\n"
        "    lda 55899,x\n"
        "    sta 55898,x\n"
        "    lda 49756,x\n"
        "    sta 49755,x\n"
        "    lda 55900,x\n"
        "    sta 55899,x\n"
        "    lda 49757,x\n"
        "    sta 49756,x\n"
        "    lda 55901,x\n"
        "    sta 55900,x\n"
        "    lda 49758,x\n"
        "    sta 49757,x\n"
        "    lda 55902,x\n"
        "    sta 55901,x\n"
        "    lda 49759,x\n"
        "    sta 49758,x\n"
        "    lda 55903,x\n"
        "    sta 55902,x\n"
        "    lda 49760,x\n"
        "    sta 49759,x\n"
        "    lda 55904,x\n"
        "    sta 55903,x\n"
        "    txa\n"
        "    clc\n"
        "    adc #16\n"
        "    tax\n"
        "    bne c64_sl2\n"
        "    ldx #0\n"
        "c64_sl3:\n"
        "    lda 50001,x\n"
        "    sta 50000,x\n"
        "    lda 56145,x\n"
        "    sta 56144,x\n"
        "    lda 50002,x\n"
        "    sta 50001,x\n"
        "    lda 56146,x\n"
        "    sta 56145,x\n"
        "    lda 50003,x\n"
        "    sta 50002,x\n"
        "    lda 56147,x\n"
        "    sta 56146,x\n"
        "    lda 50004,x\n"
        "    sta 50003,x\n"
        "    lda 56148,x\n"
        "    sta 56147,x\n"
        "    lda 50005,x\n"
        "    sta 50004,x\n"
        "    lda 56149,x\n"
        "    sta 56148,x\n"
        "    lda 50006,x\n"
        "    sta 50005,x\n"
        "    lda 56150,x\n"
        "    sta 56149,x\n"
        "    lda 50007,x\n"
        "    sta 50006,x\n"
        "    lda 56151,x\n"
        "    sta 56150,x\n"
        "    lda 50008,x\n"
        "    sta 50007,x\n"
        "    lda 56152,x\n"
        "    sta 56151,x\n"
        "    lda 50009,x\n"
        "    sta 50008,x\n"
        "    lda 56153,x\n"
        "    sta 56152,x\n"
        "    lda 50010,x\n"
        "    sta 50009,x\n"
        "    lda 56154,x\n"
        "    sta 56153,x\n"
        "    lda 50011,x\n"
        "    sta 50010,x\n"
        "    lda 56155,x\n"
        "    sta 56154,x\n"
        "    lda 50012,x\n"
        "    sta 50011,x\n"
        "    lda 56156,x\n"
        "    sta 56155,x\n"
        "    lda 50013,x\n"
        "    sta 50012,x\n"
        "    lda 56157,x\n"
        "    sta 56156,x\n"
        "    lda 50014,x\n"
        "    sta 50013,x\n"
        "    lda 56158,x\n"
        "    sta 56157,x\n"
        "    lda 50015,x\n"
        "    sta 50014,x\n"
        "    lda 56159,x\n"
        "    sta 56158,x\n"
        "    lda 50016,x\n"
        "    sta 50015,x\n"
        "    lda 56160,x\n"
        "    sta 56159,x\n"
        "    txa\n"
        "    clc\n"
        "    adc #16\n"
        "    tax\n"
        "    cpx #144\n"
        "    bne c64_sl3\n"
        "    lda $C3E1\n"
        "    sta $C3E0\n"
        "    lda $DBE1\n"
        "    sta $DBE0\n"
        "    lda $C3E2\n"
        "    sta $C3E1\n"
        "    lda $DBE2\n"
        "    sta $DBE1\n"
        "    lda $C3E3\n"
        "    sta $C3E2\n"
        "    lda $DBE3\n"
        "    sta $DBE2\n"
        "    lda $C3E4\n"
        "    sta $C3E3\n"
        "    lda $DBE4\n"
        "    sta $DBE3\n"
        "    lda $C3E5\n"
        "    sta $C3E4\n"
        "    lda $DBE5\n"
        "    sta $DBE4\n"
        "    lda $C3E6\n"
        "    sta $C3E5\n"
        "    lda $DBE6\n"
        "    sta $DBE5\n"
        "    lda $C3E7\n"
        "    sta $C3E6\n"
        "    lda $DBE7\n"
        "    sta $DBE6"
    );
    C128_RAM_OFF();
}

static void shift_view_right(void) {
    C128_RAM_ON();
    __asm__(
        "    ldx #38\n"
        "lr0:\n"
        "    lda $C050,x\n"
        "    sta $C051,x\n"
        "    lda $D850,x\n"
        "    sta $D851,x\n"
        "    dex\n"
        "    bpl lr0\n"
        "    ldx #38\n"
        "lr1:\n"
        "    lda $C078,x\n"
        "    sta $C079,x\n"
        "    lda $D878,x\n"
        "    sta $D879,x\n"
        "    dex\n"
        "    bpl lr1\n"
        "    ldx #38\n"
        "lr2:\n"
        "    lda $C0A0,x\n"
        "    sta $C0A1,x\n"
        "    lda $D8A0,x\n"
        "    sta $D8A1,x\n"
        "    dex\n"
        "    bpl lr2\n"
        "    ldx #38\n"
        "lr3:\n"
        "    lda $C0C8,x\n"
        "    sta $C0C9,x\n"
        "    lda $D8C8,x\n"
        "    sta $D8C9,x\n"
        "    dex\n"
        "    bpl lr3\n"
        "    ldx #38\n"
        "lr4:\n"
        "    lda $C0F0,x\n"
        "    sta $C0F1,x\n"
        "    lda $D8F0,x\n"
        "    sta $D8F1,x\n"
        "    dex\n"
        "    bpl lr4\n"
        "    ldx #38\n"
        "lr5:\n"
        "    lda $C118,x\n"
        "    sta $C119,x\n"
        "    lda $D918,x\n"
        "    sta $D919,x\n"
        "    dex\n"
        "    bpl lr5\n"
        "    ldx #38\n"
        "lr6:\n"
        "    lda $C140,x\n"
        "    sta $C141,x\n"
        "    lda $D940,x\n"
        "    sta $D941,x\n"
        "    dex\n"
        "    bpl lr6\n"
        "    ldx #38\n"
        "lr7:\n"
        "    lda $C168,x\n"
        "    sta $C169,x\n"
        "    lda $D968,x\n"
        "    sta $D969,x\n"
        "    dex\n"
        "    bpl lr7\n"
        "    ldx #38\n"
        "lr8:\n"
        "    lda $C190,x\n"
        "    sta $C191,x\n"
        "    lda $D990,x\n"
        "    sta $D991,x\n"
        "    dex\n"
        "    bpl lr8\n"
        "    ldx #38\n"
        "lr9:\n"
        "    lda $C1B8,x\n"
        "    sta $C1B9,x\n"
        "    lda $D9B8,x\n"
        "    sta $D9B9,x\n"
        "    dex\n"
        "    bpl lr9\n"
        "    ldx #38\n"
        "lr10:\n"
        "    lda $C1E0,x\n"
        "    sta $C1E1,x\n"
        "    lda $D9E0,x\n"
        "    sta $D9E1,x\n"
        "    dex\n"
        "    bpl lr10\n"
        "    ldx #38\n"
        "lr11:\n"
        "    lda $C208,x\n"
        "    sta $C209,x\n"
        "    lda $DA08,x\n"
        "    sta $DA09,x\n"
        "    dex\n"
        "    bpl lr11\n"
        "    ldx #38\n"
        "lr12:\n"
        "    lda $C230,x\n"
        "    sta $C231,x\n"
        "    lda $DA30,x\n"
        "    sta $DA31,x\n"
        "    dex\n"
        "    bpl lr12\n"
        "    ldx #38\n"
        "lr13:\n"
        "    lda $C258,x\n"
        "    sta $C259,x\n"
        "    lda $DA58,x\n"
        "    sta $DA59,x\n"
        "    dex\n"
        "    bpl lr13\n"
        "    ldx #38\n"
        "lr14:\n"
        "    lda $C280,x\n"
        "    sta $C281,x\n"
        "    lda $DA80,x\n"
        "    sta $DA81,x\n"
        "    dex\n"
        "    bpl lr14\n"
        "    ldx #38\n"
        "lr15:\n"
        "    lda $C2A8,x\n"
        "    sta $C2A9,x\n"
        "    lda $DAA8,x\n"
        "    sta $DAA9,x\n"
        "    dex\n"
        "    bpl lr15\n"
        "    ldx #38\n"
        "lr16:\n"
        "    lda $C2D0,x\n"
        "    sta $C2D1,x\n"
        "    lda $DAD0,x\n"
        "    sta $DAD1,x\n"
        "    dex\n"
        "    bpl lr16\n"
        "    ldx #38\n"
        "lr17:\n"
        "    lda $C2F8,x\n"
        "    sta $C2F9,x\n"
        "    lda $DAF8,x\n"
        "    sta $DAF9,x\n"
        "    dex\n"
        "    bpl lr17\n"
        "    ldx #38\n"
        "lr18:\n"
        "    lda $C320,x\n"
        "    sta $C321,x\n"
        "    lda $DB20,x\n"
        "    sta $DB21,x\n"
        "    dex\n"
        "    bpl lr18\n"
        "    ldx #38\n"
        "lr19:\n"
        "    lda $C348,x\n"
        "    sta $C349,x\n"
        "    lda $DB48,x\n"
        "    sta $DB49,x\n"
        "    dex\n"
        "    bpl lr19\n"
        "    ldx #38\n"
        "lr20:\n"
        "    lda $C370,x\n"
        "    sta $C371,x\n"
        "    lda $DB70,x\n"
        "    sta $DB71,x\n"
        "    dex\n"
        "    bpl lr20\n"
        "    ldx #38\n"
        "lr21:\n"
        "    lda $C398,x\n"
        "    sta $C399,x\n"
        "    lda $DB98,x\n"
        "    sta $DB99,x\n"
        "    dex\n"
        "    bpl lr21\n"
        "    ldx #38\n"
        "lr22:\n"
        "    lda $C3C0,x\n"
        "    sta $C3C1,x\n"
        "    lda $DBC0,x\n"
        "    sta $DBC1,x\n"
        "    dex\n"
        "    bpl lr22"
    );
    C128_RAM_OFF();
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == MAX_TEXTS) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == MAX_TEXTS) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

static void clear_text_entry(const Text *t) {
    uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
    uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
    uint8_t n = t->length;
    if (row >= CELL_H) return;
    while (n-- && col < CELL_W) {
        /* Text can sit over the scrolling playfield (title screen); restore
           the map cell under it instead of punching a hole in the level. */
        if (row >= LEVEL_ROW0 && loaded_level < 2 && loaded_col >= 0) {
            int16_t wc = (int16_t)loaded_col + col;
            if (wc >= 0 && wc < 80) {
                uint8_t wr = (uint8_t)((30 - MACO_COL_ROWS) + (row - LEVEL_ROW0));
                uint8_t meta = maps[loaded_level & 1][row40[wr >> 1] + (uint8_t)(wc >> 1)];
                uint16_t q = ((uint16_t)meta << 2) + ((wr & 1) << 1) + (uint8_t)(wc & 1);
                put_cell(col, row, maco_meta_tile[q], color_at(maco_meta_pal[q]));
            } else {
                put_cell(col, row, 0, color_at(MACO_FONT_PALETTE));
            }
        } else {
            put_cell(col, row, 0, color_at(MACO_FONT_PALETTE));
        }
        col++;
    }
}

static void draw_texts(void) {
    uint8_t i;
    for (i = text_count; i < shown_count; ++i) clear_text_entry(&shown[i]);
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        uint8_t start_col = col;
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (row >= CELL_H) { t->length = 0; shown[i] = *t; continue; }
        if (!text_force && i < shown_count &&
            t->text == shown[i].text && t->value == shown[i].value &&
            t->x == shown[i].x && t->y == shown[i].y && t->is_int == shown[i].is_int) {
            t->length = shown[i].length;
            continue;
        }
        if (i < shown_count && shown[i].length) clear_text_entry(&shown[i]);
        if (t->is_int) {
            uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            uint8_t n = 6;
            digits[6] = 0;
            do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
            if (t->value < 0) digits[--n] = '-';
            s = &digits[n];
            pad = 4;
        }
        while (s && *s && col < CELL_W) {
            uint8_t c = (uint8_t)*s++;
            /* cc65 encodes C64 string literals in PETSCII: A..Z = 0xC1..0xDA, a..z = 0x41..0x5A */
            if (c >= 0xC1u && c <= 0xDAu) c = (uint8_t)(c - 0x80u);
            else if (c >= 0x61u && c <= 0x7Au) c = (uint8_t)(c - 0x20u);
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_cell(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST), color_at(MACO_FONT_PALETTE));
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < CELL_W) put_cell(col++, row, 0, color_at(MACO_FONT_PALETTE));
        t->length = (uint8_t)(col - start_col);
        shown[i] = *t;
    }
    shown_count = text_count;
}

static void apply_background(void) {
    M_SYS_VIC[0x21] = maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE];
    M_SYS_VIC[0x20] = maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE];
}

static void apply_fade(void) {
    apply_background();
    text_force = 1;
    /* Playfield cell colours come from the faded palette too: repaint the
       view so tiles do not stay at the colour of the first fade step. */
    loaded_col = -1;
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    apply_fade();
}

void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

static void sid_tone(uint8_t ch, uint16_t period) {
    uint8_t base = ch ? 7 : 0;
    if (!period) { M_SYS_SID[ch ? 0x0B : 0x04] = 0; return; }
    M_SYS_SID[base] = (uint8_t)period;
    M_SYS_SID[base + 1] = (uint8_t)(period >> 8);
    M_SYS_SID[base + 2] = 0x00;
    M_SYS_SID[base + 3] = 0xF0;
    M_SYS_SID[base + 4] = 0x11;
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; sid_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; sid_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; sid_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; sid_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; sid_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; sid_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; sid_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

static void upload_graphics(void) {
#if defined(MACO_BG_TILES_COMPRESSED)
    static uint8_t buffer[256];
    uint16_t tile = 0;
    uint8_t c;
    for (c = 0; c < MACO_BG_TILES_CHUNKS; ++c) {
        const MacoRomChunk *chunk = &maco_bg_tiles_chunks[c];
        uint16_t n;
        maco_lz_decompress(maco_bg_tiles_lz + chunk->offset, chunk->packed, buffer, chunk->out);
        for (n = 0; n < chunk->out; ++n) ((uint8_t *)0xC800)[tile * 8 + n] = buffer[n];
        tile += chunk->out / MACO_BG_TILE_BYTES;
    }
    while (tile < 256) {
        uint16_t n;
        for (n = 0; n < MACO_BG_TILE_BYTES; ++n) ((uint8_t *)0xC800)[tile * 8 + n] = 0;
        tile++;
    }
#else
    {
        const uint8_t *src = maco_bg_tiles;
        volatile uint8_t *dst = (volatile uint8_t *)0xC800;
        uint16_t n, size = (uint16_t)MACO_BG_TILE_COUNT * MACO_BG_TILE_BYTES;
        for (n = 0; n < size; ++n) dst[n] = src[n];
        for (; n < 256 * 8; ++n) dst[n] = 0;
    }
#endif
#if defined(MACO_SPRITE_TILES_COMPRESSED)
    {
        static uint8_t buffer[256];
        uint16_t tile = 0;
        uint8_t c;
        for (c = 0; c < MACO_SPRITE_TILES_CHUNKS; ++c) {
            const MacoRomChunk *chunk = &maco_sprite_tiles_chunks[c];
            uint16_t n;
            maco_lz_decompress(maco_sprite_tiles_lz + chunk->offset, chunk->packed, buffer, chunk->out);
            /* Write sprites to RAM at $E000 (writes pass through KERNAL ROM directly
               to underlying RAM without touching $D000 VIC/SID I/O registers). */
            for (n = 0; n < chunk->out; ++n) ((uint8_t *)0xE000)[tile * 64 + n] = buffer[n];
            tile += chunk->out / 64;
        }
    }
#else
    {
        const uint8_t *src = maco_sprite_tiles;
        volatile uint8_t *dst = (volatile uint8_t *)0xE000;
        uint16_t n, size = (uint16_t)MACO_SPRITE_TILE_COUNT * 64;
        for (n = 0; n < size; ++n) dst[n] = src[n];
    }
#endif
}

void plat_init(void) {
    uint16_t i;
    /* Bank out BASIC ROM ($A000-$BFFF) so native code/BSS can use the extra
     * 8 KiB of underlying RAM while keeping I/O ($D000) and KERNAL ($E000). */
#ifdef MACO_C128
    {
        /* Reads see the ROM, writes land in RAM bank 0 underneath. */
        volatile uint8_t *top = (volatile uint8_t *)0xFF05;
        uint8_t k = 0;
        do { top[k] = top[k]; } while (++k != 0xFB);
    }
    *(volatile uint8_t *)0xD8 = 0xFF;
    C128_FAST = 0;
#else
    *(volatile uint8_t *)0x01 = (uint8_t)((*(volatile uint8_t *)0x01 & 0xF8u) | 0x06u);
#ifdef MACO_MEGA65
    /* MEGA65 in C64 mode: POKE 0,65 selects full CPU speed (40.5 MHz). The
       port's direction bits it leaves as inputs read high, so the banking
       above (BASIC out, KERNAL and I/O in) is unchanged. */
    *(volatile uint8_t *)0x00 = 65;
#endif
#endif
    maco_unpack_rom();
    upload_graphics();
    sprite_count = sprite_mask = sprite_enable = 0;
    loaded_level = 0xFF;
    loaded_col = -1;
    level_phase = 0;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    music_on = sfx_on = 0;

    /* Select VIC-II Bank 3 ($C000-$FFFF): CIA2 PA0..PA1 = 00 (inverted). */
    *(volatile uint8_t *)0xDD02 |= 0x03;
    *M_SYS_CIA2 = (uint8_t)(*M_SYS_CIA2 & 0xFCu);
    /* Screen at $C000 (offset $0000 -> bits 7..4 = 0), charset at $C800 (offset $0800 -> bits 3..1 = 1 -> 0x02). */
    M_SYS_VIC[0x18] = 0x02;
    /* CSEL=0 (38 columns) reserves the hidden columns used by smooth scroll;
       XSCROLL=7 aligns the character grid with the 38-column window. */
    M_SYS_VIC[0x16] = 7;
    level_phase = 7;
    M_SYS_VIC[0x11] = 0x1B;
    M_SYS_VIC[0x15] = 0;
    M_SYS_VIC[0x1A] = 0;
    M_SYS_VIC[0x1D] = 0;
    M_SYS_VIC[0x1C] = 0;
    M_SYS_VIC[0x23] = 0;
    apply_background();
    M_SYS_SID[0x18] = 0x0F;
    M_SYS_SID[0x17] = 0;
    for (i = 0; i < 256; ++i) {
        uint16_t at = (uint16_t)i * 4;
        M_SYS_SCREEN[at] = 0; M_SYS_SCREEN[at + 1] = 0; M_SYS_SCREEN[at + 2] = 0; M_SYS_SCREEN[at + 3] = 0;
        M_SYS_COLORS[at] = 0; M_SYS_COLORS[at + 1] = 0; M_SYS_COLORS[at + 2] = 0; M_SYS_COLORS[at + 3] = 0;
    }
    raster_next = 67;
    sprite_pending = 0;
    M_SYS_VIC[0x12] = 67;
    M_SYS_VIC[0x1A] = 0x01;
    M_SYS_VIC[0x19] = 0x01;
    set_irq(raster_irq, irq_stack, sizeof(irq_stack));
}

#if MACO_MAP_OVERLAY
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) {
    if (tx >= 40 || ty >= 15) return 0;
    return maps[maco_platform_level & 1][(uint16_t)ty * 40 + tx];
}
static void write_overlay_cell(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    if (!maco_overlay_active || loaded_level == 0xFF || loaded_level == 254) return;
    meta = (uint8_t)maco_map_get(tx, ty);
    for (r = 0; r < 2; r++) {
        uint8_t row = (uint8_t)(LEVEL_ROW0 + ty * 2 + r - (MACO_CAM_Y / 8));
        if (row >= CELL_H) continue;
        for (c = 0; c < 2; c++) {
            uint8_t wc = (uint8_t)(tx * 2 + c);
            uint8_t col = (uint8_t)(wc - loaded_col);
            uint8_t q = (uint8_t)(meta * 4 + r * 2 + c);
            if (col >= CELL_W) continue;
            put_cell(col, row, maco_meta_tile[q], color_at(maco_meta_pal[q]));
        }
    }
}
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    if (tx >= 40 || ty >= 15) return;
    write_overlay_cell(tx, ty);
}
void plat_map_dirty_all(void) {
    uint8_t i, n;
    if (!maco_overlay_active) return;
    n = maco_overlay_patch_count();
    for (i = 0; i < n; i++) {
        uint16_t word;
        if (!maco_overlay_patch_has_tile(i)) continue;
        word = maco_overlay_patch_word(i);
        write_overlay_cell((uint8_t)(word & 0x3F), (uint8_t)((word >> 6) & 0x0F));
    }
}
#endif

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) {
    text_count = 0;
    sprite_count = 0;
    sprite_mask = 0;
    sprite_enable = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, n, base, color;
    int16_t sx, sy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    if (sprite_count == 8) return;
    base = flip ? maco_sprite_flip_base[slot] : maco_sprite_base[slot];
    color = maco_sprite_pal[slot];
    /* VIC-II 38-column display starts at X=31 (7 px right of 40-column X=24);
       the two HUD rows sit above the map, so entity coordinates relative to
       the 200-line view start 16 pixels below the top of the playfield. */
    sx = x + 23;
    sy = y + 58;
    if (sx < 0 || sx >= 344 || sy < 0 || sy >= 255) return;
    n = sprite_count++;
    sprite_x[n] = (uint8_t)(sx & 0xFF);
    sprite_y[n] = (uint8_t)(sy & 0xFF);
    sprite_color[n] = color;
    if (sx >= 256) sprite_mask |= (uint8_t)(1u << n);
    sprite_enable |= (uint8_t)(1u << n);
    /* Sprites live at $E000 -> ($E000 - $C000) / 64 = 0x80. */
    sprite_ptr[n] = (uint8_t)(0x80 + base);
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t phase, xscroll, i, pad, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    phase = scroll_x & 7;
    xscroll = (uint8_t)(7 - phase);
    /* Start screen/colour updates after the playfield's first badline so the
       current frame is fetched intact; top-to-bottom writes stay behind this
       frame's beam and ahead of the next frame's fetch. Publish the next
       frame's scroll phase and queued sprites before the slower screen copy
       so the raster split and vblank IRQ can use them during the copy. */
    wait_raster(68);
    level_phase = xscroll;
    irq_sprite_count = sprite_count;
    irq_sprite_mask = sprite_mask;
    irq_sprite_enable = sprite_enable;
    for (i = 0; i < sprite_count; ++i) {
        irq_sprite_x[i] = sprite_x[i];
        irq_sprite_y[i] = sprite_y[i];
        irq_sprite_color[i] = sprite_color[i];
        irq_sprite_ptr[i] = sprite_ptr[i];
    }
    sprite_pending = 1;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    if (level != loaded_level || first != loaded_col) {
        uint8_t new_level = level != loaded_level;
        if (new_level) { loaded_level = level; loaded_col = -1; }
        if (new_level) {
            /* A new screen repaints rows 2..24 through the map renderer, so
               drop the old text cache and clear the HUD rows instead of
               erasing stale text over the newly drawn board. */
            uint8_t c;
            for (c = 0; c < CELL_W; ++c) {
                put_cell(c, 0, 0, color_at(MACO_FONT_PALETTE));
                put_cell(c, 1, 0, color_at(MACO_FONT_PALETTE));
            }
            shown_count = 0;
            text_force = 1;
            text_changed = 1;
        }
        if (!tiled) {
            draw_view(0);
        } else if (loaded_col < 0) {
            draw_view(first);
        } else if (first == loaded_col + 1) {
            shift_view_left();
            write_column(first + CELL_W - 1, CELL_W - 1);
            loaded_col = first;
#if MACO_MAP_OVERLAY
            maco_overlay_apply_column(first + CELL_W - 1);
#endif
        } else if (first == loaded_col - 1) {
            shift_view_right();
            write_column(first, 0);
            loaded_col = first;
#if MACO_MAP_OVERLAY
            maco_overlay_apply_column(first);
#endif
        } else {
            draw_view(first);
        }
#if MACO_MAP_OVERLAY
        if (level != 0xFF && maco_overlay_active) plat_map_dirty_all();
#endif
    }
    if (text_changed) {
        draw_texts();
        text_force = 0;
    }
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    pad = (uint8_t)~(*(volatile uint8_t *)0xDC00);
    next = 0;
    if (pad & 0x01) next |= 4;
    if (pad & 0x02) next |= 8;
    if (pad & 0x04) next |= 1;
    if (pad & 0x08) next |= 2;
    if (pad & 0x10) next |= 16 | 32 | 64;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) { loaded_level = 254; }

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & key_mask(key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & key_mask(key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

#ifdef __CC65__
#pragma static-locals(pop)
#endif

/* Hardware capability hook (C64 VIC-II fine scroll $D016/$D011). */
void maco_c64_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    (void)layer;
    (*(volatile uint8_t *)0xD016u) = (uint8_t)(((*(volatile uint8_t *)0xD016u) & 0xF8u) | ((uint8_t)sx & 0x07u));
    (*(volatile uint8_t *)0xD011u) = (uint8_t)(((*(volatile uint8_t *)0xD011u) & 0xF8u) | ((uint8_t)sy & 0x07u));
}

void main(void) {
    maco_run();
}

