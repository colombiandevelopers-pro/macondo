/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Linker script for 3DO big-endian ARMv3 AIF payload (base 0x00000000). */
ENTRY(_start)

SECTIONS
{
    . = 0x00000000;
    .text : {
        *(.text.startup)
        *(.text*)
        *(.rodata*)
    }
    . = ALIGN(4);
    .data : {
        *(.data*)
    }
    . = ALIGN(4);
    __bss_start = .;
    .bss : {
        *(.bss*)
        *(COMMON)
    }
    __bss_end = .;
}
