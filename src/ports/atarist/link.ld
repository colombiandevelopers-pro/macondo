/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Atari ST payload linked at 64 KiB; leaves room for the boot stack and TOS
 * screen at the top of a 512 KiB ST. The 32000-byte Shifter screens and the
 * chunky render buffer live in BSS below 0x0007B000. GPL-2.0. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    RAM (rwx) : ORIGIN = 0x00010000, LENGTH = 0x0006B000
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
ASSERT(__bss_end <= 0x0007B000, "Atari ST payload overlaps the reserved stack")
