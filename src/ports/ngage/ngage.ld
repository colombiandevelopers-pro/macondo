/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native N-Gage EKA1 E32 image layout. GPL-2.0.
 * Code/rodata live at code_base 0; writable data/bss use data_base 0x10000000.
 * The E32 loader applies base relocations to both sections when the process
 * starts, so both bases can be placed anywhere in the guest address space. */
ENTRY(_start)

SECTIONS
{
    . = 0x00000000;
    .text : {
        KEEP(*(.text._start))
        *(.text .text.*)
        *(.rodata .rodata.*)
        *(.glue_7 .glue_7t .v4_bx)
        . = ALIGN(4);
    }
    __code_end = .;

    . = 0x10000000;
    .data : {
        *(.data .data.*)
        *(.got .got.*)
        . = ALIGN(4);
    }
    __data_end = .;
    .bss (NOLOAD) : {
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
    }
    __bss_end = .;

    /DISCARD/ : {
        *(.comment)
        *(.ARM.attributes)
        *(.ARM.exidx* .ARM.extab*)
        *(.note*)
        *(.eh_frame*)
    }
}
