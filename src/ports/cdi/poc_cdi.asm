; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Philips CD-i (68000/68070) minimal big-endian PoC module.
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000000

  ; CD-RTOS OS-9 module header magic (0x4AFC)
  .dc16 0x4AFC
  .dc16 0x0001           ; Revision
  .dc32 0x00000040       ; Module size
  .dc32 name_str         ; Name offset
  .dc16 0x0101           ; Type/Lang (Program/68k)
  .dc16 0x8001           ; Attr/Rev
  .dc32 0x00000000       ; Edition
  .dc32 start            ; Execution offset

start:
  moveq #0, d0
halt_loop:
  bra.s halt_loop

name_str:
  .ascii "macondo_cdi"
  .db 0x00
