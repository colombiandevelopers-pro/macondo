/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* TI-99/4A paged cartridge bank 0: header/startup/game/runtime at >6000,
 * fixed bank-enter/exit trampolines at >7F00/>7FE0, writable RAM at
 * >2080..>2FFF (bank 1 uses >3000..>3EFF; stack top is >3FF0). */
MEMORY {
  rom (rx) : ORIGIN = 0x6000, LENGTH = 0x1F00
  tramp (rx) : ORIGIN = 0x7F00, LENGTH = 0x100
  ram (rwx) : ORIGIN = 0x2080, LENGTH = 0x0F80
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
  __data_load = LOADADDR(.data);
  .bss : {
    __bss_start = .;
    *(.bss)
    *(.bss.*)
    *(COMMON)
    __bss_end = .;
  } > ram
  .tramp0_enter 0x7F00 : { *(.tramp0_enter) } > tramp
  .tramp0_exit 0x7FE0 : { *(.tramp0_exit) } > tramp
}
