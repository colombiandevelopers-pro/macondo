; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; TI-99/4A minimal TMS9900 cartridge PoC (8 KiB @ >6000).
; Assembles with naken_asm (.tms9900).

.tms9900
.org 0x6000

; Standard TI-99/4A Cartridge Header
  .db 0xAA, 0x01       ; Valid cartridge, version 1
  .db 0x00, 0x00       ; Number of programs (reserved)
  .dw 0x0000           ; Power-up list
  .dw prog_list        ; Program list
  .dw 0x0000           ; DSR list
  .dw 0x0000           ; Subprogram list

prog_list:
  .dw 0x0000           ; Next program link (none)
  .dw start            ; Entry address
  .db 11               ; Name length
  .ascii "MACONDO POC" ; Program name (even align)
  .align 16

VDPWD equ 0x8C00
VDPWA equ 0x8C02

start:
  limi 0               ; Disable interrupts
  lwpi 0x8300          ; Workspace in 16-bit scratchpad RAM

  ; Set VDP Register 7 (FG/BG color: white on medium blue 0xF4)
  li r0, 0x87F4
  swpb r0
  movb r0, @VDPWA
  swpb r0
  movb r0, @VDPWA

  ; Set VDP Register 1 (Enable display, 16K, Graphics I)
  li r0, 0x81E0
  swpb r0
  movb r0, @VDPWA
  swpb r0
  movb r0, @VDPWA

  ; Fill name table at >0000 with visible pattern
  li r0, 0x4000
  swpb r0
  movb r0, @VDPWA
  swpb r0
  movb r0, @VDPWA

  li r1, 768
  li r2, 0x2A00        ; '*' tile byte in MSB
fill_loop:
  movb r2, @VDPWD
  dec r1
  jne fill_loop

halt_loop:
  jmp halt_loop
