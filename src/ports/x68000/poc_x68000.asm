; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sharp X68000 (68000) minimal bootable .xdf floppy boot sector PoC.
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000000

  ; X68000 IPL jumps to +0x0000 (or +0x0040 after BPB); start with BRA.S
  bra.s start
  nop
  .ascii "MACONDO "    ; OEM name (8 bytes)
  .dc16 0x0400         ; 1024 bytes/sector (BE)
  .db 0x01, 0x01       ; sectors/cluster, reserved

  .org 0x000040
start:
  ; Write bright color to X68000 Text Palette 0 (0xE82200)
  movea.l #0x00E82200, a0
  move.w #0x07C0, (a0) ; Bright green/cyan GRB
halt_loop:
  bra.s halt_loop
