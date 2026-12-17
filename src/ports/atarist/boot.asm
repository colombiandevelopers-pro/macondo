; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Atari ST .st boot sector loader. TOS calls this sector in supervisor mode;
; the loader reads @PAYLOAD_SECTORS@ sectors starting at track 0 side 1 sector 1
; (LBA 9) into 0x00010000 using XBIOS Floprd, then jumps to the payload.
; Assembles with naken_asm (.68000); position independent except fixed payload.
.68000
.big_endian

.org 0
  bra.s boot_start
  nop

.org 0x3E
boot_start:
  move #0x2000,sr           ; supervisor, interrupts enabled for TOS Floprd
  movea.l #0x00010000,a4    ; destination buffer
  move.w #@PAYLOAD_SECTORS@,d7
  move.w #0,d5              ; track
  move.w #1,d6              ; side (first payload track-side is track 0 side 1)
read_loop:
  tst.w d7
  beq.w done_reading
  move.w #9,d4              ; sectors per track-side
  cmp.w d4,d7
  bge.s count_ok
  move.w d7,d4
count_ok:
  ; XBIOS Floprd(buf, filler, dev, sector, track, side, count)
  move.w d4,-(a7)
  move.w d6,-(a7)
  move.w d5,-(a7)
  move.w #1,-(a7)
  move.w #0,-(a7)
  move.l #0,-(a7)
  move.l a4,-(a7)
  move.w #8,-(a7)
  trap #14
  addq.l #8,a7
  addq.l #8,a7
  addq.l #4,a7
  ; buffer += count * 512
  clr.l d0
  move.w d4,d0
  lsl.w #8,d0
  add.w d0,d0
  ext.l d0
  add.l d0,a4
  sub.w d4,d7
  ; next track-side: side 1 -> (next track, side 0), side 0 -> (same track, side 1)
  tst.w d6
  beq.s was_side0
  move.w #0,d6
  addq.w #1,d5
  bra.s read_loop
was_side0:
  move.w #1,d6
  bra.s read_loop
done_reading:
  movea.l #0x00010000,a0
  jmp (a0)
