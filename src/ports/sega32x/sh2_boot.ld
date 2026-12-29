/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Sega 32X (MARS) Dual SH-2 linker script.
 *   0x02020000..0x023FFFFF : Cartridge ROM (cached SH-2 view)
 *   0x06000000..0x0603FFFF : 256 KiB Work SDRAM (cached SH-2 view)
 *   0x24000000..0x2401FFFF : 128 KiB Framebuffer DRAM (cache-through)
 */
OUTPUT_FORMAT(elf32-sh)
OUTPUT_ARCH(sh)
ENTRY(_master_start)

MEMORY {
    ROM   (rx)  : ORIGIN = 0x02020000, LENGTH = 0x3E0000
    SDRAM (rwx) : ORIGIN = 0x06000000, LENGTH = 0x03F000
}

SECTIONS {
    .text.boot : {
        KEEP(*(.text.boot))
        . = ALIGN(4);
    } > ROM

    .text : {
        *(.text .text.*)
        . = ALIGN(4);
    } > ROM

    .rodata : {
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > ROM

    _data_lma = LOADADDR(.data);
    .data : AT(ALIGN(LOADADDR(.rodata) + SIZEOF(.rodata), 4)) {
        _data_start = .;
        *(.data .data.*)
        . = ALIGN(4);
        _data_end = .;
    } > SDRAM

    .bss (NOLOAD) : ALIGN(4) {
        _bss_start = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        _bss_end = .;
    } > SDRAM

    /DISCARD/ : { *(.comment) *(.eh_frame*) }
}
