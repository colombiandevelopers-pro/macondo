; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Neo Geo CD (68000) minimal PRG.PRG PoC.
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000000

  ; Standard 68000 vector / Neo Geo header stub
  .dc32 0x0010F300     ; Initial SP
  .dc32 start          ; Initial PC
  .org 0x000100
  .ascii "NEO-GEO"
  .db 0x00
  .dc16 0x1234         ; NGH number
  .dc32 0x00001000     ; Program size

  .org 0x000200
start:
  ; Write bright color to Neo Geo backdrop palette ($401FFE) & kick watchdog ($300001)
  movea.l #0x00401FFE, a0
  move.w #0x03E0, (a0)
  movea.l #0x00300001, a1
loop:
  move.b #0x00, (a1)
  bra.s loop
