; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sharp X68000 .xdf spillover boot sector loader (used ONLY when the embedded
; payload exceeds 0xD0000 bytes / 832 KiB RAM window or 1232 KiB floppy).
; Reads the code payload into 0x00010000, reads GRAPHICS.BIN + TONES.BIN from
; @ASSET_CHRN@ into @ARENA_ADDR@ via IOCS _B_READ (#$46, trap #15), records
; the MPA1 table at 0x0000F800, and jumps to 0x00010000.
.68000
.big_endian

.org 0x00002000
boot_entry:
  bra.s start
  nop
  .ascii "MACONDO "
  .dc16 0x0400
  .db 1,1
  .org 0x00002040
start:
  ; 1) Read code payload to 0x00010000
  moveq #0x46,d0
  move.w #0x9070,d1
  move.l #0x03000002,d2
  move.l #@PAYLOAD_BYTES@,d3
  movea.l #0x00010000,a1
  trap #15

  ; 2) Read contiguous GRAPHICS.BIN + TONES.BIN arena into @ARENA_ADDR@
  move.l #@ARENA_BYTES@,d3
  beq.w jump_game
  moveq #0x46,d0
  move.w #0x9070,d1
  move.l #@ASSET_CHRN@,d2
  movea.l #@ARENA_ADDR@,a1
  trap #15

  ; 3) Record MPA1 header at 0x0000F800
  movea.l #0x0000F800,a3
  move.l #0x4D504131,(a3)+       ; 'MPA1'
  clr.l (a3)+                    ; count = 0
  movea.l #@ARENA_ADDR@,a4
  move.l a4,(a3)+                ; arena_start
  move.l a4,d2
  add.l #@ARENA_BYTES@,d2
  move.l d2,(a3)+                ; arena_end

  move.l #@GFX_BYTES@,d1
  beq.s skip_gfx
  lea (gfx_name-$-2,pc),a0
  move.l a4,d0
  jsr (add_entry-$-2,pc)
  adda.l #@GFX_READ_BYTES@,a4
skip_gfx:

  move.l #@TONES_BYTES@,d1
  beq.s jump_game
  lea (tones_name-$-2,pc),a0
  move.l a4,d0
  jsr (add_entry-$-2,pc)

jump_game:
  movea.l #0x00010000,a0
  jmp (a0)

; add_entry(a0 = name, d0 = addr, d1 = size, a3 = entry ptr)
add_entry:
  move.l d0,-(sp)
  move.l d1,-(sp)
  moveq #15,d1
ae_cp:
  move.b (a0)+,d2
  move.b d2,(a3)+
  beq.s ae_pad
  dbra d1,ae_cp
  bra.s ae_meta
ae_pad:
  subq.w #1,d1
  bmi.s ae_meta
ae_z:
  clr.b (a3)+
  dbra d1,ae_z
ae_meta:
  move.l (sp)+,d1
  move.l (sp)+,d0
  move.l d0,(a3)+
  move.l d1,(a3)+
  addq.l #1,(0x0000F804).l
  rts

gfx_name:
  .ascii "GRAPHICS.BIN"
  .db 0
tones_name:
  .ascii "TONES.BIN"
  .db 0
