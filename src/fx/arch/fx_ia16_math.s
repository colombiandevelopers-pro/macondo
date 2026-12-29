/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_ia16_math.s - x86-16 (V30MZ / 8086 / 286) ASM override for fx_mul88_asm.
 *
 * Targets: WonderSwan / WonderSwan Color, PC-98 (16-bit).
 * ABI: ia16-elf-gcc cdecl (16-bit stack slots, return in %ax).
 */

    .code16
    .text
    .globl  fx_mul88_asm
fx_mul88_asm:
    push    %bp
    mov     %sp, %bp
    mov     4(%bp), %ax         /* fx16_t a                  */
    imulw   6(%bp)              /* dx:ax = a * b (signed)    */
    mov     %ah, %al            /* >> 8: low byte from ah    */
    mov     %dl, %ah            /*       high byte from dl   */
    pop     %bp
    ret
