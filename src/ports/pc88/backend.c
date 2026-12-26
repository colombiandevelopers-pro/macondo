/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* NEC PC-8801 native AOT backend.  The 640x200 8-colour GVRAM matches the
 * 640x240 game world's width 1:1, so the whole level fits on screen without
 * horizontal scrolling.  Three bitplanes are accessed at 0xC000 through
 * ports 0x5C-0x5E; the static tilemap is drawn once per level and previous
 * sprite/text rectangles are erased by redrawing only their map tiles.
 * Input polls the keyboard matrix directly; YM2203 SSG tone playback lives
 * in audio.c.  GPL-2.0. */
#include <stdint.h>
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define VRAM ((volatile uint8_t *)0xC000u)
#define PC88_W 640
#define PC88_H 200
#define PC88_VIEW_Y MACO_CAM_Y
#define MAX_RECTS 64

__sfr __at 0x00 KB0;
__sfr __at 0x01 KB1;
__sfr __at 0x02 KB2;
__sfr __at 0x03 KB3;
__sfr __at 0x04 KB4;
__sfr __at 0x05 KB5;
__sfr __at 0x06 KB6;
__sfr __at 0x07 KB7;
__sfr __at 0x08 KB8;
__sfr __at 0x09 KB9;
__sfr __at 0x0A KBA;
__sfr __at 0x0B KBB;
__sfr __at 0x0C KBC;
__sfr __at 0x30 SYS_CTL_A;
__sfr __at 0x31 SYS_CTL_B;
__sfr __at 0x40 SYS_MODE_SENSE;
__sfr __at 0x53 SCREEN_DISP;
__sfr __at 0x5C GVRAM_B;
__sfr __at 0x5D GVRAM_R;
__sfr __at 0x5E GVRAM_G;
__sfr __at 0x5F MAINRAM;

typedef struct {
    uint16_t x0, x1;
    uint8_t y0, y1;
} Rect;

uint8_t pc88_fill_value;
uint16_t pc88_save_sp;
uint16_t pc88_save_ret;
const uint8_t *pc88_blit_src;
uint16_t pc88_blit_dst;
uint8_t pc88_blit_shift_v, pc88_blit_flip_v, pc88_blit_rows_v;
uint8_t pc88_blit_s0, pc88_blit_s1, pc88_blit_m0, pc88_blit_m1;
uint8_t pc88_rev_tmp;
uint8_t pc88_blit_o0, pc88_blit_o1, pc88_blit_o2;
uint8_t pc88_blit_q0, pc88_blit_q1, pc88_blit_q2;
uint16_t pc88_clear_dst;
uint8_t pc88_clear_w, pc88_clear_h;
const char *pc88_text_src;
uint16_t pc88_text_dst;
uint8_t pc88_text_len, pc88_text_rows;

typedef struct {
    uint16_t x, y, length, hash;
    uint8_t valid;
} TextCache;

static Rect cur_rects[MAX_RECTS], prev_rects[MAX_RECTS];
static uint8_t cur_count, prev_count;
static uint8_t need_erase, map_valid, map_level, map_drawn, screen_ready;
static uint16_t frame_clock;
static TextCache text_cache[16];
static uint8_t text_seq;

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
#include "pc88_spill_info.h"

/* Patched in the .d88 logical code stream by build_pc88_d88():
 * [0]=0xCAFE, [1]=0x8801, [2]=tones_lba, [3]=gfx_lba. */
static volatile uint16_t pc88_disk_desc[4] = { 0xCAFEu, 0x8801u, 0u, 0u };
static uint8_t pc88_sec_buf[256];
static uint16_t pc88_sec_cached = 0xFFFFu;
static uint16_t pc88_fd_dst;
static uint8_t pc88_fd_trk, pc88_fd_sec;
static uint8_t pc88_tmp_img[192];
static uint8_t pc88_row_cells[40];
static uint8_t pc88_row_buf[80];
static uint8_t pc88_tmp_val;

static void pc88_read_sector_hw(void) __naked {
    __asm
        di
        push bc
        push de
        push hl
        ld hl,(_pc88_fd_dst)
        ld a,(_pc88_fd_trk)
        ld d,a
        ld a,(_pc88_fd_sec)
        ld e,a
        ld a,0x02
        call pc88_fd_cmd
        ld a,1
        call pc88_fd_send
        xor a
        call pc88_fd_send
        ld a,d
        call pc88_fd_send
        ld a,e
        call pc88_fd_send
        ld a,0x12
        call pc88_fd_cmd
        ld b,128
pc88_fd_rx:
        ld a,0x0B
        out (0xFF),a
pc88_fd_w1:
        in a,(0xFE)
        rrca
        jr nc,pc88_fd_w1
        ld a,0x0A
        out (0xFF),a
        in a,(0xFC)
        ld (hl),a
        inc hl
        ld a,0x0D
        out (0xFF),a
pc88_fd_w2:
        in a,(0xFE)
        rrca
        jr c,pc88_fd_w2
        in a,(0xFC)
        ld (hl),a
        inc hl
        ld a,0x0C
        out (0xFF),a
        djnz pc88_fd_rx
        pop hl
        pop de
        pop bc
        ret

pc88_fd_cmd:
        push af
        ld a,0x0F
        out (0xFF),a
pc88_fd_cw:
        in a,(0xFE)
        bit 1,a
        jr z,pc88_fd_cw
        ld a,0x0E
        out (0xFF),a
        jr pc88_fd_sd
pc88_fd_send:
        push af
pc88_fd_sw:
        in a,(0xFE)
        bit 1,a
        jr z,pc88_fd_sw
pc88_fd_sd:
        pop af
        out (0xFD),a
        ld a,0x09
        out (0xFF),a
pc88_fd_aw1:
        in a,(0xFE)
        bit 2,a
        jr z,pc88_fd_aw1
        ld a,0x08
        out (0xFF),a
pc88_fd_aw2:
        in a,(0xFE)
        bit 2,a
        jr nz,pc88_fd_aw2
        ret
    __endasm;
}

static void pc88_read_lba(uint16_t lba, uint8_t *dst) {
    pc88_fd_trk = (uint8_t)(lba >> 4);
    pc88_fd_sec = (uint8_t)((lba & 15u) + 1u);
    pc88_fd_dst = (uint16_t)dst;
    pc88_read_sector_hw();
}

static void pc88_read_blob(uint16_t base_lba, uint32_t off, uint8_t *dst, uint16_t len) {
    uint16_t done = 0;
    while (done < len) {
        uint32_t cur = off + done;
        uint16_t lba = (uint16_t)(base_lba + (uint16_t)(cur >> 8));
        uint16_t soff = (uint16_t)(cur & 0xFFu);
        uint16_t chunk = (uint16_t)(256u - soff);
        uint16_t i;
        if (chunk > (uint16_t)(len - done)) chunk = (uint16_t)(len - done);
        if (pc88_sec_cached != lba) {
            pc88_read_lba(lba, pc88_sec_buf);
            pc88_sec_cached = lba;
        }
        for (i = 0; i < chunk; i++) dst[done + i] = pc88_sec_buf[soff + i];
        done = (uint16_t)(done + chunk);
    }
}

static void pc88_gfx_read(uint32_t off, uint8_t *dst, uint16_t len) {
    uint16_t i;
    if (off + (uint32_t)len <= (uint32_t)PC88_GFX_RAM_BYTES) {
        const uint8_t *src = (const uint8_t *)(PC88_GFX_RAM_BASE + (uint16_t)off);
        for (i = 0; i < len; i++) dst[i] = src[i];
        return;
    }
    pc88_read_blob(pc88_disk_desc[3], off, dst, len);
}

static uint8_t pc88_gfx_cache_loaded;

static void pc88_load_gfx_cache(void) {
    uint16_t left = PC88_GFX_RAM_BYTES;
    uint16_t lba = pc88_disk_desc[3];
    uint16_t dst = PC88_GFX_RAM_BASE;
    if (pc88_gfx_cache_loaded || !left) return;
    while (left >= 256u) {
        pc88_read_lba(lba++, (uint8_t *)dst);
        dst = (uint16_t)(dst + 256u);
        left = (uint16_t)(left - 256u);
    }
    if (left) {
        uint16_t i;
        pc88_read_lba(lba, pc88_sec_buf);
        pc88_sec_cached = lba;
        for (i = 0; i < left; i++) ((uint8_t *)dst)[i] = pc88_sec_buf[i];
    }
    pc88_gfx_cache_loaded = 1;
}

void *macondo_asset_alloc(unsigned size) {
    if (!size || size > PC88_TONES_MAX_BYTES) return NULL;
    return (void *)PC88_TONES_RAM_BASE;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    (void)path;
    if (!buffer) return 0;
    if (!size) return 1;
    MAINRAM = 0;
    pc88_read_blob(pc88_disk_desc[2], 0u, (uint8_t *)buffer, (uint16_t)size);
    return 1;
}
#endif

static void invalidate_text_cache(void) {
    uint8_t i;
    for (i = 0; i < 16; i++) text_cache[i].valid = 0;
    text_seq = 0;
}

static void select_plane(uint8_t plane) {
    if (plane == 0) GVRAM_B = 0;
    else if (plane == 1) GVRAM_R = 0;
    else GVRAM_G = 0;
}

/* Fill 16000 bytes at 0xC000 using the stack pointer as a fast 16-bit writer.
 * Interrupts are disabled, the old SP and return address are kept in RAM and
 * restored before returning; 8000 pushes fill exactly 0xC000..0xFE7F. */
static void fill_plane(void) __naked {
    __asm
        pop hl
        ld (_pc88_save_ret),hl
        ld (_pc88_save_sp),sp
        ld a,(_pc88_fill_value)
        ld d,a
        ld e,a
        ld sp,#0xFE80
        ld b,#125
fill_pages:
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        push de
        djnz fill_pages
        ld hl,(_pc88_save_sp)
        ld sp,hl
        ld hl,(_pc88_save_ret)
        jp (hl)
    __endasm;
}

static void pc88_blit16_plane(void) __naked {
    __asm
        push ix
        push iy
        ld hl,(_pc88_blit_src)
        ld iy,(_pc88_blit_dst)
        ld a,#16
        ld (_pc88_blit_rows_v),a
        ld a,(_pc88_blit_flip_v)
        and a,#1
        jp nz,pc88_blit_general_loop
        ld a,(_pc88_blit_shift_v)
        or a
        jp nz,pc88_blit_general_loop
pc88_blit_aligned_loop:
        ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        or a
        jr z,pc88_blit_al_skip0
        ld c,a
        ld a,b
        and c
        ld b,a
        ld a,c
        cpl
        and (iy+0)
        or b
        ld (iy+0),a
pc88_blit_al_skip0:
        ld a,(hl)
        inc hl
        ld b,(hl)
        inc hl
        or a
        jr z,pc88_blit_al_skip1
        ld c,a
        ld a,b
        and c
        ld b,a
        ld a,c
        cpl
        and (iy+1)
        or b
        ld (iy+1),a
pc88_blit_al_skip1:
        ld de,#80
        add iy,de
        ld a,(_pc88_blit_rows_v)
        dec a
        ld (_pc88_blit_rows_v),a
        jr nz,pc88_blit_aligned_loop
        pop iy
        pop ix
        ret
pc88_blit_general_loop:
        ld a,(hl)
        inc hl
        ld (_pc88_blit_m0),a
        ld a,(hl)
        inc hl
        ld (_pc88_blit_s0),a
        ld a,(hl)
        inc hl
        ld (_pc88_blit_m1),a
        ld a,(hl)
        inc hl
        ld (_pc88_blit_s1),a
        ld a,(_pc88_blit_flip_v)
        and a,#1
        jr z,pc88_blit_no_flip
        push hl
        ld de,_pc88_rev8
        ld a,(_pc88_blit_m1)
        ld l,a
        ld h,#0
        add hl,de
        ld a,(hl)
        ld (_pc88_rev_tmp),a
        ld a,(_pc88_blit_m0)
        ld l,a
        ld h,#0
        add hl,de
        ld a,(hl)
        ld (_pc88_blit_m1),a
        ld a,(_pc88_rev_tmp)
        ld (_pc88_blit_m0),a
        ld a,(_pc88_blit_s1)
        ld l,a
        ld h,#0
        add hl,de
        ld a,(hl)
        ld (_pc88_rev_tmp),a
        ld a,(_pc88_blit_s0)
        ld l,a
        ld h,#0
        add hl,de
        ld a,(hl)
        ld (_pc88_blit_s1),a
        ld a,(_pc88_rev_tmp)
        ld (_pc88_blit_s0),a
        pop hl
pc88_blit_no_flip:
        ld a,(_pc88_blit_shift_v)
        or a
        jr nz,pc88_blit_do_shift
        ld a,(_pc88_blit_s0)
        ld (_pc88_blit_o0),a
        ld a,(_pc88_blit_s1)
        ld (_pc88_blit_o1),a
        xor a
        ld (_pc88_blit_o2),a
        ld a,(_pc88_blit_m0)
        ld (_pc88_blit_q0),a
        ld a,(_pc88_blit_m1)
        ld (_pc88_blit_q1),a
        xor a
        ld (_pc88_blit_q2),a
        jr pc88_blit_merge
pc88_blit_do_shift:
        ld a,(_pc88_blit_s0)
        ld d,a
        ld a,(_pc88_blit_s1)
        ld e,a
        ld a,(_pc88_blit_shift_v)
        ld b,a
pc88_blit_s_sh:
        srl d
        rr e
        djnz pc88_blit_s_sh
        ld a,d
        ld (_pc88_blit_o0),a
        ld a,e
        ld (_pc88_blit_o1),a
        ld a,#8
        ld c,a
        ld a,(_pc88_blit_shift_v)
        ld b,a
        ld a,c
        sub a,b
        ld b,a
        ld a,(_pc88_blit_s1)
pc88_blit_s2_sh:
        sla a
        djnz pc88_blit_s2_sh
        ld (_pc88_blit_o2),a
        ld a,(_pc88_blit_m0)
        ld d,a
        ld a,(_pc88_blit_m1)
        ld e,a
        ld a,(_pc88_blit_shift_v)
        ld b,a
pc88_blit_m_sh:
        srl d
        rr e
        djnz pc88_blit_m_sh
        ld a,d
        ld (_pc88_blit_q0),a
        ld a,e
        ld (_pc88_blit_q1),a
        ld a,#8
        ld c,a
        ld a,(_pc88_blit_shift_v)
        ld b,a
        ld a,c
        sub a,b
        ld b,a
        ld a,(_pc88_blit_m1)
pc88_blit_m2_sh:
        sla a
        djnz pc88_blit_m2_sh
        ld (_pc88_blit_q2),a
pc88_blit_merge:
        ld a,(_pc88_blit_q0)
        or a
        jr z,pc88_blit_sh_skip0
        ld b,a
        ld a,(_pc88_blit_o0)
        ld c,a
        ld a,(iy+0)
        ld e,a
        ld a,b
        cpl
        and e
        ld e,a
        ld a,c
        and b
        or e
        ld (iy+0),a
pc88_blit_sh_skip0:
        ld a,(_pc88_blit_q1)
        or a
        jr z,pc88_blit_sh_skip1
        ld b,a
        ld a,(_pc88_blit_o1)
        ld c,a
        ld a,(iy+1)
        ld e,a
        ld a,b
        cpl
        and e
        ld e,a
        ld a,c
        and b
        or e
        ld (iy+1),a
pc88_blit_sh_skip1:
        ld a,(_pc88_blit_q2)
        or a
        jr z,pc88_blit_sh_skip2
        ld b,a
        ld a,(_pc88_blit_o2)
        ld c,a
        ld a,(iy+2)
        ld e,a
        ld a,b
        cpl
        and e
        ld e,a
        ld a,c
        and b
        or e
        ld (iy+2),a
pc88_blit_sh_skip2:
        ld de,#80
        add iy,de
        ld a,(_pc88_blit_rows_v)
        dec a
        ld (_pc88_blit_rows_v),a
        jp nz,pc88_blit_general_loop
        pop iy
        pop ix
        ret
    __endasm;
}

static void pc88_clear_plane(void) __naked {
    __asm
        ld hl,(_pc88_clear_dst)
pc88_clr_row:
        push hl
        ld a,(_pc88_clear_w)
        ld c,a
        xor a
pc88_clr_byte:
        ld (hl),a
        inc hl
        dec c
        jr nz,pc88_clr_byte
        pop hl
        ld de,#80
        add hl,de
        ld a,(_pc88_clear_h)
        dec a
        ld (_pc88_clear_h),a
        jr nz,pc88_clr_row
        ret
    __endasm;
}

static void pc88_text_plane(void) __naked {
    __asm
        push ix
        push iy
        ld iy,(_pc88_text_src)
        ld bc,#80
pc88_text_char:
        ld a,(iy+0)
        inc iy
        and a,#0x7f
        ld e,a
        ld d,#0
        sla e
        rl d
        sla e
        rl d
        sla e
        rl d
        ld ix,_console_font
        add ix,de
        ld hl,(_pc88_text_dst)
        ld a,#8
        ld (_pc88_text_rows),a
pc88_text_row:
        ld a,(ix+0)
        inc ix
        or (hl)
        ld (hl),a
        add hl,bc
        ld a,(_pc88_text_rows)
        dec a
        ld (_pc88_text_rows),a
        jr nz,pc88_text_row
        ld hl,(_pc88_text_dst)
        inc hl
        ld (_pc88_text_dst),hl
        ld a,(_pc88_text_len)
        dec a
        ld (_pc88_text_len),a
        jr nz,pc88_text_char
        pop iy
        pop ix
        ret
    __endasm;
}

static void fill_all_planes(uint8_t color_index) {
    uint8_t plane;
    for (plane = 0; plane < 3; plane++) {
        select_plane(plane);
        pc88_fill_value = (color_index & (1u << plane)) ? 0xFFu : 0x00u;
        fill_plane();
    }
    MAINRAM = 0;
}

static void add_rect(int16_t x, int16_t y, uint16_t width, uint16_t height) {
    int16_t x0 = x, y0 = y;
    int16_t x1 = (int16_t)(x + (int16_t)width);
    int16_t y1 = (int16_t)(y + (int16_t)height);
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > PC88_W) x1 = PC88_W;
    if (y1 > PC88_H) y1 = PC88_H;
    if (x0 >= x1 || y0 >= y1 || cur_count >= MAX_RECTS) return;
    cur_rects[cur_count].x0 = (uint16_t)x0;
    cur_rects[cur_count].x1 = (uint16_t)x1;
    cur_rects[cur_count].y0 = (uint8_t)y0;
    cur_rects[cur_count].y1 = (uint8_t)y1;
    cur_count++;
}

static uint8_t sky_plane_byte(uint8_t plane) {
    return (CONSOLE_PC88_SKY_COLOR & (1u << plane)) ? 0xFFu : 0x00u;
}

static void restore_map_rect_plane(uint8_t plane, const Rect *r) {
    uint8_t xb0 = (uint8_t)(r->x0 >> 3);
    uint8_t xb1 = (uint8_t)((r->x1 - 1u) >> 3);
    uint8_t sky = sky_plane_byte(plane);
    uint16_t off = (uint16_t)plane * 64u;
    uint8_t y = r->y0;
    volatile uint8_t *dst = VRAM + (uint16_t)y * 80u;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    uint8_t cached_ty = 0xFFu;
    if (y >= r->y1) return;
    do {
        uint16_t my = (uint16_t)y + PC88_VIEW_Y;
        uint8_t ty = (uint8_t)(my >> 4);
        uint16_t tr = (my & 15u) * 4u;
        uint8_t bx;
        MAINRAM = 0;
        if (ty != cached_ty) {
            pc88_gfx_read(pc88_map_off[map_level] + (uint32_t)ty * 40u, pc88_row_cells, 40u);
            cached_ty = ty;
        }
        for (bx = xb0; bx <= xb1; bx++) {
            uint8_t slot = pc88_row_cells[bx >> 1];
            uint32_t ioff;
            if (slot && (ioff = pc88_image_off[slot - 1u]) != 0xFFFFFFFFu) {
                pc88_gfx_read(ioff + off + tr + (uint16_t)(bx & 1u) * 2u + 1u, &pc88_tmp_val, 1u);
                pc88_row_buf[bx] = pc88_tmp_val;
            } else {
                pc88_row_buf[bx] = sky;
            }
        }
        select_plane(plane);
        for (bx = xb0; bx <= xb1; bx++) dst[bx] = pc88_row_buf[bx];
        dst += 80;
        y++;
    } while (y < r->y1);
#else
    const uint8_t *cells = pc88_map_cells[map_level];
    if (y >= r->y1) return;
    do {
        uint16_t my = (uint16_t)y + PC88_VIEW_Y;
        const uint8_t *rowcells = cells + (my >> 4) * 40u;
        uint16_t tr = (my & 15u) * 4u;
        uint8_t bx;
        for (bx = xb0; bx <= xb1; bx++) {
            uint8_t slot = rowcells[bx >> 1];
            if (slot) {
                const uint8_t *data = pc88_image_data[slot - 1u];
                if (data) {
                    dst[bx] = data[off + tr + (uint16_t)(bx & 1u) * 2u + 1u];
                    continue;
                }
            }
            dst[bx] = sky;
        }
        dst += 80;
        y++;
    } while (y < r->y1);
#endif
}

static void clear_rect_plane(const Rect *r) {
    uint8_t xb0 = (uint8_t)(r->x0 >> 3);
    uint8_t xb1 = (uint8_t)((r->x1 - 1u) >> 3);
    if (r->y0 >= r->y1) return;
    pc88_clear_dst = (uint16_t)(VRAM + (uint16_t)r->y0 * 80u + xb0);
    pc88_clear_w = (uint8_t)(xb1 - xb0 + 1u);
    pc88_clear_h = (uint8_t)(r->y1 - r->y0);
    pc88_clear_plane();
}

static void erase_rect_now(uint16_t x0, uint16_t y0, uint16_t x1, uint16_t y1) {
    Rect r;
    uint8_t plane;
    if (x0 >= x1 || y0 >= y1) return;
    r.x0 = x0; r.x1 = x1; r.y0 = (uint8_t)y0; r.y1 = (uint8_t)y1;
    for (plane = 0; plane < 3; plane++) {
        select_plane(plane);
        if (map_valid) restore_map_rect_plane(plane, &r);
        else clear_rect_plane(&r);
    }
    MAINRAM = 0;
}

static void erase_previous(void) {
    uint8_t plane, i;
    if (!prev_count) return;
    if (map_valid) {
        for (plane = 0; plane < 3; plane++) {
            select_plane(plane);
            for (i = 0; i < prev_count; i++)
                restore_map_rect_plane(plane, &prev_rects[i]);
        }
    } else {
        for (plane = 0; plane < 3; plane++) {
            select_plane(plane);
            for (i = 0; i < prev_count; i++)
                clear_rect_plane(&prev_rects[i]);
        }
    }
    MAINRAM = 0;
    prev_count = 0;
}

static void prepare_frame(void) {
    if (!screen_ready) {
        fill_all_planes(0);
        invalidate_text_cache();
        screen_ready = 1;
        map_valid = 0;
        need_erase = 0;
        prev_count = 0;
        cur_count = 0;
        return;
    }
    if (need_erase) {
        erase_previous();
        need_erase = 0;
    }
}

static void draw_map_full(uint8_t level) {
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    uint8_t plane;
    for (plane = 0; plane < 3; plane++) {
        uint16_t plane_off = (uint16_t)plane * 64u;
        uint8_t ty, tx;
        select_plane(plane);
        pc88_fill_value = (CONSOLE_PC88_SKY_COLOR & (1u << plane)) ? 0xFFu : 0x00u;
        fill_plane();
        for (ty = 2; ty <= 14; ty++) {
            uint8_t tr_start = (ty == 2u) ? 8u : 0u;
            uint16_t base_y = (uint16_t)ty * 16u + tr_start - (uint16_t)PC88_VIEW_Y;
            MAINRAM = 0;
            pc88_gfx_read(pc88_map_off[level] + (uint32_t)ty * 40u, pc88_row_cells, 40u);
            for (tx = 0; tx < 40; tx++) {
                uint8_t slot = pc88_row_cells[tx];
                uint32_t ioff;
                volatile uint8_t *dst;
                uint8_t tr;
                if (!slot) continue;
                MAINRAM = 0;
                ioff = pc88_image_off[slot - 1u];
                if (ioff == 0xFFFFFFFFu) continue;
                pc88_gfx_read(ioff + plane_off, pc88_tmp_img, 64u);
                select_plane(plane);
                dst = VRAM + base_y * 80u + (uint16_t)tx * 2u;
                tr = tr_start;
                do {
                    const uint8_t *s = pc88_tmp_img + (uint16_t)tr * 4u;
                    dst[0] = s[1];
                    dst[1] = s[3];
                    dst += 80;
                    tr++;
                } while (tr < 16u);
            }
        }
    }
    MAINRAM = 0;
#else
    const uint8_t *cells = pc88_map_cells[level];
    uint8_t plane;
    for (plane = 0; plane < 3; plane++) {
        uint16_t plane_off = (uint16_t)plane * 64u;
        uint8_t ty, tx;
        select_plane(plane);
        pc88_fill_value = (CONSOLE_PC88_SKY_COLOR & (1u << plane)) ? 0xFFu : 0x00u;
        fill_plane();
        for (ty = 2; ty <= 14; ty++) {
            uint8_t tr_start = (ty == 2u) ? 8u : 0u;
            const uint8_t *rowcells = cells + (uint16_t)ty * 40u;
            uint16_t base_y = (uint16_t)ty * 16u + tr_start - (uint16_t)PC88_VIEW_Y;
            for (tx = 0; tx < 40; tx++) {
                uint8_t slot = rowcells[tx];
                const uint8_t *data;
                volatile uint8_t *dst;
                uint8_t tr;
                if (!slot) continue;
                data = pc88_image_data[slot - 1u];
                if (!data) continue;
                dst = VRAM + base_y * 80u + (uint16_t)tx * 2u;
                tr = tr_start;
                do {
                    const uint8_t *s = data + plane_off + (uint16_t)tr * 4u;
                    dst[0] = s[1];
                    dst[1] = s[3];
                    dst += 80;
                    tr++;
                } while (tr < 16u);
            }
        }
    }
    MAINRAM = 0;
#endif
}

void console_video_init(void) {
    __asm
        di
    __endasm;
    SYS_CTL_A = 1;
    SYS_CTL_B = 0x3B;
    SCREEN_DISP = 0;
    screen_ready = 0;
    map_valid = map_level = map_drawn = 0;
    need_erase = 0;
    cur_count = prev_count = 0;
    frame_clock = 0;
    invalidate_text_cache();
    MAINRAM = 0;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    pc88_load_gfx_cache();
#endif
}

void console_video_shutdown(void) {
    fill_all_planes(0);
}

void console_video_begin(void) {
    cur_count = 0;
    map_drawn = 0;
    text_seq = 0;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    uint8_t level;
    (void)image;
    (void)scroll;
    level = maco_platform_level;
    if (level >= CONSOLE_MAP_COUNT) return;
    map_drawn = 1;
    if (map_valid && map_level == level) return;
    draw_map_full(level);
    map_valid = 1;
    map_level = level;
    screen_ready = 1;
    need_erase = 0;
    prev_count = 0;
    cur_count = 0;
    invalidate_text_cache();
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    const uint8_t *data;
    uint16_t stride, plane_size;
    uint8_t plane;
    if (!image || !width || !height || !image->pixels) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    if (x >= PC88_W || y >= PC88_H || x + (int16_t)width <= 0 || y + (int16_t)height <= 0) return;
    prepare_frame();
    add_rect(x, y, width, height);
    data = (const uint8_t *)image->pixels;
    stride = (uint16_t)((image->width + 7u) >> 3);
    plane_size = (uint16_t)(stride * image->height * 2u);
    if (sx == 0 && sy == 0 && width == 16 && height == 16 &&
        x >= 0 && y >= 0 && x + 16 <= PC88_W && y + 16 <= PC88_H) {
        uint8_t shift = (uint8_t)((uint16_t)x & 7u);
        uint16_t byte_x = (uint16_t)((uint16_t)x >> 3);
        uint16_t dst = (uint16_t)(VRAM + (uint16_t)y * 80u + byte_x);
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
        uint16_t idx = (uint16_t)(image - console_images);
        if (idx >= CONSOLE_IMAGE_COUNT || pc88_image_off[idx] == 0xFFFFFFFFu) return;
        MAINRAM = 0;
        pc88_gfx_read(pc88_image_off[idx], pc88_tmp_img, 192u);
        data = pc88_tmp_img;
#endif
        for (plane = 0; plane < 3; plane++) {
            select_plane(plane);
            pc88_blit_src = data + (uint16_t)plane * 64u;
            pc88_blit_dst = dst;
            pc88_blit_shift_v = shift;
            pc88_blit_flip_v = flip;
            pc88_blit16_plane();
        }
        MAINRAM = 0;
        return;
    }
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    {
        uint16_t idx = (uint16_t)(image - console_images);
        uint32_t base_off;
        uint16_t row_bytes = (uint16_t)(stride * 2u);
        if (idx >= CONSOLE_IMAGE_COUNT || row_bytes > sizeof(pc88_row_buf)) return;
        base_off = pc88_image_off[idx];
        if (base_off == 0xFFFFFFFFu) return;
        for (plane = 0; plane < 3; plane++) {
            uint32_t plane_off = base_off + (uint32_t)plane * plane_size;
            uint16_t dy;
            for (dy = 0; dy < height; dy++) {
                uint16_t py = (flip & 2u) ? (uint16_t)(height - 1u - dy) : dy;
                int16_t out_y = y + (int16_t)dy;
                uint16_t dx;
                if (out_y < 0 || out_y >= PC88_H) continue;
                MAINRAM = 0;
                pc88_gfx_read(plane_off + (uint32_t)(sy + py) * row_bytes, pc88_row_buf, row_bytes);
                select_plane(plane);
                for (dx = 0; dx < width; dx++) {
                    uint16_t px = (flip & 1u) ? (uint16_t)(width - 1u - dx) : dx;
                    uint16_t src_x = sx + px;
                    uint16_t sxbyte = (src_x >> 3) * 2u;
                    uint8_t sbit = (uint8_t)(7u - (src_x & 7u));
                    int16_t out_x = x + (int16_t)dx;
                    uint8_t dbit, mask;
                    volatile uint8_t *d;
                    if (out_x < 0 || out_x >= PC88_W) continue;
                    if (!(pc88_row_buf[sxbyte] & (1u << sbit))) continue;
                    dbit = (uint8_t)(7u - ((uint16_t)out_x & 7u));
                    mask = (uint8_t)(1u << dbit);
                    d = VRAM + (uint16_t)out_y * 80u + ((uint16_t)out_x >> 3);
                    if (pc88_row_buf[sxbyte + 1u] & (1u << sbit)) *d |= mask;
                    else *d &= (uint8_t)~mask;
                }
            }
        }
        MAINRAM = 0;
        return;
    }
#endif
    for (plane = 0; plane < 3; plane++) {
        const uint8_t *src_plane = data + (uint16_t)plane * plane_size;
        uint16_t dy;
        select_plane(plane);
        for (dy = 0; dy < height; dy++) {
            uint16_t py = (flip & 2u) ? (uint16_t)(height - 1u - dy) : dy;
            int16_t out_y = y + (int16_t)dy;
            const uint8_t *srow = src_plane + (sy + py) * (uint16_t)(stride * 2u);
            uint16_t dx;
            if (out_y < 0 || out_y >= PC88_H) continue;
            for (dx = 0; dx < width; dx++) {
                uint16_t px = (flip & 1u) ? (uint16_t)(width - 1u - dx) : dx;
                uint16_t src_x = sx + px;
                uint16_t sxbyte = (src_x >> 3) * 2u;
                uint8_t sbit = (uint8_t)(7u - (src_x & 7u));
                int16_t out_x = x + (int16_t)dx;
                uint8_t dbit;
                uint8_t mask;
                volatile uint8_t *d;
                if (out_x < 0 || out_x >= PC88_W) continue;
                if (!(srow[sxbyte] & (1u << sbit))) continue;
                dbit = (uint8_t)(7u - ((uint16_t)out_x & 7u));
                mask = (uint8_t)(1u << dbit);
                d = VRAM + (uint16_t)out_y * 80u + ((uint16_t)out_x >> 3);
                if (srow[sxbyte + 1u] & (1u << sbit)) *d |= mask;
                else *d &= (uint8_t)~mask;
            }
        }
    }
    MAINRAM = 0;
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    uint16_t length = 0, hash = 0x811Cu;
    const char *s;
    TextCache *cache;
    uint16_t cell_x;
    uint16_t cell_y;
    (void)color;
    if (!text) return;
    s = text;
    while (*s) {
        unsigned char c = (unsigned char)*s++;
        length++;
        hash = (uint16_t)((hash << 5) | (hash >> 11));
        hash = (uint16_t)(hash ^ (uint16_t)c);
    }
    cache = &text_cache[text_seq & 15u];
    text_seq++;
    if (cache->valid && cache->x == (uint16_t)x && cache->y == (uint16_t)y &&
        cache->length == length && cache->hash == hash)
        return;
    if (cache->valid && x >= 0 && y >= 0 && x < PC88_W && y < PC88_H) {
        uint16_t ox1 = (uint16_t)(cache->x + cache->length * 8u);
        uint16_t oy1 = (uint16_t)(cache->y + 8u);
        uint16_t ox0 = cache->x, oy0 = cache->y;
        if (ox1 > PC88_W) ox1 = PC88_W;
        if (oy1 > PC88_H) oy1 = PC88_H;
        prepare_frame();
        erase_rect_now(ox0, oy0, ox1, oy1);
    } else {
        prepare_frame();
    }
    cache->valid = 1;
    cache->x = (uint16_t)x;
    cache->y = (uint16_t)y;
    cache->length = length;
    cache->hash = hash;
    if (!length || x >= PC88_W || y >= PC88_H) return;
    if (x >= 0 && y >= 0 && x + (int16_t)(length * 8u) <= PC88_W &&
        y + 8 <= PC88_H && (x & 7) == 0 && length <= 255u) {
        uint8_t plane;
        pc88_text_src = text;
        for (plane = 0; plane < 3; plane++) {
            select_plane(plane);
            pc88_text_len = (uint8_t)length;
            pc88_text_dst = (uint16_t)(VRAM + (uint16_t)y * 80u + ((uint16_t)x >> 3));
            pc88_text_plane();
        }
        MAINRAM = 0;
        return;
    }
    for (cell_x = 0; cell_x < 3; cell_x++) {
        uint8_t plane = (uint8_t)cell_x;
        int16_t cx = x;
        s = text;
        select_plane(plane);
        while (*s && cx < PC88_W) {
            unsigned char ch = (unsigned char)*s++;
            const unsigned char *glyph = console_font[ch & 127];
            uint8_t row;
            if (cx + 8 <= 0) { cx = (int16_t)(cx + 8); continue; }
            for (row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                int16_t py = y + row;
                if (!bits || py < 0 || py >= PC88_H) continue;
                cell_y = (uint16_t)py;
                if (cx >= 0 && cx + 8 <= PC88_W && (cx & 7) == 0) {
                    VRAM[cell_y * 80u + ((uint16_t)cx >> 3)] |= bits;
                } else {
                    uint8_t col;
                    for (col = 0; col < 8; col++) {
                        int16_t px;
                        if (!(bits & (0x80u >> col))) continue;
                        px = cx + col;
                        if (px < 0 || px >= PC88_W) continue;
                        VRAM[cell_y * 80u + ((uint16_t)px >> 3)] |=
                            (uint8_t)(0x80u >> ((uint16_t)px & 7u));
                    }
                }
            }
            cx = (int16_t)(cx + 8);
        }
        MAINRAM = 0;
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    (void)red; (void)green; (void)blue; (void)alpha;
}

void console_video_present(void) {
    if (map_valid && !map_drawn) {
        fill_all_planes(0);
        map_valid = 0;
        need_erase = 0;
        prev_count = 0;
        cur_count = 0;
        screen_ready = 1;
        invalidate_text_cache();
    } else {
        if (need_erase) {
            erase_previous();
            need_erase = 0;
        }
        prev_count = cur_count;
        if (cur_count) {
            uint8_t i;
            for (i = 0; i < cur_count; i++) prev_rects[i] = cur_rects[i];
            need_erase = 1;
        } else {
            need_erase = 0;
        }
    }
    while (SYS_MODE_SENSE & 0x20u) { }
    while (!(SYS_MODE_SENSE & 0x20u)) { }
    frame_clock++;
}

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60u; }
void console_hal_poll(void) { (void)console_input_poll(); }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {0, 0, 0, 0, 0};
    return canvas;
}

uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    uint8_t k0 = KB0, k1 = KB1, k3 = KB3, k5 = KB5;
    uint8_t k9 = KB9, ka = KBA;
    if (!(k0 & 0x10u) || !(ka & 0x04u)) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (!(k0 & 0x40u) || !(k9 & 0x04u)) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (!(k1 & 0x01u) || !(k9 & 0x02u)) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (!(k0 & 0x04u) || !(ka & 0x02u)) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (!(k5 & 0x01u) || !(k5 & 0x04u)) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (!(k1 & 0x80u) || !(k9 & 0x40u)) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    if (!(k9 & 0x80u) || !(k3 & 0x02u)) keys |= (uint8_t)(1u << HAL_KEY_ESC);
    return keys;
}

int main(void) {
    maco_run();
    return 0;
}
