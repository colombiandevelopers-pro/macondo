/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Casio Loopy native cartridge linker script (SH7021 big-endian). */
OUTPUT_FORMAT("elf32-sh", "elf32-sh", "elf32-sh")
OUTPUT_ARCH(sh)
ENTRY(start)

MEMORY {
    ROM (rx)  : ORIGIN = 0x0E000000, LENGTH = 2M
    RAM (rwx) : ORIGIN = 0x09000000, LENGTH = 512K
}

SECTIONS {
    .header 0x0E000000 : { KEEP(*(.header)) } >ROM =0xFF
    .vectors 0x0E000080 : { KEEP(*(.vectors)) } >ROM =0xFF
    .smallfunc 0x0E0001D0 : { KEEP(*(.smallfunc)) KEEP(*(.lowfunc)) } >ROM =0xFF
    .text 0x0E000480 : {
        KEEP(*(.text.reset))
        KEEP(*(.text.startup))
        *(.text)
        *(.text.*)
        . = ALIGN(4);
    } >ROM =0xFF
    .rodata ALIGN(4) : {
        *(.rodata)
        *(.rodata.*)
        . = ALIGN(4);
    } >ROM =0xFF
    __rom_data_start = .;
    . = ORIGIN(RAM) + 0x100;
    .data ALIGN(4) : AT(__rom_data_start) {
        __data_start = .;
        *(.data)
        *(.data.*)
        *(.sdata*)
        *(.lit4*)
        *(.lit8*)
        . = ALIGN(4);
        __data_end = .;
    } >RAM
    __data_load_start = LOADADDR(.data);
    .bss ALIGN(4) (NOLOAD) : {
        __bss_start = .;
        *(.bss)
        *(.bss.*)
        *(.sbss*)
        *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } >RAM
    __stack_top = 0x0907FFF0;
}
