; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Casio Loopy minimal SH-1 big-endian cartridge PoC.
; Assembles with naken_asm (.sh4 big-endian SH-1/SH-2 compatible subset).

.sh4
.big_endian
.org 0x000000

; Reset vector table (mapped at 0x0E000000 by Casio Loopy)
  .dc32 0x0E000400     ; Initial PC
  .dc32 0x0900FFFC     ; Initial SP

  .org 0x000400
start:
  ; Load VDP palette RAM base (0x0C050000) and write non-black RGB555 color
  mov.l vdp_pal, r1
  mov.w color_val, r0
  mov.w r0, @r1

halt_loop:
  bra halt_loop
  nop

  .align 32
vdp_pal:
  .dc32 0x0C050000
color_val:
  .dc16 0x03E0         ; Bright green (RGB555)
  .dc16 0x0000
