; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Atari ST / STE (68000) bootable .st floppy bootsector PoC.
; Assembles with naken_asm (.68000).

.68000
.big_endian
.org 0x000000

  bra.s boot_start
  .ascii "MACOST"      ; OEM
  .db 0x00, 0x00, 0x00 ; Serial
  .dc16 0x0002         ; 512 bytes/sector (LE in BPB, patched if needed)

  .org 0x00003E
boot_start:
  ; Set Shifter COLOR0 ($FFFF8240) to bright cyan/blue and loop
  movea.l #0xFFFF8240, a0
  move.w #0x0057, (a0)
halt_loop:
  move.w #0x0057, (a0)
  bra.s halt_loop
