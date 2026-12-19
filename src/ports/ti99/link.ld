/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* TI-99/4A 8 KiB cartridge layout: code and read-only data in cartridge ROM
 * at >6000, writable data/.bss in the 32 KiB expansion RAM (>2000..>3FFF).
 * The startup copies .data from its ROM load address (__data_load) and clears
 * .bss; stack top is >4000 in start.asm. */
MEMORY {
  rom (rx) : ORIGIN = 0x6000, LENGTH = 0x2000
  ram (rwx) : ORIGIN = 0x2080, LENGTH = 0x1F00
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
}
