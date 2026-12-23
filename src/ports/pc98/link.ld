/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PC-98 flat 32-bit runtime image loaded at 64 KiB in conventional memory.
 * The IPL lives at 0x90000 and the stack below 0x9F000, so code, data and
 * BSS must end below 0x8F000 (508 KiB). GPL-2.0. */
ENTRY(_p98_entry)
SECTIONS {
    . = 0x00010000;
    .text : {
        KEEP(*(.text.entry))
        *(.text .text.*)
        *(.rodata .rodata.*)
    }
    .data : {
        *(.data .data.*)
    }
    . = ALIGN(4);
    __bss_start = .;
    .bss (NOLOAD) : {
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
    }
    __payload_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
    ASSERT(__payload_end <= 0x0008F000, "PC-98 payload/BSS exceeds the 508 KiB conventional-memory budget")
}
