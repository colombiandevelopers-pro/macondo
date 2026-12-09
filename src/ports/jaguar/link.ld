/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* RAM-loaded executable; reserve low vectors and a 16 KiB stack. GPL-2.0. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY { RAM (rwx) : ORIGIN = 0x4000, LENGTH = 0x1f8000 }
SECTIONS {
    .text : { KEEP(*(.text.start)) *(.text .text.*) *(.rodata .rodata.*) } >RAM
    .data : { *(.data .data.*) . = ALIGN(8); } >RAM
    __image_end = .;
    .bss (NOLOAD) : { __bss_start = .; *(.bss .bss.*) *(COMMON) . = ALIGN(8); __bss_end = .; } >RAM
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(__bss_end < 0x1fc000, "Jaguar program overlaps reserved stack")
