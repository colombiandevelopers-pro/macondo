/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Game & Watch STM32H7B0 internal flash / DTCM image. GPL-2.0.
 * The image is linked at internal flash bank 1 (0x08000000) and is flashed as
 * a raw .bin. Mutable data and the stack use DTCM (0x20000000, 128 KiB); the
 * 320x240 RGB565 LTDC framebuffer lives at 0x24000000 in AXI SRAM. */
ENTRY(Reset_Handler)

MEMORY
{
    FLASH   (rx)  : ORIGIN = 0x08000000, LENGTH = 256K
    DTCMRAM (rwx) : ORIGIN = 0x20000000, LENGTH = 128K
}

_estack = ORIGIN(DTCMRAM) + LENGTH(DTCMRAM);

SECTIONS
{
    .isr_vector :
    {
        KEEP(*(.isr_vector))
    } > FLASH

    .text :
    {
        *(.text)
        *(.text*)
        *(.rodata)
        *(.rodata*)
        *(.glue_7)
        *(.glue_7t)
        . = ALIGN(4);
    } > FLASH

    _sidata = LOADADDR(.data);
    .data :
    {
        _sdata = .;
        *(.data)
        *(.data*)
        . = ALIGN(4);
        _edata = .;
    } > DTCMRAM AT> FLASH

    .bss (NOLOAD) :
    {
        _sbss = .;
        *(.bss)
        *(.bss*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > DTCMRAM

    /DISCARD/ :
    {
        *(.comment)
        *(.ARM.attributes)
        *(.ARM.exidx*)
        *(.ARM.extab*)
        *(.note*)
        *(.eh_frame*)
    }
}
