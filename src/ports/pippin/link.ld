/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Pippin game image: one block linked at 0 (header from start.S, code,
 * constants, GOT2, data) followed by bss. tools/pippin/elfimage.py lists
 * every absolute word the linker kept (--emit-relocs) and the boot blocks
 * (tools/pippin/boot.S) relocate them to the load address. GPL-2.0. */
OUTPUT_FORMAT("elf32-powerpc")
OUTPUT_ARCH(powerpc:common)
ENTRY(__maco_entry)
SECTIONS {
    . = 0;
    .text : { KEEP(*(.text.start)) *(.text .text.*) }
    .rodata : { *(.rodata .rodata.* .sdata2 .sdata2.*) . = ALIGN(16); }
    .data : {
        *(.got2) *(.got) KEEP(*(.data.maco)) *(.data .data.* .sdata .sdata.*)
        . = ALIGN(16);
        __data_end = .;
    }
    .bss (NOLOAD) : { __bss_start = .; *(.sbss .sbss.* .bss .bss.*) *(COMMON) . = ALIGN(16); __bss_end = .; }
    /DISCARD/ : { *(.comment) *(.gnu.attributes) *(.eh_frame) *(.fixup) *(.note*) }
}
