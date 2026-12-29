; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Sega CD / Mega-CD main-CPU IP loader. The builder substitutes __IP_ORG__
; with 0xFF0000 + security_blob_size and patches the binary right after the
; region security program at disc offset 0x200 + security_blob_size.

.68000
.big_endian
.org __IP_ORG__

ip_start:
  move #0x2700, sr
  movea.l #0xC00004, a0
  move.w #0x8124, (a0)       ; VDP reg1: VINT enabled, display off during load
  move #0x2000, sr           ; allow main BIOS VBlank processing
  movea.l #0xA1200E, a0      ; main -> sub communication flag
  movea.l #0xA1200F, a1      ; sub -> main communication flag
  movea.l #0xA12003, a2      ; memory mode register
  movea.l #0xA12000, a6      ; sub-CPU interrupt trigger (bit 0)
  move.b #0, (a0)
  move.w #0x1000, d7
ip_wait_i:
  subq.w #1, d7
  bne.s ip_i_nopoke
  move.b #1, (a6)
  move.w #0x1000, d7
ip_i_nopoke:
  cmpi.b #0x49, (a1)         ; 'I' from SP init
  bne.s ip_wait_i
  move.b (a2), d0
  ori.b #0x02, d0            ; give Word RAM to the sub-CPU
  move.b d0, (a2)
  move.b #0x42, (a0)         ; 'B' start loading
  move.w #0x1000, d7
ip_wait_m:
  subq.w #1, d7
  bne.s ip_m_nopoke
  move.b #1, (a6)
  move.w #0x1000, d7
ip_m_nopoke:
  cmpi.b #0x4D, (a1)         ; 'M' payload loaded
  bne.s ip_wait_m
  move.w #0x1000, d7
ip_wait_ret:
  subq.w #1, d7
  bne.s ip_r_nopoke
  move.b #1, (a6)
  move.w #0x1000, d7
ip_r_nopoke:
  btst #0, (a2)              ; RET: Word RAM returned to main-CPU
  beq.s ip_wait_ret
  move #0x2700, sr
  movea.l #0xFFFD00, a7
  movea.l #__ENTRY_ADDR__, a3
  jmp (a3)
