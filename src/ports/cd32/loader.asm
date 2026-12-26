; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Amiga CD32 loader. AmigaDOS runs this hunk executable from
; S/STARTUP-SEQUENCE on the CD. Before shutting down the OS, it uses
; dos.library to read GRAPHICS.BIN and TONES.BIN from the CD into an
; AllocMem() buffer (recording an MPA1 table at 0x0007F800) so the
; executable hunk carries no embedded asset data. Assembles with naken_asm.
.68000
.big_endian
.org 0
start:
  movea.l (4),a6                  ; SysBase
  ; Allocate one contiguous buffer for preloaded CD assets (if any).
  move.l #@ARENA_BYTES@,d0
  beq.s no_assets
  moveq #1,d1                     ; MEMF_PUBLIC
  jsr (-198,a6)                   ; AllocMem(size, MEMF_PUBLIC)
  tst.l d0
  beq.s no_assets
  movea.l d0,a4                   ; a4 = arena base
  movea.l d0,a5                   ; a5 = write cursor
  ; Record MPA1 header at 0x0007F800: magic, count, arena_start, arena_end.
  movea.l #0x0007F800,a3
  move.l #0x4D504131,(a3)+        ; 'MPA1'
  clr.l (a3)+                     ; count = 0
  move.l a4,(a3)+                 ; arena_start
  move.l a4,d0
  add.l #@ARENA_BYTES@,d0
  move.l d0,(a3)+                 ; arena_end (a3 now = 0x0007F810)
  ; Open dos.library
  lea (dos_name-$-2,pc),a1
  moveq #0,d0
  jsr (-552,a6)                   ; OpenLibrary("dos.library", 0)
  tst.l d0
  beq.s no_assets
  movea.l d0,a2                   ; a2 = DOSBase
  ; Load GRAPHICS.BIN if @GFX_BYTES@ > 0
  move.l #@GFX_BYTES@,d4
  beq.s skip_gfx
  lea (gfx_name-$-2,pc),a0
  jsr (load_asset-$-2,pc)
skip_gfx:
  ; Load TONES.BIN if @TONES_BYTES@ > 0
  move.l #@TONES_BYTES@,d4
  beq.s skip_tones
  lea (tones_name-$-2,pc),a0
  jsr (load_asset-$-2,pc)
skip_tones:
  movea.l a2,a1
  jsr (-414,a6)                   ; CloseLibrary(DOSBase)
no_assets:
  jsr (-150,a6)                   ; SuperState(): continue in supervisor mode
  .dc16 0x46FC,0x2700             ; move #0x2700,sr
  move.w #0x7FFF,(0x00DFF09A).l   ; INTENA: all off
  move.w #0x7FFF,(0x00DFF09C).l   ; INTREQ: clear
  move.w #0x7FFF,(0x00DFF096).l   ; DMACON: all off
  clr.l (0x00B80008).l            ; CDINTENA = 0
  clr.l (0x00B80024).l            ; CDFLAGS = 0
  clr.w (0x00B80020).l            ; CDPBX = 0
  lea (payload-$-2,pc),a0         ; a0 = payload source
  move.l #@PAYLOAD_BYTES@,d0      ; d0 = payload length (multiple of 4)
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
  moveq #9,d1
  .dc16 0x4E7B,0x1002             ; movec d1,cacr
  jmp (a2)

; load_asset(a0 = NUL-terminated name, d4 = byte count, a2 = DOSBase, a5 = dst, a3 = entry ptr)
load_asset:
  movem.l d2-d5/a0/a6,-(sp)
  movea.l a2,a6                   ; DOSBase
  move.l a0,d1                    ; filename
  move.l #1005,d2                 ; MODE_OLDFILE
  jsr (-30,a6)                    ; Open(name, MODE_OLDFILE)
  tst.l d0
  beq.s la_done
  move.l d0,d5                    ; fh
  move.l d5,d1
  move.l a5,d2                    ; buf
  move.l d4,d3                    ; len
  jsr (-42,a6)                    ; Read(fh, buf, len)
  move.l d0,-(sp)                 ; save bytes read
  move.l d5,d1
  jsr (-36,a6)                    ; Close(fh)
  move.l (sp)+,d0
  cmp.l d4,d0
  bne.s la_done
  ; Copy up to 16 bytes of filename into entry
  movea.l (16,sp),a0              ; restore original a0
  moveq #15,d1
la_cp:
  move.b (a0)+,d2
  move.b d2,(a3)+
  beq.s la_pad
  dbra d1,la_cp
  bra.s la_meta
la_pad:
  subq.w #1,d1
  bmi.s la_meta
la_z:
  clr.b (a3)+
  dbra d1,la_z
la_meta:
  move.l a5,(a3)+                 ; entry.addr
  move.l d4,(a3)+                 ; entry.size
  addq.l #1,(0x0007F804).l        ; count++
  move.l d4,d0
  addi.l #15,d0
  andi.l #0xFFFFFFF0,d0
  adda.l d0,a5                    ; advance 16-byte aligned cursor
la_done:
  movem.l (sp)+,d2-d5/a0/a6
  rts

dos_name:
  .ascii "dos.library"
  .db 0
gfx_name:
  .ascii "GRAPHICS.BIN"
  .db 0
tones_name:
  .ascii "TONES.BIN"
  .db 0
  .align 32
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
  .dc16 0x4E7B,0x1002             ; movec d1,cacr
  movea.l #0x00010000,a0
  jmp (a0)
tramp_end:
payload:
