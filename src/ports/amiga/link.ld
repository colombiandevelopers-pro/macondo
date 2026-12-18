/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Amiga payload linked at 64 KiB in chip RAM (the bootblock is loaded by
 * Kickstart around low chip memory and uses trackdisk.device to read the
 * payload here). The 32000-byte planar screen, chunky buffers and c2p tables
 * live in BSS well below the stack at 0x0007F000. GPL-2.0. */
OUTPUT_FORMAT(elf32-m68k)
ENTRY(_start)
MEMORY {
    RAM (rwx) : ORIGIN = 0x00010000, LENGTH = 0x0006E000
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
ASSERT(__bss_end <= 0x0007E000, "Amiga payload overlaps the user stack")
