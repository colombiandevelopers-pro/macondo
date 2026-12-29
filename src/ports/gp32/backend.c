/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GamePark GP32 native backend (Samsung S3C2400, ARM920T). The game draws
 * into a 320x240 RGBA5551 RAM canvas with the shared rasteriser; the LCD
 * runs in 16 bpp TFT mode with the GP32's portrait scan (240-pixel lines,
 * 320 lines), so present() rotates the canvas into the framebuffer: canvas
 * pixel (x, y) is framebuffer word x * 240 + (239 - y). Drawing primitives
 * record dirty rectangles and only those are rotated (full frame when the
 * map scrolls). Frames are paced on the LCD line counter (LCDCON1 LINECNT);
 * buttons are read from GPIO ports B and E. GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "game_console_font.h"

#define REG(a) (*(volatile uint32_t *)(a))
#define LCDCON1  REG(0x14A00000u)
#define LCDCON2  REG(0x14A00004u)
#define LCDCON3  REG(0x14A00008u)
#define LCDCON4  REG(0x14A0000Cu)
#define LCDCON5  REG(0x14A00010u)
#define LCDSADDR1 REG(0x14A00014u)
#define LCDSADDR2 REG(0x14A00018u)
#define LCDSADDR3 REG(0x14A0001Cu)
#define PBDAT    REG(0x1560000Cu)
#define PBCON    REG(0x15600008u)
#define PDDAT    REG(0x15600024u)
#define PEDAT    REG(0x15600030u)

#define CANVAS_W 320u
#define CANVAS_H 240u
#define LCD_LINE 240u
#define LCD_LINES 320u
#define MAX_DIRTY 32

typedef struct { int16_t x0, y0, x1, y1; } DirtyRect;

static uint16_t canvas[CANVAS_W * CANVAS_H] __attribute__((aligned(32)));
static uint16_t framebuffer[LCD_LINE * LCD_LINES] __attribute__((aligned(32)));
static DirtyRect dirty_cur[MAX_DIRTY], dirty_prev[MAX_DIRTY];
static uint8_t cur_count, prev_count;
static uint16_t frame_clock;

void console_video_init(void) {
    uint32_t fb = (uint32_t)(uintptr_t)framebuffer;
    uint32_t end = fb + sizeof(framebuffer);
    memset(canvas, 0, sizeof(canvas));
    memset(framebuffer, 0, sizeof(framebuffer));
    LCDCON1 = 0;                                        /* stop while reprogramming */
    /* VBPD 1, LINEVAL 319, VFPD 2, VSPW 1 */
    LCDCON2 = (1u << 24) | ((LCD_LINES - 1u) << 14) | (2u << 6) | 1u;
    /* HBPD 6, HOZVAL 239, HFPD 2 */
    LCDCON3 = (6u << 19) | ((LCD_LINE - 1u) << 8) | 2u;
    LCDCON4 = (13u << 8) | 4u;                          /* MVAL, HSPW 4 */
    LCDCON5 = 1u;                                       /* HWSWP: first pixel = low halfword */
    LCDSADDR1 = fb >> 1;
    LCDSADDR2 = (end >> 1) & 0x1FFFFFu;
    LCDSADDR3 = LCD_LINE;                               /* OFFSIZE 0, PAGEWIDTH 240 halfwords */
    /* CLKVAL 4 (HCLK 50 MHz -> 5 MHz VCLK, ~60 Hz), TFT, 16 bpp, ENVID */
    LCDCON1 = (4u << 8) | (3u << 5) | (0xCu << 1) | 1u;
    cur_count = prev_count = 0;
    frame_clock = 0;
}

void console_video_shutdown(void) { LCDCON1 &= ~1u; }

void console_video_dirty(int16_t x, int16_t y, uint16_t w, uint16_t h) {
    int x0 = x, y0 = y, x1 = (int)x + (int)w, y1 = (int)y + (int)h;
    unsigned i;
    if (x1 <= 0 || y1 <= 0 || x0 >= (int)CANVAS_W || y0 >= (int)CANVAS_H) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > (int)CANVAS_W) x1 = (int)CANVAS_W;
    if (y1 > (int)CANVAS_H) y1 = (int)CANVAS_H;
    for (i = 0; i < cur_count; i++) {
        DirtyRect *r = &dirty_cur[i];
        if (x0 <= r->x1 && x1 >= r->x0 && y0 <= r->y1 && y1 >= r->y0) {
            if (x0 < r->x0) r->x0 = (int16_t)x0;
            if (y0 < r->y0) r->y0 = (int16_t)y0;
            if (x1 > r->x1) r->x1 = (int16_t)x1;
            if (y1 > r->y1) r->y1 = (int16_t)y1;
            return;
        }
    }
    if (cur_count >= MAX_DIRTY) {
        dirty_cur[0].x0 = 0; dirty_cur[0].y0 = 0;
        dirty_cur[0].x1 = (int16_t)CANVAS_W; dirty_cur[0].y1 = (int16_t)CANVAS_H;
        cur_count = 1;
        return;
    }
    dirty_cur[cur_count].x0 = (int16_t)x0; dirty_cur[cur_count].y0 = (int16_t)y0;
    dirty_cur[cur_count].x1 = (int16_t)x1; dirty_cur[cur_count].y1 = (int16_t)y1;
    cur_count++;
}

void console_video_begin(void) {
    unsigned i, y;
    for (i = 0; i < prev_count; i++) {
        DirtyRect *r = &dirty_prev[i];
        if (r->x0 == 0 && r->y0 == 0 && r->x1 == (int16_t)CANVAS_W && r->y1 == (int16_t)CANVAS_H) {
            memset(canvas, 0, sizeof(canvas));
            break;
        }
        for (y = (unsigned)r->y0; y < (unsigned)r->y1; y++)
            memset(canvas + y * CANVAS_W + (unsigned)r->x0, 0, (size_t)(r->x1 - r->x0) * 2u);
    }
    /* Cleared areas must reach the LCD too: they become this frame's dirty set. */
    for (i = 0; i < prev_count; i++)
        console_video_dirty(dirty_prev[i].x0, dirty_prev[i].y0,
                            (uint16_t)(dirty_prev[i].x1 - dirty_prev[i].x0),
                            (uint16_t)(dirty_prev[i].y1 - dirty_prev[i].y0));
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas c;
    c.pixels = canvas; c.width = CANVAS_W; c.height = CANVAS_H; c.stride = CANVAS_W;
    c.format = CONSOLE_RGBA5551;
    return c;
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    console_video_dirty(x, y, width, height);
    console_raster_image(console_video_canvas(), image, sx, sy, width, height, x, y, flip);
}

void console_video_text(const char *s, int16_t x, int16_t y, uint8_t color) {
    size_t length = 0;
    (void)color;
    if (!s) return;
    while (s[length]) length++;
    console_video_dirty(x, y, (uint16_t)(length * 8u), 8);
    while (*s && x < (int16_t)CANVAS_W) {
        const unsigned char *glyph = console_font[(unsigned char)*s++ & 127];
        for (int row = 0; row < 8; row++) {
            int py = y + row;
            uint8_t bits = glyph[row];
            if (!bits || py < 0 || py >= (int)CANVAS_H) continue;
            for (int bit = 0; bit < 8; bit++) {
                int px = x + bit;
                if (px >= 0 && px < (int)CANVAS_W && (bits & (0x80u >> bit)))
                    canvas[(unsigned)py * CANVAS_W + (unsigned)px] = 0xFFFFu;
            }
        }
        x = (int16_t)(x + 8);
    }
}

/* Rotate one dirty rectangle: canvas row y becomes LCD column 239 - y. */
static void rotate_rect(const DirtyRect *r) {
    unsigned x0 = (unsigned)r->x0, x1 = (unsigned)r->x1;
    unsigned y0 = (unsigned)r->y0, y1 = (unsigned)r->y1;
    for (unsigned x = x0; x < x1; x++) {
        const uint16_t *src = canvas + y0 * CANVAS_W + x;
        uint16_t *dst = framebuffer + x * LCD_LINE + (LCD_LINE - 1u - y0);
        for (unsigned y = y0; y < y1; y++) {
            *dst-- = *src;
            src += CANVAS_W;
        }
    }
}

static unsigned lcd_line(void) {
    unsigned lineval = LCD_LINES - 1u;
    unsigned linecnt = (LCDCON1 >> 18) & 0x3FFFu;
    return (lineval - linecnt) & 0x3FFFu;
}

static void wait_vblank(void) {
    unsigned guard = 0;
    while (lcd_line() >= 300u && ++guard < 2000000u) { }
    guard = 0;
    while (lcd_line() < 300u && ++guard < 2000000u) { }
}

void console_video_present(void) {
    unsigned i;
    wait_vblank();
    for (i = 0; i < cur_count; i++) rotate_rect(&dirty_cur[i]);
    for (i = 0; i < cur_count; i++) dirty_prev[i] = dirty_cur[i];
    prev_count = cur_count;
    cur_count = 0;
    frame_clock++;
}

uint16_t console_input_poll_ex(void) {
    uint32_t b = PBDAT, e = PEDAT;
    uint16_t keys = 0;
    if (!(b & 0x0100u)) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (!(b & 0x0400u)) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (!(b & 0x0800u)) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (!(b & 0x0200u)) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (!(b & 0x4000u) || !(b & 0x2000u)) keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* A, B */
    if (!(e & 0x0040u)) keys |= (uint16_t)(1u << HAL_KEY_ENTER);                    /* START */
    if (!(e & 0x0080u) || !(b & 0x1000u)) keys |= (uint16_t)(1u << HAL_KEY_ESC);    /* SELECT, L */
    if (!(e & 0x0080u)) keys |= (uint16_t)(1u << HAL_KEY_SELECT);                   /* SELECT */
    if (!(b & 0x1000u)) keys |= (uint16_t)(1u << HAL_KEY_L);                        /* L (PB12) */
    if (!(b & 0x8000u)) keys |= (uint16_t)(1u << HAL_KEY_R);                        /* R (PB15) */
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60; }
void console_hal_poll(void) { }

#ifdef MACONDO_HAS_VIDEO
/* Bit-banged SmartMedia Card (SMC) reader for S3C2400 GPIO (matches MAME
 * src/mame/gamepark/gp32.cpp). Page 0 holds an "MVD1" directory listing
 * contiguous asset files (GRAPHICS.BIN, TONES.BIN, V*.BIN) at 512-byte pages. */
#endif
#if defined(MACONDO_HAS_VIDEO) || defined(MACONDO_DISC_EXTERNAL_ASSETS)
#define SMC_PAGE_BYTES   512u
#define SMC_CACHE_PAGES  16u
#define SMC_CACHE_BYTES  (SMC_CACHE_PAGES * SMC_PAGE_BYTES)
#define SMC_PD_WP_HI     0x040u
#define SMC_PD_CE_N      0x080u
#define SMC_PD_RE_N      0x100u
#define SMC_PD_READY     0x200u
#define SMC_PE_WE_N      0x008u
#define SMC_PE_ALE       0x010u
#define SMC_PE_CLE       0x020u
#define SMC_PE_PRESENT   0x004u
#define SMC_PE_CTRL_MASK (SMC_PE_WE_N | SMC_PE_ALE | SMC_PE_CLE)

static uint8_t smc_dir_loaded;
static uint8_t smc_dir_ok;
static uint8_t smc_dir_page[SMC_PAGE_BYTES];
static char smc_vname[16];
static uint32_t smc_vstart_page;
static uint32_t smc_vsize;
static uint8_t smc_buf[2][SMC_CACHE_BYTES];
static uint32_t smc_base_page[2] = { 0xFFFFFFFFu, 0xFFFFFFFFu };
static uint32_t smc_valid_pages[2];

static uint32_t smc_rd32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static void smc_pe_ctrl(uint32_t pe_bits) {
    uint32_t pe = PEDAT & ~SMC_PE_CTRL_MASK;
    PEDAT = pe | (pe_bits & SMC_PE_CTRL_MASK);
}

static void smc_write_byte(uint8_t val, uint32_t ctrl_mode) {
    /* ctrl_mode is SMC_PE_CLE (command) or SMC_PE_ALE (address). */
    smc_pe_ctrl(ctrl_mode | SMC_PE_WE_N);
    PBCON |= 1u;
    PBDAT = val;
    smc_pe_ctrl(ctrl_mode);
    smc_pe_ctrl(ctrl_mode | SMC_PE_WE_N);
}

static int smc_read_page(uint32_t page, uint8_t *dst) {
    uint32_t pd_base = (PDDAT & ~0x3C0u) | SMC_PD_WP_HI;
    uint32_t pd_ce_lo = pd_base | SMC_PD_RE_N;
    uint32_t pd_re_lo = pd_base;
    uint32_t pd_idle = pd_base | SMC_PD_CE_N | SMC_PD_RE_N;
    unsigned guard = 0u;
    unsigned i;
    /* PEDAT bit 2 is active-low card detect: 0 = present, 1 = absent. */
    if (PEDAT & SMC_PE_PRESENT) return 0;
    PDDAT = pd_ce_lo;
    smc_write_byte(0x00u, SMC_PE_CLE);
    smc_write_byte(0x00u, SMC_PE_ALE);
    smc_write_byte((uint8_t)(page & 0xFFu), SMC_PE_ALE);
    smc_write_byte((uint8_t)((page >> 8) & 0xFFu), SMC_PE_ALE);
    smc_pe_ctrl(SMC_PE_WE_N);
    PBCON &= ~1u;
    while (!(PDDAT & SMC_PD_READY) && ++guard < 100000u) { }
    for (i = 0u; i < SMC_PAGE_BYTES; i++) {
        PDDAT = pd_re_lo;
        dst[i] = (uint8_t)(PBDAT & 0xFFu);
        PDDAT = pd_ce_lo;
    }
    PDDAT = pd_idle;
    return 1;
}

static int smc_open_video(const char *name) {
    uint32_t count, i;
    if (!name || !name[0]) return 0;
    if (smc_vsize && strcmp(smc_vname, name) == 0) return 1;
    if (!smc_dir_loaded) {
        smc_dir_loaded = 1u;
        smc_dir_ok = 0u;
        if (smc_read_page(0u, smc_dir_page) &&
            smc_dir_page[0] == 'M' && smc_dir_page[1] == 'V' &&
            smc_dir_page[2] == 'D' && smc_dir_page[3] == '1') {
            smc_dir_ok = 1u;
        }
    }
    if (!smc_dir_ok) return 0;
    count = smc_rd32(smc_dir_page + 4u);
    if (count > 20u) count = 20u;
    for (i = 0u; i < count; i++) {
        const uint8_t *ent = smc_dir_page + 8u + i * 24u;
        char ename[13];
        unsigned k;
        for (k = 0u; k < 12u; k++) ename[k] = (char)ent[k];
        ename[12] = '\0';
        if (strcmp(ename, name) == 0) {
            uint32_t sp = smc_rd32(ent + 12u);
            uint32_t sz = smc_rd32(ent + 16u);
            if (!sp || !sz) return 0;
            for (k = 0u; k < 15u && name[k]; k++) smc_vname[k] = name[k];
            smc_vname[k] = '\0';
            smc_vstart_page = sp;
            smc_vsize = sz;
            smc_base_page[0] = smc_base_page[1] = 0xFFFFFFFFu;
            smc_valid_pages[0] = smc_valid_pages[1] = 0u;
            return 1;
        }
    }
    return 0;
}

int macondo_gp32_read_range(const char *name, unsigned offset, void *buffer, unsigned size) {
    uint8_t *dst = (uint8_t *)buffer;
    uint32_t total_pages;
    if (!dst || !smc_open_video(name)) return 0;
    if (offset > smc_vsize || size > smc_vsize - offset) return 0;
    total_pages = (smc_vsize + SMC_PAGE_BYTES - 1u) / SMC_PAGE_BYTES;
    while (size > 0u) {
        uint32_t rel_page = offset / SMC_PAGE_BYTES;
        uint32_t abs_page = smc_vstart_page + rel_page;
        int slot = -1;
        int k;
        uint32_t inner, take;
        for (k = 0; k < 2; k++) {
            if (smc_base_page[k] != 0xFFFFFFFFu &&
                abs_page >= smc_base_page[k] &&
                abs_page < smc_base_page[k] + smc_valid_pages[k]) {
                slot = k;
                break;
            }
        }
        if (slot < 0) {
            uint32_t aligned = smc_vstart_page + (rel_page - (rel_page % SMC_CACHE_PAGES));
            uint32_t d0 = (smc_base_page[0] == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > smc_base_page[0] ? aligned - smc_base_page[0] : smc_base_page[0] - aligned);
            uint32_t d1 = (smc_base_page[1] == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > smc_base_page[1] ? aligned - smc_base_page[1] : smc_base_page[1] - aligned);
            uint32_t rem = total_pages > (aligned - smc_vstart_page)
                ? total_pages - (aligned - smc_vstart_page) : 0u;
            uint32_t want = rem < SMC_CACHE_PAGES ? rem : SMC_CACHE_PAGES;
            uint32_t p;
            slot = (d0 >= d1) ? 0 : 1;
            if (!want) return 0;
            for (p = 0u; p < want; p++) {
                if (!smc_read_page(aligned + p, smc_buf[slot] + p * SMC_PAGE_BYTES)) {
                    smc_base_page[slot] = 0xFFFFFFFFu;
                    smc_valid_pages[slot] = 0u;
                    return 0;
                }
            }
            smc_base_page[slot] = aligned;
            smc_valid_pages[slot] = want;
        }
        inner = offset - (smc_base_page[slot] - smc_vstart_page) * SMC_PAGE_BYTES;
        take = smc_valid_pages[slot] * SMC_PAGE_BYTES - inner;
        if (take > size) take = size;
        memcpy(dst, smc_buf[slot] + inner, take);
        dst += take;
        offset += take;
        size -= take;
    }
    return 1;
}

extern uint8_t __bss_end[];
static uintptr_t gp32_asset_cursor;

void *macondo_asset_alloc(unsigned size) {
    uintptr_t base, end;
    if (!size) return NULL;
    if (!gp32_asset_cursor)
        gp32_asset_cursor = ((uintptr_t)__bss_end + 15u) & ~(uintptr_t)15u;
    base = (gp32_asset_cursor + 15u) & ~(uintptr_t)15u;
    end = base + (uintptr_t)size;
    if (end < base || end > 0x0C700000u) return NULL;
    gp32_asset_cursor = end;
    return (void *)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_gp32_read_range(path, 0u, buffer, size);
}
#endif
