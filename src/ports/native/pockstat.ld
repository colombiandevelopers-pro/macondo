/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
 *
 * Sony PocketStation executable. The memory-card file is mapped at
 * 0x02000000; the first 0x280 bytes hold the title sector, icons and the
 * executable icon list (built by tools/build_level1_ports.py), the code follows.
 * User RAM is 0x200..0x7FF (the lower 512 bytes belong to the kernel). */
ENTRY(_start)

MEMORY
{
    FLASH (rx)  : ORIGIN = 0x02000280, LENGTH = 0x1E000 - 0x280
    RAM   (rwx) : ORIGIN = 0x00000200, LENGTH = 0x600
}

SECTIONS
{
    .text : {
        KEEP(*(.text.start))
        *(.text .text.*)
        *(.glue_7t) *(.glue_7)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > FLASH

    .data : {
        __data_start = .;
        *(.data .data.*)
        . = ALIGN(4);
        __data_end = .;
    } > RAM AT > FLASH
    __data_load = LOADADDR(.data);

    .bss (NOLOAD) : {
        __bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM

    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.comment) *(.note*) *(.eh_frame*) }
}
