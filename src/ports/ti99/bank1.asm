* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
* Bank 1 helpers: console ROM keyboard scan and fixed paged-bank trampolines.
* A bank0 wrapper loads the bank1 function address into R0 and jumps to >7F00.
* The CLR @>6002 selects bank1; execution continues at >7F04 in bank1, saves
* the bank0 caller R15 and return address (R11), and tail-calls R0 with the
* bank0 return address parked in callee-saved R15.  The callee returns to
* bank1_exit (>7FD8), which restores R11 and R15, selects bank0 at >7FDC and
* resumes at the matching >7FE0 `b *r11` in bank0.

        .text
        .global ti99_kscan
ti99_kscan:
        lwpi    >83E0
        bl      @>000E
        lwpi    >8300
        b       *r11

        .section .tramp1_enter,"ax"
        dect    r10
        mov     r15, *r10
        mov     r11, r15
        li      r11, bank1_exit
        b       *r0
        .section .tramp1_exit,"ax"
bank1_exit:
        mov     r15, r11
        mov     *r10+, r15
        .section .tramp1_switch,"ax"
        clr     @>6000
