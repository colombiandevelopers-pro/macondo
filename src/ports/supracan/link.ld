/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Super A'Can cartridge: code and assets in ROM at 0x000000 (up to 4 MiB),
 * .data/.bss in the 64 KiB work RAM at 0xFC0000. The top 4 KiB of RAM are
 * left for the stack. GPL-2.0. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    ROM (rx)  : ORIGIN = 0x00000000, LENGTH = 0x00400000
    RAM (rwx) : ORIGIN = 0x00FC0000, LENGTH = 0x00010000
}
SECTIONS {
    .text : {
        KEEP(*(.vectors))
        KEEP(*(.text.start))
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > ROM
    .data : {
        __data_start = .;
        *(.data .data.*)
        . = ALIGN(4);
        __data_end = .;
    } > RAM AT > ROM
    __data_load = LOADADDR(.data);
    __rom_end = __data_load + SIZEOF(.data);
    .bss (NOLOAD) : ALIGN(4) {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(__bss_end <= 0x00FCF000, "Super A'Can program needs more than 60 KiB of work RAM")
