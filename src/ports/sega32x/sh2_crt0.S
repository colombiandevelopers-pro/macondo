! Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
! Sega 32X Dual SH-2 startup & vector table (linked at 0x02020000).

    .section .text.boot, "ax"
    .align 2
    .global _master_start
    .global _slave_start

_master_start:
    ! Fixed offset 0x00: Master SH-2 entry (0x02020000)
    bra     master_init
    nop
    .align 5
_slave_start:
    ! Fixed offset 0x20: Slave SH-2 entry (0x02020020)
    bra     slave_init
    nop

master_init:
    mov.l   .L_master_sp, r15
    ! Disable interrupts briefly during init
    mov.w   .L_sr_mask, r0
    ldc     r0, sr
    ! Enable SH-2 instruction/data cache (CCR = 0x01 at 0xFFFFFE92)
    mov.l   .L_ccr, r1
    mov     #0x11, r0           ! cache purge + enable
    mov.b   r0, @r1
    ! Copy .data from ROM (_data_lma) to SDRAM (_data_start.._data_end)
    mov.l   .L_data_lma, r1
    mov.l   .L_data_s, r2
    mov.l   .L_data_e, r3
.L_copy_data:
    cmp/hs  r3, r2
    bt      .L_data_done
    mov.l   @r1+, r0
    mov.l   r0, @r2
    bra     .L_copy_data
    add     #4, r2
.L_data_done:
    ! Clear .bss (_bss_start.._bss_end)
    mov.l   .L_bss_s, r2
    mov.l   .L_bss_e, r3
    mov     #0, r0
.L_clr_bss:
    cmp/hs  r3, r2
    bt      .L_bss_done
    mov.l   r0, @r2
    bra     .L_clr_bss
    add     #4, r2
.L_bss_done:
    ! Enable interrupts (mask 0) and call _mars_master_main
    mov     #0, r0
    ldc     r0, sr
    mov.l   .L_master_main, r0
    jsr     @r0
    nop
.L_m_halt:
    bra     .L_m_halt
    nop

slave_init:
    mov.l   .L_slave_sp, r15
    mov.w   .L_sr_mask, r0
    ldc     r0, sr
    mov.l   .L_ccr, r1
    mov     #0x11, r0           ! cache purge + enable
    mov.b   r0, @r1
    mov.l   .L_slave_main, r0
    jsr     @r0
    nop
.L_s_halt:
    bra     .L_s_halt
    nop

    .align 2
.L_sr_mask:     .word 0x00F0
    .align 2
.L_ccr:         .long 0xFFFFFE92
.L_master_sp:   .long 0x0603E000
.L_slave_sp:    .long 0x0603F800
.L_data_lma:    .long _data_lma
.L_data_s:      .long _data_start
.L_data_e:      .long _data_end
.L_bss_s:       .long _bss_start
.L_bss_e:       .long _bss_end
.L_master_main: .long _mars_master_main
.L_slave_main:  .long _mars_slave_main
