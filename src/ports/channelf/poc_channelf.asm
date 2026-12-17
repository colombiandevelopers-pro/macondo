; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Fairchild Channel F minimal F8 cartridge PoC (2 KiB @ 0x0800).
; Assembles with naken_asm (.f8).

.f8
.org 0x0800

; Standard Channel F Cartridge Header
  .db 0x55             ; Cartridge magic byte
  .db 0x2B             ; Header byte

start:
  ; Write a visible color strip to Channel F framebuffer (ports 0x20..0x25)
  li 0x00
  out 0x20             ; Clear/latch port 0
  li 0x20              ; X coordinate
  out 0x24
  li 0x18              ; Y coordinate
  out 0x25
  li 0xC0              ; Pixel color (green/blue)
  out 0x21
  li 0x60              ; Write strobe
  out 0x20
  li 0x50
  out 0x20

halt_loop:
  jmp halt_loop
