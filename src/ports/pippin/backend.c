/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Bandai Pippin native backend (PowerPC 603, bare game image).
 *
 * The game runs straight from the boot blocks of tools/pippin/boot.S: no
 * Mac OS, no Toolbox calls. It only reads what the ROM keeps in low memory
 * and drives the hardware itself.
 *
 * The game draws into a 320x240 RGBA5551 RAM canvas with the shared
 * rasteriser. present() doubles every dirty rectangle into the screen the
 * ROM set up (the main GDevice's PixMap: 640x480 on the Taos video): at
 * 16 bpp the pixels are written as x555 directly, at 8 bpp through a
 * 32K-entry table built from the device colour table. Frames are paced on
 * the ROM tick count (60.15 Hz, low memory Ticks). Keys come from the ROM's
 * key map (low memory KeyMap: arrow keys, Space/Z/X fire, Return, Esc) and
 * the AppleJack pad from the state the boot code's ADB service routine
 * stores (see machine.h). GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "game_console_font.h"
#include "machine.h"

#define CANVAS_W 320u
#define CANVAS_H 240u
#define MAX_DIRTY 32

typedef struct { int16_t x0, y0, x1, y1; } DirtyRect;

static uint16_t canvas[CANVAS_W * CANVAS_H] __attribute__((aligned(32)));
static uint8_t clut_lut[32768];
static DirtyRect dirty_cur[MAX_DIRTY], dirty_prev[MAX_DIRTY];
static uint8_t cur_count, prev_count;
static uint16_t frame_clock;
static uint8_t *screen_base;
static uint32_t screen_row;
static int16_t screen_depth, screen_w, screen_h, origin_x, origin_y;
static uint32_t last_tick, last_tb;

/* Bandai Pippin uses a 66 MHz bus; the PPC 603 timebase runs at bus/4 = 16.5 MHz. */
#define PIPPIN_FRAME_TB (16500000u / 60u)

static uint32_t tb_now(void) {
    uint32_t v;
    __asm__ volatile("mftb %0" : "=r"(v));
    return v;
}

static uint16_t rd16(const uint8_t *p) { return (uint16_t)((p[0] << 8) | p[1]); }
static uint32_t rd32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | p[3];
}

static void read_screen(void) {
    uint8_t **gd = (uint8_t **)(uintptr_t)LM_U32(LM_MAIN_DEVICE);
    if (!gd || !*gd) return;
    uint8_t **pm = *(uint8_t ***)(*gd + GD_PMAP);
    uint8_t *pix = *pm;
    screen_base = (uint8_t *)(uintptr_t)rd32(pix + PM_BASEADDR);
    screen_row = rd16(pix + PM_ROWBYTES) & 0x3FFFu;
    screen_h = (int16_t)(rd16(pix + PM_BOUNDS + 4) - rd16(pix + PM_BOUNDS));
    screen_w = (int16_t)(rd16(pix + PM_BOUNDS + 6) - rd16(pix + PM_BOUNDS + 2));
    screen_depth = (int16_t)rd16(pix + PM_PIXELSIZE);
    origin_x = screen_w > 640 ? (int16_t)((screen_w - 640) / 2) : 0;
    origin_y = screen_h > 480 ? (int16_t)((screen_h - 480) / 2) : 0;
    if (screen_depth == 8) {
        /* Nearest colour-table entry for each of the 32x32x32 canvas colours,
           searched on a 8x8x8 grid and expanded (the system CLUT is a 6x6x6
           cube plus ramps, so the grid loses nothing visible). */
        uint8_t **table = *(uint8_t ***)(pix + PM_TABLE);
        const uint8_t *ct = *table;
        unsigned entries = (unsigned)rd16(ct + 6) + 1u;
        static uint8_t grid[512];
        if (entries > 256) entries = 256;
        for (unsigned c = 0; c < 512; c++) {
            int r = (int)((c >> 6) & 7) * 255 / 7, g = (int)((c >> 3) & 7) * 255 / 7, b = (int)(c & 7) * 255 / 7;
            unsigned best = 0, best_d = 0xFFFFFFFFu;
            for (unsigned i = 0; i < entries; i++) {
                const uint8_t *e = ct + 8 + i * 8;
                int dr = r - e[2], dg = g - e[4], db = b - e[6];
                unsigned d = (unsigned)(dr * dr + dg * dg + db * db);
                if (d < best_d) { best_d = d; best = i; }   /* device CLUT: index = position */
            }
            grid[c] = (uint8_t)best;
        }
        for (unsigned p = 0; p < 32768u; p++) {
            unsigned r = (p >> 10) & 31, g = (p >> 5) & 31, b = p & 31;
            clut_lut[p] = grid[((r * 7 + 15) / 31) << 6 | ((g * 7 + 15) / 31) << 3 | ((b * 7 + 15) / 31)];
        }
    }
}

static void clear_screen(void) {
    if (!screen_base) return;
    uint8_t fill = screen_depth == 8 ? clut_lut[0] : 0;
    unsigned bytes = (unsigned)screen_w * (unsigned)(screen_depth / 8);
    for (int y = 0; y < screen_h; y++) memset(screen_base + (uint32_t)y * screen_row, fill, bytes);
}

/* ---- AppleJack pad -------------------------------------------------------
 * The boot code (tools/pippin/boot.S) switches the AppleJack from mouse mode
 * to its own protocol (ADB handler 0x46) and installs an ADB service routine
 * that copies every report into maco_pippin_pad: the mouse byte (bit 7 =
 * triggers) and the 16 pad buttons, active low. */
#define AJ_BLUE 8
#define AJ_YELLOW 9
#define AJ_UP 10
#define AJ_LEFT 11
#define AJ_RIGHT 12
#define AJ_DOWN 13
#define AJ_RED 14
#define AJ_GREEN 15
#define AJ_FRONT_LEFT 0
#define AJ_FRONT_MIDDLE 1
#define AJ_FRONT_RIGHT 2

/* Written by the boot code's ADB service routine (see machine.h). */
PippinPad maco_pippin_pad __attribute__((aligned(4)));

static uint16_t pad_buttons(void) {
    return (uint16_t)~(((unsigned)maco_pippin_pad.buttons_hi << 8) | maco_pippin_pad.buttons_lo);
}

static int pad_triggers(void) { return (maco_pippin_pad.mouse & 0x80) ? 0 : 1; }

#define PIPPIN_MPA_MAX 16u
typedef struct {
    char name[16];
    uint32_t offset;
    uint32_t size;
} PippinAssetEntry;

static uint32_t pippin_video_offset;
static uint32_t pippin_video_size;
static uint32_t pippin_assets_offset;
static uint32_t pippin_assets_size;
static uint32_t pippin_heap_cursor;
static uint32_t pippin_heap_limit;
static uint32_t pippin_mpa_count;
static uint8_t pippin_mpa_probed;
static PippinAssetEntry pippin_mpa_entries[PIPPIN_MPA_MAX];
static uint32_t pippin_active_offset;

/* MESH SCSI controller (Grand Central + 0x18000, stride 16 bytes, CD-ROM ID 3). */
#define MESH_XFER0    0x0u
#define MESH_XFER1    0x1u
#define MESH_FIFO     0x2u
#define MESH_SEQ      0x3u
#define MESH_FIFOCNT  0x6u
#define MESH_EXC      0x7u
#define MESH_INTMASK  0x9u
#define MESH_INT      0xAu
#define MESH_SRCID    0xBu
#define MESH_DSTID    0xCu
#define MESH_CHIPID   0xEu

#define MESH_CMD_ARB     0x1u
#define MESH_CMD_SEL     0x2u
#define MESH_CMD_CMD     0x3u
#define MESH_CMD_STATUS  0x4u
#define MESH_CMD_DATAIN  0x6u
#define MESH_CMD_MSGIN   0x8u
#define MESH_CMD_BUSFREE 0x9u
#define MESH_CMD_RESET   0xEu
#define MESH_CMD_FLUSH   0xFu

#define MESH_INT_DONE    0x1u
#define MESH_INT_EXC     0x2u
#define MESH_INT_ERR     0x4u

#define PIPPIN_CD_SECTORS 16u
#define PIPPIN_CD_BYTES   (PIPPIN_CD_SECTORS * 2048u)

static uint8_t pippin_cd_buf[2][PIPPIN_CD_BYTES] __attribute__((aligned(32)));
static uint32_t pippin_cd_base[2] = { 0xFFFFFFFFu, 0xFFFFFFFFu };
static uint32_t pippin_cd_valid[2];
static uint8_t pippin_cd_id = 3u;

static inline uint8_t mesh_rd(unsigned reg) {
    uint8_t v = *(volatile uint8_t *)(uintptr_t)(GC_MESH + (reg << 4));
    __asm__ volatile("eieio" : : : "memory");
    return v;
}

static inline void mesh_wr(unsigned reg, uint8_t val) {
    *(volatile uint8_t *)(uintptr_t)(GC_MESH + (reg << 4)) = val;
    __asm__ volatile("eieio" : : : "memory");
}

static int mesh_wait(void) {
    for (unsigned guard = 0; guard < 2000000u; guard++) {
        uint8_t st = mesh_rd(MESH_INT);
        if (st & (MESH_INT_DONE | MESH_INT_EXC | MESH_INT_ERR)) {
            mesh_wr(MESH_INT, 7u);
            return (st & (MESH_INT_EXC | MESH_INT_ERR)) ? -1 : 0;
        }
    }
    mesh_wr(MESH_INT, 7u);
    return -1;
}

static int mesh_read_sectors(uint32_t lba, uint32_t count, uint8_t *dst) {
    uint32_t bytes = count * 2048u;
    if (!count || bytes > 65535u) return 0;
    mesh_wr(MESH_INTMASK, 0u);
    mesh_wr(MESH_INT, 7u);
    mesh_wr(MESH_SEQ, MESH_CMD_FLUSH);
    mesh_wr(MESH_SRCID, 7u);
    mesh_wr(MESH_DSTID, pippin_cd_id);
    mesh_wr(MESH_SEQ, MESH_CMD_ARB);
    if (mesh_wait() != 0) return 0;
    mesh_wr(MESH_SEQ, MESH_CMD_SEL);
    if (mesh_wait() != 0) {
        mesh_wr(MESH_SEQ, MESH_CMD_BUSFREE);
        (void)mesh_wait();
        return 0;
    }
    /* SCSI READ (10) */
    mesh_wr(MESH_XFER0, 10u);
    mesh_wr(MESH_XFER1, 0u);
    mesh_wr(MESH_SEQ, MESH_CMD_CMD);
    mesh_wr(MESH_FIFO, 0x28u);
    mesh_wr(MESH_FIFO, 0x00u);
    mesh_wr(MESH_FIFO, (uint8_t)(lba >> 24));
    mesh_wr(MESH_FIFO, (uint8_t)(lba >> 16));
    mesh_wr(MESH_FIFO, (uint8_t)(lba >> 8));
    mesh_wr(MESH_FIFO, (uint8_t)lba);
    mesh_wr(MESH_FIFO, 0x00u);
    mesh_wr(MESH_FIFO, (uint8_t)(count >> 8));
    mesh_wr(MESH_FIFO, (uint8_t)count);
    mesh_wr(MESH_FIFO, 0x00u);
    if (mesh_wait() != 0) {
        mesh_wr(MESH_SEQ, MESH_CMD_BUSFREE);
        (void)mesh_wait();
        return 0;
    }
    /* Data-In (PIO) */
    mesh_wr(MESH_XFER0, (uint8_t)(bytes & 0xFFu));
    mesh_wr(MESH_XFER1, (uint8_t)(bytes >> 8));
    mesh_wr(MESH_SEQ, MESH_CMD_DATAIN);
    for (uint32_t i = 0; i < bytes; i++) {
        unsigned guard = 0;
        while (!mesh_rd(MESH_FIFOCNT) && ++guard < 200000u) { }
        dst[i] = mesh_rd(MESH_FIFO);
    }
    /* Wait for XFER_END completion interrupt before STATUS phase. */
    (void)mesh_wait();
    /* Status + Message-In + Bus Free */
    mesh_wr(MESH_INT, 7u);
    mesh_wr(MESH_XFER0, 1u);
    mesh_wr(MESH_XFER1, 0u);
    mesh_wr(MESH_SEQ, MESH_CMD_STATUS);
    (void)mesh_wait();
    uint8_t scsi_status = mesh_rd(MESH_FIFO);
    mesh_wr(MESH_XFER0, 1u);
    mesh_wr(MESH_XFER1, 0u);
    mesh_wr(MESH_SEQ, MESH_CMD_MSGIN);
    (void)mesh_wait();
    (void)mesh_rd(MESH_FIFO);
    mesh_wr(MESH_SEQ, MESH_CMD_BUSFREE);
    (void)mesh_wait();
    return scsi_status == 0u;
}

static int pippin_read_abs(uint32_t base_offset, uint32_t file_size,
                           unsigned offset, void *buffer, unsigned size) {
    uint8_t *dst = (uint8_t *)buffer;
    if (!dst || !file_size || !base_offset) return 0;
    if (offset > file_size || size > file_size - offset) return 0;
    if (size == 0u) return 1;
    if (pippin_active_offset != base_offset) {
        pippin_cd_base[0] = pippin_cd_base[1] = 0xFFFFFFFFu;
        pippin_cd_valid[0] = pippin_cd_valid[1] = 0;
        pippin_active_offset = base_offset;
    }
    uint32_t base_byte = base_offset + offset;
    uint32_t end_byte = base_offset + file_size;
    uint32_t total_lbas = (end_byte + 2047u) / 2048u;
    while (size > 0) {
        uint32_t abs_off = base_byte;
        uint32_t lba = abs_off / 2048u;
        int slot = -1;
        for (int k = 0; k < 2; k++) {
            if (pippin_cd_base[k] != 0xFFFFFFFFu &&
                lba >= pippin_cd_base[k] &&
                lba < pippin_cd_base[k] + (pippin_cd_valid[k] / 2048u)) {
                slot = k;
                break;
            }
        }
        if (slot < 0) {
            uint32_t aligned = lba & ~(PIPPIN_CD_SECTORS - 1u);
            uint32_t d0 = (pippin_cd_base[0] == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > pippin_cd_base[0] ? aligned - pippin_cd_base[0] : pippin_cd_base[0] - aligned);
            uint32_t d1 = (pippin_cd_base[1] == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > pippin_cd_base[1] ? aligned - pippin_cd_base[1] : pippin_cd_base[1] - aligned);
            slot = (d0 >= d1) ? 0 : 1;
            uint32_t rem = total_lbas > aligned ? total_lbas - aligned : 0u;
            uint32_t want = rem < PIPPIN_CD_SECTORS ? rem : PIPPIN_CD_SECTORS;
            if (!want || !mesh_read_sectors(aligned, want, pippin_cd_buf[slot])) {
                pippin_cd_base[slot] = 0xFFFFFFFFu;
                pippin_cd_valid[slot] = 0;
                return 0;
            }
            pippin_cd_base[slot] = aligned;
            pippin_cd_valid[slot] = want * 2048u;
        }
        uint32_t inner = abs_off - pippin_cd_base[slot] * 2048u;
        uint32_t take = pippin_cd_valid[slot] - inner;
        if (take > size) take = size;
        memcpy(dst, pippin_cd_buf[slot] + inner, take);
        dst += take;
        base_byte += take;
        size -= take;
    }
    return 1;
}

static void pippin_probe_assets(void) {
    uint8_t raw[8 + 28 * PIPPIN_MPA_MAX];
    uint32_t read_len, count, i;
    if (pippin_mpa_probed) return;
    pippin_mpa_probed = 1u;
    if (!pippin_assets_offset || pippin_assets_size < 8u) return;
    read_len = pippin_assets_size;
    if (read_len > (uint32_t)sizeof(raw)) read_len = (uint32_t)sizeof(raw);
    if (!pippin_read_abs(pippin_assets_offset, pippin_assets_size, 0u, raw, read_len)) return;
    if (raw[0] != 'M' || raw[1] != 'P' || raw[2] != 'A' || raw[3] != '1') return;
    count = rd32(raw + 4u);
    if (count > PIPPIN_MPA_MAX) count = PIPPIN_MPA_MAX;
    if (8u + count * 28u > read_len) count = (read_len - 8u) / 28u;
    for (i = 0; i < count; i++) {
        const uint8_t *e = raw + 8u + i * 28u;
        unsigned j = 0;
        while (j < 15u && e[j] != 0) {
            pippin_mpa_entries[i].name[j] = (char)e[j];
            j++;
        }
        pippin_mpa_entries[i].name[j] = '\0';
        pippin_mpa_entries[i].offset = rd32(e + 16u);
        pippin_mpa_entries[i].size = rd32(e + 20u);
    }
    pippin_mpa_count = count;
}

static int pippin_name_eq(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && b[i]) {
        char ca = a[i], cb = b[i];
        if (ca >= 'a' && ca <= 'z') ca = (char)(ca - 32);
        if (cb >= 'a' && cb <= 'z') cb = (char)(cb - 32);
        if (ca != cb) return 0;
        i++;
    }
    return a[i] == '\0' && b[i] == '\0';
}

int macondo_pippin_read_range(const char *name, unsigned offset, void *buffer, unsigned size) {
    uint32_t file_off = 0u, file_size = 0u;
    pippin_probe_assets();
    if (name && name[0]) {
        for (uint32_t i = 0; i < pippin_mpa_count; i++) {
            if (pippin_name_eq(pippin_mpa_entries[i].name, name)) {
                file_off = pippin_mpa_entries[i].offset;
                file_size = pippin_mpa_entries[i].size;
                break;
            }
        }
    }
    if (!file_off && pippin_video_offset && pippin_video_size &&
        (!name || name[0] == 'V' || name[0] == 'v')) {
        file_off = pippin_video_offset;
        file_size = pippin_video_size;
    }
    return pippin_read_abs(file_off, file_size, offset, buffer, size);
}

void *macondo_asset_alloc(unsigned size) {
    uint32_t base, end;
    if (!size || !pippin_heap_cursor || !pippin_heap_limit) return NULL;
    base = (pippin_heap_cursor + 15u) & ~15u;
    end = base + size;
    if (end < base || end > pippin_heap_limit) return NULL;
    pippin_heap_cursor = end;
    return (void *)(uintptr_t)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_pippin_read_range(path, 0u, buffer, size);
}

void maco_run(void);

void maco_pippin_main(const PippinBootInfo *info) {
    if (info && info->magic == PIPPIN_BOOT_MAGIC) {
        pippin_video_offset = info->video_offset;
        pippin_video_size = info->video_size;
        pippin_assets_offset = info->assets_offset;
        pippin_assets_size = info->assets_size;
        pippin_heap_cursor = (info->load_base + info->mem_size + 15u) & ~15u;
        pippin_heap_limit = info->heap_limit;
    }
    pippin_cd_base[0] = pippin_cd_base[1] = 0xFFFFFFFFu;
    pippin_cd_valid[0] = pippin_cd_valid[1] = 0;
    pippin_active_offset = 0;
    pippin_mpa_probed = 0;
    pippin_mpa_count = 0;
    read_screen();
    maco_run();
    /* The game owns the machine: there is nothing to return to. */
    for (;;) { }
}

void console_video_init(void) {
    memset(canvas, 0, sizeof(canvas));
    cur_count = prev_count = 0;
    frame_clock = 0;
    if (!screen_base) read_screen();
    clear_screen();
    last_tick = LM_U32(LM_TICKS);
    last_tb = tb_now();
}

void console_video_shutdown(void) { }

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

/* Double one dirty rectangle into the screen. */
static void blit_rect(const DirtyRect *r) {
    unsigned x0 = (unsigned)r->x0, x1 = (unsigned)r->x1;
    int lim_x = (screen_w - origin_x) / 2, lim_y = (screen_h - origin_y) / 2;
    if ((int)x1 > lim_x) x1 = (unsigned)(lim_x < 0 ? 0 : lim_x);
    for (unsigned y = (unsigned)r->y0; y < (unsigned)r->y1 && (int)y < lim_y; y++) {
        const uint16_t *src = canvas + y * CANVAS_W;
        uint8_t *row0 = screen_base + (uint32_t)(origin_y + 2 * (int)y) * screen_row;
        uint8_t *row1 = row0 + screen_row;
        if (screen_depth == 16) {
            uint32_t *d0 = (uint32_t *)(void *)(row0 + (uint32_t)origin_x * 2u);
            uint32_t *d1 = (uint32_t *)(void *)(row1 + (uint32_t)origin_x * 2u);
            for (unsigned x = x0; x < x1; x++) {
                uint32_t v = (uint32_t)(src[x] >> 1);
                v |= v << 16;
                d0[x] = v;
                d1[x] = v;
            }
        } else if (screen_depth == 8) {
            uint16_t *d0 = (uint16_t *)(void *)(row0 + (uint32_t)origin_x);
            uint16_t *d1 = (uint16_t *)(void *)(row1 + (uint32_t)origin_x);
            for (unsigned x = x0; x < x1; x++) {
                uint16_t v = (uint16_t)(clut_lut[src[x] >> 1] * 0x0101u);
                d0[x] = v;
                d1[x] = v;
            }
        }
    }
}

#ifdef MACO_PIPPIN_PERF_DEBUG
static uint32_t perf_frame_start, perf_work, perf_blit, perf_wait_loops;
static void perf_text(char *p, uint32_t v) {
    static const char hex[] = "0123456789ABCDEF";
    for (int n = 0; n < 6; n++) p[n] = hex[(v >> (20 - 4 * n)) & 15];
}
#endif

static void wait_tick(void) {
    uint32_t guard = 0, now;
    while ((now = LM_U32(LM_TICKS)) == last_tick && ++guard < 50000000u) { }
    last_tick = now;
    /* Cap frame rate to 60 fps using the PPC 603 timebase even if LM_TICKS
       advances faster than 60 Hz under emulation. */
    while ((uint32_t)(tb_now() - last_tb) < PIPPIN_FRAME_TB && ++guard < 50000000u) { }
    last_tb = tb_now();
#ifdef MACO_PIPPIN_PERF_DEBUG
    perf_wait_loops = guard;
#endif
}

void console_video_present(void) {
    unsigned i;
#ifdef MACO_PIPPIN_PAD_DEBUG
    {
        /* pad state, key map bytes 0x0F (arrows) and 0x06 (Space) */
        static const char hex[] = "0123456789ABCDEF";
        char line[40] = "AJ i? a? r?? b???? K?? ??";
        uint16_t b = pad_buttons();
        uint8_t r = maco_pippin_pad.reports, k = LM_U8(LM_KEYMAP + 0x0F), s = LM_U8(LM_KEYMAP + 0x06);
        line[4] = hex[maco_pippin_pad.installed & 15];
        line[7] = hex[maco_pippin_pad.address & 15];
        line[10] = hex[r >> 4]; line[11] = hex[r & 15];
        for (int n = 0; n < 4; n++) line[14 + n] = hex[(b >> (12 - 4 * n)) & 15];
        line[20] = hex[k >> 4]; line[21] = hex[k & 15];
        line[23] = hex[s >> 4]; line[24] = hex[s & 15];
        console_video_text(line, 0, 232, 15);
    }
#endif
#ifdef MACO_PIPPIN_PERF_DEBUG
    {
        /* time base ticks (hex): game work, blit of the previous frame,
           wait-loop iterations of the previous frame */
        char line[40] = "W?????? B?????? L??????";
        perf_work = tb_now() - perf_frame_start;
        perf_text(line + 1, perf_work);
        perf_text(line + 9, perf_blit);
        perf_text(line + 17, perf_wait_loops);
        console_video_text(line, 0, 224, 15);
    }
#endif
    wait_tick();
#ifdef MACO_PIPPIN_PERF_DEBUG
    uint32_t blit_start = tb_now();
#endif
    if (screen_base)
        for (i = 0; i < cur_count; i++) blit_rect(&dirty_cur[i]);
#ifdef MACO_PIPPIN_PERF_DEBUG
    perf_frame_start = tb_now();
    perf_blit = perf_frame_start - blit_start;
#endif
    for (i = 0; i < cur_count; i++) dirty_prev[i] = dirty_cur[i];
    prev_count = cur_count;
    cur_count = 0;
    frame_clock++;
}

static int key_down(const uint8_t *map, unsigned code) { return (map[code >> 3] >> (code & 7)) & 1; }

uint16_t console_input_poll_ex(void) {
    uint8_t map[16];
    uint16_t keys = 0;
    for (unsigned i = 0; i < sizeof(map); i++) map[i] = LM_U8(LM_KEYMAP + i);
    if (key_down(map, 0x7B)) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (key_down(map, 0x7C)) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (key_down(map, 0x7E)) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (key_down(map, 0x7D)) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (key_down(map, 0x31) || key_down(map, 0x06) || key_down(map, 0x07))
        keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (key_down(map, 0x24) || key_down(map, 0x4C)) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (key_down(map, 0x35)) keys |= (uint16_t)(1u << HAL_KEY_ESC);
    if (maco_pippin_pad.installed) {
        uint16_t b = pad_buttons();
        if (b & (1u << AJ_LEFT)) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
        if (b & (1u << AJ_RIGHT)) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
        if (b & (1u << AJ_UP)) keys |= (uint16_t)(1u << HAL_KEY_UP);
        if (b & (1u << AJ_DOWN)) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
        if ((b & ((1u << AJ_RED) | (1u << AJ_GREEN) | (1u << AJ_YELLOW) | (1u << AJ_BLUE))) || pad_triggers())
            keys |= (uint16_t)(1u << HAL_KEY_FIRE);
        if (b & (1u << AJ_BLUE)) keys |= (uint16_t)(1u << HAL_KEY_X);
        if (b & (1u << AJ_YELLOW)) keys |= (uint16_t)(1u << HAL_KEY_Y);
        if (b & ((1u << AJ_FRONT_RIGHT) | (1u << AJ_FRONT_MIDDLE))) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
        if (b & (1u << AJ_FRONT_LEFT)) keys |= (uint16_t)((1u << HAL_KEY_ESC) | (1u << HAL_KEY_SELECT));
        if (pad_triggers()) keys |= (uint16_t)((1u << HAL_KEY_L) | (1u << HAL_KEY_R));
    }
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60; }
void console_hal_poll(void) { }
