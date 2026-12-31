/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Philips CD-i (68000/CD-RTOS) backend. GPL-2.0.
 *
 * Uses the CD-i UCM video device with plane A in 384x280 CLUT7 (8bpp) mode.
 * The game renders into a 320x240 4bpp nibble-packed canvas which is expanded
 * to 8bpp into the centred 320x240 viewport of the video buffer. To keep the
 * 68000 fast enough, previous small sprite/text rectangles are cleared instead
 * of the full canvas, identical map/background layers are cached, and only
 * changed 32-bit canvas words are expanded to the 15-colour CLUT7 buffer.
 * A 16-colour CLUT is programmed through the plane A FCT; fades interpolate
 * the 16 CLUT entries. Input uses pointing-device relative coordinates and
 * buttons. Audio lives in audio.c (CD-i soundmap ADPCM tones). */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "maco_rt.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#include <csd.h>
#include <sysio.h>
#include <ucm.h>
#include <memory.h>

extern char *csd_devname();
extern char *malloc();
extern void free();
extern int open();
extern int read();
extern int close();
extern char *srqcmem();
extern int dc_crfct();
extern int dc_crlct();
extern int dc_flnk();
extern int dc_nop();
extern int dc_wrfct();
extern int dc_wrli();
extern int dc_exec();
extern int dc_dllct();
extern int dc_dlfct();
extern int dc_setcmp();
extern int dc_intl();
extern int gc_hide();
extern int pt_coord();
extern int pt_pos();
extern int pt_org();

#define CDI_W 320
#define CDI_H 240
#define CDI_ROW_BYTES 160
#define CDI_SCREEN_W 384
#define CDI_SCREEN_H 280
#define CDI_XOFF 32
#define CDI_YOFF 20
#define CDI_VIEW_Y MACO_CAM_Y
#define CDI_VBUFFER_SIZE 108544
#define CDI_PT_CENTER 512
#define CDI_FCT_SIZE 160
#define CDI_LCT_SIZE (280 * 2 + 2)
#define CDI_PIXELS (CDI_W * CDI_H)
#define CDI_WORDS (CDI_ROW_BYTES * CDI_H / 4)
#define CDI_MAX_RECTS 96
#define CDI_MAX_DIRTY 192

typedef struct {
    int16_t x, y;
    uint16_t w, h;
} CdiRect;

static int video_path = -1;
static int fct_a = -1, fct_b = -1, lct_a = -1, lct_b = -1;
static uint32_t fct_buffer[CDI_FCT_SIZE];
static uint32_t chunky_words[CDI_WORDS];
static uint32_t last_video_words[CDI_WORDS];
#define chunky ((uint8_t *)(void *)chunky_words)
#define last_video ((uint8_t *)(void *)last_video_words)
static uint8_t *vid_buf;
static uint16_t palette_base[16];
static uint16_t palette_target[16];
static uint16_t expand2[256];
static uint32_t text_mask[256];
static uint16_t img_ops[256];
static uint32_t glyph_mask[128][8];
static uint8_t palette_dirty;
static uint8_t overlay_active;
static uint8_t video_ok;
static uint8_t ptr_ok;
static int ptr_path = -1;
static int ptr_dx, ptr_dy;
static uint16_t frame_clock;
static CdiRect cur_rects[CDI_MAX_RECTS];
static int cur_rect_count;
static CdiRect dirty_rects[CDI_MAX_DIRTY];
static int dirty_count;
static const ConsoleImage *cached_map;
static int16_t cached_scroll;
static const ConsoleImage *cached_bg;

static void put_pixel(uint8_t *row, unsigned x, uint8_t color);

static void use_palette(void) {
    int i;
    for (i = 0; i < 16; i++) palette_target[i] = palette_base[i];
    palette_dirty = 1;
}

static void init_tables(void) {
    int b, col;
    for (b = 0; b < 256; b++) {
        expand2[b] = (uint16_t)(((b & 15) << 8) | (b >> 4));
        {
            unsigned hi = (unsigned)(b >> 4);
            unsigned lo = (unsigned)(b & 15);
            unsigned keep = (hi ? 0u : 0xF0u) | (lo ? 0u : 0x0Fu);
            unsigned set = (hi ? hi << 4 : 0u) | (lo ? lo : 0u);
            img_ops[b] = (uint16_t)((set << 8) | keep);
        }
        text_mask[b] = 0;
        for (col = 0; col < 8; col++) {
            if (b & (0x80 >> col)) {
                unsigned byte = (unsigned)(col >> 1);
                unsigned shift = (3u - byte) * 8u + ((col & 1) ? 4u : 0u);
                text_mask[b] |= (uint32_t)0x0Fu << shift;
            }
        }
    }
    for (b = 0; b < 128; b++) {
        for (col = 0; col < 8; col++)
            glyph_mask[b][col] = text_mask[console_font[b][col]];
    }
}

static void send_palette(void) {
    int i;
    if (!video_ok) return;
    for (i = 0; i < 16; i++) {
        unsigned v = palette_target[i];
        unsigned r5 = (v >> 10) & 31u;
        unsigned g5 = (v >> 5) & 31u;
        unsigned b5 = v & 31u;
        unsigned r8 = (r5 << 3) | (r5 >> 2);
        unsigned g8 = (g5 << 3) | (g5 >> 2);
        unsigned b8 = (b5 << 3) | (b5 >> 2);
        fct_buffer[i] = (uint32_t)cp_clut((unsigned)i, r8, g8, b8);
    }
    dc_wrfct(video_path, fct_a, 12, 16, fct_buffer);
}

static void setup_plane_a(void) {
    fct_a = dc_crfct(video_path, PA, CDI_FCT_SIZE, 0);
    lct_a = dc_crlct(video_path, PA, CDI_LCT_SIZE, 0);
    dc_nop(video_path, lct_a, 0, 0, CDI_LCT_SIZE, 8);
    dc_flnk(video_path, fct_a, lct_a, 0);
    fct_buffer[0] = (uint32_t)cp_icm(ICM_CLUT7, ICM_CLUT7, NM_1, EV_OFF, CS_A);
    fct_buffer[1] = (uint32_t)cp_tci(MIX_OFF, TR_OFF, TR_OFF);
    fct_buffer[2] = (uint32_t)cp_po(PR_AB);
    fct_buffer[3] = (uint32_t)cp_bkcol(BK_LOW, BK_BLACK);
    fct_buffer[4] = (uint32_t)cp_tcol(PA, 1, 2, 3);
    fct_buffer[5] = (uint32_t)cp_mcol(PA, 0, 0, 0);
    fct_buffer[6] = (uint32_t)cp_yuv(PA, 16, 128, 128);
    fct_buffer[7] = (uint32_t)cp_phld(PA, PH_OFF, 1);
    fct_buffer[8] = (uint32_t)cp_icf(PA, ICF_MAX);
    fct_buffer[9] = (uint32_t)cp_matte(0, MO_END, MF_MF0, ICF_MAX, 0);
    fct_buffer[10] = (uint32_t)cp_dprm(RMS_NORMAL, PRF_X2, BP_NORMAL);
    dc_wrfct(video_path, fct_a, 0, 10, fct_buffer);
}

static void setup_plane_b(void) {
    fct_b = dc_crfct(video_path, PB, CDI_FCT_SIZE, 0);
    lct_b = dc_crlct(video_path, PB, CDI_LCT_SIZE, 0);
    dc_nop(video_path, lct_b, 0, 0, CDI_LCT_SIZE, 8);
    dc_flnk(video_path, fct_b, lct_b, 0);
    fct_buffer[0] = (uint32_t)cp_nop();
    fct_buffer[1] = (uint32_t)cp_nop();
    fct_buffer[2] = (uint32_t)cp_nop();
    fct_buffer[3] = (uint32_t)cp_nop();
    fct_buffer[4] = (uint32_t)cp_tcol(PB, 0, 0, 0);
    fct_buffer[5] = (uint32_t)cp_mcol(PB, 0, 0, 0);
    fct_buffer[6] = (uint32_t)cp_yuv(PB, 16, 128, 128);
    fct_buffer[7] = (uint32_t)cp_phld(PB, PH_OFF, 1);
    fct_buffer[8] = (uint32_t)cp_icf(PB, ICF_MIN);
    fct_buffer[9] = (uint32_t)cp_nop();
    fct_buffer[10] = (uint32_t)cp_dprm(RMS_NORMAL, PRF_X2, BP_NORMAL);
    dc_wrfct(video_path, fct_b, 0, 10, fct_buffer);
}

void console_video_init(void) {
    int i;
    char *dev_name;
    for (i = 0; i < CDI_WORDS; i++) { chunky_words[i] = 0; last_video_words[i] = 0; }
    init_tables();
    for (i = 0; i < 16; i++) palette_base[i] = console_cdi_palette[i];
    overlay_active = 0;
    use_palette();
    video_ok = 0;
    frame_clock = 0;
    ptr_path = -1;
    ptr_ok = 0;
    ptr_dx = ptr_dy = 0;
    cur_rect_count = 0;
    dirty_count = 0;
    cached_map = NULL;
    cached_scroll = -1;
    cached_bg = NULL;

    dev_name = csd_devname(DT_VIDEO, 1);
    if (dev_name) {
        video_path = open(dev_name, UPDAT_);
        free(dev_name);
    }
    if (video_path >= 0) {
        vid_buf = (uint8_t *)srqcmem(CDI_VBUFFER_SIZE, VIDEO1);
        if (vid_buf && (int)vid_buf != -1) {
            for (i = 0; i < CDI_VBUFFER_SIZE; i++) vid_buf[i] = 0;
            dc_setcmp(video_path, 0);
            dc_intl(video_path, 0);
            gc_hide(video_path);
            setup_plane_a();
            setup_plane_b();
            video_ok = 1;
            send_palette();
            palette_dirty = 0;
            dc_wrli(video_path, lct_a, 0, 1, (int)cp_dadr((int)vid_buf));
            dc_exec(video_path, fct_a, fct_b);
        }
    }

    dev_name = csd_devname(DT_PTR, 1);
    if (dev_name) {
        ptr_path = open(dev_name, UPDAT_);
        free(dev_name);
    }
    if (ptr_path >= 0) {
        pt_org(ptr_path, 0, 0);
        ptr_ok = 1;
    }
}

void console_video_shutdown(void) {
    if (video_ok) {
        dc_dllct(video_path, lct_a);
        dc_dllct(video_path, lct_b);
        dc_dlfct(video_path, fct_a);
        dc_dlfct(video_path, fct_b);
        close(video_path);
        video_ok = 0;
    }
    if (ptr_ok) {
        close(ptr_path);
        ptr_ok = 0;
    }
}

static void add_dirty_rect(int x, int y, int w, int h) {
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > CDI_W) w = CDI_W - x;
    if (y + h > CDI_H) h = CDI_H - y;
    if (w <= 0 || h <= 0) return;
    if (dirty_count < CDI_MAX_DIRTY) {
        CdiRect *r = &dirty_rects[dirty_count++];
        r->x = (int16_t)x; r->y = (int16_t)y;
        r->w = (uint16_t)w; r->h = (uint16_t)h;
    }
}

static void record_rect(int x, int y, int w, int h) {
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > CDI_W) w = CDI_W - x;
    if (y + h > CDI_H) h = CDI_H - y;
    if (w <= 0 || h <= 0) return;
    if (cur_rect_count < CDI_MAX_RECTS) {
        CdiRect *r = &cur_rects[cur_rect_count++];
        r->x = (int16_t)x; r->y = (int16_t)y;
        r->w = (uint16_t)w; r->h = (uint16_t)h;
    }
    add_dirty_rect(x, y, w, h);
}

static void clear_rect(const CdiRect *r) {
    int y, b0, b1;
    int x0 = r->x, x1 = r->x + r->w;
    if (x0 < 0) x0 = 0;
    if (x1 > CDI_W) x1 = CDI_W;
    if (x0 >= x1) return;
    b0 = x0 >> 1;
    b1 = (x1 - 1) >> 1;
    if ((x0 & 7) == 0 && (x1 & 7) == 0) {
        int words = (x1 - x0) >> 3;
        for (y = r->y; y < r->y + r->h; y++) {
            uint32_t *dw;
            int w;
            if (y < 0 || y >= CDI_H) continue;
            dw = (uint32_t *)(void *)(chunky + y * CDI_ROW_BYTES + (x0 >> 1));
            for (w = 0; w < words; w++) dw[w] = 0;
        }
        return;
    }
    for (y = r->y; y < r->y + r->h; y++) {
        uint8_t *row;
        int lo = b0, hi = b1;
        if (y < 0 || y >= CDI_H) continue;
        row = chunky + y * CDI_ROW_BYTES;
        if (x0 & 1) { row[lo] &= 0x0Fu; lo++; }
        if ((x1 & 1) == 0) { row[hi] &= 0xF0u; hi--; }
        if (hi >= lo) memset(row + lo, 0, (size_t)(hi - lo + 1));
    }
}

static void copy_row_4bpp(uint8_t *dst, int dx, const uint8_t *src, int sx, int width) {
    int px = 0;
    int pairs;
    unsigned spix;
    if (width <= 0) return;
    if (dx & 1) {
        unsigned c;
        uint8_t *d = dst + ((unsigned)dx >> 1);
        spix = (unsigned)sx;
        c = (unsigned)((src[spix >> 1] >> ((spix & 1u) ? 4 : 0)) & 0x0Fu);
        *d = (uint8_t)((*d & 0x0Fu) | (c << 4));
        px = 1;
    }
    pairs = (width - px) >> 1;
    if (pairs > 0) {
        uint8_t *d = dst + (((unsigned)dx + (unsigned)px) >> 1);
        spix = (unsigned)sx + (unsigned)px;
        if ((spix & 1u) == 0u) {
            const uint8_t *s = src + (spix >> 1);
            int n = pairs;
            while (n > 0 && (((uintptr_t)d) & 3u) != 0u) { *d++ = *s++; n--; }
            if ((((uintptr_t)s) & 3u) == 0u) {
                while (n >= 4) {
                    *(uint32_t *)(void *)d = *(const uint32_t *)(const void *)s;
                    d += 4; s += 4; n -= 4;
                }
            } else if ((((uintptr_t)s) & 1u) == 0u) {
                while (n >= 2) {
                    *(uint16_t *)(void *)d = *(const uint16_t *)(const void *)s;
                    d += 2; s += 2; n -= 2;
                }
            }
            while (n-- > 0) *d++ = *s++;
        } else {
            const uint8_t *s = src + (spix >> 1);
            int k;
            for (k = 0; k < pairs; k++)
                d[k] = (uint8_t)((s[k] >> 4) | ((s[k + 1] & 0x0Fu) << 4));
        }
        px += pairs * 2;
    }
    if (px < width) {
        unsigned c;
        unsigned dpix = (unsigned)dx + (unsigned)px;
        spix = (unsigned)sx + (unsigned)px;
        c = (unsigned)((src[spix >> 1] >> ((spix & 1u) ? 4 : 0)) & 0x0Fu);
        {
            uint8_t *d = dst + (dpix >> 1);
            *d = (uint8_t)((*d & 0xF0u) | c);
        }
    }
}

static void restore_bg_rect(const CdiRect *r) {
    int y;
    int x = r->x, w = r->w;
    if (!cached_map && !cached_bg) return;
    if (x < 0) { w += x; x = 0; }
    if (x + w > CDI_W) w = CDI_W - x;
    if (w <= 0) return;
    if (cached_map) {
        unsigned stride = (unsigned)((cached_map->width + 1) >> 1);
        int sx = x + (int)cached_scroll;
        for (y = r->y; y < r->y + r->h; y++) {
            uint8_t *row;
            unsigned sy;
            if (y < 0 || y >= CDI_H) continue;
            row = chunky + (unsigned)y * CDI_ROW_BYTES;
            sy = (unsigned)(CDI_VIEW_Y + y);
            if (sy >= cached_map->height) {
                int x2;
                for (x2 = x; x2 < x + w; x2++) {
                    uint8_t *cell = &row[x2 >> 1];
                    if (x2 & 1) *cell &= 0x0Fu; else *cell &= 0xF0u;
                }
                continue;
            }
            copy_row_4bpp(row, x,
                          (const uint8_t *)(const void *)cached_map->pixels + sy * stride,
                          sx, w);
        }
    } else {
        unsigned stride = (unsigned)((cached_bg->width + 1) >> 1);
        for (y = r->y; y < r->y + r->h; y++) {
            uint8_t *row;
            if (y < 0 || y >= CDI_H) continue;
            row = chunky + (unsigned)y * CDI_ROW_BYTES;
            if ((unsigned)y >= cached_bg->height) {
                int x2;
                for (x2 = x; x2 < x + w; x2++) {
                    uint8_t *cell = &row[x2 >> 1];
                    if (x2 & 1) *cell &= 0x0Fu; else *cell &= 0xF0u;
                }
                continue;
            }
            copy_row_4bpp(row, x,
                          (const uint8_t *)(const void *)cached_bg->pixels + (unsigned)y * stride,
                          x, w);
        }
    }
}

void console_video_begin(void) {
    int i;
    for (i = 0; i < cur_rect_count; i++) {
        clear_rect(&cur_rects[i]);
        restore_bg_rect(&cur_rects[i]);
        add_dirty_rect(cur_rects[i].x, cur_rects[i].y, cur_rects[i].w, cur_rects[i].h);
    }
    cur_rect_count = 0;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    unsigned row, i;
    int s, max_scroll;
    unsigned stride;
    if (!image || !image->pixels || image->width < CDI_W) return;
    max_scroll = (int)image->width - CDI_W;
    s = scroll;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    cached_bg = NULL;
    if (image == cached_map && s == (int)cached_scroll) return;
    cached_map = image;
    cached_scroll = (int16_t)s;
    add_dirty_rect(0, 0, CDI_W, CDI_H);
    stride = (unsigned)((image->width + 1) >> 1);
    for (row = 0; row < CDI_H; row++) {
        unsigned sy = (unsigned)CDI_VIEW_Y + row;
        uint8_t *dst = chunky + row * CDI_ROW_BYTES;
        const uint8_t *srow;
        if (sy >= image->height) {
            uint32_t *dw = chunky_words + row * (CDI_ROW_BYTES / 4);
            for (i = 0; i < CDI_ROW_BYTES / 4u; i++) dw[i] = 0;
            continue;
        }
        srow = (const uint8_t *)(const void *)image->pixels + sy * stride;
        if ((s & 1) == 0) {
            srow += (s >> 1);
            if ((((uintptr_t)srow) & 3u) == 0u) {
                const uint32_t *sw = (const uint32_t *)(const void *)srow;
                uint32_t *dw = chunky_words + row * (CDI_ROW_BYTES / 4);
                for (i = 0; i < CDI_ROW_BYTES / 4u; i++) dw[i] = sw[i];
            } else if ((((uintptr_t)srow) & 1u) == 0u) {
                const uint16_t *sw = (const uint16_t *)(const void *)srow;
                uint16_t *dw = (uint16_t *)(void *)dst;
                for (i = 0; i < CDI_ROW_BYTES / 2u; i++) dw[i] = sw[i];
            } else {
                for (i = 0; i < CDI_ROW_BYTES; i++) dst[i] = srow[i];
            }
        } else {
            unsigned off = (unsigned)(s >> 1);
            for (i = 0; i < CDI_ROW_BYTES; i++)
                dst[i] = (uint8_t)((srow[off + i] >> 4) | (srow[off + i + 1] << 4));
        }
    }
}

static void put_pixel(uint8_t *row, unsigned x, uint8_t color) {
    uint8_t *cell = &row[x >> 1];
    if (x & 1u) *cell = (uint8_t)((*cell & 0x0Fu) | (color << 4));
    else *cell = (uint8_t)((*cell & 0xF0u) | color);
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    int left, top, right, bottom, dy;
    unsigned stride;
    const uint8_t *src;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    if (x <= 0 && y <= 0 && width >= CDI_W && height >= CDI_H && sx == 0 && sy == 0 && flip == 0) {
        if (image == cached_bg) return;
        cached_bg = image;
        cached_map = NULL;
        add_dirty_rect(0, 0, CDI_W, CDI_H);
    } else {
        record_rect((int)x, (int)y, (int)width, (int)height);
    }
    left = x < 0 ? -x : 0;
    top = y < 0 ? -y : 0;
    right = (int)x + (int)width > CDI_W ? CDI_W - x : (int)width;
    bottom = (int)y + (int)height > CDI_H ? CDI_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    stride = (unsigned)((image->width + 1) >> 1);
    src = (const uint8_t *)(const void *)image->pixels;
    if (!flip && x >= 0 && y >= 0 && (int)x + (int)width <= CDI_W && (int)y + (int)height <= CDI_H) {
        const uint8_t *sp = src + (unsigned)sy * stride;
        uint8_t *dp = chunky + (unsigned)y * CDI_ROW_BYTES;
        int row;
        for (row = 0; row < (int)height; row++, sp += stride, dp += CDI_ROW_BYTES) {
            int px = 0;
            uint8_t *d;
            const uint8_t *s;
            if (x & 1) {
                unsigned source_x = sx;
                uint8_t color = (uint8_t)((sp[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(dp, (unsigned)x, color);
                px = 1;
            }
            {
                int npairs = ((int)width - px) >> 1;
                unsigned sxp = (unsigned)sx + (unsigned)px;
                d = dp + (((unsigned)x + (unsigned)px) >> 1);
                s = sp + (sxp >> 1);
                if (npairs > 0) {
                    int k;
                    if ((sxp & 1u) == 0u) {
                        for (k = 0; k < npairs; k++) {
                            unsigned v = s[k];
                            if (v) {
                                unsigned op = img_ops[v];
                                d[k] = (uint8_t)((d[k] & op) | (op >> 8));
                            }
                        }
                    } else {
                        for (k = 0; k < npairs; k++) {
                            unsigned v = (unsigned)(s[k] >> 4) | ((unsigned)(s[k + 1] & 0x0Fu) << 4);
                            if (v) {
                                unsigned op = img_ops[v];
                                d[k] = (uint8_t)((d[k] & op) | (op >> 8));
                            }
                        }
                    }
                }
                px += npairs * 2;
                if (px < (int)width) {
                    unsigned source_x = (unsigned)sx + (unsigned)px;
                    uint8_t color = (uint8_t)((sp[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
                    if (color) put_pixel(dp, (unsigned)((int)x + px), color);
                }
            }
        }
        return;
    }
    if ((flip & 1u) && x >= 0 && y >= 0 && (int)x + (int)width <= CDI_W &&
        (int)y + (int)height <= CDI_H && ((x | (int)width | (int)sx) & 1) == 0) {
        int row;
        int npairs = (int)width >> 1;
        const uint8_t *sbase = src + (unsigned)sy * stride;
        uint8_t *dp = chunky + (unsigned)y * CDI_ROW_BYTES;
        for (row = 0; row < (int)height; row++, dp += CDI_ROW_BYTES) {
            const uint8_t *srow;
            const uint8_t *sp;
            uint8_t *d;
            int k;
            if (flip & 2u) srow = sbase + (uint32_t)(height - 1u - (unsigned)row) * stride;
            else srow = sbase + (uint32_t)(unsigned)row * stride;
            sp = srow + (((unsigned)sx + (unsigned)width) >> 1) - 1;
            d = dp + ((unsigned)x >> 1);
            for (k = 0; k < npairs; k++) {
                unsigned v = *sp--;
                v = ((v & 0x0Fu) << 4) | (v >> 4);
                if (v) {
                    unsigned op = img_ops[v];
                    d[k] = (uint8_t)((d[k] & op) | (op >> 8));
                }
            }
        }
        return;
    }
    for (dy = top; dy < bottom; dy++) {
        const uint8_t *srow;
        uint8_t *drow;
        int px0 = left;
        int px1 = right;
        int dx;
        if (flip & 2u) {
            unsigned py = (unsigned)dy;
            srow = src + (uint32_t)(sy + height - 1u - py) * stride;
        } else {
            srow = src + (uint32_t)(sy + (unsigned)dy) * stride;
        }
        drow = chunky + (uint32_t)(y + dy) * CDI_ROW_BYTES;
        if (flip & 1u) {
            for (dx = px0; dx < px1; dx++) {
                unsigned source_x = sx + (unsigned)(width - 1 - dx);
                uint8_t color = (uint8_t)((srow[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
            continue;
        }
        dx = (int)x + px0;
        if (dx & 1) {
            unsigned source_x = sx + (unsigned)px0;
            uint8_t color = (uint8_t)((srow[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
            if (color) put_pixel(drow, (unsigned)dx, color);
            px0++;
            dx++;
        }
        {
            int npairs = (px1 - px0) >> 1;
            if (npairs > 0) {
                uint8_t *d = drow + (unsigned)(dx >> 1);
                unsigned sp = sx + (unsigned)px0;
                const uint8_t *sprow = srow + (sp >> 1);
                int k;
                if ((sp & 1u) == 0u) {
                    for (k = 0; k < npairs; k++) {
                        unsigned v = sprow[k];
                        if (v) {
                            unsigned op = img_ops[v];
                            d[k] = (uint8_t)((d[k] & op) | (op >> 8));
                        }
                    }
                } else {
                    for (k = 0; k < npairs; k++) {
                        unsigned v = (unsigned)(sprow[k] >> 4) | ((unsigned)(sprow[k + 1] & 0x0Fu) << 4);
                        if (v) {
                            unsigned op = img_ops[v];
                            d[k] = (uint8_t)((d[k] & op) | (op >> 8));
                        }
                    }
                }
                px0 += npairs * 2;
            }
        }
        if (px0 < px1) {
            unsigned source_x = sx + (unsigned)px0;
            uint8_t color = (uint8_t)((srow[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
            if (color) put_pixel(drow, (unsigned)(x + px0), color);
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    int length;
    (void)color;
    if (!text) return;
    length = (int)strlen(text);
    if (length > 0) record_rect((int)x, (int)y, length * 8, 8);
    if (x >= 0 && y >= 0 && (x & 7) == 0 && (int)y + 8 <= CDI_H && (int)x + length * 8 <= CDI_W) {
        uint32_t *p = (uint32_t *)(void *)(chunky + (unsigned)y * CDI_ROW_BYTES + (unsigned)(x >> 1));
        while (*text) {
            const uint32_t *g = glyph_mask[(unsigned char)*text++ & 127u];
            p[0] |= g[0];
            p[40] |= g[1];
            p[80] |= g[2];
            p[120] |= g[3];
            p[160] |= g[4];
            p[200] |= g[5];
            p[240] |= g[6];
            p[280] |= g[7];
            p++;
        }
        return;
    }
    while (*text && x < CDI_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        int row;
        for (row = 0; row < 8; row++) {
            int py = (int)y + row;
            unsigned bits;
            int col;
            if (py < 0 || py >= CDI_H) continue;
            bits = glyph[row];
            if (!bits) continue;
            if (x >= 0 && (x & 7) == 0 && x + 8 <= CDI_W) {
                uint32_t *word = (uint32_t *)(void *)(chunky +
                                   (unsigned)py * CDI_ROW_BYTES + (unsigned)(x >> 1));
                *word |= text_mask[bits];
                continue;
            }
            for (col = 0; col < 8; col++) {
                int px = (int)x + col;
                if (px < 0 || px >= CDI_W) continue;
                if (bits & (0x80u >> col))
                    put_pixel(chunky + (unsigned)py * CDI_ROW_BYTES, (unsigned)px, 15);
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    int i;
    unsigned tr, tg, tb, keep;
    if (!alpha) {
        if (overlay_active) { use_palette(); overlay_active = 0; }
        return;
    }
    overlay_active = 1;
    tr = ((unsigned)red * 31u + 127u) / 255u;
    tg = ((unsigned)green * 31u + 127u) / 255u;
    tb = ((unsigned)blue * 31u + 127u) / 255u;
    keep = 255u - alpha;
    for (i = 0; i < 16; i++) {
        unsigned value = palette_base[i];
        unsigned r = (value >> 10) & 31u;
        unsigned g = (value >> 5) & 31u;
        unsigned b = value & 31u;
        r = (r * keep + tr * alpha + 127u) / 255u;
        g = (g * keep + tg * alpha + 127u) / 255u;
        b = (b * keep + tb * alpha + 127u) / 255u;
        palette_target[i] = (uint16_t)((r << 10) | (g << 5) | b);
    }
    palette_dirty = 1;
}

static void merge_dirty_rects(void) {
    int i, out = 0;
    for (i = 0; i < dirty_count; i++) {
        CdiRect cur = dirty_rects[i];
        int j, again = 1;
        int x0 = cur.x, y0 = cur.y, x1 = x0 + cur.w, y1 = y0 + cur.h;
        while (again) {
            again = 0;
            for (j = 0; j < out; j++) {
                int ox0 = dirty_rects[j].x, oy0 = dirty_rects[j].y;
                int ox1 = ox0 + dirty_rects[j].w, oy1 = oy0 + dirty_rects[j].h;
                if (x0 < ox1 && ox0 < x1 && y0 < oy1 && oy0 < y1) {
                    if (ox0 < x0) x0 = ox0;
                    if (oy0 < y0) y0 = oy0;
                    if (ox1 > x1) x1 = ox1;
                    if (oy1 > y1) y1 = oy1;
                    out--;
                    dirty_rects[j] = dirty_rects[out];
                    again = 1;
                    break;
                }
            }
        }
        dirty_rects[out].x = (int16_t)x0;
        dirty_rects[out].y = (int16_t)y0;
        dirty_rects[out].w = (uint16_t)(x1 - x0);
        dirty_rects[out].h = (uint16_t)(y1 - y0);
        out++;
    }
    dirty_count = out;
}

void console_video_present(void) {
    int r;
    if (!video_ok) { frame_clock++; return; }
    merge_dirty_rects();
    for (r = 0; r < dirty_count; r++) {
        const CdiRect *dr = &dirty_rects[r];
        int y;
        int xb0 = dr->x >> 1;
        int xb1 = (dr->x + dr->w + 1) >> 1;
        int bytes = xb1 - xb0;
        for (y = dr->y; y < dr->y + dr->h; y++) {
            const uint8_t *sb = chunky + y * CDI_ROW_BYTES + xb0;
            uint8_t *lb = last_video + y * CDI_ROW_BYTES + xb0;
            uint16_t *dw = (uint16_t *)(void *)(vid_buf + (CDI_YOFF + y) * CDI_SCREEN_W + CDI_XOFF + xb0 * 2);
            int i = 0;
            while (i < bytes && (((xb0 + i) & 3) != 0)) {
                uint8_t v = sb[i];
                if (v != lb[i]) { lb[i] = v; dw[i] = expand2[v]; }
                i++;
            }
            {
                const uint32_t *sw = (const uint32_t *)(const void *)(sb + i);
                uint32_t *lw = (uint32_t *)(void *)(lb + i);
                uint16_t *pd = dw + i;
                int words = (bytes - i) >> 2;
                while (words-- > 0) {
                    uint32_t a = *sw++;
                    uint32_t b = *lw;
                    if (a != b) {
                        const uint8_t *ps = (const uint8_t *)(const void *)(sw - 1);
                        *lw = a;
                        pd[0] = expand2[ps[0]];
                        pd[1] = expand2[ps[1]];
                        pd[2] = expand2[ps[2]];
                        pd[3] = expand2[ps[3]];
                    }
                    lw++;
                    pd += 4;
                }
                i += (bytes - i) & ~3;
            }
            while (i < bytes) {
                uint8_t v = sb[i];
                if (v != lb[i]) { lb[i] = v; dw[i] = expand2[v]; }
                i++;
            }
        }
    }
    dirty_count = 0;
    if (palette_dirty) {
        send_palette();
        palette_dirty = 0;
    }
    frame_clock++;
}

uint8_t console_input_poll(void) {
    int x, y, buttons;
    int dx, dy;
    uint8_t keys = 0;
    if (!ptr_ok) return 0;
    buttons = 0; x = CDI_PT_CENTER; y = CDI_PT_CENTER;
    if (pt_coord(ptr_path, &buttons, &x, &y) < 0) return 0;
    buttons &= 7;
    if (buttons & 1) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    if (buttons & 6) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    x -= CDI_PT_CENTER;
    y -= CDI_PT_CENTER;
    dx = ptr_dx + x;
    dy = ptr_dy + y;
    if (dx < -2) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (dx > 2) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (dy < -2) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (dy > 2) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    ptr_dx = x;
    ptr_dy = y;
    if (x || y) pt_pos(ptr_path, CDI_PT_CENTER, CDI_PT_CENTER);
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 50; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas c;
    c.pixels = NULL;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}

#include "../common/mode7_4bpp.h"

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    cached_map = NULL;
    cached_bg = NULL;
    m7_4bpp_render_linear(chunky, CDI_W, CDI_H, floor_img, sky_img,
                          cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy);
    add_dirty_rect(0, 0, CDI_W, CDI_H);
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    m7_4bpp_sprite_ex_linear(chunky, CDI_W, CDI_H, image, cx, cy, flip,
                             sx_pct, sy_pct, angle_deg, alpha);
    add_dirty_rect(0, 0, CDI_W, CDI_H);
}

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
void *macondo_asset_alloc(unsigned size) {
    if (!size) return NULL;
    return (void *)malloc(size);
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    char full[64];
    int fd;
    unsigned done = 0u;
    unsigned char *dst = (unsigned char *)buffer;
    unsigned i = 0u;
    unsigned j = 0u;
    const char *prefix = "/cd/";
    if (!path || !dst) return 0;
    if (size == 0u) return 1;
    while (prefix[i] && i < 63u) {
        full[i] = prefix[i];
        i++;
    }
    while (path[j] && i < 63u) {
        full[i++] = path[j++];
    }
    full[i] = '\0';
    fd = open(full, 1); /* READ_ */
    if (fd < 0) fd = open(path, 1);
    if (fd < 0) return 0;
    while (done < size) {
        int got = read(fd, dst + done, (int)(size - done));
        if (got <= 0) {
            close(fd);
            return 0;
        }
        done += (unsigned)got;
    }
    close(fd);
    return 1;
}
#endif
