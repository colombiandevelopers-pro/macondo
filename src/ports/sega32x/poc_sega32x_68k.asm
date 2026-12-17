; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sega 32X (68000) MD+32X combined ROM header & startup PoC.
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000000

  .dc32 0x00FFFE00     ; Initial SP
  .dc32 md_start       ; Initial PC

  .org 0x000100
  .ascii "SEGA 32X        "
  .ascii "(C)MACONDO 2026 "
  .ascii "MACONDO 32X POC                                 "
  .ascii "MACONDO 32X POC                                 "
  .ascii "GM 00000000-00"
  .dc16 0x0000         ; Checksum
  .ascii "J               "

  .org 0x0003C0
  .ascii "MARS CHECK MODE "

  .org 0x000400
md_start:
  ; Write Genesis VDP backdrop color and loop
  movea.l #0x00C00004, a0
  move.w #0x8700, (a0)
halt_loop:
  bra.s halt_loop
