/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PC-FX payload: loaded by the BIOS at 0x8000 in the 2 MiB main RAM. */
OUTPUT_FORMAT("elf32-v810", "elf32-v810", "elf32-v810")
OUTPUT_ARCH(v810)
ENTRY(_start)

MEMORY {
    /* Keep clear of the top stack area and BIOS scratch RAM below 0x8000. */
    ram (rwx): ORIGIN = 0x00008000, LENGTH = 0x001E0000
}

SECTIONS
{
    .text : {
        *(.text)
        *(.text.*)
        *(.gnu.linkonce.t*)
    } >ram

    .rodata : {
        *(.rodata)
        *(.rodata.*)
        *(.rodata.*.*)
        *(.gnu.linkonce.r*)
    } >ram

    __data_lma = .;
    __data_vma = .;
    .data : {
        *(.data)
        *(.data.*)
        *(.sdata)
        *(.sdata.*)
        *(.gnu.linkonce.d*)
    } >ram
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

    /DISCARD/ : {
        *(.comment)
        *(.llvm_addrsig)
        *(.note*)
    }
}
