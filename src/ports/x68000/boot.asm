; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sharp X68000 .xdf boot sector loader. The IPL loads this 1024-byte sector at
; $002000 and jumps to it; the loader reads @PAYLOAD_BYTES@ bytes from the
; second sector using IOCS _B_READ (#$46, trap #15), then jumps to $00010000.
.68000
.big_endian

.org 0x00002000
boot_entry:
  bra.s start
  nop
  .ascii "MACONDO "
  .dc16 0x0400
  .db 1,1
  .org 0x00002040
start:
  moveq #0x46,d0
  move.w #0x9070,d1
  move.l #0x03000002,d2
  move.l #@PAYLOAD_BYTES@,d3
  movea.l #0x00010000,a1
  trap #15
  movea.l #0x00010000,a0
  jmp (a0)
