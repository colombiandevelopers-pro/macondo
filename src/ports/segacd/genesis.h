/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Minimal SGDK-compatible declarations for the freestanding Sega CD runtime.
 * Only the subset used by src/ports/native/plat_genesis.c is provided; the
 * implementation is our own direct Genesis VDP/PSG/controller code. */
#ifndef MACONDO_SEGACD_GENESIS_H
#define MACONDO_SEGACD_GENESIS_H

#include <stdint.h>
#include <stdbool.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int8_t s8;
typedef int16_t s16;
typedef int32_t s32;

#define TRUE 1
#define FALSE 0

typedef enum
{
    BG_A = 0,
    BG_B = 1,
    WINDOW = 2
} VDPPlane;

typedef enum
{
    CPU = 0,
    DMA = 1
} TransferMethod;

#define PAL0 0
#define PAL1 1
#define PAL2 2
#define PAL3 3

#define JOY_1 0
#define JOY_2 1
#define BUTTON_UP 0x0001
#define BUTTON_DOWN 0x0002
#define BUTTON_LEFT 0x0004
#define BUTTON_RIGHT 0x0008
#define BUTTON_B 0x0010
#define BUTTON_C 0x0020
#define BUTTON_A 0x0040
#define BUTTON_START 0x0080
#define BUTTON_Z 0x0100
#define BUTTON_Y 0x0200
#define BUTTON_X 0x0400
#define BUTTON_MODE 0x0800

#define TILE_ATTR_HFLIP_SFT 11
#define TILE_ATTR_VFLIP_SFT 12
#define TILE_ATTR_PALETTE_SFT 13
#define TILE_ATTR_PRIORITY_SFT 15
#define TILE_ATTR_FULL(pal, prio, flipV, flipH, index) \
    (((flipH) << TILE_ATTR_HFLIP_SFT) + ((flipV) << TILE_ATTR_VFLIP_SFT) + \
     ((pal) << TILE_ATTR_PALETTE_SFT) + ((prio) << TILE_ATTR_PRIORITY_SFT) + (index))
#define SPRITE_SIZE(w, h) ((((w) - 1) << 2) | ((h) - 1))

void VDP_setScreenWidth320(void);
void VDP_setScreenWidth256(void);
void segacd_set_vram_layout(u16 pa, u16 pb, u16 sat, u16 hs);
void segacd_set_plane_a(u16 pa);
void VDP_setPlaneSize(u16 w, u16 h, bool setupVram);
void VDP_clearPlane(VDPPlane plane, bool wait);
void VDP_loadTileData(const u32 *data, u16 index, u16 num, TransferMethod tm);
void PAL_setColors(u16 index, const u16 *pal, u16 count, TransferMethod tm);
void VDP_setTileMapXY(VDPPlane plane, u16 tile, u16 x, u16 y);
void VDP_setSpriteFull(u16 index, s16 x, s16 y, u8 size, u16 attribut, u8 link);
void VDP_setSpriteLink(u16 index, u8 link);
void VDP_setSpritePosition(u16 index, s16 x, s16 y);
void VDP_updateSprites(u16 num, TransferMethod tm);
typedef enum
{
    HSCROLL_PLANE = 0,
    HSCROLL_TILE = 2,
    HSCROLL_LINE = 3
} VDPScrollModeH;

typedef enum
{
    VSCROLL_PLANE = 0,
    VSCROLL_2TILE = 1
} VDPScrollModeV;

void VDP_setHorizontalScroll(VDPPlane plane, s16 value);
void VDP_setVerticalScroll(VDPPlane plane, s16 value);
void VDP_setHilightShadow(bool enable);
void VDP_setWindowHPos(bool right, u16 pos);
void VDP_setWindowVPos(bool down, u16 pos);
void VDP_setScrollingMode(u16 hscroll, u16 vscroll);
void VDP_setHorizontalScrollLine(VDPPlane plane, u16 line, const s16 *values, u16 len, TransferMethod tm);

/* Mega-CD / Sega CD Gate Array ASIC rotation/scaling helper API (Word RAM 2M mode). */
void SCD_asic_set_stamp_config(u16 stamp_map_base, u16 stamp_size_flags);
void SCD_asic_set_image_buffer(u16 img_start, u16 img_offset, u16 h_dots, u16 v_dots);
void SCD_asic_start(u16 trace_vector_addr);
bool SCD_asic_busy(void);

void PSG_reset(void);
void PSG_setEnvelope(u8 channel, u8 value);
void PSG_setTone(u8 channel, u16 value);
void YM2612_reset(void);
void YM2612_writeReg(u16 part, u8 reg, u8 data);

void JOY_init(void);
u16 JOY_readJoypad(u16 joy);

void SYS_doVBlankProcess(void);

#endif
