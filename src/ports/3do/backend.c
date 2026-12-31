/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native 3DO (ARM60, Portfolio OS) backend. GPL-2.0.
 *
 * Uses the public Portfolio graphics folio (CreateBasicDisplay) for a
 * double-buffered 320x240 NTSC display. The game draws into a 320x240
 * 15-bit RGB software canvas (320x240) which is converted each frame into
 * the 3DO left/right paired 16-bit frame buffer words (even row in the high
 * half, odd row in the low half). Input is read with the Portfolio control
 * pad API. Audio lives in audio.c (square.dsp synthesis oscillators). */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "maco_rt.h"
#include "game_console_font.h"

#include "displayutils.h"
#include "graphics.h"
#include "io.h"
#include "filefunctions.h"
#include "filesystem.h"
#include "controlpad.h"
#include "event.h"
#include "mem.h"

#define DO_W 320u
#define DO_H 240u
#define DO_PIXELS (DO_W * DO_H)

static ScreenContext sc;
static Item vbl_ioreq;
static uint8_t video_ok;
static int cur_screen;
#define DO_HW_SPR_CAP 16
static CCB do_cels[DO_HW_SPR_CAP];
static uint16_t do_cel_pix[DO_HW_SPR_CAP][64 * 64];
static uint8_t do_hw_spr_count;

void console_hw_begin_sprites(void) {
    do_hw_spr_count = 0;
}
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    uint8_t idx;
    uint16_t y, x, w, h;
    int32_t sxp, syp, dw, dh, x0, y0;
    uint32_t hdx, vdy;
    const uint16_t *src;
    uint16_t *dst;
    CCB *c;
    (void)image; (void)cx; (void)cy; (void)flip; (void)sx; (void)sy;
    (void)angle; (void)alpha; (void)blend_mode;
    /* Route sprites through the 15-bit canvas blitter so Mode 7 ground, scaled
     * karts, shadows and HUD text composite cleanly in Opera and real 3DO HW. */
    return 0;
}
void console_hw_end_sprites(void) {}
static union {
    uint32_t words[DO_PIXELS / 2u];
    uint16_t pix[DO_PIXELS];
} canvas;
static uint16_t overlay_lut[32768];
static uint16_t frame_clock;
static int16_t dirty_x0, dirty_y0, dirty_x1, dirty_y1;
static int16_t prev_x0, prev_y0, prev_x1, prev_y1;
#define DO_HUD_MAX 4096
static uint16_t hud_idx[DO_HUD_MAX];
static uint16_t hud_val[DO_HUD_MAX];
static uint16_t hud_count;
static uint8_t hud_overflow;
#ifdef MACONDO_HAS_VIDEO
static uint16_t vid_lut[256];
static uint32_t vid_lut_hi[256];
static uint32_t vid_lut_lo[256];
static uint32_t vid_lut2[256];
static uint32_t vid_last_gen, vid_last_pal_gen;
static uint16_t vid_last_w, vid_last_h;
static uint8_t direct_active;
#endif
#define DO_TEXT_CMDS 32
#define DO_TEXT_SIZE 64

static uint8_t cur_text_count;
static int16_t cur_text_x[DO_TEXT_CMDS], cur_text_y[DO_TEXT_CMDS];
static uint8_t cur_text_len[DO_TEXT_CMDS];
static char cur_text_buf[DO_TEXT_CMDS][DO_TEXT_SIZE];
static uint8_t prev_text_count;
static int16_t prev_text_x[DO_TEXT_CMDS], prev_text_y[DO_TEXT_CMDS];
static uint8_t prev_text_len[DO_TEXT_CMDS];
static char prev_text_buf[DO_TEXT_CMDS][DO_TEXT_SIZE];
static uint8_t prev_text_valid;
static uint8_t canvas_cleared;
static uint8_t text_overflow;
static uint8_t frame_nontext;
static uint8_t text_rendered;


static void mark_dirty(int x0, int y0, int x1, int y1) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > (int)DO_W) x1 = (int)DO_W;
    if (y1 > (int)DO_H) y1 = (int)DO_H;
    if (x0 >= x1 || y0 >= y1) return;
    if (dirty_x1 <= dirty_x0 || dirty_y1 <= dirty_y0) {
        dirty_x0 = (int16_t)x0; dirty_y0 = (int16_t)y0;
        dirty_x1 = (int16_t)x1; dirty_y1 = (int16_t)y1;
    } else {
        if (x0 < dirty_x0) dirty_x0 = (int16_t)x0;
        if (y0 < dirty_y0) dirty_y0 = (int16_t)y0;
        if (x1 > dirty_x1) dirty_x1 = (int16_t)x1;
        if (y1 > dirty_y1) dirty_y1 = (int16_t)y1;
    }
}

static void clear_rect(int x0, int y0, int x1, int y1) {
    int y;
    if (x0 >= x1 || y0 >= y1) return;
    for (y = y0; y < y1; y++) {
        uint16_t* row = canvas.pix + (unsigned)y * DO_W;
        int x = x0;
        if ((x & 1) != 0) row[x++] = 0;
        if ((((uintptr_t)(row + x)) & 3u) == 0u) {
            uint32_t* w = (uint32_t*)(void*)(row + x);
            while (x + 1 < x1) { *w++ = 0u; x += 2; }
        }
        while (x < x1) row[x++] = 0;
    }
}

void console_video_init(void) {
    int i;
    Item disp;
    for (i = 0; i < (int)DO_PIXELS; i++) canvas.pix[i] = 0;
    dirty_x0 = dirty_y0 = dirty_x1 = dirty_y1 = 0;
    prev_x0 = prev_y0 = prev_x1 = prev_y1 = 0;
    prev_text_valid = 0u;
    cur_text_count = 0u;
    prev_text_count = 0u;
    canvas_cleared = 0u;
    text_overflow = 0u;
    frame_nontext = 0u;
    text_rendered = 0u;
    hud_count = 0u;
    hud_overflow = 0u;
#ifdef MACONDO_HAS_VIDEO
    vid_last_gen = 0u;
    vid_last_pal_gen = 0u;
    vid_last_w = vid_last_h = 0u;
    direct_active = 0u;
    macondo_video_set_direct(1);
#endif
    video_ok = 0;
    cur_screen = 0;
    frame_clock = 0;
    InitControlPad(1);
    disp = CreateBasicDisplay(&sc, DI_TYPE_NTSC, 2);
    if (disp < 0) return;
    for (i = 0; i < (int)sc.sc_NumScreens; i++) {
        DisableHAVG(sc.sc_ScreenItems[i]);
        DisableVAVG(sc.sc_ScreenItems[i]);
    }
    vbl_ioreq = CreateVBLIOReq();
    DisplayScreen(sc.sc_ScreenItems[0], 0);
    video_ok = 1;
}

void console_video_shutdown(void) {
    if (!video_ok) return;
    if (vbl_ioreq >= 0) DeleteVBLIOReq(vbl_ioreq);
    DeleteBasicDisplay(&sc);
    video_ok = 0;
}

static void prepare_canvas(void) {
    if (canvas_cleared) return;
    if (prev_x1 > prev_x0 && prev_y1 > prev_y0)
        clear_rect(prev_x0, prev_y0, prev_x1, prev_y1);
    canvas_cleared = 1u;
}

static void draw_text_pixels(const char *text, int16_t x, int16_t y) {
    int16_t startx = x;
    while (*text && x < (int)DO_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        int row;
        for (row = 0; row < 8; row++) {
            int py = (int)y + row;
            unsigned bits;
            int col;
            if (py < 0 || py >= (int)DO_H) continue;
            bits = glyph[row];
            if (!bits) continue;
            for (col = 0; col < 8; col++) {
                int px = (int)x + col;
                if (px < 0 || px >= (int)DO_W) continue;
                if (bits & (0x80u >> col)) canvas.pix[py * DO_W + px] = 0x7FFFu;
            }
        }
        x = (int16_t)(x + 8);
    }
    if (x > startx) mark_dirty(startx, y, x, (int)y + 8);
}

static void render_pending_text(void) {
    uint8_t i;
    if (text_rendered) return;
    if (!cur_text_count) {
        text_rendered = 1u;
        return;
    }
    prepare_canvas();
    for (i = 0; i < cur_text_count; i++)
        draw_text_pixels(cur_text_buf[i], cur_text_x[i], cur_text_y[i]);
    text_rendered = 1u;
}

void console_video_begin(void) {
#ifdef MACONDO_HAS_VIDEO
    extern void macondo_3do_audio_clock(void);
    macondo_3do_audio_clock();
#endif
    dirty_x0 = dirty_y0 = dirty_x1 = dirty_y1 = 0;
    cur_text_count = 0u;
    text_overflow = 0u;
    frame_nontext = 0u;
    text_rendered = 0u;
    canvas_cleared = 0u;
    do_hw_spr_count = 0u;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    unsigned row, x;
    int s, max_scroll;
    if (!image || !image->pixels || image->width < DO_W) return;
    frame_nontext = 1u;
    render_pending_text();
    prepare_canvas();
    mark_dirty(0, 0, (int)DO_W, (int)DO_H);
    max_scroll = (int)image->width - (int)DO_W;
    s = scroll;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    for (row = 0; row < DO_H; row++) {
        unsigned sy = (unsigned)MACO_CAM_Y + row;
        uint16_t *dst = canvas.pix + row * DO_W;
        if (sy >= image->height) {
            for (x = 0; x < DO_W / 2u; x++) canvas.words[row * (DO_W / 2u) + x] = 0;
            continue;
        }
        {
            const uint16_t *src = image->pixels + (uint32_t)sy * image->width + (unsigned)s;
            uint32_t *dstw = canvas.words + row * (DO_W / 2u);
            if (((uintptr_t)src & 3u) == 0u && ((uintptr_t)dstw & 3u) == 0u) {
                const uint32_t *srcw = (const uint32_t *)(const void *)src;
                for (x = 0; x < DO_W / 2u; x++) {
                    uint32_t w = srcw[x];
                    dstw[x] = (w >> 1) & 0x7FFF7FFFu;
                }
            } else {
                for (x = 0; x < DO_W; x++) {
                    uint16_t p = src[x];
                    dst[x] = (p & 1u) ? (uint16_t)(p >> 1) : 0u;
                }
            }
        }
    }
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    int left, top, right, bottom, dy, dx;
    unsigned stride;
    const uint16_t *src;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    left = x < 0 ? -x : 0;
    top = y < 0 ? -y : 0;
    right = (int)x + (int)width > (int)DO_W ? (int)DO_W - x : (int)width;
    bottom = (int)y + (int)height > (int)DO_H ? (int)DO_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    frame_nontext = 1u;
    render_pending_text();
    prepare_canvas();
    mark_dirty(x + left, y + top, x + right, y + bottom);
    stride = image->width;
    src = image->pixels;
    for (dy = top; dy < bottom; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
        const uint16_t *srow = src + (uint32_t)(sy + py) * stride;
        uint16_t *drow = canvas.pix + (uint32_t)(y + dy) * DO_W;
        if (flip == 0) {
            for (dx = left; dx < right; dx++) {
                uint16_t p = srow[sx + (unsigned)dx];
                if (p & 1u) drow[x + dx] = (uint16_t)(p >> 1);
            }
        } else {
            for (dx = left; dx < right; dx++) {
                unsigned px = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                uint16_t p = srow[sx + px];
                if (p & 1u) drow[x + dx] = (uint16_t)(p >> 1);
            }
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    uint8_t len;
    (void)color;
    if (!text) return;
    if (frame_nontext || text_overflow) {
        prepare_canvas();
        draw_text_pixels(text, x, y);
        return;
    }
    len = 0u;
    while (text[len] && len < DO_TEXT_SIZE - 1u) len++;
    if (cur_text_count >= DO_TEXT_CMDS || text[len] != '\0') {
        render_pending_text();
        text_overflow = 1u;
        prepare_canvas();
        draw_text_pixels(text, x, y);
        return;
    }
    cur_text_x[cur_text_count] = x;
    cur_text_y[cur_text_count] = y;
    cur_text_len[cur_text_count] = len;
    {
        uint8_t i;
        for (i = 0; i < len; i++) cur_text_buf[cur_text_count][i] = text[i];
        cur_text_buf[cur_text_count][len] = '\0';
    }
    cur_text_count++;
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    unsigned i, v;
    unsigned tr, tg, tb, keep;
    uint8_t rlut[32], glut[32], blut[32];
    if (!alpha) return;
    frame_nontext = 1u;
    render_pending_text();
    prepare_canvas();
    mark_dirty(0, 0, (int)DO_W, (int)DO_H);
    tr = ((unsigned)red * 31u + 127u) / 255u;
    tg = ((unsigned)green * 31u + 127u) / 255u;
    tb = ((unsigned)blue * 31u + 127u) / 255u;
    if (alpha == 255u) {
        uint16_t color = (uint16_t)((tr << 10) | (tg << 5) | tb);
        for (i = 0; i < DO_PIXELS; i++) canvas.pix[i] = color;
        return;
    }
    keep = 255u - alpha;
    for (v = 0; v < 32u; v++) {
        rlut[v] = (uint8_t)((v * keep + tr * alpha + 127u) / 255u);
        glut[v] = (uint8_t)((v * keep + tg * alpha + 127u) / 255u);
        blut[v] = (uint8_t)((v * keep + tb * alpha + 127u) / 255u);
    }
    for (v = 0; v < 32768u; v++) {
        overlay_lut[v] = (uint16_t)(((uint16_t)rlut[(v >> 10) & 31u] << 10) |
                                    ((uint16_t)glut[(v >> 5) & 31u] << 5) |
                                    (uint16_t)blut[v & 31u]);
    }
    for (i = 0; i < DO_PIXELS; i++) canvas.pix[i] = overlay_lut[canvas.pix[i] & 0x7FFFu];
}

#ifdef MACONDO_HAS_VIDEO
static void save_text_cache(void) {
    uint8_t i;
    prev_text_count = cur_text_count;
    for (i = 0; i < cur_text_count; i++) {
        uint8_t j;
        prev_text_x[i] = cur_text_x[i];
        prev_text_y[i] = cur_text_y[i];
        prev_text_len[i] = cur_text_len[i];
        for (j = 0; j <= cur_text_len[i]; j++) prev_text_buf[i][j] = cur_text_buf[i][j];
    }
}

static uint8_t text_cache_matches(void) {
    uint8_t i;
    if (!prev_text_valid || frame_nontext || text_overflow) return 0;
    if (cur_text_count != prev_text_count) return 0;
    for (i = 0; i < cur_text_count; i++) {
        uint8_t j;
        if (cur_text_x[i] != prev_text_x[i] || cur_text_y[i] != prev_text_y[i] ||
            cur_text_len[i] != prev_text_len[i]) return 0;
        for (j = 0; j < cur_text_len[i]; j++)
            if (cur_text_buf[i][j] != prev_text_buf[i][j]) return 0;
    }
    return 1;
}

static void commit_hud_cache(void) {
    prev_x0 = dirty_x0; prev_y0 = dirty_y0;
    prev_x1 = dirty_x1; prev_y1 = dirty_y1;
    if (!frame_nontext && !text_overflow) {
        save_text_cache();
        prev_text_valid = 1u;
    } else {
        prev_text_valid = 0u;
    }
}

static void build_hud_list(void) {
    int x, y;
    hud_count = 0u;
    hud_overflow = 0u;
    if (dirty_x1 <= dirty_x0 || dirty_y1 <= dirty_y0) return;
    for (y = dirty_y0; y < dirty_y1; y++) {
        unsigned off = (unsigned)y * DO_W;
        for (x = dirty_x0; x < dirty_x1; x++) {
            uint16_t c = canvas.pix[off + (unsigned)x];
            if (!c) continue;
            if (hud_count >= DO_HUD_MAX) { hud_overflow = 1u; return; }
            hud_idx[hud_count] = (uint16_t)(((unsigned)(y >> 1) * DO_W) + (unsigned)x);
            hud_val[hud_count] = (uint16_t)(c | ((y & 1) ? 0x8000u : 0u));
            hud_count++;
        }
    }
}

static uint8_t finalize_hud_direct(uint8_t force) {
    if (!force && text_cache_matches()) return 0;
    prepare_canvas();
    render_pending_text();
    commit_hud_cache();
    build_hud_list();
    return 1;
}

static void finalize_canvas_nondirect(void) {
    if (text_cache_matches()) return;
    prepare_canvas();
    render_pending_text();
    commit_hud_cache();
}

static void compose_direct_video(uint32_t* fb, const uint8_t* vp,
                                 uint16_t vw, uint16_t vh) {
    unsigned pair, x, r, i;
    int x0 = ((int)DO_W - (int)vw) / 2;
    int y0 = ((int)DO_H - (int)vh) / 2;
    int y;
    if ((uint32_t)vw * 2u <= DO_W && (uint32_t)vh * 2u <= DO_H &&
        ((((int)DO_W - (int)vw * 2) >> 1) & 1) == 0 &&
        ((((int)DO_H - (int)vh * 2) >> 1) & 1) == 0) {
        int sx0 = ((int)DO_W - (int)vw * 2) >> 1;
        int sy0 = ((int)DO_H - (int)vh * 2) >> 1;
        for (r = 0; r < vh; r++) {
            const uint8_t* src = vp + (uint32_t)r * vw;
            uint32_t* dst = fb + (unsigned)((sy0 >> 1) + (int)r) * DO_W + sx0;
            for (x = 0; x + 3u < vw; x += 4u) {
                uint32_t w0 = vid_lut2[src[x]];
                uint32_t w1 = vid_lut2[src[x + 1u]];
                uint32_t w2 = vid_lut2[src[x + 2u]];
                uint32_t w3 = vid_lut2[src[x + 3u]];
                dst[x * 2u] = w0; dst[x * 2u + 1u] = w0;
                dst[x * 2u + 2u] = w1; dst[x * 2u + 3u] = w1;
                dst[x * 2u + 4u] = w2; dst[x * 2u + 5u] = w2;
                dst[x * 2u + 6u] = w3; dst[x * 2u + 7u] = w3;
            }
            for (; x < vw; x++) {
                uint32_t w = vid_lut2[src[x]];
                dst[x * 2u] = w;
                dst[x * 2u + 1u] = w;
            }
        }
    } else if (x0 >= 0 && y0 >= 0 && ((x0 | y0 | (int)vw | (int)vh) & 1) == 0) {
        for (pair = 0; pair < (unsigned)(vh >> 1); pair++) {
            const uint8_t* se = vp + (uint32_t)(pair * 2u) * vw;
            const uint8_t* so = se + vw;
            uint32_t* dst = fb + (uint32_t)((y0 >> 1) + (int)pair) * DO_W + x0;
            for (x = 0; x + 3u < vw; x += 4u) {
                dst[x] = vid_lut_hi[se[x]] | vid_lut_lo[so[x]];
                dst[x + 1u] = vid_lut_hi[se[x + 1u]] | vid_lut_lo[so[x + 1u]];
                dst[x + 2u] = vid_lut_hi[se[x + 2u]] | vid_lut_lo[so[x + 2u]];
                dst[x + 3u] = vid_lut_hi[se[x + 3u]] | vid_lut_lo[so[x + 3u]];
            }
            for (; x < vw; x++)
                dst[x] = vid_lut_hi[se[x]] | vid_lut_lo[so[x]];
        }
    } else {
        for (pair = 0; pair < DO_H / 2u; pair++) {
            unsigned ye = pair * 2u;
            unsigned yo = ye + 1u;
            const uint8_t* se = NULL;
            const uint8_t* so = NULL;
            uint32_t* dst = fb + pair * DO_W;
            if ((int)ye >= y0 && (int)ye < y0 + (int)vh)
                se = vp + (uint32_t)((int)ye - y0) * vw;
            if ((int)yo >= y0 && (int)yo < y0 + (int)vh)
                so = vp + (uint32_t)((int)yo - y0) * vw;
            for (x = 0; x < DO_W; x++) {
                int vx = (int)x - x0;
                uint16_t ce = 0, co = 0;
                if (vx >= 0 && vx < (int)vw) {
                    if (se) ce = vid_lut[se[vx]];
                    if (so) co = vid_lut[so[vx]];
                }
                dst[x] = ((uint32_t)ce << 16) | (uint32_t)co;
            }
        }
    }
    if (!hud_overflow) {
        for (i = 0u; i < hud_count; i++) {
            uint16_t idx = hud_idx[i];
            uint16_t v = hud_val[i];
            uint16_t c = (uint16_t)(v & 0x7FFFu);
            if (v & 0x8000u)
                fb[idx] = (fb[idx] & 0xFFFF0000u) | (uint32_t)c;
            else
                fb[idx] = (fb[idx] & 0x0000FFFFu) | ((uint32_t)c << 16);
        }
    } else {
        for (y = prev_y0; y < prev_y1; y++) {
            const uint16_t* src = canvas.pix + (unsigned)y * DO_W;
            uint32_t* drow = fb + (unsigned)(y >> 1) * DO_W;
            if ((y & 1) == 0) {
                for (x = (unsigned)prev_x0; x < (unsigned)prev_x1; x++) {
                    uint16_t c = src[x];
                    if (c) drow[x] = (drow[x] & 0xFFFFu) | ((uint32_t)c << 16);
                }
            } else {
                for (x = (unsigned)prev_x0; x < (unsigned)prev_x1; x++) {
                    uint16_t c = src[x];
                    if (c) drow[x] = (drow[x] & 0xFFFF0000u) | (uint32_t)c;
                }
            }
        }
    }
}
static void clear_video_buffers(void) {
    int s;
    unsigned i;
    for (s = 0; s < (int)sc.sc_NumScreens; s++) {
        uint32_t* fb = (uint32_t*)(void*)sc.sc_Bitmaps[s]->bm_Buffer;
        for (i = 0; i < DO_PIXELS / 2u; i++) fb[i] = 0u;
    }
}

#endif

void console_video_present(void) {
    unsigned pair, x;
    uint32_t *fb;
    Bitmap *bm;
    if (!video_ok) {
        frame_clock++;
        return;
    }
#ifdef MACONDO_HAS_VIDEO
    {
        const uint8_t* vp = NULL;
        const uint16_t* vpal = NULL;
        uint16_t vw = 0, vh = 0, vpal_count = 0;
        uint32_t vgen = 0, pgen = 0;
        if (macondo_video_get_indexed_frame(&vp, &vw, &vh, &vpal, &vpal_count,
                                             &vgen, &pgen) &&
            vp && vw && vh && vw <= DO_W && vh <= DO_H) {
            uint8_t video_changed = (uint8_t)(!direct_active ||
                vgen != vid_last_gen || pgen != vid_last_pal_gen ||
                vw != vid_last_w || vh != vid_last_h);
            uint8_t hud_changed = finalize_hud_direct((uint8_t)!direct_active);
            if (pgen != vid_last_pal_gen || !direct_active ||
                vw != vid_last_w || vh != vid_last_h) {
                unsigned i, n = (unsigned)vpal_count;
                if (n > 256u) n = 256u;
                for (i = 0; i < n; i++) {
                    uint16_t p = vpal[i];
                    uint16_t r = (uint16_t)((p >> 11) & 31u);
                    uint16_t g = (uint16_t)((p >> 6) & 31u);
                    uint16_t b = (uint16_t)((p >> 1) & 31u);
                    vid_lut[i] = (uint16_t)((r << 10) | (g << 5) | b);
                    vid_lut_lo[i] = (uint32_t)vid_lut[i];
                    vid_lut_hi[i] = (uint32_t)vid_lut[i] << 16;
                    vid_lut2[i] = ((uint32_t)vid_lut[i] << 16) | (uint32_t)vid_lut[i];
                }
            }
            if (video_changed || hud_changed) {
                if (!direct_active || vw != vid_last_w || vh != vid_last_h)
                    clear_video_buffers();
                bm = sc.sc_Bitmaps[cur_screen];
                fb = (uint32_t *)(void *)bm->bm_Buffer;
                compose_direct_video(fb, vp, vw, vh);
                DisplayScreen(sc.sc_ScreenItems[cur_screen], 0);
                cur_screen ^= 1;
            } else {
                if (vbl_ioreq >= 0) WaitVBL(vbl_ioreq, 1);
            }
            vid_last_gen = vgen;
            vid_last_pal_gen = pgen;
            vid_last_w = vw;
            vid_last_h = vh;
            direct_active = 1u;
            frame_clock++;
            return;
        }
        direct_active = 0u;
    }
#endif
    finalize_canvas_nondirect();
    bm = sc.sc_Bitmaps[cur_screen];
    fb = (uint32_t *)(void *)bm->bm_Buffer;
    /* Optimized 32-bit paired scanline present (halves ARM60 loads). */
    for (pair = 0; pair < DO_H / 2u; pair++) {
        const uint32_t *r0 = (const uint32_t *)(const void *)(canvas.pix + (pair * 2u) * DO_W);
        const uint32_t *r1 = (const uint32_t *)(const void *)(canvas.pix + (pair * 2u + 1u) * DO_W);
        uint32_t *dst = fb + pair * DO_W;
        for (x = 0; x < DO_W / 2u; x += 2u) {
            uint32_t w0 = r0[x];
            uint32_t v0 = r1[x];
            uint32_t w1 = r0[x + 1u];
            uint32_t v1 = r1[x + 1u];
            /* Big-endian ARM60: high half = even x, low half = odd x. */
            dst[x * 2u]      = (w0 & 0xFFFF0000u) | (v0 >> 16);
            dst[x * 2u + 1u] = (w0 << 16) | (v0 & 0xFFFFu);
            dst[x * 2u + 2u] = (w1 & 0xFFFF0000u) | (v1 >> 16);
            dst[x * 2u + 3u] = (w1 << 16) | (v1 & 0xFFFFu);
        }
    }
    if (do_hw_spr_count > 0u) {
        DrawCels(sc.sc_BitmapItems[cur_screen], &do_cels[0]);
    }
    DisplayScreen(sc.sc_ScreenItems[cur_screen], 0);
    cur_screen ^= 1;
    frame_clock++;
}

uint16_t console_input_poll_ex(void) {
    u32 buttons = 0;
    uint16_t keys = 0;
    /* Continuous bits return the held state every frame instead of edges. */
    if (DoControlPad(1, &buttons,
                     ControlUp | ControlDown | ControlLeft | ControlRight |
                     ControlA | ControlB | ControlC | ControlStart | ControlX |
                     ControlLeftShift | ControlRightShift) < 0)
        buttons = 0;
    if (buttons & ControlUp) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (buttons & ControlDown) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (buttons & ControlLeft) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (buttons & ControlRight) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (buttons & (ControlB | ControlC)) keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (buttons & (ControlStart | ControlA)) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (buttons & ControlX) keys |= (uint16_t)(1u << HAL_KEY_ESC);
    if (buttons & ControlC) keys |= (uint16_t)(1u << HAL_KEY_X);
    if (buttons & ControlLeftShift) keys |= (uint16_t)(1u << HAL_KEY_L);
    if (buttons & ControlRightShift) keys |= (uint16_t)(1u << HAL_KEY_R);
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
    return 60;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas c;
#ifdef MACONDO_HAS_VIDEO
    c.pixels = canvas.pix;
    c.width = (uint16_t)DO_W;
    c.height = (uint16_t)DO_H;
    c.stride = (uint16_t)DO_W;
    c.format = CONSOLE_RGB555;
#else
    c.pixels = NULL;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
#endif
    return c;
}

#ifdef MACONDO_HAS_VIDEO
#define DO_CD_SECTORS 16u
#define DO_CD_BYTES   (DO_CD_SECTORS * 2048u)
#define DO_CD_SLOTS   4

typedef struct {
    Item req;
    uint32_t base;
    uint32_t valid;
    uint8_t state; /* 0 empty, 1 pending, 2 ready */
} DoCdSlot;

static Item do_vfile = -1;
static Item do_vioreq = -1;
static uint32_t do_vsize;
static uint32_t do_vbs;
static uint32_t do_chunk;
static char do_vname[32];
static uint8_t do_cd_buf[DO_CD_SLOTS][DO_CD_BYTES];
static DoCdSlot do_slots[DO_CD_SLOTS] = {
    { -1, 0xFFFFFFFFu, 0u, 0u }, { -1, 0xFFFFFFFFu, 0u, 0u },
    { -1, 0xFFFFFFFFu, 0u, 0u }, { -1, 0xFFFFFFFFu, 0u, 0u }
};
static uint8_t do_mvid_valid;
static uint32_t do_mvid_audio_off, do_mvid_audio_end;


static Err do_file_io(Item req, uint8_t cmd, s32 offset, void *recv, s32 recv_len) {
    IOInfo info;
    memset(&info, 0, sizeof(info));
    info.ioi_Command = cmd;
    info.ioi_Offset = offset;
    info.ioi_Recv.iob_Buffer = recv;
    info.ioi_Recv.iob_Len = recv_len;
    return DoIO(req, &info);
}

static void do_close_video(void) {
    int k;
    for (k = 0; k < DO_CD_SLOTS; k++) {
        if (do_slots[k].req >= 0) {
            if (do_slots[k].state == 1u) {
                AbortIO(do_slots[k].req);
                WaitIO(do_slots[k].req);
            }
            DeleteIOReq(do_slots[k].req);
            do_slots[k].req = -1;
        }
        do_slots[k].state = 0u;
        do_slots[k].base = 0xFFFFFFFFu;
        do_slots[k].valid = 0u;
    }
    if (do_vioreq >= 0) { DeleteIOReq(do_vioreq); do_vioreq = -1; }
    if (do_vfile >= 0) { CloseDiskFile(do_vfile); do_vfile = -1; }
}

static void do_slot_start(int slot, uint32_t base, uint32_t bytes) {
    IOInfo info;
    /* File CMD_READ lengths are device-block based: round the tail up for the
     * request while keeping the true byte count in valid. */
    s32 read_len = (s32)(((bytes + do_vbs - 1u) / do_vbs) * do_vbs);
    memset(&info, 0, sizeof(info));
    info.ioi_Command = CMD_READ;
    info.ioi_Offset = (s32)(base / do_vbs);
    info.ioi_Recv.iob_Buffer = do_cd_buf[slot];
    info.ioi_Recv.iob_Len = read_len;
    do_slots[slot].base = base;
    do_slots[slot].valid = bytes;
    do_slots[slot].state = 1u;
    if (SendIO(do_slots[slot].req, &info) < 0) {
        if (do_file_io(do_vioreq, CMD_READ, (s32)(base / do_vbs),
                       do_cd_buf[slot], read_len) < 0) {
            do_slots[slot].state = 0u;
            do_slots[slot].base = 0xFFFFFFFFu;
            do_slots[slot].valid = 0u;
            return;
        }
        do_slots[slot].state = 2u;
    }
}

static int do_slot_wait(int slot) {
    if (do_slots[slot].state == 1u) {
        Err err = WaitIO(do_slots[slot].req);
        if (err < 0) {
            s32 read_len = (s32)(((do_slots[slot].valid + do_vbs - 1u) / do_vbs) * do_vbs);
            if (do_file_io(do_vioreq, CMD_READ, (s32)(do_slots[slot].base / do_vbs),
                           do_cd_buf[slot], read_len) < 0) {
                do_slots[slot].state = 0u;
                do_slots[slot].base = 0xFFFFFFFFu;
                do_slots[slot].valid = 0u;
                return 0;
            }
        }
        do_slots[slot].state = 2u;
    }
    return do_slots[slot].state == 2u;
}

static int do_pool_find(uint32_t base, int pool) {
    int k, first = pool * 2;
    for (k = 0; k < 2; k++) {
        int s = first + k;
        if (do_slots[s].state != 0u && do_slots[s].base == base) return s;
    }
    return -1;
}

static int do_pool_get(int pool, uint32_t base) {
    int first = pool * 2, k, s, avail = -1;
    uint32_t want;
    s = do_pool_find(base, pool);
    if (s >= 0) {
        if (!do_slot_wait(s)) return -1;
        return s;
    }
    for (k = 0; k < 2; k++) {
        s = first + k;
        if (do_slots[s].state == 0u) { avail = s; break; }
    }
    if (avail < 0) {
        for (k = 0; k < 2; k++) {
            s = first + k;
            if (do_slots[s].state == 2u) { avail = s; break; }
        }
    }
    if (avail < 0) {
        s = first;
        if (!do_slot_wait(s)) return -1;
        avail = s;
    }
    want = do_vsize - base;
    if (want > do_chunk) want = do_chunk;
    if (!want) return -1;
    do_slot_start(avail, base, want);
    if (!do_slot_wait(avail)) return -1;
    return avail;
}

static void do_pool_prefetch(int pool, int used, uint32_t next_base, uint32_t limit) {
    int first = pool * 2;
    int other = (used == first) ? first + 1 : first;
    uint32_t want;
    if (next_base >= limit) return;
    if (do_pool_find(next_base, pool) >= 0) return;
    if (do_slots[other].state == 1u) return;
    want = do_vsize - next_base;
    if (want > do_chunk) want = do_chunk;
    if (want) do_slot_start(other, next_base, want);
}

static int do_offset_pool(uint32_t offset) {
    if (do_mvid_valid && offset >= do_mvid_audio_off && offset < do_mvid_audio_end)
        return 1;
    return 0;
}

static int do_open_video(const char *name) {
    char path[64];
    FileStatus st;
    uint8_t hdr[24];
    unsigned i;
    int k;
    if (!name || !name[0]) return 0;
    if (do_vfile >= 0 && do_vioreq >= 0 && strcmp(do_vname, name) == 0) return 1;
    do_close_video();
    do_vsize = 0u;
    do_vbs = 0u;
    do_chunk = 0u;
    do_mvid_valid = 0u;
    do_mvid_audio_off = 0u;
    do_mvid_audio_end = 0u;
    for (i = 0; i < 31u && name[i]; i++) do_vname[i] = name[i];
    do_vname[i] = '\0';

    /* Try /CD-ROM/<name>, then $boot/<name>, then <name>. */
    strcpy(path, "/CD-ROM/");
    strncat(path, name, sizeof(path) - 9u);
    do_vfile = OpenDiskFile(path);
    if (do_vfile < 0) {
        strcpy(path, "$boot/");
        strncat(path, name, sizeof(path) - 7u);
        do_vfile = OpenDiskFile(path);
    }
    if (do_vfile < 0) do_vfile = OpenDiskFile((char *)name);

    do_vioreq = CreateIOReq(NULL, 0, do_vfile, 0);
    if (do_vioreq < 0) {
        do_close_video();
        return 0;
    }
    memset(&st, 0, sizeof(st));
    if (do_file_io(do_vioreq, CMD_STATUS, 0, &st, (s32)sizeof(st)) < 0 ||
        !st.fs.ds_DeviceBlockSize || st.fs.ds_DeviceBlockSize > 2048u) {
        do_close_video();
        return 0;
    }
    do_vbs = st.fs.ds_DeviceBlockSize;
    do_vsize = (uint32_t)st.fs_ByteCount;
    do_chunk = DO_CD_SECTORS * do_vbs;
    if (do_vsize >= 24u &&
        do_file_io(do_vioreq, CMD_READ, 0, do_cd_buf[0], (s32)do_vbs) >= 0) {
        memcpy(hdr, do_cd_buf[0], 24u);
        if (memcmp(hdr, "MVID", 4) == 0) {
            uint32_t pal = (uint32_t)hdr[12] | ((uint32_t)hdr[13] << 8);
            uint32_t frames = (uint32_t)hdr[14] | ((uint32_t)hdr[15] << 8);
            uint32_t abytes = (uint32_t)hdr[20] | ((uint32_t)hdr[21] << 8) |
                              ((uint32_t)hdr[22] << 16) | ((uint32_t)hdr[23] << 24);
            uint32_t aoff = 24u + 2u * pal + 8u * frames;
            if (aoff <= do_vsize && abytes <= do_vsize - aoff) {
                do_mvid_audio_off = aoff;
                do_mvid_audio_end = aoff + abytes;
                do_mvid_valid = 1u;
            }
        }
    }
    for (k = 0; k < DO_CD_SLOTS; k++) {
        do_slots[k].req = CreateIOReq(NULL, 0, do_vfile, 0);
        do_slots[k].state = 0u;
        do_slots[k].base = 0xFFFFFFFFu;
        do_slots[k].valid = 0u;
        if (do_slots[k].req < 0) {
            do_close_video();
            return 0;
        }
    }
    return 1;
}

int macondo_3do_read_range(const char *name, unsigned offset, void *buffer, unsigned size) {
    uint8_t *dst = (uint8_t *)buffer;
    if (!dst || !do_open_video(name)) return 0;
    if (offset > do_vsize || size > do_vsize - offset) return 0;
    while (size > 0u) {
        uint32_t base = (offset / do_chunk) * do_chunk;
        int pool = do_offset_pool(offset);
        int s = do_pool_get(pool, base);
        uint32_t inner, take, limit, next_base;
        if (s < 0) return 0;
        inner = offset - base;
        if (inner >= do_slots[s].valid) return 0;
        take = do_slots[s].valid - inner;
        if (take > size) take = size;
        memcpy(dst, do_cd_buf[s] + inner, take);
        dst += take;
        offset += take;
        size -= take;
        next_base = base + do_chunk;
        limit = (pool == 1 && do_mvid_valid) ? do_mvid_audio_end : do_vsize;
        do_pool_prefetch(pool, s, next_base, limit);
    }
    return 1;
}

void *macondo_asset_alloc(unsigned size) {
    if (!size) return NULL;
    return AllocMem((int32)size, MEMTYPE_ANY);
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_3do_read_range(path, 0u, buffer, size);
}
#endif

static const int16_t do_sin_q12[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
    2048, 2109, 2170, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3824,
    3849, 3873, 3896, 3917, 3937, 3956, 3974, 3989, 4005, 4019,
    4032, 4044, 4054, 4064, 4072, 4079, 4085, 4090, 4094, 4095,
    4096
};

static void do_sincos_q12(int16_t angle, int32_t *s_out, int32_t *c_out) {
    int32_t a = (int32_t)angle % 360;
    if (a < 0) a += 360;
    if (a < 90) { *s_out = do_sin_q12[a]; *c_out = do_sin_q12[90 - a]; }
    else if (a < 180) { *s_out = do_sin_q12[180 - a]; *c_out = -do_sin_q12[a - 90]; }
    else if (a < 270) { *s_out = -do_sin_q12[a - 180]; *c_out = -do_sin_q12[270 - a]; }
    else { *s_out = -do_sin_q12[360 - a]; *c_out = do_sin_q12[a - 270]; }
}

void console_raster_mode7(ConsoleCanvas c, const ConsoleImage *floor_img,
                          const ConsoleImage *sky_img, int16_t cam_x, int16_t cam_y,
                          int16_t cam_a, int16_t zoom, int16_t sky_scroll,
                          int16_t horizon_y) {
    int32_t w, h, half_w, horizon, sy, sx;
    int32_t s12, c12, fx, fy, rx, ry, scale_pct, proj, cx_q16, cy_q16;
    uint16_t grass_a, grass_b;
    uint32_t fw, fh;
    const uint16_t *floor_px;
    if (!c.pixels || !floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height)
        return;
    /* Full-frame rewrite: prevent prepare_canvas() from clearing last frame's HUD box over the sky. */
    frame_nontext = 1u;
    canvas_cleared = 1u;
    mark_dirty(0, 0, (int)DO_W, (int)DO_H);
    w = (int32_t)c.width;
    h = (int32_t)c.height;
    half_w = w >> 1;
    if (half_w <= 0) return;
    horizon = horizon_y > 0 ? (int32_t)horizon_y : (h * 7 / 20);
    if (horizon < 16) horizon = 16;
    if (horizon > h - 16) horizon = h - 16;

    /* Fast sky band above horizon (paired 32-bit writes, zero per-pixel modulo or div). */
    if (sky_img && sky_img->pixels && sky_img->width > 0 && sky_img->height > 0) {
        int32_t sky_w = (int32_t)sky_img->width;
        int32_t sky_h = (int32_t)sky_img->height;
        int32_t base_tx = (int32_t)sky_scroll % sky_w;
        int32_t half_w_u = w >> 1;
        int32_t sky_step_q16 = (sky_h << 16) / horizon;
        int32_t row_y_q16 = 0;
        if (base_tx < 0) base_tx += sky_w;
        for (sy = 0; sy < horizon; sy++, row_y_q16 += sky_step_q16) {
            int32_t row_y = row_y_q16 >> 16;
            const uint16_t *srow;
            uint32_t *d32;
            int32_t tx;
            if (row_y >= sky_h) row_y = sky_h - 1;
            srow = sky_img->pixels + (uint32_t)row_y * (uint32_t)sky_w;
            d32 = (uint32_t *)(void *)(c.pixels + (uint32_t)sy * c.stride);
            tx = base_tx;
            for (sx = 0; sx < half_w_u; sx++) {
                uint32_t p0 = (uint32_t)(srow[tx] >> 1);
                uint32_t p1;
                if (++tx >= sky_w) tx = 0;
                p1 = (uint32_t)(srow[tx] >> 1);
                if (++tx >= sky_w) tx = 0;
                d32[sx] = (p0 << 16) | p1;
            }
        }
    } else {
        for (sy = 0; sy < horizon; sy++) {
            uint8_t t = (uint8_t)((sy * 60) / horizon);
            uint16_t sr = (uint16_t)(128 + t / 2);
            uint16_t sg = (uint16_t)(184 + t / 3);
            uint16_t sky_c = (uint16_t)(((sr >> 3) << 10) | ((sg >> 3) << 5) | 31u);
            uint32_t sky32 = ((uint32_t)sky_c << 16) | (uint32_t)sky_c;
            uint32_t *d32 = (uint32_t *)(void *)(c.pixels + (uint32_t)sy * c.stride);
            for (sx = 0; sx < (w >> 1); sx++) d32[sx] = sky32;
        }
    }

    /* Fast 2x2 chunky Mode 7 ground (~4x fewer texels & writes on 12.5 MHz ARM60):
     * - Precomputed inverse-dz LUT (zero divisions per scanline)
     * - Shift-based 512x512 inner loop with all_in fast path (zero mul, zero branch)
     * - 32-bit paired pixel writes + memcpy row duplication */
    {
        static uint16_t inv_dz_q12[DO_H];
        static uint32_t inv_step_q20[DO_H];
        static uint8_t inv_dz_ready;
        uint8_t world_shift = (floor_img->native_tile <= 3u)
            ? (uint8_t)floor_img->native_tile : 0u;
        int is_512;
        int32_t half_pairs = half_w; /* 160 horizontal 2px pairs for 320px width */
        do_sincos_q12(cam_a, &s12, &c12);
        fx = c12;
        fy = s12;
        rx = -fy;
        ry = fx;
        scale_pct = zoom > 0 ? (int32_t)zoom : 100;
        if (scale_pct < 30) scale_pct = 30;
        if (scale_pct > 400) scale_pct = 400;
        proj = ((4200 * 100) / scale_pct) >> world_shift;
        cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
        cy_q16 = ((int32_t)cam_y << 16) >> world_shift;
        grass_a = (uint16_t)(((26u >> 3) << 10) | ((142u >> 3) << 5) | (48u >> 3));
        grass_b = (uint16_t)(((38u >> 3) << 10) | ((168u >> 3) << 5) | (60u >> 3));
        floor_px = floor_img->pixels;
        fw = (uint32_t)floor_img->width;
        fh = (uint32_t)floor_img->height;
        is_512 = (fw == 512u && fh == 512u);
        if (!inv_dz_ready) {
            int32_t k;
            for (k = 1; k < (int32_t)DO_H; k++) {
                inv_dz_q12[k] = (uint16_t)(4096u / (uint32_t)k);
                inv_step_q20[k] = 1048576u / (uint32_t)(k * 10);
            }
            inv_dz_ready = 1u;
        }
        for (sy = horizon; sy < h; sy += 2) {
            int32_t dz = sy - horizon + 1;
            int32_t dist_q4 = (proj * (int32_t)inv_dz_q12[dz]) >> 8;
            int32_t step_x, step_y;
            int32_t step_x2, step_y2;
            int32_t wx, wy;
            uint16_t *drow = c.pixels + (uint32_t)sy * c.stride;
            uint32_t *d32 = (uint32_t *)(void *)drow;
            if (half_w == 160) {
                int32_t s_q8 = (proj * (int32_t)inv_step_q20[dz]) >> 12;
                step_x = (rx * s_q8) >> 8;
                step_y = (ry * s_q8) >> 8;
            } else {
                step_x = (rx * dist_q4) / half_w;
                step_y = (ry * dist_q4) / half_w;
            }
            step_x2 = step_x << 1;
            step_y2 = step_y << 1;
            wx = cx_q16 + fx * dist_q4 - step_x * half_w;
            wy = cy_q16 + fy * dist_q4 - step_y * half_w;
            if (is_512) {
                int32_t wx_end = wx + step_x * (w - 2);
                int32_t wy_end = wy + step_y * (w - 2);
                int32_t tx0 = wx >> 16, ty0 = wy >> 16;
                int32_t tx1 = wx_end >> 16, ty1 = wy_end >> 16;
                if ((uint32_t)tx0 < 512u && (uint32_t)tx1 < 512u &&
                    (uint32_t)ty0 < 512u && (uint32_t)ty1 < 512u) {
                    for (sx = 0; sx + 3 < half_pairs; sx += 4) {
                        uint32_t p0 = (uint32_t)(floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)] >> 1);
                        uint32_t p1;
                        uint32_t p2;
                        uint32_t p3;
                        wx += step_x2; wy += step_y2;
                        p1 = (uint32_t)(floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)] >> 1);
                        wx += step_x2; wy += step_y2;
                        p2 = (uint32_t)(floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)] >> 1);
                        wx += step_x2; wy += step_y2;
                        p3 = (uint32_t)(floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)] >> 1);
                        wx += step_x2; wy += step_y2;
                        d32[sx]     = (p0 << 16) | p0;
                        d32[sx + 1] = (p1 << 16) | p1;
                        d32[sx + 2] = (p2 << 16) | p2;
                        d32[sx + 3] = (p3 << 16) | p3;
                    }
                    for (; sx < half_pairs; sx++) {
                        uint32_t p = (uint32_t)(floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)] >> 1);
                        d32[sx] = (p << 16) | p;
                        wx += step_x2;
                        wy += step_y2;
                    }
                } else {
                    for (sx = 0; sx < half_pairs; sx++) {
                        int32_t ix = wx >> 16;
                        int32_t iy = wy >> 16;
                        uint32_t p = ((uint32_t)ix < 512u && (uint32_t)iy < 512u)
                            ? (uint32_t)(floor_px[((uint32_t)iy << 9) + (uint32_t)ix] >> 1)
                            : (uint32_t)((((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a);
                        d32[sx] = (p << 16) | p;
                        wx += step_x2;
                        wy += step_y2;
                    }
                }
            } else {
                for (sx = 0; sx < half_pairs; sx++) {
                    int32_t ix = wx >> 16;
                    int32_t iy = wy >> 16;
                    uint32_t p = ((uint32_t)ix < fw && (uint32_t)iy < fh)
                        ? (uint32_t)(floor_px[(uint32_t)iy * fw + (uint32_t)ix] >> 1)
                        : (uint32_t)((((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a);
                    d32[sx] = (p << 16) | p;
                    wx += step_x2;
                    wy += step_y2;
                }
            }
            if (sy + 1 < h) {
                memcpy(drow + c.stride, drow, (size_t)w * sizeof(uint16_t));
            }
        }
    }
}

void console_raster_image_rotscale(ConsoleCanvas c, const ConsoleImage *image,
                                   int16_t cx, int16_t cy, uint8_t flip,
                                   int16_t scale_x, int16_t scale_y,
                                   int16_t angle, uint8_t alpha) {
    int32_t sx_pct, sy_pct, dw, dh, ox0, oy0, x0, y0, x1, y1, y, x;
    int32_t inv_x, inv_y, sw, sh, u0, v;
    (void)angle;
    if (!c.pixels || !image || !image->pixels || !image->width || !image->height || !alpha)
        return;
    frame_nontext = 1u;
    prepare_canvas();
    sw = (int32_t)image->width;
    sh = (int32_t)image->height;
    sx_pct = scale_x ? (int32_t)scale_x : 100;
    sy_pct = scale_y ? (int32_t)scale_y : 100;
    if (sx_pct < 0) { flip ^= 1u; sx_pct = -sx_pct; }
    if (sy_pct < 0) { flip ^= 2u; sy_pct = -sy_pct; }
    dw = (sw * sx_pct) / 100;
    dh = (sh * sy_pct) / 100;
    if (dw < 1 || dh < 1) return;
    ox0 = (int32_t)cx - (dw >> 1);
    oy0 = (int32_t)cy - (dh >> 1);
    x0 = ox0 < 0 ? 0 : ox0;
    y0 = oy0 < 0 ? 0 : oy0;
    x1 = ox0 + dw;
    y1 = oy0 + dh;
    if (x1 > (int32_t)c.width) x1 = (int32_t)c.width;
    if (y1 > (int32_t)c.height) y1 = (int32_t)c.height;
    if (x0 >= x1 || y0 >= y1) return;
    if (dw == sw && dh == sh && flip == 0) {
        int32_t sx0 = x0 - ox0;
        for (y = y0; y < y1; y++) {
            const uint16_t *srow = image->pixels + (uint32_t)(y - oy0) * (uint32_t)sw + (uint32_t)sx0;
            uint16_t *drow = c.pixels + (uint32_t)y * c.stride + (uint32_t)x0;
            int32_t n = x1 - x0;
            for (x = 0; x < n; x++) {
                uint16_t p = srow[x];
                if (p & 1u) drow[x] = (uint16_t)(p >> 1);
            }
        }
        return;
    }
    inv_x = (sw << 16) / dw;
    inv_y = (sh << 16) / dh;
    u0 = (x0 - ox0) * inv_x;
    v = (y0 - oy0) * inv_y;
    if (flip & 1u) {
        u0 = ((sw << 16) - 1) - u0;
        inv_x = -inv_x;
    }
    if (flip & 2u) {
        v = ((sh << 16) - 1) - v;
        inv_y = -inv_y;
    }
    for (y = y0; y < y1; y++, v += inv_y) {
        int32_t ty = v >> 16;
        const uint16_t *srow = image->pixels + (uint32_t)ty * (uint32_t)sw;
        uint16_t *drow = c.pixels + (uint32_t)y * c.stride;
        int32_t u = u0;
        for (x = x0; x < x1; x++, u += inv_x) {
            uint16_t p = srow[u >> 16];
            if (p & 1u) drow[x] = (uint16_t)(p >> 1);
        }
    }
}
