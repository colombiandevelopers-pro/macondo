/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Sega CD / Mega-CD freestanding main-CPU hardware backend.
 *
 * The game runtime is linked in the 256 KiB Word RAM at 0x200000 and uses the
 * Genesis VDP, SN76489 PSG and controller port of the host Mega Drive.  The
 * public entry points match the small SGDK subset used by plat_genesis.c so
 * that the shared Genesis AOT backend runs unmodified. */
#include <genesis.h>
#include <stdint.h>

#define VDP_DATA (*(volatile u16 *)0xC00000)
#define VDP_CTRL (*(volatile u16 *)0xC00004)
#define VDP_STATUS (*(volatile u16 *)0xC00004)
#define PSG_PORT (*(volatile u8 *)0xC00011)

#define VDP_VBLANK_FLAG 0x0008

static u16 plane_a = 0xE000;
static u16 plane_b = 0xC000;
static u16 hscroll_table = 0xA800;
static u16 sprite_table = 0xAC00;
static u16 plane_width = 128;
static u16 plane_height = 32;
static u16 plane_shift = 7;
static u16 sky_hscroll_rows = 11;
static u16 sprite_cache[80 * 4];

static void vdp_reg(u8 reg, u8 value)
{
    VDP_CTRL = (u16)(0x8000u | ((u16)reg << 8) | value);
}

static void vdp_command(u32 command)
{
    *(volatile u32 *)0xC00004 = command;
}

static void vdp_vram_address(u32 addr)
{
    vdp_command((0x4000u + (addr & 0x3FFFu)) << 16 | ((addr >> 14) & 3u));
}

static void vdp_cram_address(u32 addr)
{
    vdp_command((0xC000u + (addr & 0x7Fu)) << 16);
}

static void vdp_vsram_address(u32 addr)
{
    vdp_command(((0x4000u + (addr & 0x7Fu)) << 16) + 0x10u);
}

static void clear_vram(void)
{
    u32 i;
    vdp_vram_address(0);
    for (i = 0; i < 0x8000u; i++)
        VDP_DATA = 0;
}

static void clear_cram(void)
{
    u32 i;
    vdp_cram_address(0);
    for (i = 0; i < 64u; i++)
        VDP_DATA = 0;
}

static void clear_vsram(void)
{
    u32 i;
    vdp_vsram_address(0);
    for (i = 0; i < 40u; i++)
        VDP_DATA = 0;
}

static void segacd_hal_init(void)
{
    u16 i;

    /* Keep the VDP quiet while clearing stale BIOS/license-screen state. */
    vdp_reg(1, 0x34);
    for (i = 0; i < 0x13; i++)
        vdp_reg(i, 0);
    vdp_reg(0x00, 0x04);
    vdp_reg(0x01, 0x34);
    vdp_reg(0x02, (u8)(plane_a >> 10));
    vdp_reg(0x03, 0x2C);
    vdp_reg(0x04, (u8)(plane_b >> 13));
    vdp_reg(0x05, (u8)(sprite_table >> 9));
    vdp_reg(0x07, 0x00);
    vdp_reg(0x0A, 0x01);
    vdp_reg(0x0B, 0x02); /* per-tile-row (8px cell) HScroll for multi-band parallax sky */
    vdp_reg(0x0C, 0x81);
    vdp_reg(0x0D, (u8)(hscroll_table >> 10));
    vdp_reg(0x0F, 0x02);
    vdp_reg(0x10, 0x01);
    vdp_reg(0x11, 0x00);
    vdp_reg(0x12, 0x00);

    clear_vram();
    clear_cram();
    clear_vsram();

    for (i = 0; i < 80 * 4; i++)
        sprite_cache[i] = 0;
    vdp_vram_address(sprite_table);
    for (i = 0; i < 80 * 4; i++)
        VDP_DATA = 0;

    /* Display enabled, VBlank/DMA/VCell bits as in SGDK's default mode.
     * CPU interrupts stay masked in the startup code and the runtime polls
     * the VDP VBlank status flag instead. */
    vdp_reg(0x01, 0x74);
}

void segacd_entry(void)
{
    extern int main(bool hardReset);
    segacd_hal_init();
    main(FALSE);
}

void VDP_setScreenWidth320(void)
{
    sky_hscroll_rows = 11;
    vdp_reg(0x0C, 0x81);
}

void VDP_setScreenWidth256(void)
{
    sky_hscroll_rows = 10;
    vdp_reg(0x0C, 0x00);
}

void segacd_set_vram_layout(u16 pa, u16 pb, u16 sat, u16 hs)
{
    plane_a = pa;
    plane_b = pb;
    sprite_table = sat;
    hscroll_table = hs;
    vdp_reg(0x02, (u8)(plane_a >> 10));
    vdp_reg(0x04, (u8)(plane_b >> 13));
    vdp_reg(0x05, (u8)(sprite_table >> 9));
    vdp_reg(0x0D, (u8)(hscroll_table >> 10));
}

void segacd_set_plane_a(u16 pa)
{
    plane_a = pa;
    vdp_reg(0x02, (u8)(plane_a >> 10));
}

void VDP_setPlaneSize(u16 w, u16 h, bool setupVram)
{
    if (w == 128)
    {
        plane_width = 128;
        plane_shift = 7;
        plane_height = 32;
        vdp_reg(0x10, 0x03);
    }
    else if (w == 64)
    {
        plane_width = 64;
        plane_shift = 6;
        plane_height = h;
        vdp_reg(0x10, (u8)(0x01 | (h == 64 ? 0x10 : 0)));
    }
    else
    {
        plane_width = 32;
        plane_shift = 5;
        plane_height = h;
        vdp_reg(0x10, (u8)((h == 128 ? 0x30 : h == 64 ? 0x10 : 0)));
    }
    (void)setupVram;
    plane_a = 0xE000;
    plane_b = 0xC000;
    hscroll_table = 0xA800;
    sprite_table = 0xAC00;
    vdp_reg(0x02, (u8)(plane_a >> 10));
    vdp_reg(0x03, 0x2C);
    vdp_reg(0x04, (u8)(plane_b >> 13));
    vdp_reg(0x05, (u8)(sprite_table >> 9));
    vdp_reg(0x0D, (u8)(hscroll_table >> 10));
}

static void clear_plane_words(u16 base, u16 words)
{
    u32 i;
    vdp_vram_address(base);
    for (i = 0; i < words; i++)
        VDP_DATA = 0;
}

void VDP_clearPlane(VDPPlane plane, bool wait)
{
    (void)wait;
    if (plane == BG_A)
        clear_plane_words(plane_a, (u16)(plane_width * plane_height));
    else if (plane == BG_B)
        clear_plane_words(plane_b, (u16)(plane_width * plane_height));
}

void VDP_loadTileData(const u32 *data, u16 index, u16 num, TransferMethod tm)
{
    u32 dst = (u32)index * 32u;
    if (tm == DMA && (((u32)data & 0xFF0000u) >= 0x200000u)) {
        /* Mega-CD Word RAM DMA pipeline emits 1 dummy word before word 0,
         * so start 2 bytes earlier (guard tile) and transfer words + 1. */
        u32 words = (u32)num * 16u + 1u;
        u32 dma_dst = dst - 2u;
        u32 src_w = ((u32)data) >> 1;
        vdp_reg(0x0F, 0x02);
        vdp_reg(0x13, (u8)(words & 0xFFu));
        vdp_reg(0x14, (u8)((words >> 8) & 0xFFu));
        vdp_reg(0x15, (u8)(src_w & 0xFFu));
        vdp_reg(0x16, (u8)((src_w >> 8) & 0xFFu));
        vdp_reg(0x17, (u8)((src_w >> 16) & 0x7Fu));
        vdp_command(((0x4000u + (dma_dst & 0x3FFFu)) << 16) | (((dma_dst >> 14) & 3u) | 0x80u));
        while (VDP_STATUS & 0x0002u) {}
        return;
    }
    {
        u32 longs = (u32)num * 8u;
        volatile u32 *vdp_l = (volatile u32 *)0xC00000u;
        vdp_vram_address(dst);
        while (longs >= 8u) {
            *vdp_l = data[0]; *vdp_l = data[1]; *vdp_l = data[2]; *vdp_l = data[3];
            *vdp_l = data[4]; *vdp_l = data[5]; *vdp_l = data[6]; *vdp_l = data[7];
            data += 8;
            longs -= 8u;
        }
        while (longs--)
            *vdp_l = *data++;
    }
}

void PAL_setColors(u16 index, const u16 *pal, u16 count, TransferMethod tm)
{
    u16 i;
    (void)tm;
    vdp_cram_address((u32)index * 2u);
    for (i = 0; i < count; i++)
        VDP_DATA = pal[i];
}

void VDP_setTileMapXY(VDPPlane plane, u16 tile, u16 x, u16 y)
{
    u32 base;
    u32 cell;
    if (plane == BG_B)
        base = plane_b;
    else if (plane == WINDOW)
        base = 0xB000;
    else
        base = plane_a;
    cell = ((x & (plane_width - 1u)) + ((y & (plane_height - 1u)) << plane_shift));
    vdp_vram_address(base + cell * 2u);
    VDP_DATA = tile;
}

void VDP_setSpriteFull(u16 index, s16 x, s16 y, u8 size, u16 attribut, u8 link)
{
    if (index >= 80)
        return;
    sprite_cache[index * 4 + 0] = (u16)(y + 0x80);
    sprite_cache[index * 4 + 1] = (u16)(((u16)size << 8) | (link & 0x7Fu));
    sprite_cache[index * 4 + 2] = attribut;
    sprite_cache[index * 4 + 3] = (u16)(x + 0x80);
}

void VDP_setSpriteLink(u16 index, u8 link)
{
    if (index >= 80)
        return;
    sprite_cache[index * 4 + 1] =
        (u16)((sprite_cache[index * 4 + 1] & 0xFF00u) | (link & 0x7Fu));
}

void VDP_setSpritePosition(u16 index, s16 x, s16 y)
{
    if (index >= 80)
        return;
    sprite_cache[index * 4 + 0] = (u16)(y + 0x80);
    sprite_cache[index * 4 + 3] = (u16)(x + 0x80);
}

void VDP_updateSprites(u16 num, TransferMethod tm)
{
    u32 words;
    u32 i;
    (void)tm;
    if (num == 0)
    {
        sprite_cache[0] = 0;
        sprite_cache[1] = 0;
        num = 1;
    }
    if (num > 80)
        num = 80;
    words = (u32)num * 4u;
    vdp_vram_address(sprite_table);
    for (i = 0; i < words; i++)
        VDP_DATA = sprite_cache[i];
}

void segacd_set_sky_hscroll(s16 base_sx)
{
    /* HSCROLL_TILE (R11=0x02) reads one BG_B word per 8-pixel tile row at
     * offset +2 with 32-byte stride, so R15=0x20 updates all sky bands in
     * 10-11 writes instead of 448. */
    u16 row;
    u16 rows = sky_hscroll_rows;
    vdp_reg(0x0F, 0x20);
    vdp_vram_address(hscroll_table + 2u);
    if (rows == 10u) {
        /* 256x80 sky_solaris layout: 0..3 clouds/sun, 4..6 mountains,
         * 7..8 coastal hills/villas/lighthouse, 9 ocean horizon. */
        for (row = 0; row < 10u; row++) {
            s16 s;
            if (row < 4u)       s = (s16)(base_sx >> 3);
            else if (row < 7u)  s = (s16)(base_sx >> 2);
            else if (row < 9u)  s = (s16)(base_sx >> 1);
            else                s = base_sx;
            VDP_DATA = (u16)s;
        }
    } else {
        for (row = 0; row < 11u; row++) {
            s16 s;
            if (row < 5u)       s = (s16)(base_sx >> 3);
            else if (row < 9u)  s = (s16)(base_sx >> 2);
            else if (row == 9u) s = (s16)(base_sx >> 1);
            else                s = base_sx;
            VDP_DATA = (u16)s;
        }
    }
    vdp_reg(0x0F, 0x02);
}

void VDP_setHorizontalScroll(VDPPlane plane, s16 value)
{
    u32 addr = (u32)hscroll_table + (plane == BG_B ? 2u : 0u);
    vdp_vram_address(addr);
    VDP_DATA = (u16)value;
}

void VDP_setVerticalScroll(VDPPlane plane, s16 value)
{
    u32 addr = (plane == BG_B ? 2u : 0u);
    vdp_vsram_address(addr);
    VDP_DATA = (u16)value;
}

void PSG_reset(void)
{
    u8 i;
    for (i = 0; i < 4; i++)
    {
        PSG_PORT = (u8)(0x80u | (i << 5));
        PSG_PORT = 0x00;
        PSG_PORT = (u8)(0x90u | (i << 5) | 0x0Fu);
    }
}

void PSG_setEnvelope(u8 channel, u8 value)
{
    PSG_PORT = (u8)(0x90u | ((channel & 3u) << 5) | (value & 0x0Fu));
}

void PSG_setTone(u8 channel, u16 value)
{
    PSG_PORT = (u8)(0x80u | ((channel & 3u) << 5) | (value & 0x0Fu));
    PSG_PORT = (u8)((value >> 4) & 0x3Fu);
}

void JOY_init(void)
{
}

u16 JOY_readJoypad(u16 joy)
{
    volatile u8 *pb;
    u8 low, high;
    u16 value;
    if (joy != JOY_1)
        return 0;
    pb = (volatile u8 *)0xA10003;
    *pb = 0x00;
    __asm__ volatile("nop\n\tnop\n\tnop\n\tnop" ::: "memory");
    low = *pb;
    *pb = 0x40;
    __asm__ volatile("nop\n\tnop\n\tnop\n\tnop" ::: "memory");
    high = *pb;
    value = (u16)(((u16)low << 8) | high);
    value = (u16)(((value & 0x3000u) >> 6) | (value & 0x003Fu));
    return (u16)(value ^ 0x00FFu);
}

void SYS_doVBlankProcess(void)
{
    /* Rising edge of the VDP VBlank status flag: one call == one frame. */
    while (VDP_STATUS & VDP_VBLANK_FLAG)
        ;
    while (!(VDP_STATUS & VDP_VBLANK_FLAG))
        ;
}

void VDP_setHilightShadow(bool enable)
{
    vdp_reg(0x0C, enable ? 0x89 : 0x81);
}

void VDP_setWindowHPos(bool right, u16 pos)
{
    vdp_reg(0x11, (u8)((right ? 0x80u : 0x00u) | (pos & 0x1Fu)));
}

void VDP_setWindowVPos(bool down, u16 pos)
{
    vdp_reg(0x12, (u8)((down ? 0x80u : 0x00u) | (pos & 0x1Fu)));
}

void VDP_setScrollingMode(u16 hscroll, u16 vscroll)
{
    vdp_reg(0x0B, (u8)(((vscroll & 1u) << 2) | (hscroll & 3u)));
}

void VDP_setHorizontalScrollLine(VDPPlane plane, u16 line, const s16 *values, u16 len, TransferMethod tm)
{
    u16 i;
    (void)tm;
    if (!values) return;
    for (i = 0; i < len; i++) {
        u16 addr = (u16)(hscroll_table + ((line + i) << 2) + (plane == BG_B ? 2u : 0u));
        vdp_vram_address(addr);
        VDP_DATA = (u16)values[i];
    }
}

/* Mega-CD / Sega CD ASIC Gate Array registers (Sub-CPU view 0xFF8058..0xFF8066).
 * Note: the main-CPU runtime queues Mode 7 parameters into comm registers or
 * directly configures Word RAM when the sub-CPU owns the ASIC in 2M mode. */
#define SCD_ASIC_STAMP_SIZE   (*(volatile u16 *)0xFF8058u)
#define SCD_ASIC_STAMP_MAP    (*(volatile u16 *)0xFF805Au)
#define SCD_ASIC_IMG_VCELL    (*(volatile u16 *)0xFF805Cu)
#define SCD_ASIC_IMG_START    (*(volatile u16 *)0xFF805Eu)
#define SCD_ASIC_IMG_OFFSET   (*(volatile u16 *)0xFF8060u)
#define SCD_ASIC_IMG_HDOT     (*(volatile u16 *)0xFF8062u)
#define SCD_ASIC_IMG_VDOT     (*(volatile u16 *)0xFF8064u)
#define SCD_ASIC_TRACE_VECTOR (*(volatile u16 *)0xFF8066u)

void SCD_asic_set_stamp_config(u16 stamp_map_base, u16 stamp_size_flags)
{
    SCD_ASIC_STAMP_MAP = (u16)(stamp_map_base >> 2);
    SCD_ASIC_STAMP_SIZE = (u16)(stamp_size_flags & 0x0007u);
}

void SCD_asic_set_image_buffer(u16 img_start, u16 img_offset, u16 h_dots, u16 v_dots)
{
    SCD_ASIC_IMG_VCELL = (u16)((v_dots + 7u) >> 3);
    SCD_ASIC_IMG_START = (u16)(img_start >> 2);
    SCD_ASIC_IMG_OFFSET = img_offset;
    SCD_ASIC_IMG_HDOT = h_dots;
    SCD_ASIC_IMG_VDOT = v_dots;
}

void SCD_asic_start(u16 trace_vector_addr)
{
    SCD_ASIC_TRACE_VECTOR = (u16)(trace_vector_addr >> 2);
}

bool SCD_asic_busy(void)
{
    return (SCD_ASIC_STAMP_SIZE & 0x8000u) != 0;
}

void YM2612_reset(void) {}
void YM2612_writeReg(u16 part, u8 reg, u8 data)
{
    (void)part; (void)reg; (void)data;
}
