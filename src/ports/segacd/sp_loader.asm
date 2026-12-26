; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sega CD / Mega-CD sub-CPU SP loader (loaded at PRG-RAM 0x6000 from disc
; offset 0x1000). The builder substitutes __PAYLOAD_LBA__ and
; __PAYLOAD_SECTORS__ for the native game payload stored in the ISO9660 image.
; The SP reads that payload into Word RAM (sub-CPU view 0x080000) through the
; licensed CD BIOS calls and returns Word RAM to the main-CPU.

.68000
.big_endian
.org 0x6000

sp_header:
  .ascii "MAIN-SUBCPU"
  .db 0
  .dc16 0x0100, 0            ; version, type
  .dc32 0, sp_end-sp_header  ; link module pointer, module size
  .dc32 sp_entries-sp_header, 0 ; entry table offset, work RAM size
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

; Called with JSR by the sub-CPU BIOS level-2 handler: must return with RTS.
sp_int2:
  rts

sp_null:
  rts

sp_main:
  movea.l #0xFF800E, a5
  movea.l #0xFF800F, a4
  movea.l #0xFF8003, a6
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
  movea.l #0x080000, a0      ; Word RAM (sub-CPU 2M mode view)
  move.l #__PAYLOAD_LBA__, d0
  move.l #__PAYLOAD_SECTORS__, d1
  jsr sp_read_cd
  move.l #__ASSETS_SECTORS__, d1
  beq.s sp_no_assets
  movea.l #__ASSETS_SUB_ADDR__, a0
  move.l #__ASSETS_LBA__, d0
  jsr sp_read_cd
sp_no_assets:
  movea.l #0xFF800F, a4
  movea.l #0xFF8003, a6
  move.b #0x4D, (a4)         ; 'M' payload loaded
  move.b #1, (a6)            ; RET = 1, return Word RAM to main-CPU
sp_halt:
  bra.s sp_halt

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
