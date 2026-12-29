/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Freestanding Sega CD Mode 7 ASIC payload linked at 0x20E000.
 * Word RAM layout (256 KiB total, 0x200000..0x23FFFF):
 *   0x200000..0x20007F : Stamp 0 (blank/transparent)
 *   0x200080..0x20807F : 256 floor stamps (16x16 4bpp, 128 B each)
 *   0x208200..0x2083FF : Stamp map (16x16 words, 512 B aligned)
 *   0x208400..0x20D8FF : ASIC image buffer (40x17 tiles = 21,760 B)
 *   0x20DA00..0x20DE3F : ASIC trace vector table (136 lines x 8 B)
 *   0x20E000..0x23FFFF : Main-CPU code + data + BSS + ASSETS.BIN
 */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    WRAM (rwx) : ORIGIN = 0x20E000, LENGTH = 0x32000
}
SECTIONS {
    .text : {
        KEEP(*(.text.boot))
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > WRAM
    .data : {
        *(.data .data.*)
        . = ALIGN(4);
    } > WRAM
    .bss (NOLOAD) : ALIGN(4) {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > WRAM
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(__bss_end <= 0x240000, "Sega CD ASIC payload exceeds Word RAM")
