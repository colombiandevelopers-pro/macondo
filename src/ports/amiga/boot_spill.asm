; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Amiga .adf spillover bootblock loader (used ONLY when the embedded payload
; exceeds the 440 KiB Chip RAM / 880 KiB single-block budget).
; Reads the code payload into 0x00010000, allocates Fast/Public RAM for
; GRAPHICS.BIN and TONES.BIN via ExecBase->AllocMem, loads them from the
; trailing sectors of the same ADF via trackdisk.device, records the MPA1
; table at 0x0007F800 (matching src/ports/amiga/backend.c), then jumps.
.68000
.big_endian

.org 0
  .ascii "DOS"
  .db 0
  .dc32 0
  .dc32 880
boot_entry:
  lea (io-$-2,pc),a2
  moveq #0,d0
  moveq #19,d1
zeroio:
  move.l d0,(a2)+
  dbra d1,zeroio
  lea (port-$-2,pc),a3
  move.w #0x0400,(8,a3)          ; ln_Type = NT_MSGPORT
  move.b #2,(14,a3)              ; mp_Flags = PA_IGNORE
  lea (20,a3),a4
  lea (4,a4),a5
  move.l a5,(a4)
  move.l d0,(4,a4)
  move.l a4,(8,a4)
  lea (io-$-2,pc),a2
  move.l a3,(14,a2)              ; mn_ReplyPort
  move.w #48,(18,a2)             ; mn_Length
  movea.l (4),a6                 ; ExecBase
  lea (devname-$-2,pc),a0
  lea (io-$-2,pc),a1
  moveq #0,d0
  moveq #0,d1
  jsr (-444,a6)                  ; OpenDevice("trackdisk.device", 0, io, 0)

  ; 1) Read code payload into 0x00010000
  move.l #1024,d0
  move.l #@PAYLOAD_BYTES@,d1
  movea.l #0x00010000,a0
  jsr (read_td-$-2,pc)

  ; 2) Place arena cleanly at top of Chip RAM right below the 0x0007F000 stack
  ;    (verified against __bss_end in build_phase3_ports.py) so trackdisk DMA
  ;    always writes to real Chip RAM on every Amiga model (A500/A500+/A1200).
  move.l #0x0007E000,d0
  sub.l #@ARENA_BYTES@,d0
  movea.l d0,a4                  ; a4 = arena base
  movea.l #0x0007F800,a3
  move.l #0x4D504131,(a3)+       ; 'MPA1'
  clr.l (a3)+                    ; count = 0
  move.l a4,(a3)+                ; arena_start
  move.l a4,d2
  add.l #@ARENA_BYTES@,d2
  move.l d2,(a3)+                ; arena_end (a3 = 0x0007F810)

  ; Single trackdisk read for contiguous GRAPHICS.BIN + TONES.BIN arena
  move.l #@GFX_DISK_OFF@,d0
  move.l #@ARENA_BYTES@,d1
  movea.l a4,a0
  jsr (read_td-$-2,pc)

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

; read_td(d0 = disk_off, d1 = length, a0 = dst)
read_td:
  lea (port-$-2,pc),a5
  lea (20,a5),a1
  lea (4,a1),a2
  move.l a2,(a1)                 ; lh_Head = &lh_Tail
  clr.l (4,a1)                   ; lh_Tail = NULL
  move.l a1,(8,a1)               ; lh_TailPred = &lh_Head
  lea (io-$-2,pc),a2
  clr.b (8,a2)                   ; ln_Type = 0
  move.w #2,(28,a2)              ; CMD_READ
  move.l d1,(36,a2)              ; io_Length
  move.l a0,(40,a2)              ; io_Data
  move.l d0,(44,a2)              ; io_Offset
  movea.l (4),a6
  movea.l a2,a1
  jsr (-462,a6)                  ; SendIO(io)
poll_reply:
  lea (io-$-2,pc),a2
  cmpi.b #7,(8,a2)               ; NT_REPLYMSG
  bne.s poll_reply
  rts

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
  addq.l #1,(0x0007F804).l
  rts

devname:
  .ascii "trackdisk.device"
  .db 0
gfx_name:
  .ascii "GRAPHICS.BIN"
  .db 0
tones_name:
  .ascii "TONES.BIN"
  .db 0
  .align 16
io:
  .db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
port:
  .db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
