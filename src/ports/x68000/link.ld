/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Sharp X68000 payload linked at 64 KiB in main RAM; stack at 0x000F0000. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    RAM (rwx) : ORIGIN = 0x00010000, LENGTH = 0x000D0000
}
SECTIONS {
    .text : {
        KEEP(*(.text.start))
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > RAM
    .data : {
        *(.data .data.*)
        . = ALIGN(4);
    } > RAM
    __image_end = .;
    .bss (NOLOAD) : ALIGN(4) {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
ASSERT(__bss_end <= 0x000E0000, "X68000 payload overlaps the stack")
