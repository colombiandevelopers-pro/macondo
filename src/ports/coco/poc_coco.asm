; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; TRS-80 CoCo (6809) minimal Program Pak cartridge PoC (8 KiB @ 0xC000).
; Assembles with naken_asm (.6809).

.6809
.org 0xC000

start:
  orcc #0x50           ; Disable IRQ/FIRQ
  ldx #0x0400          ; CoCo default text screen RAM
  lda #0x6A            ; Visible green block character
  ldb #0x00            ; 256 bytes
fill_loop:
  sta ,x+
  decb
  bne fill_loop

halt_loop:
  bra halt_loop
