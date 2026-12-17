/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Freestanding Sega CD main-CPU payload linked into 256 KiB Word RAM. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    WRAM (rwx) : ORIGIN = 0x200000, LENGTH = 0x40000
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
ASSERT(__bss_end <= 0x240000, "Sega CD payload exceeds 256 KiB Word RAM")
