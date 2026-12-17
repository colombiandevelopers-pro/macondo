; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sega CD / Mega-CD (68000) Initial Program (IP) PoC @ 0x0200.
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000200

ip_start:
  ; Minimal Sega CD IP loop (BIOS jumps to 0xFF0000 / IP entry after security)
  moveq #0, d0
halt_loop:
  bra.s halt_loop
