; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Magnavox Odyssey 2 / Philips Videopac minimal Intel 8048 cartridge PoC (2 KiB @ 0x0400).
; Assembles with naken_asm (.8048).

.8048
.org 0x0400

; Standard Odyssey 2 BIOS entry vectors at 0x0400
  jmp start            ; 0x0400: Reset / game start
  jmp irq_nop          ; 0x0402: External IRQ
  jmp irq_nop          ; 0x0404: Timer/counter IRQ
  jmp irq_nop          ; 0x0406: VSync IRQ
  jmp irq_nop          ; 0x0408: Sound IRQ

irq_nop:
  retr

start:
  dis i
  dis tcnti
  ; Enable VDC access via P1 (clear bit 3, set bit 4)
  in a, p1
  anl a, #0xF7
  orl a, #0x10
  outl p1, a

  ; Write background color (blue/cyan) to VDC register 0xA3
  mov r0, #0xA3
  mov a, #0x24
  movx @r0, a

  ; Enable grid/display in VDC control register 0xA0
  mov r0, #0xA0
  mov a, #0x20
  movx @r0, a

halt_loop:
  jmp halt_loop
