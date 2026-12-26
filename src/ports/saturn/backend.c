/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Saturn 15-bit bitmap backend with double-buffered VDP2 VRAM. GPL-2.0. */
#include <yaul.h>
#include "../common/raster.h"
#include "../common/audio.h"
#include "game_console_font.h"
static unsigned drawing;
static volatile uint16_t vblanks;
static vdp2_scrn_bitmap_format_t format;
#define SOUND_REG(offset) (*(volatile uint16_t*)(0x25b00000u+(offset)))
static volatile bool sound_ready;
static unsigned sound_half;
static int16_t mix_buffer[8192];
static void sound_service(void) {
    if (!sound_ready) return;
    /* SCSP CA (bits 10:7) counts in 4096-sample units, so bit 7 flips every
     * 4096 samples (half of our 8192-sample looping ring buffer). */
    unsigned playing_half = (SOUND_REG(0x408) >> 7) & 1u;
    if (playing_half == sound_half) return;
    unsigned refill_half = sound_half;
    sound_half = playing_half;
    console_audio_mix(mix_buffer, 4096, 32000);
    volatile int16_t* destination = (volatile int16_t*)(0x25a10000u+refill_half*8192);
    for (unsigned i = 0; i < 4096; i++) destination[i] = mix_buffer[i*2];
}
static void vblank_out(void* work) {
    (void)work; vblanks++; sound_service(); smpc_peripheral_intback_issue();
}
bool console_audio_platform_init(void) {
    SOUND_REG(0x400) = 0x020f; /* full 512 KiB sound RAM and master volume */
    SOUND_REG(0x41e) = SOUND_REG(0x42a) = 0;
    SOUND_REG(0x422) = SOUND_REG(0x42e) = 0x7ff;
    for (unsigned slot = 0; slot < 32; slot++) SOUND_REG(slot*32) = 0x1000;
    volatile int16_t* destination = (volatile int16_t*)0x25a10000;
    for (unsigned i = 0; i < 8192; i++) destination[i] = 0;
    SOUND_REG(0) = 0x21;    /* 16-bit forward loop, SA=0x10000 */
    SOUND_REG(2) = 0;       /* SA low */
    SOUND_REG(4) = 0;       /* LSA: loop start (sample 0) */
    SOUND_REG(6) = 8191;    /* LEA: loop end (sample 8191) */
    SOUND_REG(8) = 0x001f;  /* AR=31 (instant attack), D1R=0, D2R=0 */
    SOUND_REG(10) = 0;      /* DL=0, RR=0 */
    SOUND_REG(12) = 0x0100; /* SDIR=1 (direct output), TL=0 (full volume) */
    SOUND_REG(14) = 0;      /* MDL/MDXSL/MDYSL=0 */
    SOUND_REG(16) = 0x79ce; /* OCT=-1, FNS=462: approximately 32 kHz */
    SOUND_REG(18) = 0;      /* LFO off */
    SOUND_REG(20) = 0;      /* ISEL/IMXL=0 */
    SOUND_REG(22) = 0xe000; /* DISDL=7 (max), DIPAN=0 (center) */
    SOUND_REG(0x408) = 0;   /* monitor slot zero */
    sound_half = 0;
    sound_ready = true;
    SOUND_REG(0) = 0x1821;
    return true;
}
void console_audio_platform_shutdown(void) { sound_ready = false; SOUND_REG(0) = 0x1021; }
void console_audio_platform_pump(void) {} /* VBlank refills the inactive SCSP ring half. */
void user_init(void) {
    /* Stop the BIOS 68EC000 driver before installing INTBACK's callback;
     * simultaneous SMPC commands would otherwise race/deadlock. */
    smpc_smc_sndoff_call();
    for (volatile unsigned delay = 0; delay < 100000; delay++) __asm__ volatile("nop");
    smpc_peripheral_init();
    vdp2_tvmd_display_res_set(VDP2_TVMD_INTERLACE_NONE, VDP2_TVMD_HORZ_NORMAL_A, VDP2_TVMD_VERT_240);
    vdp2_scrn_back_color_set(VDP2_VRAM_ADDR(3, 0x1FFFE), RGB1555(1, 0, 0, 0));
    vdp_sync_vblank_out_set(vblank_out, NULL);
}
#define SATURN_MAX_DIRTY 48
typedef struct { uint16_t x0, y0, x1, y1; } SaturnRect;
/* Stage the converted 320x240 background in uncached Low Work RAM so High RAM
   has enough room for large native AOT assets and runtime buffers. */
static uint16_t *const bg_cache = (uint16_t *)0x20200000u;
static const ConsoleImage *bg_cached_img;
static const ConsoleImage *buf_bg[2];
static SaturnRect buf_dirty[2][SATURN_MAX_DIRTY];
static uint8_t buf_dirty_count[2];
static uint8_t buf_prepared;
static const ConsoleImage *const BUF_UNKNOWN = (const ConsoleImage *)1;

static uint16_t *saturn_vram_buf(unsigned idx) {
    return (uint16_t *)VDP2_VRAM_ADDR(idx ? 2 : 0, 0);
}

static void saturn_fill_rect(uint16_t *vram, uint16_t x0, uint16_t y0, uint16_t x1, uint16_t y1,
                             const ConsoleImage *bg) {
    uint16_t y, x;
    x0 &= ~1u;
    x1 = (x1 + 1u) & ~1u;
    if (x1 > 320) x1 = 320;
    if (y1 > 240) y1 = 240;
    if (x0 >= x1 || y0 >= y1) return;
    if (bg && bg == bg_cached_img) {
        for (y = y0; y < y1; y++) {
            uint32_t *dst = (uint32_t *)(vram + (uint32_t)y * 512u + x0);
            const uint32_t *src = (const uint32_t *)(bg_cache + (uint32_t)y * 320u + x0);
            uint16_t pairs = (x1 - x0) >> 1;
            for (x = 0; x < pairs; x++) dst[x] = src[x];
        }
    } else {
        for (y = y0; y < y1; y++) {
            uint32_t *dst = (uint32_t *)(vram + (uint32_t)y * 512u + x0);
            uint16_t pairs = (x1 - x0) >> 1;
            for (x = 0; x < pairs; x++) dst[x] = 0x80008000u;
        }
    }
}

static void saturn_record_dirty(int16_t x, int16_t y, int16_t w, int16_t h) {
    int16_t x0 = x, y0 = y, x1 = x + w, y1 = y + h;
    if (x1 <= 0 || y1 <= 0 || x0 >= 320 || y0 >= 240) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > 320) x1 = 320;
    if (y1 > 240) y1 = 240;
    if (buf_dirty_count[drawing] < SATURN_MAX_DIRTY) {
        SaturnRect *r = &buf_dirty[drawing][buf_dirty_count[drawing]++];
        r->x0 = (uint16_t)x0; r->y0 = (uint16_t)y0;
        r->x1 = (uint16_t)x1; r->y1 = (uint16_t)y1;
    } else {
        buf_bg[drawing] = BUF_UNKNOWN;
    }
}

static void saturn_prepare_buffer(const ConsoleImage *target_bg) {
    uint16_t *vram = saturn_vram_buf(drawing);
    if (buf_prepared) return;
    buf_prepared = 1;
    if (target_bg && target_bg != bg_cached_img) {
        const uint16_t *src = target_bg->pixels;
        for (unsigned i = 0; i < 320u * 240u; i++) {
            uint16_t p = src[i];
            if (p & 1) {
                unsigned r = p >> 11, g = (p >> 6) & 31, b = (p >> 1) & 31;
                bg_cache[i] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
            } else {
                bg_cache[i] = 0x8000u;
            }
        }
        bg_cached_img = target_bg;
        buf_bg[0] = buf_bg[1] = BUF_UNKNOWN;
    }
    if (buf_bg[drawing] == target_bg) {
        uint8_t n = buf_dirty_count[drawing];
        for (uint8_t i = 0; i < n; i++) {
            SaturnRect *r = &buf_dirty[drawing][i];
            saturn_fill_rect(vram, r->x0, r->y0, r->x1, r->y1, target_bg);
        }
    } else {
        saturn_fill_rect(vram, 0, 0, 320, 240, target_bg);
        buf_bg[drawing] = target_bg;
    }
    buf_dirty_count[drawing] = 0;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {saturn_vram_buf(drawing), 320, 240, 512, CONSOLE_BGR555};
    /* Direct canvas writes (tiled maps / fades) invalidate the dirty-rect cache. */
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    buf_bg[drawing] = BUF_UNKNOWN;
    return canvas;
}
void console_video_init(void) {
    drawing = 0;
    bg_cached_img = NULL;
    buf_bg[0] = buf_bg[1] = BUF_UNKNOWN;
    buf_dirty_count[0] = buf_dirty_count[1] = 0;
    buf_prepared = 0;
    format.scroll_screen = VDP2_SCRN_NBG0;
    format.ccc = VDP2_SCRN_CCC_RGB_32768;
    format.bitmap_size = VDP2_SCRN_BITMAP_SIZE_512X256;
    format.palette_base = 0;
    format.bitmap_base = VDP2_VRAM_ADDR(0, 0);
    vdp2_scrn_bitmap_format_set(&format);
    vdp2_scrn_priority_set(VDP2_SCRN_NBG0, 7);
    vdp2_scrn_display_set(VDP2_SCRN_DISP_NBG0);
    vdp2_vram_cycp_t cycles = {0};
    for (unsigned bank = 0; bank < 4; bank++) {
        cycles.pt[bank].t0 = cycles.pt[bank].t1 = cycles.pt[bank].t2 = cycles.pt[bank].t3 = VDP2_VRAM_CYCP_CHPNDR_NBG0;
        cycles.pt[bank].t4 = cycles.pt[bank].t5 = cycles.pt[bank].t6 = cycles.pt[bank].t7 = VDP2_VRAM_CYCP_NO_ACCESS;
    }
    vdp2_vram_cycp_set(&cycles);
    vdp2_tvmd_display_set();
    vdp2_sync(); vdp2_sync_wait();
}
void console_video_shutdown(void) {}
void console_video_begin(void) {
    drawing ^= 1;
    buf_prepared = 0;
}
void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if (!buf_prepared && !flip && sx == 0 && sy == 0 && x == 0 && y == 0 &&
        width == 320 && height == 240 && image->width == 320 && image->height == 240) {
        saturn_prepare_buffer(image);
        return;
    }
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    saturn_record_dirty(x, y, (int16_t)width, (int16_t)height);
    {
        ConsoleCanvas canvas = {saturn_vram_buf(drawing), 320, 240, 512, CONSOLE_BGR555};
        console_raster_image(canvas, image, sx, sy, width, height, x, y, flip);
    }
}
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!s || y <= -8 || y >= 240) return;
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    {
        uint16_t *vram = saturn_vram_buf(drawing);
        int16_t start_x = x;
        int16_t drawn = 0;
        while (*s && x + 8 <= 320) {
            const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
            if (x >= 0) {
                uint16_t *dst = vram + (uint32_t)y * 512u + (uint16_t)x;
                for (unsigned row = 0; row < 8; row++, dst += 512) {
                    uint8_t bits = glyph[row];
                    if (!bits) continue;
                    if (y + (int)row < 0 || y + (int)row >= 240) continue;
                    if (bits & 0x80u) dst[0] = 0xffff;
                    if (bits & 0x40u) dst[1] = 0xffff;
                    if (bits & 0x20u) dst[2] = 0xffff;
                    if (bits & 0x10u) dst[3] = 0xffff;
                    if (bits & 0x08u) dst[4] = 0xffff;
                    if (bits & 0x04u) dst[5] = 0xffff;
                    if (bits & 0x02u) dst[6] = 0xffff;
                    if (bits & 0x01u) dst[7] = 0xffff;
                }
            }
            x += 8;
            drawn += 8;
        }
        if (drawn) saturn_record_dirty(start_x, y, drawn, 8);
    }
}

void console_video_present(void) {
    if (!buf_prepared) saturn_prepare_buffer(NULL);
    format.bitmap_base = VDP2_VRAM_ADDR(drawing ? 2 : 0, 0);
    vdp2_scrn_bitmap_format_set(&format);
    vdp2_sync(); vdp2_sync_wait();
}
uint8_t console_input_poll(void) {
    smpc_peripheral_digital_t pad;
    uint8_t keys = 0;
    smpc_peripheral_process();
    const smpc_peripheral_port_t* port = smpc_peripheral_raw_port(1);
    if (!port->peripheral) return 0;
    smpc_peripheral_digital_port(1, &pad);
    if (!pad.connected) return 0;
    if (pad.pressed.button.left) keys |= 1u << HAL_KEY_LEFT;
    if (pad.pressed.button.right) keys |= 1u << HAL_KEY_RIGHT;
    if (pad.pressed.button.up) keys |= 1u << HAL_KEY_UP;
    if (pad.pressed.button.down) keys |= 1u << HAL_KEY_DOWN;
    if (pad.pressed.button.a) keys |= 1u << HAL_KEY_FIRE;
    if (pad.pressed.button.b) keys |= 1u << HAL_KEY_ESC;
    if (pad.pressed.button.start) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}
uint16_t console_clock(void) { return vblanks; }
uint16_t console_clock_hz(void) { return vdp2_tvmd_tv_standard_get() == VDP2_TVMD_TV_STANDARD_PAL ? 50 : 60; }

/* Two 16 KiB (8-sector) read-ahead CD caches in uncached Low Work RAM
 * (past bg_cache at 0x20200000..0x20225800) so sequential video reads and
 * audio window reads do not thrash/re-seek each other on the CD drive.
 * Called strictly from the main thread (never from VBlank sound_service ISR). */
#include <string.h>
#define SAT_CD_CACHE_SECTORS 16u
#define SAT_CD_CACHE_BYTES   (SAT_CD_CACHE_SECTORS * CDFS_SECTOR_SIZE)
static bool sat_cd_ready;
static char sat_cd_name[48];
static fad_t sat_cd_fad;
static uint32_t sat_cd_size;
typedef struct {
    uint32_t base_lba;
    uint32_t valid_bytes;
    uint8_t* data;
} SatCdCache;
/* Placed at 0x2028C000 / 0x20294000 in uncached Low Work RAM (past
 * bg_cache at 0x20200000..0x202257FF and map cache 0x20240000..0x2028AFFF). */
static SatCdCache sat_cd_caches[2] = {
    { 0xFFFFFFFFu, 0u, (uint8_t*)0x2028C000u },
    { 0xFFFFFFFFu, 0u, (uint8_t*)0x20294000u },
};

#define SAT_CD_HIRQ 0x0008UL
#define SAT_CD_CSCT 0x0004u
#define SAT_CD_PEND 0x0010u
/* Wait on HIRQ CSCT/PEND instead of spamming sector_number_get (0x5100),
 * which starves Mednafen Saturn's SH-1 CD-Block CPU during seeks. */
static int sat_cd_start_play(fad_t fad, uint32_t bytes) {
    uint32_t sectors = (bytes + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
    int ret;
    if ((ret = cd_block_cmd_selector_reset(0, 0)) != 0) return ret;
    if ((ret = cd_block_cmd_cd_dev_connection_set(0)) != 0) return ret;
    if ((ret = cd_block_cmd_disk_play(0, fad, (int32_t)sectors)) != 0) return ret;
    return 0;
}

static int sat_cd_finish_read(uint8_t* dst, uint32_t bytes) {
    uint32_t missing = bytes;
    uint32_t spins = 0;
    int ret;
    while (missing > 0) {
        uint16_t hirq = MEMORY_READ(16, CD_BLOCK(SAT_CD_HIRQ));
        if (!(hirq & (SAT_CD_CSCT | SAT_CD_PEND))) {
            if (++spins > 0x200000u) return -1;
            continue;
        }
        MEMORY_WRITE_AND(16, CD_BLOCK(SAT_CD_HIRQ), ~SAT_CD_CSCT);
        uint32_t ready = cd_block_cmd_sector_number_get(0);
        if (ready == 0) {
            if (++spins > 0x200000u) return -1;
            continue;
        }
        spins = 0;
        uint32_t chunk = ready * CDFS_SECTOR_SIZE;
        if (chunk > missing) chunk = missing;
        if ((ret = cd_block_transfer_data(0, 0, dst, chunk)) != 0) return ret;
        dst += chunk;
        missing -= chunk;
    }
    return 0;
}

static int sat_cd_read_sectors(fad_t fad, uint8_t* dst, uint32_t bytes) {
    int ret = sat_cd_start_play(fad, bytes);
    if (ret != 0) return ret;
    return sat_cd_finish_read(dst, bytes);
}

/* One asynchronously prefetched aligned cache block.  Kicking the CD
 * read after serving the current block lets the drive fill its hardware
 * buffer while the CPU renders/decodes the current cache window. */
static uint8_t sat_pf_valid;
static uint32_t sat_pf_lba, sat_pf_bytes;

static int sat_cd_read_direct(uint32_t offset, uint8_t* dst, uint32_t size) {
    static uint8_t scratch[32u * 1024u];
    sat_pf_valid = 0;
    while (size > 0u) {
        uint32_t lba = offset / CDFS_SECTOR_SIZE;
        uint32_t inner = offset - lba * CDFS_SECTOR_SIZE;
        uint32_t sectors = (inner + size + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
        uint32_t take;
        if (sectors > SAT_CD_CACHE_SECTORS) sectors = SAT_CD_CACHE_SECTORS;
        if (sat_cd_read_sectors(sat_cd_fad + lba, scratch, sectors * CDFS_SECTOR_SIZE) != 0)
            return 0;
        take = sectors * CDFS_SECTOR_SIZE - inner;
        if (take > size) take = size;
        memcpy(dst, scratch + inner, take);
        dst += take;
        offset += take;
        size -= take;
    }
    return 1;
}

static uint32_t sat_rd32_le(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static bool sat_cd_dir_lookup(uint32_t dir_lba, uint32_t dir_bytes,
                              const char* name, size_t name_len, bool want_dir,
                              uint32_t* out_lba, uint32_t* out_size) {
    static uint8_t sec[CDFS_SECTOR_SIZE] __attribute__((aligned(4)));
    uint32_t dir_sectors = (dir_bytes + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
    if (!dir_sectors || dir_sectors > 64u) return false;
    for (uint32_t ds = 0; ds < dir_sectors; ds++) {
        if (cd_block_sector_read(LBA2FAD(dir_lba + ds), sec) != 0) return false;
        uint32_t pos = 0;
        while (pos < CDFS_SECTOR_SIZE) {
            uint8_t rec_len = sec[pos];
            if (!rec_len) break;
            if (pos + rec_len > CDFS_SECTOR_SIZE || rec_len < 34) break;
            uint8_t flags = sec[pos + 25];
            uint8_t id_len = sec[pos + 32];
            if (id_len > 0 && pos + 33 + id_len <= CDFS_SECTOR_SIZE) {
                char fname[32];
                uint8_t copy = id_len < 31 ? id_len : 31;
                memcpy(fname, sec + pos + 33, copy);
                fname[copy] = '\0';
                /* Strip ISO9660 version suffix ";1". */
                char *semi = strchr(fname, ';');
                if (semi) *semi = '\0';
                size_t flen = strlen(fname);
                if (flen > 0 && fname[flen - 1] == '.') fname[flen - 1] = '\0';
                if (((flags & 2u) != 0) == want_dir &&
                    flen == name_len && memcmp(fname, name, name_len) == 0) {
                    *out_lba = sat_rd32_le(sec + pos + 2);
                    *out_size = sat_rd32_le(sec + pos + 10);
                    return true;
                }
            }
            pos += rec_len;
        }
    }
    return false;
}

static bool sat_cd_open(const char* name) {
    if (!name || !*name) return false;
    if (sat_cd_ready && strcmp(sat_cd_name, name) == 0) return true;
    static bool cdfs_started;
    if (!cdfs_started) {
        cd_block_init();
        (void)cd_block_cmd_sector_length_set(SECTOR_LENGTH_2048);
        cdfs_init();
        cdfs_started = true;
    }
    sat_cd_ready = false;
    sat_pf_valid = 0;
    sat_cd_caches[0].base_lba = sat_cd_caches[1].base_lba = 0xFFFFFFFFu;
    sat_cd_caches[0].valid_bytes = sat_cd_caches[1].valid_bytes = 0u;
    /* Read ISO9660 PVD + directories directly via cd_block_sector_read
     * (avoids Yaul cdfs_filelist_root_read assertions/hangs in YabaSanshiro). */
    static uint8_t pvd[CDFS_SECTOR_SIZE] __attribute__((aligned(4)));
    if (cd_block_sector_read(LBA2FAD(16), pvd) != 0) return false;
    if (pvd[0] != 1 || memcmp(pvd + 1, "CD001", 5) != 0) return false;
    uint32_t dir_lba = sat_rd32_le(pvd + 156 + 2);
    uint32_t dir_size = sat_rd32_le(pvd + 156 + 10);
    const char* part = name;
    while (*part == '/' || *part == '\\') part++;
    while (*part) {
        const char* slash = part;
        while (*slash && *slash != '/' && *slash != '\\') slash++;
        size_t part_len = (size_t)(slash - part);
        if (!part_len) {
            part = slash + 1;
            continue;
        }
        const char* rest = slash;
        while (*rest == '/' || *rest == '\\') rest++;
        bool want_dir = *rest != '\0';
        uint32_t entry_lba, entry_size;
        if (!sat_cd_dir_lookup(dir_lba, dir_size, part, part_len, want_dir,
                               &entry_lba, &entry_size))
            return false;
        if (want_dir) {
            dir_lba = entry_lba;
            dir_size = entry_size;
            part = rest;
            continue;
        }
        size_t len = strlen(name);
        if (len >= sizeof(sat_cd_name)) len = sizeof(sat_cd_name) - 1;
        memcpy(sat_cd_name, name, len);
        sat_cd_name[len] = '\0';
        sat_cd_fad = LBA2FAD(entry_lba);
        sat_cd_size = entry_size;
        sat_cd_ready = true;
        return true;
    }
    return false;
}

unsigned macondo_saturn_file_size(const char* name) {
    return sat_cd_open(name) ? sat_cd_size : 0u;
}

int macondo_saturn_read_range(const char* name, unsigned offset, void* buffer, unsigned size) {
    uint8_t* dst = (uint8_t*)buffer;
    if (!dst || !sat_cd_open(name)) return 0;
    if (offset > sat_cd_size || size > sat_cd_size - offset) return 0;
    /* Route audio region (< ~1 MiB) and video region (>= ~1 MiB) into separate
     * 16 KiB read-ahead caches so alternating reads never evict each other. */
    uint32_t total_sectors = (sat_cd_size + CDFS_SECTOR_SIZE - 1u) / CDFS_SECTOR_SIZE;
    /* Large ADPCM window reads would overwrite both cache slots of the
     * sequential video stream; stream them straight into the caller. */
    if (size >= 65536u) return sat_cd_read_direct(offset, dst, size);
    while (size > 0) {
        uint32_t lba = offset / CDFS_SECTOR_SIZE;
        SatCdCache* cache = NULL;
        for (unsigned k = 0; k < 2u; k++) {
            uint32_t end = sat_cd_caches[k].base_lba + (sat_cd_caches[k].valid_bytes / CDFS_SECTOR_SIZE);
            if (sat_cd_caches[k].base_lba != 0xFFFFFFFFu && lba >= sat_cd_caches[k].base_lba && lba < end) {
                cache = &sat_cd_caches[k];
                break;
            }
        }
        if (!cache) {
            /* Align refills to SAT_CD_CACHE_SECTORS so backwards keyframe scans
             * stay inside the cached block instead of missing on every frame. */
            uint32_t aligned = lba & ~(SAT_CD_CACHE_SECTORS - 1u);
            /* Evict whichever cache is farthest from aligned (keeps audio & video separate). */
            uint32_t d0 = (sat_cd_caches[0].base_lba == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > sat_cd_caches[0].base_lba ? aligned - sat_cd_caches[0].base_lba : sat_cd_caches[0].base_lba - aligned);
            uint32_t d1 = (sat_cd_caches[1].base_lba == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > sat_cd_caches[1].base_lba ? aligned - sat_cd_caches[1].base_lba : sat_cd_caches[1].base_lba - aligned);
            cache = (d0 >= d1) ? &sat_cd_caches[0] : &sat_cd_caches[1];
            uint32_t rem = total_sectors - aligned;
            uint32_t want = rem < SAT_CD_CACHE_SECTORS ? rem : SAT_CD_CACHE_SECTORS;
            uint32_t bytes = want * CDFS_SECTOR_SIZE;
            if (sat_pf_valid && sat_pf_lba == aligned && sat_pf_bytes == bytes) {
                sat_pf_valid = 0;
                if (sat_cd_finish_read(cache->data, bytes) != 0) return 0;
            } else {
                    sat_pf_valid = 0;
                if (sat_cd_read_sectors(sat_cd_fad + aligned, cache->data, bytes) != 0)
                    return 0;
            }
            cache->base_lba = aligned;
            cache->valid_bytes = bytes;
            {
                uint32_t next = aligned + SAT_CD_CACHE_SECTORS;
                if (next < total_sectors) {
                    uint32_t nrem = total_sectors - next;
                    uint32_t nwant = nrem < SAT_CD_CACHE_SECTORS ? nrem : SAT_CD_CACHE_SECTORS;
                    uint32_t nbytes = nwant * CDFS_SECTOR_SIZE;
                    if (sat_cd_start_play(sat_cd_fad + next, nbytes) == 0) {
                        sat_pf_valid = 1;
                        sat_pf_lba = next;
                        sat_pf_bytes = nbytes;
                    }
                }
            }
        }
        uint32_t inner = offset - cache->base_lba * CDFS_SECTOR_SIZE;
        uint32_t take = cache->valid_bytes - inner;
        if (take > size) take = size;
        memcpy(dst, cache->data + inner, take);
        dst += take;
        offset += take;
        size -= take;
    }
    return 1;
}
