/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* FM Towns flat 32-bit runtime image loaded at 1 MiB. GPL-2.0. */
ENTRY(_fmt_entry)
SECTIONS {
    . = 0x00100000;
    .text : {
        KEEP(*(.text.entry))
        *(.text .text.*)
        *(.rodata .rodata.*)
    }
    .data : {
        *(.data .data.*)
    }
    .bss (NOLOAD) : {
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
    }
    __payload_end = .;
    /DISCARD/ : { *(.comment) *(.eh_frame*) }
    ASSERT(__payload_end <= 0x001F0000, "FM Towns payload/BSS exceeds the 992 KiB low-extended-RAM budget")
}
