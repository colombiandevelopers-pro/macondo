; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - Intellivision boot/display kernel (CP1610).
; Header and vblank pattern follow the documented cartridge format;
; no exec/GROM ROM bytes are included.

.cp1610

.define BIDECLE(a) .dw a & 0xff, a >> 8

.org 0x57ff
.dw 0x0000

.org 0x5000
rom_header:
  .dw zero           ; MOB picture base
  .dw zero           ; process table
  .dw main           ; program start
  .dw zero           ; background picture base
  .dw ones           ; GRAM pictures
  .dw title          ; cartridge title
  .dw 0x03c0         ; flags
zero:
  .dw 0, 0, ones
ones:
  .dw 0, 7, 3, 5, 6
title:
  .dw 107, 'N', 'A', 'N', 'O', 0

main:
  mvii #vblank, r0
  mvo r0, 0x100
  swap r0
  mvo r0, 0x101
  eis

  ; "NANO" on the backtab, row 5, columns 8..11
  mvii #(0x200 + 5 * 20 + 8), r1
  mvii #((0x21 + 13) << 3) | 7, r0     ; N
  mvo@ r0, r1
  mvii #(0x21 << 3) | 7, r0            ; A
  mvo@ r0, r1
  mvii #((0x21 + 13) << 3) | 7, r0     ; N
  mvo@ r0, r1
  mvii #((0x21 + 14) << 3) | 7, r0     ; O
  mvo@ r0, r1

  ; a moving block on row 10
  mvii #0, r2
move_loop:
  mvii #(0x200 + 10 * 20), r1
  addr r2, r1
  mvii #((0x21 + 14) << 3) | 4, r0     ; O in green
  mvo@ r0, r1
  incr r2
  andi #15, r2
  b move_loop

vblank:
  mvii #1, r0
  mvo r0, 0x0020
  mvii #1, r0
  mvo r0, 0x0102
  jr r5
