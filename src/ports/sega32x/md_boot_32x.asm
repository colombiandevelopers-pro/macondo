; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sega 32X combined 68000 boot ROM header + joypad server (0x000000..0x0005FF).
; The SH-2 Dual CPU binary is concatenated at ROM offset 0x020000 (0x02020000 SH-2 view).

.68000
.big_endian
.org 0x000000

  .dc32 0x00FFFE00          ; 0x000: Initial SP
  .dc32 md_start            ; 0x004: Initial PC
  .dc32 md_rte, md_rte, md_rte, md_rte, md_rte, md_rte
  .dc32 md_rte, md_rte, md_rte, md_rte, md_rte, md_rte, md_rte, md_rte
  .dc32 md_rte, md_rte, md_rte, md_rte, md_rte, md_rte, md_rte, md_rte
  .dc32 md_rte, md_rte, md_rte, md_rte, md_rte, md_rte, md_rte, md_rte

  .org 0x000100
  .ascii "SEGA 32X        "
  .ascii "(C)MACONDO 2026 "
  .ascii "MACONDO 32X SH2 MODE7                           "
  .ascii "MACONDO 32X SH2 MODE7                           "
  .ascii "GM 00000000-00"
  .dc16 0x0000              ; Checksum (patched by builder)
  .ascii "J               "
  .dc32 0x00000000          ; ROM start
  .dc32 0x0007FFFF          ; ROM end (patched by builder)
  .dc32 0x00FF0000          ; RAM start
  .dc32 0x00FFFFFF          ; RAM end
  .org 0x0001F0
  .ascii "JUE             "

  .org 0x0003C0
  ; MARS header (read by 32X SH-2 boot ROM / PicoDrive)
  .ascii "MACONDO 32X     " ; 0x3C0: Module name (16 B)
  .dc32 0x00000000          ; 0x3D0: Version
  .dc32 0x00020000          ; 0x3D4: Source offset in ROM
  .dc32 0x00000000          ; 0x3D8: Dest offset (0 = execute from ROM)
  .dc32 0x00000000          ; 0x3DC: Copy size (0 = execute from ROM)
  .dc32 0x02020000          ; 0x3E0: Master SH-2 start PC
  .dc32 0x02020020          ; 0x3E4: Slave SH-2 start PC
  .dc32 0x00000000          ; 0x3E8: Master SH-2 VBR
  .dc32 0x00000000          ; 0x3EC: Slave SH-2 VBR

  .org 0x000400
md_rte:
  rte

md_start:
  move #0x2700, sr
  ; Disable TMSS / enable Genesis joypad port
  movea.l #0xA10001, a2
  move.b  (a2), d0
  andi.b  #0x0F, d0
  beq.s   md_no_tmss
  movea.l #0xA14000, a0
  move.l  #0x53454741, (a0) ; 'SEGA'
md_no_tmss:
  ; Initialize 3-button Genesis joypad port direction (TH out)
  movea.l #0xA10009, a0
  move.b  #0x40, (a0)
  movea.l #0xA10003, a0
  move.b  #0x40, (a0)

  ; Keep MD VDP dark/blanked so 32X Super VDP layer owns display
  movea.l #0xC00004, a0
  move.w  #0x8104, (a0)     ; display off, no VInt
  move.w  #0x8700, (a0)     ; backdrop 0

  ; Enable 32X adapter, clear comm regs, release SH-2s with FM=1 (SH-2 owns VDP)
  movea.l #0xA15100, a1
  move.w  #0x0001, (a1)     ; ADEN=1, nRES=0, FM=0
  moveq   #15, d0
md_rst_wait:
  dbf     d0, md_rst_wait
  clr.w   (0x20,a1)         ; COMM0 = 0 (joypad state)
  clr.w   (0x22,a1)         ; COMM1 = 0
  clr.w   (0x24,a1)         ; COMM2 = 0
  clr.w   (0x26,a1)         ; COMM3 = 0
  clr.w   (0x28,a1)         ; COMM8 = 0 (6-btn pad)
  clr.w   (0x2C,a1)         ; COMM6 = 0 (PSG mailbox)
  move.w  #0x8083, (a1)     ; FM=1, REN=1, nRES=1, ADEN=1 -> START BOTH SH-2s!

  ; Copy tiny joypad-polling loop into Mega Drive Work RAM (0xFF0000)
  ; so the 68000 never contends with SH-2 ROM reads.
  movea.l #md_ram_loop, a2
  movea.l #0xFF0000, a3
  moveq   #(md_ram_end - md_ram_loop)/2 - 1, d0
md_copy_loop:
  move.w  (a2)+, (a3)+
  dbf     d0, md_copy_loop
  movea.l #0xFF0000, a3
  jmp     (a3)

md_ram_loop:
  movea.l #0xA10003, a0
  movea.l #0xA15120, a1     ; COMM0 (68k -> Master SH-2 joypad state)
md_poll:
  move.b  #0x00, (a0)
  nop
  nop
  nop
  nop
  move.b  (a0), d0          ; TH=0: bits 5=Start, 4=A, 1=Down, 0=Up
  andi.w  #0x0033, d0
  lsl.w   #8, d0
  move.b  #0x40, (a0)
  nop
  nop
  nop
  nop
  move.b  (a0), d1          ; TH=1: bits 5=C, 4=B, 3=Right, 2=Left, 1=Down, 0=Up
  andi.w  #0x003F, d1
  or.w    d1, d0
  eori.w  #0x333F, d0       ; active-high
  move.w  d0, (a1)
  ; 6-button controller probe (cycles 2 & 3). If TH=0 #3 reports bits 3..0 == 0,
  ; read TH=1 #3 for active-low MODE(3)/X(2)/Y(1)/Z(0) into COMM8 (0xA15128).
  move.b  #0x00, (a0)
  nop
  nop
  move.b  #0x40, (a0)
  nop
  nop
  move.b  #0x00, (a0)
  nop
  nop
  nop
  move.b  (a0), d3
  andi.b  #0x0F, d3
  bne.s   md_no_6btn
  move.b  #0x40, (a0)
  nop
  nop
  nop
  move.b  (a0), d3
  not.b   d3
  andi.w  #0x000F, d3
  move.w  d3, (0x08,a1)     ; COMM8 (0xA15128): bit3=MODE, bit2=X, bit1=Y, bit0=Z
  bra.s   md_after_pad
md_no_6btn:
  clr.w   (0x08,a1)
md_after_pad:
  movea.l #0xA1512C, a2     ; COMM6 (PSG mailbox)
  move.w  (a2), d2
  bpl.s   md_poll
  movea.l #0xC00011, a3     ; SN76489 PSG port
  move.b  d2, (a3)
  clr.w   (a2)
  bra.w   md_poll
md_ram_end:
