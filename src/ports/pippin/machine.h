/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Bandai Pippin machine definitions for the bare game image: the boot info
 * block from tools/pippin/boot.S, the AppleJack state its ADB service
 * routine writes, the ROM's low-memory globals the game reads (tick count,
 * key map, main screen device) and the Grand Central sound hardware.
 * Structure offsets follow Inside Macintosh (68k alignment, big-endian).
 * GPL-2.0. */
#ifndef MACONDO_PIPPIN_MACHINE_H
#define MACONDO_PIPPIN_MACHINE_H

#include <stdint.h>

typedef struct {
    uint32_t magic;             /* 'MBI1' */
    uint32_t load_base;         /* image address */
    uint32_t mem_size;          /* image size including bss */
    uint16_t boot_drive;
    uint16_t cd_refnum;         /* ROM CD driver reference number */
    uint32_t disc_offset;       /* image byte offset on the CD */
    uint32_t video_offset;      /* V*.BIN byte offset on the CD (0 if none) */
    uint32_t video_size;        /* V*.BIN byte size on the CD (0 if none) */
    uint32_t assets_offset;     /* ASSETS.DIR (MPA1) byte offset on the CD */
    uint32_t assets_size;       /* ASSETS.DIR (MPA1) byte size on the CD */
    uint32_t heap_limit;        /* safe upper bound below the 68k stack */
} __attribute__((packed)) PippinBootInfo;

#define PIPPIN_BOOT_MAGIC 0x4D424931u

typedef struct {
    volatile uint8_t installed;   /* 1 when the service routine is in place */
    volatile uint8_t mouse;       /* bit 7: triggers, active low */
    volatile uint8_t buttons_hi;  /* 16 buttons, active low */
    volatile uint8_t buttons_lo;
    volatile uint8_t reports;     /* report counter */
    volatile uint8_t address;     /* ADB address */
    uint8_t spare[2];
} PippinPad;

extern PippinPad maco_pippin_pad;

/* ROM low-memory globals (kept up to date by the ROM's interrupt handlers). */
#define LM_TICKS        0x016Au   /* uint32: 60.15 Hz tick count */
#define LM_KEYMAP       0x0174u   /* 16 bytes: KeyMap, bit k = key code k */
#define LM_MAIN_DEVICE  0x08A4u   /* GDHandle */
#define LM_U32(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define LM_U8(a) (*(volatile uint8_t *)(uintptr_t)(a))

/* GDevice / PixMap / ColorTable */
#define GD_PMAP        22
#define PM_BASEADDR     0
#define PM_ROWBYTES     4
#define PM_BOUNDS       6
#define PM_PIXELSIZE   32
#define PM_TABLE       42

/* Grand Central (the ROM maps its PCI BAR at 0xF3000000). Registers are
 * little-endian. */
#define GC_BASE             0xF3000000u
#define GC_AUDIO_OUT_DMA    (GC_BASE + 0x8800u)   /* DBDMA channel 8 */
#define GC_MESH_DMA         (GC_BASE + 0x8A00u)   /* DBDMA channel 10 */
#define GC_AWACS            (GC_BASE + 0x14000u)
#define GC_MESH             (GC_BASE + 0x18000u)  /* internal SCSI (CD-ROM ID 3) */
#define AWACS_SOUND_CTRL    0x00u
#define DBDMA_CONTROL       0x00u
#define DBDMA_STATUS        0x04u
#define DBDMA_CMDPTR_HI     0x08u
#define DBDMA_CMDPTR_LO     0x0Cu
#define DBDMA_RUN           0x8000u
#define DBDMA_PAUSE         0x4000u
#define DBDMA_FLUSH         0x2000u
#define DBDMA_WAKE          0x1000u
#define DBDMA_DEAD          0x0800u
#define DBDMA_ACTIVE        0x0400u

/* RAM below 4 MiB is mapped 1:1 (first memory bank); DMA buffers must lie
 * there. */
#define PIPPIN_DMA_LIMIT    0x00400000u

static inline void mmio_write_le32(uint32_t addr, uint32_t value) {
    __asm__ volatile("stwbrx %0,0,%1; eieio" : : "r"(value), "r"(addr) : "memory");
}

static inline uint32_t mmio_read_le32(uint32_t addr) {
    uint32_t value;
    __asm__ volatile("lwbrx %0,0,%1; eieio" : "=r"(value) : "r"(addr) : "memory");
    return value;
}

static inline void cache_flush_range(const void *p, uint32_t bytes) {
    uintptr_t a = (uintptr_t)p & ~(uintptr_t)31, end = (uintptr_t)p + bytes;
    for (; a < end; a += 32) __asm__ volatile("dcbst 0,%0" : : "r"(a) : "memory");
    __asm__ volatile("sync" : : : "memory");
}

static inline void cache_inv_range(const void *p, uint32_t bytes) {
    uintptr_t a = (uintptr_t)p & ~(uintptr_t)31, end = (uintptr_t)p + bytes;
    for (; a < end; a += 32) __asm__ volatile("dcbf 0,%0" : : "r"(a) : "memory");
    __asm__ volatile("sync" : : : "memory");
}

#endif
