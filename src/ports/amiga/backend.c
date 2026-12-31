/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Amiga OCS/ECS native backend: 320x200 16-colour four-bitplane screen.
 * The game draws into a nibble-packed 4bpp chunky buffer which is converted
 * into four Amiga bitplanes; a copper list programs BPLCON0, the display
 * window, bitplane pointers/modulos and the 16 colour registers every frame.
 * Input uses the hardware joystick registers (JOY1DAT) and the CIA-A PRA /
 * POTGOR button lines. VBlank is polled from INTREQR. GPL-2.0. */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define AMI_W 320
#define AMI_H 200
#define AMI_ROW_BYTES 160
#define AMI_SCREEN_BYTES (AMI_H * AMI_ROW_BYTES)
#define AMI_VIEW_Y MACO_CAM_Y
#define AMI_PLANE_STRIDE_WORDS 20
#define AMI_PLANE_WORDS (AMI_H * AMI_PLANE_STRIDE_WORDS)

static uint8_t chunky[AMI_SCREEN_BYTES] __attribute__((aligned(4)));
static uint8_t chunky_prev[AMI_SCREEN_BYTES] __attribute__((aligned(4)));
static uint16_t screen_planes[4][AMI_PLANE_WORDS] __attribute__((aligned(8)));
static uint16_t palette_target[16];
static uint8_t palette_dirty;
static uint32_t text_mask[256];
/* One 16-bit plane word for each byte position (two pixels) and byte value. */
static uint16_t c2p_planes[4][8][256];
static uint16_t copper[112] __attribute__((aligned(2)));
static uint16_t *copper_colors;
static uint16_t frame_clock;

#define CUSTOM_REG(off) (*(volatile uint16_t *)(0x00DFF000u + (off)))
#define DMACON  CUSTOM_REG(0x096)
#define INTENA  CUSTOM_REG(0x09A)
#define INTREQ  CUSTOM_REG(0x09C)
#define INTREQR CUSTOM_REG(0x01E)
#define COP1LCH CUSTOM_REG(0x080)
#define COP1LCL CUSTOM_REG(0x082)
#define JOY1DAT CUSTOM_REG(0x00C)
#define POTGOR  CUSTOM_REG(0x016)
#define CIA_PRA (*(volatile uint8_t *)0x00BFE001u)

static uint16_t *copper_write(uint16_t *p, uint16_t reg, uint16_t value) {
    *p++ = reg;
    *p++ = value;
    return p;
}

static void use_palette(void) {
    for (unsigned i = 0; i < 16; i++) palette_target[i] = console_amiga_palette[i];
    palette_dirty = 1;
}

static void c2p_init(void) {
    for (unsigned pos = 0; pos < 8; pos++) {
        unsigned high_bit = 15u - pos * 2u;
        for (unsigned byte = 0; byte < 256; byte++) {
            unsigned left = byte & 15u, right = byte >> 4;
            for (unsigned plane = 0; plane < 4; plane++) {
                c2p_planes[plane][pos][byte] = (uint16_t)(
                    (((left >> plane) & 1u) << high_bit) |
                    (((right >> plane) & 1u) << (high_bit - 1u)));
            }
        }
    }
}

#ifdef MACONDO_AMIGA_CD32
#define AKIKO_C2P (*(volatile uint32_t *)0x00B80038u)
static void convert_screen(void) {
    /* Hardware Akiko chunky-to-planar on CD32: 10 groups of 32 px per row.
     * Note: all 8 reads must execute to reset Akiko's internal counter. */
    const uint32_t *src32 = (const uint32_t *)(const void *)chunky;
    uint32_t *prev32 = (uint32_t *)(void *)chunky_prev;
    for (unsigned y = 0; y < AMI_H; y++) {
        uint32_t *p0 = (uint32_t *)(void *)&screen_planes[0][y * AMI_PLANE_STRIDE_WORDS];
        uint32_t *p1 = (uint32_t *)(void *)&screen_planes[1][y * AMI_PLANE_STRIDE_WORDS];
        uint32_t *p2 = (uint32_t *)(void *)&screen_planes[2][y * AMI_PLANE_STRIDE_WORDS];
        uint32_t *p3 = (uint32_t *)(void *)&screen_planes[3][y * AMI_PLANE_STRIDE_WORDS];
        for (unsigned g = 0; g < AMI_PLANE_STRIDE_WORDS / 2u; g++) {
            uint32_t c0 = src32[0], c1 = src32[1], c2 = src32[2], c3 = src32[3];
            if (c0 != prev32[0] || c1 != prev32[1] || c2 != prev32[2] || c3 != prev32[3]) {
                const uint8_t *s = (const uint8_t *)(const void *)src32;
                for (unsigned k = 0; k < 16u; k += 2u) {
                    uint8_t b0 = s[k], b1 = s[k + 1u];
                    AKIKO_C2P = ((uint32_t)(b0 & 0x0Fu) << 24) |
                                ((uint32_t)(b0 >> 4)     << 16) |
                                ((uint32_t)(b1 & 0x0Fu) <<  8) |
                                ((uint32_t)(b1 >> 4));
                }
                p0[g] = AKIKO_C2P;
                p1[g] = AKIKO_C2P;
                p2[g] = AKIKO_C2P;
                p3[g] = AKIKO_C2P;
                (void)AKIKO_C2P; (void)AKIKO_C2P; (void)AKIKO_C2P; (void)AKIKO_C2P;
                prev32[0] = c0; prev32[1] = c1; prev32[2] = c2; prev32[3] = c3;
            }
            src32 += 4;
            prev32 += 4;
        }
    }
}
#else
static void convert_screen(void) {
    const uint32_t *src32 = (const uint32_t *)(const void *)chunky;
    uint32_t *prev32 = (uint32_t *)(void *)chunky_prev;
    for (unsigned y = 0; y < AMI_H; y++) {
        uint16_t *p0 = &screen_planes[0][y * AMI_PLANE_STRIDE_WORDS];
        uint16_t *p1 = &screen_planes[1][y * AMI_PLANE_STRIDE_WORDS];
        uint16_t *p2 = &screen_planes[2][y * AMI_PLANE_STRIDE_WORDS];
        uint16_t *p3 = &screen_planes[3][y * AMI_PLANE_STRIDE_WORDS];
        for (unsigned group = 0; group < AMI_PLANE_STRIDE_WORDS; group++) {
            uint32_t c0 = src32[0], c1 = src32[1];
            if (c0 != prev32[0] || c1 != prev32[1]) {
                const uint8_t *src = (const uint8_t *)(const void *)src32;
                uint16_t w0 = 0, w1 = 0, w2 = 0, w3 = 0;
                for (unsigned pos = 0; pos < 8; pos++) {
                    unsigned index = src[pos];
                    w0 |= c2p_planes[0][pos][index];
                    w1 |= c2p_planes[1][pos][index];
                    w2 |= c2p_planes[2][pos][index];
                    w3 |= c2p_planes[3][pos][index];
                }
                p0[group] = w0;
                p1[group] = w1;
                p2[group] = w2;
                p3[group] = w3;
                prev32[0] = c0;
                prev32[1] = c1;
            }
            src32 += 2;
            prev32 += 2;
        }
    }
}
#endif

void console_video_init(void) {
#ifdef MACONDO_AMIGA_CD32_DEBUG
    CUSTOM_REG(0x180) = 0x000Fu; /* debug: blue = payload reached video init */
#endif
    INTENA = 0x7FFFu;
    INTREQ = 0x7FFFu;
    DMACON = 0x7FFFu;
    c2p_init();
    for (unsigned bits = 0; bits < 256; bits++) {
        uint32_t mask = 0;
        for (unsigned col = 0; col < 8; col++) {
            if (bits & (0x80u >> col)) {
                unsigned byte = col >> 1;
                unsigned shift = (3u - byte) * 8u + ((col & 1u) ? 4u : 0u);
                mask |= (uint32_t)0x0Fu << shift;
            }
        }
        text_mask[bits] = mask;
    }
    memset(chunky, 0, sizeof(chunky));
    memset(chunky_prev, 0, sizeof(chunky_prev));
    memset(screen_planes, 0, sizeof(screen_planes));
    frame_clock = 0;

    uint16_t *p = copper;
    p = copper_write(p, 0x0100, 0x4200); /* BPLCON0: 4 bitplanes, colour */
    p = copper_write(p, 0x0102, 0x0000); /* BPLCON1 */
    p = copper_write(p, 0x0104, 0x0000); /* BPLCON2 */
    p = copper_write(p, 0x008E, 0x2C81); /* DIWSTRT: PAL line 44, x 129 */
    p = copper_write(p, 0x0090, 0xF4C1); /* DIWSTOP: 200 lines, 320 px */
    p = copper_write(p, 0x0092, 0x0038); /* DDFSTRT */
    p = copper_write(p, 0x0094, 0x00D0); /* DDFSTOP */
    p = copper_write(p, 0x0108, 0x0000); /* BPL1MOD */
    p = copper_write(p, 0x010A, 0x0000); /* BPL2MOD */
#ifdef MACONDO_AMIGA_CD32
    /* CD32 (AGA): Kickstart 3.1 leaves AGA fetch/palette modes programmed;
     * force the OCS-compatible values so the 4-bitplane lowres screen and the
     * 12-bit COLORxx writes behave exactly like on the A500 port. */
    p = copper_write(p, 0x01FC, 0x0000); /* FMODE: 16-bit fetch */
    p = copper_write(p, 0x0106, 0x0C00); /* BPLCON3: bank 0, lowres sprites */
    p = copper_write(p, 0x010C, 0x0011); /* BPLCON4: no XOR, sprite banks */
#endif
    for (unsigned plane = 0; plane < 4; plane++) {
        uint32_t address = (uint32_t)(uintptr_t)&screen_planes[plane][0];
        p = copper_write(p, (uint16_t)(0x00E0u + plane * 4u), (uint16_t)(address >> 16));
        p = copper_write(p, (uint16_t)(0x00E2u + plane * 4u), (uint16_t)(address & 0xFFFEu));
    }
    for (unsigned i = 0; i < 16; i++) palette_target[i] = console_amiga_palette[i];
    p = copper_write(p, 0x0180, palette_target[0]);
    copper_colors = p - 1;
    for (unsigned i = 1; i < 16; i++)
        p = copper_write(p, (uint16_t)(0x0180u + i * 2u), palette_target[i]);
    p = copper_write(p, 0xFFFF, 0xFFFE);
    palette_dirty = 0;

    uint32_t list = (uint32_t)(uintptr_t)copper;
    COP1LCH = (uint16_t)(list >> 16);
    COP1LCL = (uint16_t)(list & 0xFFFEu);
#ifdef MACONDO_AMIGA_CD32_DEBUG
    CUSTOM_REG(0x180) = 0x0FF0u; /* debug: yellow = copper list ready */
#endif
    /* Master DMA + blitter DMA + bitplane DMA + copper DMA. */
    DMACON = 0x83C0u;
}

void console_video_shutdown(void) {
    DMACON = 0x7FFFu;
}

#define DMACONR CUSTOM_REG(0x002)
#define BLTCON0 CUSTOM_REG(0x040)
#define BLTCON1 CUSTOM_REG(0x042)
#define BLTAFWM CUSTOM_REG(0x044)
#define BLTALWM CUSTOM_REG(0x046)
#define BLTAPT  (*(volatile uint32_t *)(0x00DFF050u))
#define BLTDPT  (*(volatile uint32_t *)(0x00DFF054u))
#define BLTSIZE CUSTOM_REG(0x058)
#define BLTAMOD CUSTOM_REG(0x064)
#define BLTDMOD CUSTOM_REG(0x066)

void console_video_begin(void) {
    use_palette();
    /* Use real Amiga Blitter clear when chunky buffer resides in Chip RAM. */
    if ((uint32_t)(uintptr_t)chunky < 0x00200000u && (DMACONR & 0x0040u)) {
        while (DMACONR & 0x4000u) {} /* BBUSY */
        BLTCON0 = 0x0100u;           /* DEST only, minterm 0 (clear) */
        BLTCON1 = 0x0000u;
        BLTDMOD = 0x0000u;
        BLTDPT  = (uint32_t)(uintptr_t)chunky;
        /* AMI_SCREEN_BYTES = 32000 bytes = 16000 words = 500 rows x 32 words. */
        BLTSIZE = (uint16_t)(((AMI_SCREEN_BYTES / 64u) << 6) | 32u);
        while (DMACONR & 0x4000u) {}
        return;
    }
    uint32_t *words = (uint32_t *)(void *)chunky;
    for (unsigned i = 0; i < AMI_SCREEN_BYTES / 32; i++) {
        words[0] = 0; words[1] = 0; words[2] = 0; words[3] = 0;
        words[4] = 0; words[5] = 0; words[6] = 0; words[7] = 0;
        words += 8;
    }
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < AMI_W) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    int s = scroll;
    if (s < 0) s = 0;
    if (s > (int)image->width - AMI_W) s = (int)image->width - AMI_W;
    /* Hardware Amiga Blitter A->D full-map copy when both buffers are in Chip RAM
     * and the horizontal offset is word-aligned (multiple of 4 pixels = 2 bytes). */
    if ((s & 3) == 0 && (int)AMI_VIEW_Y >= 0 &&
        (int)AMI_VIEW_Y + AMI_H <= (int)image->height &&
        (stride & 1u) == 0u &&
        ((uint32_t)(uintptr_t)src & 1u) == 0u &&
        (uint32_t)(uintptr_t)src < 0x00200000u &&
        (uint32_t)(uintptr_t)chunky < 0x00200000u &&
        (DMACONR & 0x0040u)) {
        const uint8_t *sbase = src + (uint32_t)AMI_VIEW_Y * stride + (unsigned)(s >> 1);
        while (DMACONR & 0x4000u) {}
        BLTCON0 = 0x09F0u; /* USEA + USED, minterm D = A */
        BLTCON1 = 0x0000u;
        BLTAFWM = 0xFFFFu;
        BLTALWM = 0xFFFFu;
        /* AMI_ROW_BYTES = 160 B (80 words > 63-word BLTSIZE width limit): 2 passes of 40 words. */
        BLTAMOD = (uint16_t)(stride - 80u);
        BLTDMOD = 80u;
        BLTAPT  = (uint32_t)(uintptr_t)sbase;
        BLTDPT  = (uint32_t)(uintptr_t)chunky;
        BLTSIZE = (uint16_t)((AMI_H << 6) | 40u);
        while (DMACONR & 0x4000u) {}
        BLTAPT  = (uint32_t)(uintptr_t)(sbase + 80u);
        BLTDPT  = (uint32_t)(uintptr_t)(chunky + 80u);
        BLTSIZE = (uint16_t)((AMI_H << 6) | 40u);
        while (DMACONR & 0x4000u) {}
        return;
    }
    for (unsigned row = 0; row < AMI_H; row++) {
        int sy = (int)AMI_VIEW_Y + (int)row;
        uint8_t *dst = chunky + row * AMI_ROW_BYTES;
        if (sy < 0 || sy >= (int)image->height) {
            memset(dst, 0, AMI_ROW_BYTES);
        } else {
            const uint8_t *srow = src + (unsigned)sy * stride;
            if ((s & 7) == 0) {
                const uint32_t *sp = (const uint32_t *)(const void *)(srow + (unsigned)(s >> 1));
                uint32_t *dp = (uint32_t *)(void *)dst;
                for (unsigned i = 0; i < AMI_ROW_BYTES / 4; i += 8) {
                    dp[0] = sp[0]; dp[1] = sp[1]; dp[2] = sp[2]; dp[3] = sp[3];
                    dp[4] = sp[4]; dp[5] = sp[5]; dp[6] = sp[6]; dp[7] = sp[7];
                    sp += 8; dp += 8;
                }
            } else if ((s & 1) == 0) {
                memcpy(dst, srow + (unsigned)(s >> 1), AMI_ROW_BYTES);
            } else {
                const uint8_t *sp = srow + (unsigned)(s >> 1);
                for (unsigned i = 0; i < AMI_ROW_BYTES; i++)
                    dst[i] = (uint8_t)((sp[i] >> 4) | (sp[i + 1] << 4));
            }
        }
    }
}

static inline void put_pixel(uint8_t *row, unsigned x, uint8_t color) {
    uint8_t *cell = &row[x >> 1];
    if (x & 1u) *cell = (uint8_t)((*cell & 0x0Fu) | (color << 4));
    else *cell = (uint8_t)((*cell & 0xF0u) | color);
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    int left = x < 0 ? -x : 0;
    int top = y < 0 ? -y : 0;
    int right = (int)x + (int)width > AMI_W ? AMI_W - x : (int)width;
    int bottom = (int)y + (int)height > AMI_H ? AMI_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    if (flip == 0 && (x & 1) == 0 && (sx & 1) == 0 && ((right - left) & 1) == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride + ((sx + left) >> 1);
            uint8_t *drow = chunky + (uint32_t)(y + dy) * AMI_ROW_BYTES + (unsigned)((x + left) >> 1);
            int pairs = (right - left) >> 1;
            for (int k = 0; k < pairs; k++) {
                uint8_t value = srow[k];
                if (!value) continue;
                unsigned low = value & 0x0Fu, high = value >> 4;
                uint8_t mask = (uint8_t)((low ? 0x0Fu : 0u) | (high ? 0xF0u : 0u));
                drow[k] = (uint8_t)((drow[k] & (uint8_t)~mask) | (value & mask));
            }
        }
    } else if (flip == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * AMI_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = sx + (unsigned)dx;
                uint8_t color = (uint8_t)((srow[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
        }
    } else {
        for (int dy = top; dy < bottom; dy++) {
            unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
            const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * AMI_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                uint8_t color = (uint8_t)((srow[(sx + source_x) >> 1] >>
                                          (((sx + source_x) & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    if (!alpha) {
        use_palette();
        return;
    }
    unsigned tr = ((unsigned)red * 15u + 127u) / 255u;
    unsigned tg = ((unsigned)green * 15u + 127u) / 255u;
    unsigned tb = ((unsigned)blue * 15u + 127u) / 255u;
    unsigned keep = 255u - alpha;
    for (unsigned i = 0; i < 16; i++) {
        unsigned word = console_amiga_palette[i];
        unsigned r = (word >> 8) & 15u, g = (word >> 4) & 15u, b = word & 15u;
        r = (r * keep + tr * alpha + 127u) / 255u;
        g = (g * keep + tg * alpha + 127u) / 255u;
        b = (b * keep + tb * alpha + 127u) / 255u;
        palette_target[i] = (uint16_t)((r << 8) | (g << 4) | b);
    }
    palette_dirty = 1;
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < AMI_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127];
        if ((x & 7) == 0 && x >= 0 && x + 8 <= AMI_W && y >= 0 && y + 8 <= AMI_H) {
            for (int row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint32_t *word = (uint32_t *)(void *)(chunky +
                                   (unsigned)(y + row) * AMI_ROW_BYTES + (unsigned)(x >> 1));
                *word |= text_mask[bits];
            }
        } else {
            for (int row = 0; row < 8; row++) {
                int py = y + row;
                if (py < 0 || py >= AMI_H) continue;
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint8_t *drow = chunky + (unsigned)py * AMI_ROW_BYTES;
                for (int col = 0; col < 8; col++) {
                    int px = x + col;
                    if (px < 0 || px >= AMI_W) continue;
                    if (bits & (0x80u >> col)) put_pixel(drow, (unsigned)px, 15);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_present(void) {
    convert_screen();
    if (palette_dirty) {
        for (unsigned i = 0; i < 16; i++) copper_colors[i * 2] = palette_target[i];
        palette_dirty = 0;
    }
    while (!(INTREQR & 0x0020u)) { }
    INTREQ = 0x0020u;
    frame_clock++;
}

#ifdef MACONDO_AMIGA_CD32
#define POTGO   CUSTOM_REG(0x034)
#define CIA_DDRA (*(volatile uint8_t *)0x00BFE201u)
/* CD32 pad on port 1: the fire line (CIA-A PRA bit 7) becomes the shift
 * clock and the pin-9 pot line (POTINP bit 14) returns one button per clock,
 * active low, in the order Blue, Red, Yellow, Green, Forward, Reverse, Play.
 * Returns the seven buttons in bits 6..0 (bit 6 = Blue, bit 0 = Play). */
static uint8_t cd32_pad_buttons(void) {
    uint8_t buttons = 0;
    POTGO = 0x6F00u;
    CIA_DDRA |= 0x80u;
    CIA_PRA &= (uint8_t)~0x80u;
    for (int bit = 6; bit >= 0; bit--) {
        (void)CIA_PRA; (void)CIA_PRA;          /* ~1.4 us settle time */
        uint16_t pot = POTGOR;
        CIA_PRA |= 0x80u;
        CIA_PRA &= (uint8_t)~0x80u;
        if (!(pot & 0x4000u)) buttons |= (uint8_t)(1u << bit);
    }
    CIA_DDRA &= (uint8_t)~0x80u;
    POTGO = 0xFF00u;
    return buttons;
}
#endif

uint16_t console_input_poll_ex(void) {
#ifdef MACONDO_AMIGA_CD32
    uint8_t pad = cd32_pad_buttons();
#endif
    uint16_t joy = JOY1DAT;
    uint8_t pra = CIA_PRA;
    uint16_t potgor = POTGOR;
    uint16_t keys = 0;
    if (joy & 0x0002u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    else if (joy & 0x0001u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (joy & 0x0200u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    else if (joy & 0x0100u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (!(pra & 0x80u)) keys |= (uint16_t)(1u << HAL_KEY_FIRE); /* B / first fire */
    if (!(potgor & 0x4000u)) keys |= (uint16_t)(1u << HAL_KEY_ENTER); /* A / START (2nd fire) */
    if (!(pra & 0x40u)) keys |= (uint16_t)(1u << HAL_KEY_ESC); /* L2 / mouse left */
#ifdef MACONDO_AMIGA_CD32
    /* While the pad is being clocked the fire/pot lines are not plain
     * buttons, so the pad bits are authoritative for buttons on CD32. */
    keys &= (uint16_t)~((1u << HAL_KEY_FIRE) | (1u << HAL_KEY_ENTER) | (1u << HAL_KEY_ESC));
    if (pad & 0x20u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);  /* Red     */
    if (pad & 0x10u) keys |= (uint16_t)(1u << HAL_KEY_FIRE | 1u << HAL_KEY_Y); /* Yellow */
    if (pad & 0x08u) keys |= (uint16_t)(1u << HAL_KEY_X);     /* Green   */
    if (pad & 0x04u) keys |= (uint16_t)(1u << HAL_KEY_L);     /* Reverse */
    if (pad & 0x02u) keys |= (uint16_t)(1u << HAL_KEY_R);     /* Forward */
    if (pad & 0x01u) keys |= (uint16_t)(1u << HAL_KEY_ENTER); /* Play    */
    if (pad & 0x40u) keys |= (uint16_t)(1u << HAL_KEY_ESC);   /* Blue    */
#endif
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return frame_clock;
}

uint16_t console_clock_hz(void) {
    return 50;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {NULL, 0, 0, 0, CONSOLE_RGBA5551};
    return canvas;
}

#include "../common/mode7_4bpp.h"

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    m7_4bpp_render_linear(chunky, AMI_W, AMI_H, floor_img, sky_img,
                          cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy);
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    m7_4bpp_sprite_ex_linear(chunky, AMI_W, AMI_H, image, cx, cy, flip,
                             sx_pct, sy_pct, angle_deg, alpha);
}

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
#define CD32_MPA_ADDR 0x0007F800u
static uint32_t cd32_asset_cursor;
static uint32_t cd32_asset_end;

static int cd32_name_eq(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && b[i]) {
        if (a[i] != b[i]) return 0;
        i++;
    }
    return a[i] == '\0' && b[i] == '\0';
}

void *macondo_asset_alloc(unsigned size) {
    const uint32_t *hdr = (const uint32_t *)CD32_MPA_ADDR;
    uint32_t base, end;
    if (!size || hdr[0] != 0x4D504131u) return NULL;
    if (!cd32_asset_cursor) {
        cd32_asset_cursor = hdr[2];
        cd32_asset_end = hdr[3];
    }
    base = (cd32_asset_cursor + 15u) & ~15u;
    end = base + (uint32_t)size;
    if (end < base || end > cd32_asset_end) return NULL;
    cd32_asset_cursor = end;
    return (void *)(uintptr_t)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    const uint8_t *tbl = (const uint8_t *)CD32_MPA_ADDR;
    uint32_t count, i;
    if (!path || !buffer) return 0;
    if (size == 0u) return 1;
    if (*(const uint32_t *)tbl != 0x4D504131u) return 0;
    count = *(const uint32_t *)(tbl + 4u);
    if (count > 8u) count = 8u;
    for (i = 0u; i < count; i++) {
        const uint8_t *e = tbl + 16u + i * 24u;
        char ename[17];
        unsigned k;
        for (k = 0u; k < 16u; k++) ename[k] = (char)e[k];
        ename[16] = '\0';
        if (cd32_name_eq(ename, path)) {
            uint32_t addr = *(const uint32_t *)(e + 16u);
            uint32_t esize = *(const uint32_t *)(e + 20u);
            if (!addr || esize < size) return 0;
            if ((uintptr_t)buffer != (uintptr_t)addr)
                memcpy(buffer, (const void *)(uintptr_t)addr, size);
            return 1;
        }
    }
    return 0;
}
#endif
