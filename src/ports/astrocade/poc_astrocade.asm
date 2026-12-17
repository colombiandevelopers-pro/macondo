; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Bally Astrocade minimal Z80 cartridge PoC (8 KiB @ 0x2000).
; Assembles with naken_asm (.z80).

.z80
.org 0x2000

; Standard Bally Astrocade Cartridge Header
  .db 0x55             ; Sentinel byte (0x55 = valid cartridge)
  .dw menu_str         ; Pointer to menu title string (or 0)
  .dw start            ; Entry vector

menu_str:
  .ascii "MACONDO"
  .db 0x00

start:
  di
  ld sp, 0x4FFF

  ; Set Astrocade color registers (ports 0x00..0x07)
  ld a, 0x4E           ; Bright cyan/blue palette entry
  out (0x00), a
  ld a, 0xC7           ; Warm gold/red accent
  out (0x01), a
  ld a, 0x24
  out (0x02), a
  ld a, 0x07
  out (0x03), a

  ; Horizontal color boundary = 80 (port 0x09)
  ld a, 80
  out (0x09), a

  ; Fill screen RAM (0x4000..0x4FA0) with visible stripes
  ld hl, 0x4000
  ld bc, 0x0FA0
  ld a, 0x55
fill_loop:
  ld (hl), a
  inc hl
  dec bc
  ld d, a
  ld a, b
  or c
  ld a, d
  jr nz, fill_loop

halt_loop:
  jr halt_loop
