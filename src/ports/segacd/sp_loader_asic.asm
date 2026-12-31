; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sega CD / Mega-CD resident Sub-CPU SP loader with hardware ASIC Mode 7 loop.
; Word RAM layout (Sub-CPU 2M view 0x080000..0x0BFFFF):
;   0x080000..0x08007F : Stamp 0 (blank/transparent)
;   0x080080..0x08807F : STAMPS.BIN (256 x 16x16 4bpp stamps = 32,768 B)
;   0x088200..0x0883FF : Stamp map (16x16 words = 512 B, built at boot)
;   0x088400..0x08D8FF : ASIC image buffer (40x17 tiles = 21,760 B)
;   0x08DA00..0x08DE3F : ASIC trace vector table (136 lines x 8 B)
;   0x08E000..0x0BFFFF : MACONDO.BIN + ASSETS.BIN

.68000
.big_endian
.org 0x6000

sp_header:
  .ascii "MAIN-SUBCPU"
  .db 0
  .dc16 0x0100, 0
  .dc32 0, sp_end-sp_header
  .dc32 sp_entries-sp_header, 0
sp_entries:
  .dc16 sp_init-sp_entries, sp_main-sp_entries, sp_int2-sp_entries, sp_null-sp_entries, 0

sp_init:
  movea.l #0xFF8003, a6
  move.b (a6), d0
  andi.b #0xE2, d0           ; priority mode off, 2M mode
  move.b d0, (a6)
  movea.l #0xFF800F, a4
  move.b #0x49, (a4)         ; 'I' ready for main-CPU
  rts

sp_int2:
  rts

sp_null:
  rts

sp_main:
  movea.l #0xFF800E, a5      ; main -> sub flag
  movea.l #0xFF800F, a4      ; sub -> main flag
  movea.l #0xFF8003, a6      ; memory mode (DMNA/RET)
sp_wait_b:
  cmpi.b #0x42, (a5)         ; wait for 'B'
  bne.s sp_wait_b
  move.b #0, (a4)
  movea.l #0x5F22, a3        ; CD BIOS entry point
  movea.l #sp_drive_parms, a0
  move.w #0x0010, d0         ; DRVINIT
  jsr (a3)
  move.w #0, d1
  move.w #0x0096, d0         ; CDCSETMODE, mode 1
  jsr (a3)

  ; Clear stamp 0 (0x080000..0x08007F)
  movea.l #0x080000, a0
  moveq #31, d0
sp_clr_s0:
  clr.l (a0)+
  dbf d0, sp_clr_s0

  ; Load STAMPS.BIN to 0x080080
  move.l #__STAMPS_SECTORS__, d1
  beq.s sp_no_stamps
  movea.l #0x080080, a0
  move.l #__STAMPS_LBA__, d0
  jsr sp_read_cd
sp_no_stamps:

  ; Build 16x16 stamp map at 0x088200 pointing to stamps 1..256
  movea.l #0x088200, a0
  moveq #1, d0
  move.w #255, d1
sp_build_map:
  move.w d0, (a0)+
  addq.w #1, d0
  dbf d1, sp_build_map

  ; Load MACONDO.BIN to 0x08E000
  movea.l #0x08E000, a0
  move.l #__PAYLOAD_LBA__, d0
  move.l #__PAYLOAD_SECTORS__, d1
  jsr sp_read_cd

  ; Load ASSETS.BIN if present
  move.l #__ASSETS_SECTORS__, d1
  beq.s sp_no_assets
  movea.l #__ASSETS_SUB_ADDR__, a0
  move.l #__ASSETS_LBA__, d0
  jsr sp_read_cd
sp_no_assets:

  movea.l #0xFF800F, a4
  movea.l #0xFF800E, a5
  movea.l #0xFF8003, a6
  move.b #0x4D, (a4)         ; 'M' payload loaded
  move.b #1, (a6)            ; RET = 1, return Word RAM to main-CPU
sp_wait_boot_ack:
  cmpi.b #0x42, (a5)         ; wait until main clears 'B' (acknowledges 'M')
  beq.s sp_wait_boot_ack
  move.b #0x00, (a4)         ; clear 'M' -> ready for '7' commands

; Resident ASIC Mode 7 command loop.
; Main-CPU fills trace vectors at 0x20DA00, sets COMM_MAIN_FLAG='7', sets DMNA=1,
; then spins in Mega Drive RAM until RET==1.
sp_cmd_loop:
  cmpi.b #0x37, (a5)         ; '7' = ASIC Mode 7 render request
  bne.s sp_cmd_loop
sp_wait_wram:
  btst #1, (a6)              ; wait until Sub-CPU owns Word RAM (DMNA == 1)
  beq.s sp_wait_wram

  ; Program Mega-CD ASIC Gate Array registers (0xFF8058..0xFF8066)
  movea.l #0xFF8058, a0
  move.w #0x0000, (a0)       ; 0xFF8058: 16x16 stamps, 256x256 map, repeat OFF (outside = Stamp 0 grass)
  move.w #0x2080, (2,a0)     ; 0xFF805A: Stamp map base (0x08200 >> 2)
  move.w #__ASIC_VCELL__, (4,a0)  ; 0xFF805C: Image buffer VCell size - 1
  move.w #0x2100, (6,a0)     ; 0xFF805E: Image buffer start (0x08400 >> 2)
  move.w #0, (8,a0)          ; 0xFF8060: Image buffer offset (0)
  move.w #__ASIC_HDOT__, (10,a0)  ; 0xFF8062: Horizontal dots
  move.w #__ASIC_VDOT__, (12,a0)  ; 0xFF8064: Vertical dots
  move.w #0x3680, (14,a0)    ; 0xFF8066: Trace vector base (0x0DA00 >> 2) -> START!

sp_wait_asic:
  btst #7, (a0)              ; GRON bit (bit 15 of word = bit 7 of high byte)
  bne.s sp_wait_asic

  move.b #1, (a6)            ; RET = 1, return Word RAM to main-CPU
  move.b #0x44, (a4)         ; 'D' done
sp_wait_ack:
  cmpi.b #0x37, (a5)         ; wait until main clears '7'
  beq.s sp_wait_ack
  move.b #0x00, (a4)         ; ready for next command
  bra.s sp_cmd_loop

; read_cd(a0=buffer, d0=start LBA, d1=sector count)
sp_read_cd:
  movem.l d2-d4/a2-a3, -(sp)
  move.l d0, d2
  move.l d1, d3
  movea.l a0, a2
  subq.l #8, sp
  subq.l #4, sp
sp_retry:
  move.w #0x0089, d0         ; CDCSTOP
  jsr (a3)
  move.l d2, (sp)
  move.l d3, (4,sp)
  movea.l sp, a0
  move.w #0x0020, d0         ; ROMREADN
  jsr (a3)
sp_loop:
  move.w #0x008A, d0         ; CDCSTAT
  jsr (a3)
  bcs.s sp_loop
  movea.l #0xFF8004, a0
  move.w (a0), d0
  andi.w #0xF8FF, d0
  ori.w #0x0300, d0          ; CDC mode destination = sub-CPU
  move.w d0, (a0)
sp_wait_ready:
  move.w #0x008B, d0         ; CDCREAD
  jsr (a3)
  bcs.s sp_wait_ready
  movea.l a2, a0
  lea (8,sp), a1
  move.w #0x008C, d0         ; CDCTRN
  jsr (a3)
  bcs.s sp_retry
  move.w #0x008D, d0         ; CDCACK
  jsr (a3)
  addq.l #1, d2
  lea (2048,a2), a2
  subq.l #1, d3
  bne.s sp_loop
  addq.l #8, sp
  addq.l #4, sp
  movem.l (sp)+, d2-d4/a2-a3
  rts

sp_drive_parms:
  .db 0x01, 0xFF, 0, 0
sp_end:
