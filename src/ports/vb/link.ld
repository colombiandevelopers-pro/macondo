/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Virtual Boy (V810) ROM + WRAM linker script. */
OUTPUT_FORMAT("elf32-v810", "elf32-v810", "elf32-v810")
OUTPUT_ARCH(v810)
ENTRY(_start)

MEMORY {
    /* Leave the top 4 KiB of WRAM for the stack and interrupt pointers. */
    ram (!r): ORIGIN = 0x05000000, LENGTH = 60k
    rom (rx) : ORIGIN = 0x07000000, LENGTH = 16M
}

__text_vma = 0x07000000;
__data_vma = 0x05000000;

SECTIONS
{
    .text __text_vma : {
        *(.text)
        *(.text.*)
        *(.gnu.linkonce.t*)
    } >rom = 0xFF

    .rodata : {
        *(.rodata)
        *(.rodata.*)
        *(.rodata.*.*)
        *(.gnu.linkonce.r*)
    } >rom = 0xFF

    __data_lma = .;
    .data __data_vma : AT(__data_lma) {
        *(.data)
        *(.data.*)
        *(.sdata)
        *(.sdata.*)
        *(.gnu.linkonce.d*)
    } >ram = 0xFF
    __data_end = .;

    __bss_start = .;
    .bss (NOLOAD) : {
        *(.bss)
        *(.bss.*)
        *(.sbss)
        *(.sbss.*)
        *(COMMON)
        *(COMMON.*)
    } >ram
    __bss_end = .;

    /* Place the 544-byte header/vector block at the end of the next
     * power-of-two ROM size.  The cartridge ROM is mirrored in hardware,
     * so the reset vector at 0x07FFFFF0 maps to the end of this image. */
    __sections_size = SIZEOF(.text) + SIZEOF(.rodata) + SIZEOF(.data);
    __rom_size = 1 << LOG2CEIL(__sections_size + 0x220);
    __rom_end = ORIGIN(rom) + __rom_size;

    .vbvectors 0x07FFFDE0 : AT(__rom_end - 0x220) {
        KEEP(*(.vbvectors))
    } >rom = 0xFF

    /DISCARD/ : {
        *(.comment)
        *(.llvm_addrsig)
        *(.note*)
    }
}
