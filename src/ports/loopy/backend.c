/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Casio Loopy (SH7021, 256x224, 8bpp palette bitmap layer). GPL-2.0.
 *
 * The game renders into a 256x224 8-bit canvas in work RAM (0x09000000-
 * 0x0907FFFF). Each present DMA-copies the canvas into the hidden page of the
 * RH-7500 8bpp bitmap VRAM (two 256x256 pages, 0x0C000000 / 0x0C010000),
 * waits for vertical blank and flips pages with a single BM_SCROLLY store.
 * Palette index 0 is the black backdrop/transparent colour, index 1 is the
 * diagnostic white and the rest are the project's RGB555 colours emitted by
 * tools/make_console_assets.py. Input reads the raw gamepad VDP registers
 * (D-pad, Start = ENTER, A = FIRE). */
#include <stdint.h>
#include <string.h>
#include "maco_config.h"
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define LOOPY_W 256u
#define LOOPY_H 224u
#define LOOPY_STRIDE 256u
#define LOOPY_WHITE 1u

#define VDP_BASE          0x0C000000u
#define VDP_BITMAP        0x0C000000u
#define VDP_PALETTE       0x0C051000u
#define VDP_MODE          0x0C058000u
#define VDP_VCOUNT        0x0C058004u
#define VDP_BM_SCROLLX    0x0C059000u
#define VDP_BM_SCROLLY    0x0C059008u
#define VDP_BM_SCREENX    0x0C059010u
#define VDP_BM_SCREENY    0x0C059018u
#define VDP_BM_WIDTH      0x0C059020u
#define VDP_BM_HEIGHT     0x0C059028u
#define VDP_BM_CTRL       0x0C059030u
#define VDP_BM_SUBPAL     0x0C059040u
#define VDP_BLEND         0x0C05B000u
#define VDP_LAYER_CTRL    0x0C05B002u
#define VDP_SCREENPRIO    0x0C05B004u
#define VDP_BACKDROP_B    0x0C05B006u
#define VDP_BACKDROP_A    0x0C05B008u
#define VDP_GAMEPAD0      0x0C05D010u
#define VDP_GAMEPAD1      0x0C05D012u
#define DMA_SAR0          0x05FFFF40u
#define DMA_DAR0          0x05FFFF44u
#define DMA_DMAOR         0x05FFFF48u
#define DMA_TCR0          0x05FFFF4Au
#define DMA_CHCR0         0x05FFFF4Eu

#define V8(a)  (*(volatile uint8_t *)(uintptr_t)(a))
#define V16(a) (*(volatile uint16_t *)(uintptr_t)(a))
#define V32(a) (*(volatile uint32_t *)(uintptr_t)(a))

static uint8_t canvas[LOOPY_H * LOOPY_STRIDE] __attribute__((aligned(4)));
static uint16_t frame_clock;
static uint8_t back_page;
static uint8_t clear_pending;
static uint8_t last_ov_r, last_ov_g, last_ov_b, last_ov_a;
static uint8_t ov_dirty = 1u;

/* 64-entry sine LUT scaled by 256 for SH-1-safe Mode 7 / sprite rotation. */
static const int16_t loopy_sin64[64] = {
      0,  25,  50,  74,  98, 121, 142, 162, 181, 198, 213, 226, 237, 245, 251, 255,
    256, 255, 251, 245, 237, 226, 213, 198, 181, 162, 142, 121,  98,  74,  50,  25,
      0, -25, -50, -74, -98,-121,-142,-162,-181,-198,-213,-226,-237,-245,-251,-255,
   -256,-255,-251,-245,-237,-226,-213,-198,-181,-162,-142,-121, -98, -74, -50, -25
};

static int16_t loopy_sin_deg(int16_t deg)
{
    int a = deg;
    while (a < 0) a += 360;
    while (a >= 360) a -= 360;
    /* Map 0..359 -> 0..63 without division: (a * 182) >> 10 ~= a * 64 / 360 */
    return loopy_sin64[((a * 182) >> 10) & 63];
}

static int16_t loopy_cos_deg(int16_t deg)
{
    return loopy_sin_deg((int16_t)(deg + 90));
}

static void wait_vblank(void)
{
    while (V16(VDP_VCOUNT) & 0x100u) {}
    while (!(V16(VDP_VCOUNT) & 0x100u)) {}
}

static void dma_wait(void)
{
    volatile uint32_t spin = 0;
    while (!(V16(DMA_CHCR0) & 0x0002u) && spin < 100000u) spin++;
}

static void dma_copy_bytes(void *dst, const void *src, uint32_t count)
{
    V32(DMA_SAR0) = (uint32_t)(uintptr_t)src;
    V32(DMA_DAR0) = (uint32_t)(uintptr_t)dst;
    V16(DMA_TCR0) = (uint16_t)count;
    V16(DMA_CHCR0) = 0x5C11u; /* auto-request burst, byte, both increment */
    dma_wait();
}

static void dma_copy_words(void *dst, const void *src, uint32_t words)
{
    V32(DMA_SAR0) = (uint32_t)(uintptr_t)src;
    V32(DMA_DAR0) = (uint32_t)(uintptr_t)dst;
    V16(DMA_TCR0) = (uint16_t)words;
    V16(DMA_CHCR0) = 0x5C19u; /* auto-request burst, word, both increment */
    dma_wait();
}

static void ensure_cleared(void)
{
    if (!clear_pending) return;
    memset(canvas, 0, sizeof(canvas));
    clear_pending = 0;
}

void console_video_init(void)
{
    uint16_t i;
    V16(VDP_MODE) = 0x0010u;       /* 224-line display, gamepad scan enable */
    for (i = 0; i < 256u; i++)
        V16(VDP_PALETTE + (uint32_t)i * 2u) = console_loopy_palette[i];
    V16(VDP_BM_SCROLLX) = 0;
    V16(VDP_BM_SCROLLY) = 0;       /* page 0 visible initially */
    V16(VDP_BM_SCREENX) = 0;
    V16(VDP_BM_SCREENY) = 0;
    V16(VDP_BM_WIDTH) = LOOPY_W - 1u;
    V16(VDP_BM_HEIGHT) = LOOPY_H - 1u;
    V16(VDP_BM_CTRL) = 1;          /* 8bpp shared 256x512 bitmap pages */
    V16(VDP_BM_SUBPAL) = 0;
    V16(VDP_BLEND) = 0;
    V16(VDP_SCREENPRIO) = 0x40;    /* screen A enable, priority mode 4 */
    V16(VDP_BACKDROP_B) = 0;
    V16(VDP_BACKDROP_A) = console_loopy_palette[0];
    V16(DMA_DMAOR) = 1;            /* DMAC master enable */
    V16(VDP_LAYER_CTRL) = 0xAA04;  /* screens A + bitmap layer BM0 only */
    memset(canvas, 0, sizeof(canvas));
    clear_pending = 0;
    frame_clock = 0;
    back_page = 1;
    last_ov_r = last_ov_g = last_ov_b = last_ov_a = 0;
    ov_dirty = 0;
    wait_vblank();                 /* let the controller matrix scan settle */
}

void console_video_shutdown(void)
{
    V16(VDP_LAYER_CTRL) = 0;
}

void console_video_begin(void)
{
    clear_pending = 1;
}

void console_video_map(const ConsoleImage *image, int16_t scroll)
{
    unsigned row;
    int s = scroll;
    int max_scroll;
    if (!image || !image->pixels || image->width < LOOPY_W) return;
    if (image->height < (uint16_t)(MACO_CAM_Y + LOOPY_H)) return;
    max_scroll = (int)image->width - (int)LOOPY_W;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    for (row = 0; row < LOOPY_H; row++) {
        const uint8_t *src = image->pixels +
            (uint32_t)(MACO_CAM_Y + row) * image->width + (unsigned)s;
        dma_copy_bytes(canvas + row * LOOPY_STRIDE, src, LOOPY_W);
    }
    clear_pending = 0;
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip)
{
    int dx0, dx1, dy0, dy1, dy;
    uint32_t stride;
    const uint8_t *src;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width ||
        (uint32_t)sy + height > image->height) return;
    if ((int)x >= (int)LOOPY_W || (int)y >= (int)LOOPY_H ||
        (int)x + (int)width <= 0 || (int)y + (int)height <= 0) return;
    ensure_cleared();
    dx0 = x < 0 ? -(int)x : 0;
    dx1 = ((int)x + (int)width > (int)LOOPY_W) ? (int)LOOPY_W - (int)x : (int)width;
    dy0 = y < 0 ? -(int)y : 0;
    dy1 = ((int)y + (int)height > (int)LOOPY_H) ? (int)LOOPY_H - (int)y : (int)height;
    stride = image->width;
    src = image->pixels;
    for (dy = dy0; dy < dy1; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1u - dy) : (unsigned)dy;
        const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
        uint8_t *drow = canvas + (unsigned)((int)y + dy) * LOOPY_STRIDE;
        int dx;
        for (dx = dx0; dx < dx1; dx++) {
            unsigned px = (flip & 1u) ? (unsigned)(width - 1u - dx) : (unsigned)dx;
            uint8_t pixel = srow[sx + px];
            if (pixel) drow[(int)x + dx] = pixel;
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color)
{
    (void)color;
    if (!text) return;
    ensure_cleared();
    while (*text && x < (int16_t)LOOPY_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        int row;
        for (row = 0; row < 8; row++) {
            int py = (int)y + row;
            unsigned bits = glyph[row];
            int col;
            if (!bits || py < 0 || py >= (int)LOOPY_H) continue;
            for (col = 0; col < 8; col++) {
                int px = (int)x + col;
                if (px < 0 || px >= (int)LOOPY_W) continue;
                if (bits & (0x80u >> col))
                    canvas[(unsigned)py * LOOPY_STRIDE + (unsigned)px] = LOOPY_WHITE;
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha)
{
    int dw, dh, x0, y0, dy, dx;
    int inv_sx, inv_sy;
    int sa, ca;
    int half_w, half_h;
    if (!image || !image->pixels || !image->width || !image->height) return;
    if (alpha < 16u) return;
    if (sx_pct <= 0) sx_pct = 100;
    if (sy_pct <= 0) sy_pct = 100;
    if (sx_pct == 100 && sy_pct == 100 && angle_deg == 0 && alpha >= 240u) {
        console_video_image(image, 0, 0, image->width, image->height,
                            (int16_t)(cx - (int16_t)(image->width / 2u)),
                            (int16_t)(cy - (int16_t)(image->height / 2u)), flip);
        return;
    }
    ensure_cleared();
    dw = ((int)image->width * (int)sx_pct) / 100;
    dh = ((int)image->height * (int)sy_pct) / 100;
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;
    if (dw > 256) dw = 256;
    if (dh > 224) dh = 224;
    if (angle_deg == 0) {
        int dy0, dy1, dx0, dx1;
        x0 = (int)cx - (dw >> 1);
        y0 = (int)cy - (dh >> 1);
        if (x0 >= (int)LOOPY_W || y0 >= (int)LOOPY_H || x0 + dw <= 0 || y0 + dh <= 0)
            return;
        inv_sx = ((int)image->width << 8) / dw;
        inv_sy = ((int)image->height << 8) / dh;
        dx0 = x0 < 0 ? -x0 : 0;
        dx1 = x0 + dw > (int)LOOPY_W ? (int)LOOPY_W - x0 : dw;
        dy0 = y0 < 0 ? -y0 : 0;
        dy1 = y0 + dh > (int)LOOPY_H ? (int)LOOPY_H - y0 : dh;
        for (dy = dy0; dy < dy1; dy++) {
            int sy = (dy * inv_sy) >> 8;
            const uint8_t *srow;
            uint8_t *drow = canvas + (unsigned)(y0 + dy) * LOOPY_STRIDE;
            if (flip & 2u) sy = (int)image->height - 1 - sy;
            srow = image->pixels + (uint32_t)sy * image->width;
            for (dx = dx0; dx < dx1; dx++) {
                int sx;
                uint8_t px;
                if (alpha < 192u && (((x0 + dx) ^ (y0 + dy)) & 1)) continue;
                sx = (dx * inv_sx) >> 8;
                if (flip & 1u) sx = (int)image->width - 1 - sx;
                px = srow[sx];
                if (px) drow[x0 + dx] = px;
            }
        }
        return;
    }
    /* Rotated + scaled blit using fixed-point 8-bit sine/cosine. */
    half_w = dw >> 1;
    half_h = dh >> 1;
    sa = loopy_sin_deg((int16_t)(-angle_deg));
    ca = loopy_cos_deg((int16_t)(-angle_deg));
    inv_sx = ((int)image->width << 8) / dw;
    inv_sy = ((int)image->height << 8) / dh;
    for (dy = -half_h; dy <= half_h; dy++) {
        int py = (int)cy + dy;
        uint8_t *drow;
        if (py < 0 || py >= (int)LOOPY_H) continue;
        drow = canvas + (unsigned)py * LOOPY_STRIDE;
        for (dx = -half_w; dx <= half_w; dx++) {
            int px = (int)cx + dx;
            int rx, ry, sx, sy;
            uint8_t color;
            if (px < 0 || px >= (int)LOOPY_W) continue;
            if (alpha < 192u && ((px ^ py) & 1)) continue;
            rx = (dx * ca - dy * sa) >> 8;
            ry = (dx * sa + dy * ca) >> 8;
            sx = ((rx + half_w) * inv_sx) >> 8;
            sy = ((ry + half_h) * inv_sy) >> 8;
            if (sx < 0 || sx >= (int)image->width || sy < 0 || sy >= (int)image->height) continue;
            if (flip & 1u) sx = (int)image->width - 1 - sx;
            if (flip & 2u) sy = (int)image->height - 1 - sy;
            color = image->pixels[(uint32_t)sy * image->width + (unsigned)sx];
            if (color) drow[px] = color;
        }
    }
}

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy)
{
    int horizon = (int)sky_sy > 0 && (int)sky_sy < (int)LOOPY_H ? (int)sky_sy : (int)(LOOPY_H / 2u - 16u);
    int sa = loopy_sin_deg(cam_a);
    int ca = loopy_cos_deg(cam_a);
    int z = zoom > 0 ? (int)zoom : 100;
    int fw, fh, y, x;
    if (!floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height) return;
    ensure_cleared();
    fw = (int)floor_img->width;
    fh = (int)floor_img->height;
    /* Sky band above horizon (fast split memcpy, zero per-pixel modulo). */
    if (sky_img && sky_img->pixels && sky_img->width && sky_img->height) {
        int sw = (int)sky_img->width;
        int sh = (int)sky_img->height;
        int sbase = sky_scroll % sw;
        if (sbase < 0) sbase += sw;
        for (y = 0; y < horizon; y++) {
            int sy = (y * sh) / horizon;
            const uint8_t *srow = sky_img->pixels + (uint32_t)sy * (unsigned)sw;
            uint8_t *drow = canvas + (unsigned)y * LOOPY_STRIDE;
            int done = 0;
            int sx = sbase;
            while (done < (int)LOOPY_W) {
                int chunk = sw - sx;
                if (chunk > (int)LOOPY_W - done) chunk = (int)LOOPY_W - done;
                memcpy(drow + done, srow + sx, (size_t)chunk);
                done += chunk;
                sx = 0;
            }
        }
    } else {
        memset(canvas, 0, (size_t)horizon * LOOPY_STRIDE);
    }
    /* Fast 2x2 chunky Mode 7 perspective floor matching common/raster.c (Q12 trig, Q16 world).
     * Downscaled floor bitmaps (1024x1024 -> 512x512) store their power-of-2 shift in
     * floor_img->native_tile so cam_x, cam_y and proj stay in original world units.
     * Renders 128 unique texels per pair of scanlines via branchless SH-1 asm
     * (~4x faster than 1x1 512x512 and ~10x faster than the old 1024x1024 C fallback). */
    {
        extern void loopy_m7_span_512_2x1_in(uint16_t *dst16, const uint8_t *floor_px,
                                             int32_t wx, int32_t wy,
                                             int32_t step_x2, int32_t step_y2,
                                             uint32_t pairs);
        static uint16_t inv_dz_q12[LOOPY_H];
        static uint8_t inv_dz_ready;
        uint8_t world_shift = (floor_img->native_tile <= 3u)
            ? (uint8_t)floor_img->native_tile : 0u;
        int32_t fx = (int32_t)ca << 4; /* Q8 -> Q12 */
        int32_t fy = (int32_t)sa << 4;
        int32_t rx = -fy;
        int32_t ry = fx;
        int32_t scale_pct = z;
        int32_t proj;
        int32_t cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
        int32_t cy_q16 = ((int32_t)cam_y << 16) >> world_shift;
        uint8_t grass_px = floor_img->pixels[0] ? floor_img->pixels[0] : floor_img->pixels[(uint32_t)fw * (uint32_t)fh >> 1];
        uint32_t grass32 = (uint32_t)grass_px | ((uint32_t)grass_px << 8) |
                           ((uint32_t)grass_px << 16) | ((uint32_t)grass_px << 24);
        int is_512 = (fw == 512 && fh == 512);
        if (!inv_dz_ready) {
            int k;
            for (k = 1; k < (int)LOOPY_H; k++)
                inv_dz_q12[k] = (uint16_t)(4096u / (uint32_t)k);
            inv_dz_ready = 1u;
        }
        if (scale_pct < 30) scale_pct = 30;
        if (scale_pct > 400) scale_pct = 400;
        proj = ((4200 * 100) / scale_pct) >> world_shift;
        for (y = horizon; y < (int)LOOPY_H; y += 2) {
            int32_t dz = (int32_t)(y - horizon) + 1;
            int32_t dist_q4 = (proj * (int32_t)inv_dz_q12[dz]) >> 8; /* (proj << 4) / dz */
            int32_t step_x = (rx * dist_q4) >> 7; /* half_w = 128 */
            int32_t step_y = (ry * dist_q4) >> 7;
            int32_t step_x2 = step_x << 1;
            int32_t step_y2 = step_y << 1;
            int32_t wx = cx_q16 + fx * dist_q4 - (step_x << 7);
            int32_t wy = cy_q16 + fy * dist_q4 - (step_y << 7);
            uint8_t *drow = canvas + (unsigned)y * LOOPY_STRIDE;
            uint16_t *drow16 = (uint16_t *)(void *)drow;
            if (is_512) {
                int32_t wx_end = wx + step_x * (int32_t)(LOOPY_W - 2u);
                int32_t wy_end = wy + step_y * (int32_t)(LOOPY_W - 2u);
                int32_t tx0 = wx >> 16, ty0 = wy >> 16;
                int32_t tx1 = wx_end >> 16, ty1 = wy_end >> 16;
                if ((uint32_t)tx0 < 512u && (uint32_t)tx1 < 512u &&
                    (uint32_t)ty0 < 512u && (uint32_t)ty1 < 512u) {
                    /* Entire scanline inside 512x512: branchless SH-1 2x1 asm loop. */
                    loopy_m7_span_512_2x1_in(drow16, floor_img->pixels, wx, wy,
                                             step_x2, step_y2, LOOPY_W >> 1);
                } else if ((tx0 < 0 && tx1 < 0) || (tx0 >= 512 && tx1 >= 512) ||
                           (ty0 < 0 && ty1 < 0) || (ty0 >= 512 && ty1 >= 512)) {
                    uint32_t *d32 = (uint32_t *)(void *)drow;
                    for (x = 0; x < (int)(LOOPY_W / 4u); x++) d32[x] = grass32;
                } else {
                    for (x = 0; x < (int)(LOOPY_W >> 1); x++) {
                        int32_t tx = wx >> 16;
                        int32_t ty = wy >> 16;
                        uint8_t px = ((uint32_t)tx < 512u && (uint32_t)ty < 512u)
                            ? floor_img->pixels[((uint32_t)ty << 9) + (uint32_t)tx]
                            : grass_px;
                        drow16[x] = (uint16_t)(((uint16_t)px << 8) | px);
                        wx += step_x2;
                        wy += step_y2;
                    }
                }
            } else {
                for (x = 0; x < (int)(LOOPY_W >> 1); x++) {
                    int32_t tx = wx >> 16;
                    int32_t ty = wy >> 16;
                    uint8_t px = ((uint32_t)tx < (uint32_t)fw && (uint32_t)ty < (uint32_t)fh)
                        ? floor_img->pixels[(uint32_t)ty * (unsigned)fw + (uint32_t)tx]
                        : grass_px;
                    drow16[x] = (uint16_t)(((uint16_t)px << 8) | px);
                    wx += step_x2;
                    wy += step_y2;
                }
            }
            if (y + 1 < (int)LOOPY_H) {
                memcpy(drow + LOOPY_STRIDE, drow, LOOPY_STRIDE);
            }
        }
    }
    clear_pending = 0;
}

void console_video_post_fx(uint8_t hdma_type, int16_t p1, int16_t p2,
                           uint8_t mosaic, int16_t wx1, int16_t wy1,
                           int16_t wx2, int16_t wy2)
{
    static uint8_t row_tmp[LOOPY_W];
    int y, x;
    if (hdma_type == 1) {
        static uint8_t wave_phase;
        int amp = p1 > 0 ? (p1 > 16 ? 16 : p1) : 4;
        wave_phase = (uint8_t)(wave_phase + (p2 ? (uint8_t)p2 : 2u));
        for (y = 0; y < (int)LOOPY_H; y++) {
            int shift = (loopy_sin64[(uint8_t)(y + wave_phase) & 63u] * amp) >> 8;
            uint8_t *row = canvas + (unsigned)y * LOOPY_STRIDE;
            if (!shift) continue;
            memcpy(row_tmp, row, LOOPY_W);
            for (x = 0; x < (int)LOOPY_W; x++) {
                int sx = x - shift;
                if (sx < 0) sx += (int)LOOPY_W;
                else if (sx >= (int)LOOPY_W) sx -= (int)LOOPY_W;
                row[x] = row_tmp[sx];
            }
        }
    } else if (hdma_type == 4 && p2 != 0) {
        int split_y = (p1 > 0 && p1 < (int)LOOPY_H) ? p1 : (int)(LOOPY_H / 2u);
        int shift = p2 % (int)LOOPY_W;
        if (shift < 0) shift += (int)LOOPY_W;
        for (y = split_y; y < (int)LOOPY_H; y++) {
            uint8_t *row = canvas + (unsigned)y * LOOPY_STRIDE;
            memcpy(row_tmp, row, LOOPY_W);
            for (x = 0; x < (int)LOOPY_W; x++) {
                int sx = x - shift;
                if (sx < 0) sx += (int)LOOPY_W;
                row[x] = row_tmp[sx];
            }
        }
    }
    if (mosaic > 1u) {
        int block = mosaic > 16u ? 16 : (int)mosaic;
        for (y = 0; y < (int)LOOPY_H; y += block) {
            uint8_t *src_row = canvas + (unsigned)y * LOOPY_STRIDE;
            for (x = 0; x < (int)LOOPY_W; x += block) {
                uint8_t px = src_row[x];
                int by, bx;
                for (by = y; by < y + block && by < (int)LOOPY_H; by++) {
                    uint8_t *drow = canvas + (unsigned)by * LOOPY_STRIDE;
                    for (bx = x; bx < x + block && bx < (int)LOOPY_W; bx++)
                        drow[bx] = px;
                }
            }
        }
    }
    if (wx2 > wx1 && wy2 > wy1) {
        for (y = 0; y < (int)LOOPY_H; y++) {
            uint8_t *row = canvas + (unsigned)y * LOOPY_STRIDE;
            if (y < wy1 || y >= wy2) {
                memset(row, 0, LOOPY_W);
            } else {
                if (wx1 > 0) memset(row, 0, (size_t)(wx1 < (int)LOOPY_W ? wx1 : (int)LOOPY_W));
                if (wx2 < (int)LOOPY_W) memset(row + (wx2 > 0 ? wx2 : 0), 0, (size_t)((int)LOOPY_W - (wx2 > 0 ? wx2 : 0)));
            }
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha)
{
    /* Real RH-7500 hardware palette fade/tint (zero per-pixel cost). */
    uint16_t i;
    if (!ov_dirty && red == last_ov_r && green == last_ov_g &&
        blue == last_ov_b && alpha == last_ov_a)
        return;
    last_ov_r = red;
    last_ov_g = green;
    last_ov_b = blue;
    last_ov_a = alpha;
    ov_dirty = 0;
    if (alpha == 0u) {
        for (i = 0; i < 256u; i++)
            V16(VDP_PALETTE + (uint32_t)i * 2u) = console_loopy_palette[i];
        return;
    }
    {
        uint32_t tr = (uint32_t)(red >> 3);
        uint32_t tg = (uint32_t)(green >> 3);
        uint32_t tb = (uint32_t)(blue >> 3);
        uint32_t a = alpha;
        uint32_t inv = 255u - a;
        for (i = 0; i < 256u; i++) {
            uint16_t src = console_loopy_palette[i];
            uint32_t r = (src >> 10) & 31u;
            uint32_t g = (src >> 5) & 31u;
            uint32_t b = src & 31u;
            r = (r * inv + tr * a) >> 8;
            g = (g * inv + tg * a) >> 8;
            b = (b * inv + tb * a) >> 8;
            V16(VDP_PALETTE + (uint32_t)i * 2u) = (uint16_t)((r << 10) | (g << 5) | b);
        }
    }
}

void console_video_present(void)
{
    ensure_cleared();
    dma_copy_words((void *)(uintptr_t)(VDP_BITMAP + (back_page ? 0x10000u : 0u)),
                   canvas, (LOOPY_W * LOOPY_H) / 2u);
    wait_vblank();
    V16(VDP_BM_SCROLLY) = back_page ? 0x0100u : 0x0000u;
    back_page = (uint8_t)(back_page ^ 1u);
    frame_clock++;
}

uint16_t console_input_poll_ex(void)
{
    uint16_t keys = 0;
    uint16_t pad0 = V16(VDP_GAMEPAD0);
    uint16_t pad1 = V16(VDP_GAMEPAD1);
    if (pad1 & 0x0001u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (pad1 & 0x0002u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (pad1 & 0x0004u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (pad1 & 0x0008u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad0 & 0x0100u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* A */
    if (pad0 & 0x0800u) keys |= (uint16_t)(1u << HAL_KEY_ESC);    /* B */
    if (pad0 & 0x0002u) keys |= (uint16_t)(1u << HAL_KEY_ENTER);  /* Start */
    if (pad0 & 0x0400u) keys |= (uint16_t)(1u << HAL_KEY_SELECT); /* C */
    if (pad0 & 0x0200u) keys |= (uint16_t)(1u << HAL_KEY_X);      /* D */
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60u; }

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = NULL;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}
