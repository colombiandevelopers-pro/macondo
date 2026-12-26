; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Atari ST .st spillover boot sector loader (used ONLY when the embedded
; payload exceeds 0x6B000 bytes). Reads payload from track 0 side 1 sector 1
; into 0x00010000 via XBIOS Floprd, allocates an asset buffer via GEMDOS
; Malloc, reads trailing GRAPHICS.BIN / TONES.BIN sectors into it, writes
; the MPA1 table at 0x0000F800, and jumps to 0x00010000.
; Fits well inside 510 bytes (checksum written by build_phase1_ports.py).
.68000
.big_endian

.org 0
  bra.s boot_start
  nop

.org 0x3E
boot_start:
  move #0x2000,sr
  moveq #0,d5                ; track = 0
  moveq #1,d6                ; side = 1
  moveq #1,d3                ; sector = 1 (1..9)

  ; 1) Load code payload to 0x00010000
  movea.l #0x00010000,a4
  move.w #@PAYLOAD_SECTORS@,d7
  jsr (read_sectors-$-2,pc)

  ; 2) Allocate arena via GEMDOS Malloc(@ARENA_BYTES@)
  move.l #@ARENA_BYTES@,-(sp)
  move.w #0x48,-(sp)
  trap #1
  addq.l #6,sp
  tst.l d0
  beq.s jump_game
  movea.l d0,a4              ; a4 = arena write cursor
  movea.l #0x0000F800,a3
  move.l #0x4D504131,(a3)+   ; 'MPA1'
  clr.l (a3)+                ; count = 0
  move.l a4,(a3)+            ; arena_start
  move.l a4,d2
  add.l #@ARENA_BYTES@,d2
  move.l d2,(a3)+            ; arena_end (a3 = 0x0000F810)

  ; Load GRAPHICS.BIN
  move.w #@GFX_SECTORS@,d7
  beq.s skip_gfx
  move.l a4,-(sp)
  jsr (read_sectors-$-2,pc)
  move.l (sp)+,d0
  lea (gfx_name-$-2,pc),a0
  move.l #@GFX_BYTES@,d1
  jsr (add_entry-$-2,pc)
skip_gfx:

  ; Load TONES.BIN
  move.w #@TONES_SECTORS@,d7
  beq.s jump_game
  move.l a4,-(sp)
  jsr (read_sectors-$-2,pc)
  move.l (sp)+,d0
  lea (tones_name-$-2,pc),a0
  move.l #@TONES_BYTES@,d1
  jsr (add_entry-$-2,pc)

jump_game:
  movea.l #0x00010000,a0
  jmp (a0)

; read_sectors(d7 = count, a4 = dst, d5/d6/d3 = trk/side/sec)
read_sectors:
  tst.w d7
  beq.s rs_done
  moveq #10,d4
  sub.w d3,d4                ; remaining sectors on this track-side (1..9)
  cmp.w d4,d7
  bge.s rs_cnt_ok
  move.w d7,d4
rs_cnt_ok:
  movem.l d3/d5-d7,-(sp)
  move.w d4,-(sp)            ; count
  move.w d6,-(sp)            ; side
  move.w d5,-(sp)            ; track
  move.w d3,-(sp)            ; start sector
  clr.w -(sp)                ; drive A
  clr.l -(sp)                ; filler
  move.l a4,-(sp)            ; buf
  move.w #8,-(sp)            ; XBIOS Floprd
  trap #14
  lea (20,sp),sp
  movem.l (sp)+,d3/d5-d7
  move.w d4,d0
  lsl.w #8,d0
  add.w d0,d0
  ext.l d0
  adda.l d0,a4
  sub.w d4,d7
  add.w d4,d3
  cmpi.w #10,d3
  blt.s read_sectors
  moveq #1,d3
  tst.w d6
  beq.s rs_s0
  moveq #0,d6
  addq.w #1,d5
  bra.s read_sectors
rs_s0:
  moveq #1,d6
  bra.s read_sectors
rs_done:
  rts

; add_entry(a0 = name, d0 = addr, d1 = size, a3 = entry ptr)
add_entry:
  moveq #15,d2
ae_cp:
  move.b (a0)+,d4
  move.b d4,(a3)+
  beq.s ae_pad
  dbra d2,ae_cp
  bra.s ae_meta
ae_pad:
  subq.w #1,d2
  bmi.s ae_meta
ae_z:
  clr.b (a3)+
  dbra d2,ae_z
ae_meta:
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
