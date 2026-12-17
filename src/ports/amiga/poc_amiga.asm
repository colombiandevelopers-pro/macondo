; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Amiga / AGA (68000) minimal bootblock PoC for .adf (880 KiB).
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000000

  .ascii "DOS"
  .db 0x00             ; DOS\0 OFS bootblock magic
  .dc32 0x00000000     ; Bootblock checksum (patched by build_phase3_ports.py)
  .dc32 880            ; Rootblock (880 for DD ADF)

boot_entry:
  ; Set COLOR00 ($DFF180) to bright cyan-blue and loop
  movea.l #0x00DFF180, a0
  move.w #0x026E, (a0)
halt_loop:
  move.w #0x026E, (a0)
  bra.s halt_loop
