ENTRY(maco_apploader_entry)

SECTIONS
{
    . = 0x81200000;
    .text : {
        *(.text.entry)
        *(.text .text.*)
    }
    .rodata : ALIGN(16) {
        *(.rodata .rodata.*)
    }
    .data : ALIGN(16) {
        *(.data .data.*)
    }
    .cfg : ALIGN(16) {
        KEEP(*(.cfg))
    }
    /DISCARD/ : {
        *(.comment)
        *(.eh_frame)
        *(.gnu.attributes)
    }
}
