/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * fx_x86_32_math.s - Hand-tuned IA-32 ASM overrides (DJGPP COFF / _underscore).
 *
 * Targets: MS-DOS (386/486/Pentium protected mode), FM Towns.
 * ABI: cdecl (leading underscore on DJGPP; args on stack, return in %eax).
 */

    .text
    .align 4

/* fx16_t fx_mul88_asm(fx16_t a, fx16_t b) */
    .globl _fx_mul88_asm
_fx_mul88_asm:
    movswl  4(%esp), %eax
    movswl  8(%esp), %ecx
    imul    %ecx, %eax
    sar     $8, %eax
    ret

/* fx32_t fx_mul1616_asm(fx32_t a, fx32_t b) */
    .globl _fx_mul1616_asm
_fx_mul1616_asm:
    movl    4(%esp), %eax
    imull   8(%esp)             /* edx:eax = signed 32x32 -> 64 */
    shrd    $16, %edx, %eax     /* middle 32 bits = Q16.16      */
    ret
