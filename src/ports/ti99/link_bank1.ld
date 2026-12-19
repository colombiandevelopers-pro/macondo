/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* TI-99/4A paged cartridge bank 1: VDP backend + SN94624 audio at >6000,
 * fixed bank-exit/enter trampolines at >7FD8/>7FDC/>7F04, and disjoint RAM
 * at >3000..>3EFF so bank 1's BSS cannot overlap bank 0's RAM. Bank 1 has no
 * initialised .data (audio state is reset in console_audio_platform_init). */
MEMORY {
  rom (rx) : ORIGIN = 0x6000, LENGTH = 0x1F00
  tramp (rx) : ORIGIN = 0x7F00, LENGTH = 0x100
  ram (rwx) : ORIGIN = 0x3000, LENGTH = 0x0F00
}
SECTIONS {
  .text : {
    *(.text)
    *(.text.*)
    *(.rodata)
    *(.rodata.*)
  } > rom
  .data : {
    __data_start = .;
    *(.data)
    *(.data.*)
    __data_end = .;
  } > ram AT > rom
  .bss : {
    __bss_start = .;
    *(.bss)
    *(.bss.*)
    *(COMMON)
    __bss_end = .;
  } > ram
  .tramp1_enter 0x7F04 : { *(.tramp1_enter) } > tramp
  .tramp1_exit 0x7FD8 : { *(.tramp1_exit) } > tramp
  .tramp1_switch 0x7FDC : { *(.tramp1_switch) } > tramp
}
