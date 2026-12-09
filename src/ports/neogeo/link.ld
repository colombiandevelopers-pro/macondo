/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original Macondo freestanding AES/MVS link layout. GPL-2.0. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    ROM (rx) : ORIGIN = 0, LENGTH = 1M
    RAM (rw) : ORIGIN = 0x100000, LENGTH = 0xe300
}
SECTIONS {
    .text : { KEEP(*(.text.boot)) *(.text .text.*) *(.rodata .rodata.*) . = ALIGN(4); } >ROM
    .bram (NOLOAD) : {
        __neogeo_backup_start = .;
        KEEP(*(.bss.neogeo_backup))
        . = ALIGN(4);
    } >RAM
    .data : AT(LOADADDR(.text) + SIZEOF(.text)) {
        __data_start_in_ram = .;
        *(.data .data.*)
        . = ALIGN(4);
    } >RAM
    __data_start = LOADADDR(.data);
    __data_end = __data_start + SIZEOF(.data);
    .bss (NOLOAD) : ALIGN(4) {
        __bss_start = .;
        *(.bss .bss.*) *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } >RAM
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(__bss_end <= 0x10e300, "Neo Geo work RAM exceeds stack-safe budget")
ASSERT(__data_end <= 0x100000, "Neo Geo P1 ROM exceeds 1 MiB")
