; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Amiga CD32 loader. AmigaDOS runs this hunk executable from
; S/STARTUP-SEQUENCE on the CD. The native Amiga payload (linked at
; 0x00010000, see src/ports/amiga/link.ld) is appended right after this code.
; The loader enters supervisor mode with exec SuperState() while the OS is
; still intact, turns off interrupts and DMA, copies a small memmove
; trampoline to a safe address outside the payload window and the loaded
; hunk; the trampoline moves the payload to 0x00010000, clears the 68EC020
; instruction cache (stale OS code otherwise survives the copy) and jumps to
; the payload. The OS is never resumed. Assembles with naken_asm (.68000;
; the single 68020 MOVEC is emitted as data words).
.68000
.big_endian
.org 0
start:
  movea.l (4),a6
  jsr (-150,a6)                   ; SuperState(): continue in supervisor mode
  .dc16 0x46FC,0x2700             ; move #0x2700,sr
  move.w #0x7FFF,(0x00DFF09A).l   ; INTENA: all off
  move.w #0x7FFF,(0x00DFF09C).l   ; INTREQ: clear
  move.w #0x7FFF,(0x00DFF096).l   ; DMACON: all off
  ; Akiko CD DMA (sector, subcode, command buffers) ignores DMACON and keeps
  ; writing into cd.device buffers in chip RAM, which may lie inside the
  ; payload window: disable its interrupts and every DMA flag.
  clr.l (0x00B80008).l            ; CDINTENA = 0
  clr.l (0x00B80024).l            ; CDFLAGS = 0 (SUBCODE/TXD/RXD/PBX/ENABLE)
  clr.w (0x00B80020).l            ; CDPBX: no sector buffers armed
  lea (payload-$-2,pc),a0         ; a0 = payload source
  move.l #@PAYLOAD_BYTES@,d0      ; d0 = payload length (multiple of 4)
  ; Trampoline destination: 0x001F0000 (top of the 2 MiB chip RAM) unless
  ; the hunk itself sits there, then 0x00008000.
  ; Use 0x001F0000 when the source [a0, a0+d0) ends below it or starts
  ; above its 256-byte window, otherwise 0x00008000.
  movea.l #0x001F0000,a2
  move.l a0,d2
  add.l d0,d2
  cmpi.l #0x001F0000,d2
  bls.s have_tramp
  cmpa.l #0x001F0100,a0
  bcc.s have_tramp
  movea.l #0x00008000,a2
have_tramp:
  lea (tramp-$-2,pc),a1
  movea.l a2,a3
  moveq #((tramp_end-tramp)/2)-1,d1
copy_tramp:
  move.w (a1)+,(a3)+
  dbra d1,copy_tramp
  moveq #9,d1                     ; CACR: enable + clear instruction cache
  .dc16 0x4E7B,0x1002             ; movec d1,cacr
  jmp (a2)
; Position-independent memmove(0x10000, a0, d0) followed by a jump.
tramp:
  movea.l #0x00010000,a1
  lsr.l #2,d0
  subq.l #1,d0
  cmpa.l a1,a0
  bcs.s backward
forward:
  move.l (a0)+,(a1)+
  subq.l #1,d0
  bpl.s forward
  bra.s go
backward:
  move.l d0,d1
  addq.l #1,d1
  lsl.l #2,d1
  adda.l d1,a0
  adda.l d1,a1
back_loop:
  move.l -(a0),-(a1)
  subq.l #1,d0
  bpl.s back_loop
go:
  moveq #9,d1
  .dc16 0x4E7B,0x1002             ; movec d1,cacr (flush before entering)
  movea.l #0x00010000,a0
  jmp (a0)
tramp_end:
payload:
