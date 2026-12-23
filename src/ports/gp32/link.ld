/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* GP32 GXB image linked at the SDRAM base. The top 512 KiB of the 8 MiB
 * SDRAM hold the stacks and the boot-ROM mailbox. GPL-2.0. */
OUTPUT_FORMAT("elf32-littlearm")
ENTRY(_start)
MEMORY { RAM (rwx) : ORIGIN = 0x0C000000, LENGTH = 0x00780000 }
SECTIONS {
    .text : { KEEP(*(.text.start)) *(.text .text.*) *(.rodata .rodata.*) . = ALIGN(4); } > RAM
    .data : { *(.data .data.*) . = ALIGN(4); __data_end = .; } > RAM
    .bss (NOLOAD) : { __bss_start = .; *(.bss .bss.*) *(COMMON) . = ALIGN(4); __bss_end = .; } > RAM
    /DISCARD/ : { *(.comment) *(.ARM.exidx*) *(.ARM.attributes) }
}
ASSERT(__bss_end <= 0x0C700000, "GP32 game exceeds the 7 MiB SDRAM budget")
