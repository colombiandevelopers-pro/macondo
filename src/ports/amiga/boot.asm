; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Amiga .adf bootblock loader. Kickstart loads this 1024-byte bootblock in
; user mode; the loader opens trackdisk.device, reads @PAYLOAD_BYTES@ bytes
; from byte offset 1024 (sector 2) into chip RAM at 0x00010000, waits for the
; reply message and jumps to the native payload. Position independent except
; for the fixed payload address. Assembles with naken_asm (.68000).
.68000
.big_endian

.org 0
  .ascii "DOS"
  .db 0
  .dc32 0
  .dc32 880
boot_entry:
  ; Zero IOStdReq (48 bytes) and MsgPort (32 bytes).
  lea (io-$-2,pc),a2
  moveq #0,d0
  moveq #19,d1
zeroio:
  move.l d0,(a2)+
  dbra d1,zeroio
  ; Initialise a private MsgPort with PA_IGNORE: the reply is queued on
  ; mp_MsgList and polled through io_Message.mn_Node.ln_Type, so no task
  ; signal allocation is required in the bootblock environment.
  lea (port-$-2,pc),a3
  move.w #0x0400,(8,a3)          ; ln_Type = NT_MSGPORT, ln_Pri = 0
  move.b #2,(14,a3)              ; mp_Flags = PA_IGNORE
  lea (20,a3),a4                 ; &mp_MsgList
  lea (4,a4),a5                  ; &lh_Tail
  move.l a5,(a4)                 ; lh_Head = &lh_Tail
  move.l d0,(4,a4)               ; lh_Tail = NULL
  move.l a4,(8,a4)               ; lh_TailPred = &lh_Head
  lea (io-$-2,pc),a2
  move.l a3,(14,a2)              ; io_Message.mn_ReplyPort
  move.w #48,(18,a2)             ; io_Message.mn_Length
  ; OpenDevice("trackdisk.device", 0, io, 0)
  ; OpenDevice(devName A0, unit D0, iORequest A1, flags D1)
  movea.l (4),a6                 ; ExecBase
  lea (dosname-$-2,pc),a0
  lea (io-$-2,pc),a1
  moveq #0,d0
  moveq #0,d1
  jsr (-444,a6)
  ; Setup CMD_READ of the whole payload rounded up to sectors.
  lea (io-$-2,pc),a2
  move.w #2,(28,a2)              ; io_Command = CMD_READ
  move.l #@PAYLOAD_BYTES@,(36,a2) ; io_Length
  move.l #0x00010000,(40,a2)     ; io_Data
  move.l #1024,(44,a2)           ; io_Offset (after the 2 bootblock sectors)
  ; SendIO(io) and poll until ReplyMsg sets ln_Type to NT_REPLYMSG (7).
  movea.l (4),a6
  lea (io-$-2,pc),a1
  jsr (-462,a6)
poll_reply:
  lea (io-$-2,pc),a2
  moveq #0,d0
  move.b (8,a2),d0
  moveq #7,d1
  cmp.b d1,d0
  bne.s poll_reply
  ; Jump to the loaded payload at 0x00010000.
  movea.l #0x00010000,a0
  jmp (a0)
dosname:
  .ascii "trackdisk.device"
  .db 0
  .db 0
io:
  .db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
port:
  .db 0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
