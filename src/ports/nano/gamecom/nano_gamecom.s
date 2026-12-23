; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - Tiger Game.com (Sharp SM8521) kernel + P-code interpreter.
; Original code, assembled by tools/nanoasm/asm_sm8500.py. Register usage
; follows the SM8521 register map documented by MAME (tiger/gamecom*.cpp,
; cpu/sm8500).
;
; Cartridge (32 KiB): the header at offset 0 is read by the Game.com kernel,
; which maps cartridge bank 0x20 at 0x4000 and calls the entry point. The
; cartridge never returns: it disables interrupts and owns the machine.
;   CPU 0x4000-0x9FFF = cartridge 0x0000-0x5FFF (MMU2-4 = banks 0x20-0x22)
;   CPU 0x2000-0x3FFF = cartridge 0x6000-0x7FFF (MMU1 = bank 0x23)
;   cartridge 0x7400-0x7FFF = DMA sheet (font + 16x16 sprites), DMA bank 17
;
; Display: 200x160, 2bpp, column-major VRAM (40 bytes per column), two
; pages. Every frame the back page is cleared and drawn with the LCD DMA
; (ROM -> VRAM, palette remap, colour 0 transparent), then shown at vblank.
; The DMA runs while the CPU is halted; it raises the DMA interrupt, which
; ends the HALT even with interrupts disabled. Vblank is polled on IR0 bit 0.
; Input: keypad matrix row 0x7FFF on P0/P1. Sound: square-wave wavetable
; channels, SG0 for PLAY_SOUND and SG1 looping PLAY_MUSIC, playing the note
; lists the build generates from the game's .m8t scores.

; ---- SM8521 registers ----
IR0   = 0x12
P0    = 0x14
P1    = 0x15
P2    = 0x16
SYS   = 0x19
SPH   = 0x1C
SPL   = 0x1D
PS0   = 0x1E
MMU1  = 0x25
MMU3  = 0x27
MMU4  = 0x28
LCDC  = 0x30
DMC   = 0x34
DMX1  = 0x35
DMY1  = 0x36
DMDX  = 0x37
DMDY  = 0x38
DMX2  = 0x39
DMY2  = 0x3A
DMPL  = 0x3B
DMBR  = 0x3C
DMVP  = 0x3D
SGC   = 0x40
SG0L  = 0x42
SG1L  = 0x44
SG0TH = 0x46
SG0TL = 0x47
SG1TH = 0x48
SG1TL = 0x49
SG0W  = 0x60

; ---- page-0 interpreter state (direct addresses) ----
VR      = 0x80          ; 16 VM registers, big-endian words
V_PC    = 0xA0
V_RND   = 0xA2
V_FRAME = 0xA4
V_T0    = 0xA6
V_T1    = 0xA8          ; sprite x
V_T2    = 0xAA          ; sprite y
V_A     = 0xAD
V_B     = 0xAE          ; word at V_B = immediate (b << 8 | c)
V_C     = 0xAF
V_S     = 0xB0          ; current entity, 0xFF = none
V_KEYS  = 0xB1
V_PRESS = 0xB2
V_PREVK = 0xB3
V_POOL  = 0xB4
V_DEPTH = 0xB5
V_CSP   = 0xB6
V_CBASE = 0xB7
V_I     = 0xB8
V_NSPR  = 0xBA
V_PAGE  = 0xBB          ; back page (0/1)
V_T3    = 0xBC          ; sprite flip
V_HUDN  = 0xBD
V_SLOT  = 0xBE
V_QN    = 0xBF
V_HUDP  = 0xC0
V_TX    = 0xC2
V_TY    = 0xC4
V_SP    = 0xC6
V_QP    = 0xC8
V_FXP   = 0xCA          ; effect: next note (0 = idle)
V_FXN   = 0xCC          ; effect: frames left in the current note
V_MUP   = 0xCE          ; music: next note (0 = stopped)
V_MUB   = 0xD0          ; music: loop start
V_MUN   = 0xD2          ; music: frames left
V_SGC   = 0xD3          ; channel enable bits (SG0 effect, SG1 music)
V_VARS  = 0xE0          ; 16 words

; ---- internal RAM arrays ----
V_P     = 0x0100        ; p[prop*16 + entity*2], 6 props x 8 entities
V_ACT   = 0x0160
V_TYPE  = 0x0168
V_CSTK  = 0x0170        ; 16-entry call stack
V_SPR   = 0x0190        ; sprite queue, 24 x 6 bytes
V_STR   = 0x0220        ; integer text
V_DUMMY = 0x0230        ; property sink for events without an entity
NENT    = 8
NSPRMAX = 24
SHEET_LINE = 208        ; first DMA line of the font/sprite sheet in bank 17

.include "gamecom_defs.s"

.org 0x4000, 0x0000
; Game.com cartridge header (32 bytes).
  .db 0x08, 0x20                ; size code, entry bank (cartridge bank 0)
  .db 0x40, 0x40                ; entry point 0x4040 (same in either byte order)
  .db 0x01                      ; flags: no icon
  .ascii "TigerDMGC"
  .db 0x20, 0, 0                ; icon bank / x / y (unused)
  .ascii "MACONDO  "
  .db 0x4D, 0x43                ; game id
  .db ((0x4D + 0x43) & 0xFF) ^ 0xA5   ; security: kernel checks (id0 + id1) ^ 0xA5
  .db 0, 0, 0

.org 0x4040, 0x0040
entry:
  di
  mov PS0, #0                   ; register file at 0x00-0x0F
  or SYS, #0x40                 ; 16-bit stack pointer
  mov SPH, #0x04
  mov SPL, #0x00
  mov MMU3, #0x21
  mov MMU4, #0x22
  mov MMU1, #0x23
  ; clear 0x80-0x3FF
  movw rr8, #0x0080
  clr r0
clr_ram:
  mov (rr8)+, r0
  cmpw rr8, #0x0400
  j ne, clr_ram
  ; video: DMA from cartridge bank 17, show page 0, draw page 1
  mov DMBR, #17
  mov LCDC, #0x80
  mov DMVP, #0x00
  call clear_back
  mov DMVP, #0x02
  call clear_back
  mov V_PAGE, #1
  call snd_init
  ; interpreter
  movw V_RND, #0x79F5
  mov V_S, #0xFF
  movw rr8, #nano_var_init
  movw rr10, #V_VARS
  mov r6, #32
var_loop:
  mov r0, (rr8)+
  mov (rr10)+, r0
  dbnz r6, var_loop
  movw rr0, @nano_entry
  cmpw rr0, #0xFFFF
  j eq, frame_loop
  call prog_addr
  call run

frame_loop:
  call read_pad
  call clear_back
  call vm_step
  call draw_hud
  call build_sprites
  call draw_queue
  call wait_vblank
  call present
  call snd_tick
  incw V_FRAME
  j frame_loop

; rr0 = instruction index -> V_PC = nano_prog + index * 4
prog_addr:
  addw rr0, rr0
  addw rr0, rr0
  addw rr0, #nano_prog
  movw V_PC, rr0
  ret

; ------------------------------------------------------------------ video
wait_vblank:
  bbc IR0, #0, wait_vblank
  bclr IR0, #0
  ret

present:
  cmp V_PAGE, #0
  j ne, pr_page1
  mov LCDC, #0x80
  mov V_PAGE, #1
  mov DMVP, #0x02
  ret
pr_page1:
  mov LCDC, #0xC0
  mov V_PAGE, #0
  mov DMVP, #0x00
  ret

; Fill the back page with colour 0 (the DMA palette maps every pixel to 0).
clear_back:
  mov DMX1, #0
  mov DMY1, #0
  mov DMDX, #159
  mov DMDY, #199
  mov DMX2, #0
  mov DMY2, #0
  mov DMPL, #0
  mov DMC, #0x83                ; start, ROM -> VRAM, overwrite
  halt
  ret

; Scripts use the shared 320x240 Macondo coordinate space; the LCD is
; 200x160. scale_x: rr2 = rr2 * 5 / 8, scale_y: rr4 = rr4 * 21 / 32
; (signed, rr8 is scratch).
scale_x:
  movw rr8, rr2
  addw rr2, rr2
  addw rr2, rr2
  addw rr2, rr8
  sra r2
  rrc r3
  sra r2
  rrc r3
  sra r2
  rrc r3
  ret

scale_y:
  movw rr8, rr4
  addw rr4, rr4
  addw rr4, rr4
  addw rr8, rr4                 ; y * 5
  addw rr4, rr4
  addw rr4, rr4                 ; y * 16
  addw rr4, rr8                 ; y * 21
  sra r4
  rrc r5
  sra r4
  rrc r5
  sra r4
  rrc r5
  sra r4
  rrc r5
  sra r4
  rrc r5
  ret

; V_SP = string, V_TX/V_TY = top-left pixel in script coordinates.
; Whole 8x8 cells only.
text_at:
  movw rr2, V_TX
  call scale_x
  movw V_TX, rr2
  movw rr4, V_TY
  call scale_y
  movw V_TY, rr4
  cmpw V_TY, #0
  j lt, ta_done
  cmpw V_TY, #153
  j ge, ta_done
  cmpw V_TX, #0
  j lt, ta_done
ta_loop:
  cmpw V_TX, #193
  j ge, ta_done
  movw rr14, V_SP
  mov r0, (rr14)+
  movw V_SP, rr14
  cmp r0, #0
  j eq, ta_done
  call draw_char
  addw V_TX, #8
  j ta_loop
ta_done:
  ret

; r0 = character at V_TX/V_TY. Font cell c: sheet x = (c & 31) * 8,
; line = SHEET_LINE + (c >> 5) * 8.
draw_char:
  and r0, #0x7F
  cmp r0, #33
  j ult, dc_done
  mov r1, r0
  and r1, #31
  sll r1
  sll r1
  sll r1
  mov DMX1, r1
  mov r1, r0
  and r1, #0x60
  srl r1
  srl r1
  add r1, #SHEET_LINE
  mov DMY1, r1
  mov DMDX, #7
  mov DMDY, #7
  mov DMX2, V_TY+1
  mov DMY2, V_TX+1
  mov DMPL, #0xE4
  mov DMC, #0x82                ; start, ROM -> VRAM, colour 0 transparent
  halt
dc_done:
  ret

; rr0 = signed value -> V_STR, V_SP = V_STR
itoa:
  movw rr14, #V_STR
  cmpw rr0, #0
  j ge, it_pos
  mov r2, #45
  mov (rr14)+, r2
  com r0
  com r1
  incw rr0
it_pos:
  clr r6
it_div:
  mov r3, #10
  div rr0, rr2                  ; rr0 /= r3, r2 = remainder
  add r2, #48
  push r2
  inc r6
  cmpw rr0, #0
  j ne, it_div
it_pop:
  pop r2
  mov (rr14)+, r2
  dbnz r6, it_pop
  clr r2
  mov (rr14)+, r2
  movw V_SP, #V_STR
  ret

; HUD entries: kind (1 text, 2 var), id, x (word), y (word)
draw_hud:
  mov r0, @nano_hud_count
  mov V_HUDN, r0
  movw V_HUDP, #nano_hud
dh_loop:
  cmp V_HUDN, #0
  j eq, dh_done
  dec V_HUDN
  movw rr14, V_HUDP
  mov r0, (rr14)+
  mov r1, (rr14)+
  movw rr2, (rr14)+
  movw rr4, (rr14)+
  movw V_HUDP, rr14
  movw V_TX, rr2
  movw V_TY, rr4
  cmp r0, #1
  j eq, dh_text
  cmp r0, #2
  j ne, dh_loop
  mov r5, r1
  sll r5
  add r5, #V_VARS
  clr r4
  movw rr0, @rr4
  call itoa
  call text_at
  j dh_loop
dh_text:
  clr r4
  mov r5, r1
  sll r5
  movw rr0, nano_text_tab(rr4)
  movw V_SP, rr0
  call text_at
  j dh_loop
dh_done:
  ret

; Queue one sprite per active entity with a graph (after DRAW_SPRITE ones).
build_sprites:
  clr V_I
bs_loop:
  mov r0, V_I
  cmp r0, V_POOL
  j uge, bs_done
  clr r4
  mov r5, r0
  mov r1, V_ACT(rr4)
  cmp r1, #0
  j eq, bs_next
  sll r5
  movw rr0, V_P+32(rr4)         ; p2 = graph
  cmpw rr0, #0
  j le, bs_next
  movw rr2, V_P(rr4)
  movw V_T1, rr2
  movw rr2, V_P+16(rr4)
  movw V_T2, rr2
  movw rr2, V_P+48(rr4)         ; p3 = flip
  mov V_T3, r3
  mov r0, r1
  call stage_sprite
bs_next:
  inc V_I
  j bs_loop
bs_done:
  ret

; r0 = graph, V_T1 = x centre, V_T2 = y centre, V_T3 = flip
stage_sprite:
  mov r1, V_NSPR
  cmp r1, #NSPRMAX
  j uge, ss_done
  clr r2
  mov r3, r1
  mult rr2, #6
  addw rr2, #V_SPR
  and r0, #15
  mov (rr2)+, r0
  mov r0, V_T3
  mov (rr2)+, r0
  movw rr0, V_T1
  movw (rr2)+, rr0
  movw rr0, V_T2
  movw (rr2)+, rr0
  inc V_NSPR
ss_done:
  ret

draw_queue:
  movw V_QP, #V_SPR
  mov V_QN, V_NSPR
dq_loop:
  cmp V_QN, #0
  j eq, dq_done
  dec V_QN
  movw rr14, V_QP
  mov r0, (rr14)+
  mov r1, (rr14)+
  movw rr2, (rr14)+
  movw rr4, (rr14)+
  movw V_QP, rr14
  call blit16
  j dq_loop
dq_done:
  ret

; r0 = graph, r1 = flip, rr2 = x centre, rr4 = y centre. Clipped 16x16 DMA.
; Screen y runs along a VRAM column (DMA "x"), screen x across columns
; (DMA "y" lines).
blit16:
  clr r6
  mov r7, r0
  mov r6, nano_spr_map(rr6)     ; sheet slot 0..15
  call scale_x
  call scale_y
  subw rr2, #8
  subw rr4, #8
  cmpw rr2, #-15
  j lt, bl_done
  cmpw rr2, #200
  j ge, bl_done
  cmpw rr4, #-15
  j lt, bl_done
  cmpw rr4, #160
  j ge, bl_done
  ; vertical: r8 = sheet pixel, r9 = rows, r10 = screen y
  mov r8, r6
  swap r8
  mov r9, #16
  mov r10, r5
  bbc r4, #7, bl_y_top
  mov r11, r5
  neg r11
  add r8, r11
  sub r9, r11
  clr r10
bl_y_top:
  mov r11, r10
  add r11, r9
  cmp r11, #160
  j ule, bl_y_bottom
  mov r9, #160
  sub r9, r10
bl_y_bottom:
  ; horizontal: r11 = columns, r12 = skipped columns, r13 = screen x
  mov r11, #16
  clr r12
  mov r13, r3
  bbc r2, #7, bl_x_left
  mov r12, r3
  neg r12
  sub r11, r12
  clr r13
bl_x_left:
  mov r7, r13
  add r7, r11
  cmp r7, #200
  j ule, bl_x_right
  mov r11, #200
  sub r11, r13
bl_x_right:
  ; source line: 240 + skip, or 255 - skip walking backwards when flipped
  mov r7, #240
  add r7, r12
  mov r6, #0x82
  cmp r1, #0
  j eq, bl_go
  mov r7, #255
  sub r7, r12
  mov r6, #0x92                 ; DMA decrements the source line
bl_go:
  mov DMX1, r8
  mov DMY1, r7
  dec r9
  mov DMDX, r9
  dec r11
  mov DMDY, r11
  mov DMX2, r10
  mov DMY2, r13
  mov DMPL, #0xE4
  mov DMC, r6
  halt
bl_done:
  ret

; ------------------------------------------------------------------ input
; Macondo key bits: 1 LEFT, 2 RIGHT, 4 UP, 8 DOWN, 16 FIRE, 32 ESC, 64 ENTER.
read_pad:
  mov P2, #0x7F
  mov P1, #0xFF                 ; selects keypad row 0x7FFF
  mov r0, P0
  mov r1, P1
  com r0
  com r1
  clr r2
  bbc r0, #0, rp_1
  bset r2, #2
rp_1:
  bbc r0, #1, rp_2
  bset r2, #3
rp_2:
  bbc r0, #2, rp_3
  bset r2, #0
rp_3:
  bbc r0, #3, rp_4
  bset r2, #1
rp_4:
  bbc r0, #7, rp_5              ; A -> FIRE + ENTER
  or r2, #80
rp_5:
  bbc r0, #4, rp_6              ; MENU -> ESC
  bset r2, #5
rp_6:
  bbc r0, #5, rp_7              ; PAUSE -> ENTER
  bset r2, #6
rp_7:
  bbc r1, #0, rp_8              ; B -> FIRE
  bset r2, #4
rp_8:
  bbc r1, #1, rp_9              ; C -> ESC
  bset r2, #5
rp_9:
  mov r3, V_PREVK
  com r3
  and r3, r2
  mov V_PRESS, r3
  mov V_KEYS, r2
  mov V_PREVK, r2
  ret

; ------------------------------------------------------------------ sound
; SG0 plays effects, SG1 loops the music. Both use a 32-sample square
; wave; a note is (frames, period) with period = 2764800 / (32 * Hz), and a
; period of 0 is a rest. The note lists are generated from the .m8t assets.
snd_init:
  movw rr4, #SG0W               ; SG0W and SG1W are contiguous (0x60-0x7F)
  mov r7, #2
si_wave:
  mov r0, #0xFF
  mov r6, #8
si_hi:
  mov (rr4)+, r0
  dbnz r6, si_hi
  clr r0
  mov r6, #8
si_lo:
  mov (rr4)+, r0
  dbnz r6, si_lo
  dbnz r7, si_wave
  mov SG0L, #0
  mov SG1L, #0
  mov SGC, #0
  ret

; Advance both players by one frame and update the channel enables.
snd_tick:
  cmpw V_FXP, #0
  j eq, st_fx_off
  cmp V_FXN, #0
  j ne, st_fx_run
  movw rr14, V_FXP
  mov r0, (rr14)+
  cmp r0, #0
  j eq, st_fx_end
  mov V_FXN, r0
  movw rr0, (rr14)+
  movw V_FXP, rr14
  mov SG0TH, r0
  mov SG0TL, r1
  mov SG0L, #31
  cmpw rr0, #0
  j ne, st_fx_run
  mov SG0L, #0
st_fx_run:
  dec V_FXN
  bset V_SGC, #0
  j st_mus
st_fx_end:
  movw V_FXP, #0
st_fx_off:
  bclr V_SGC, #0
st_mus:
  cmpw V_MUP, #0
  j eq, st_mu_off
  cmp V_MUN, #0
  j ne, st_mu_run
  movw rr14, V_MUP
  mov r0, (rr14)+
  cmp r0, #0
  j ne, st_mu_note
  movw rr14, V_MUB              ; end of the score: loop
  mov r0, (rr14)+
st_mu_note:
  mov V_MUN, r0
  movw rr0, (rr14)+
  movw V_MUP, rr14
  mov SG1TH, r0
  mov SG1TL, r1
  mov SG1L, #20
  cmpw rr0, #0
  j ne, st_mu_run
  mov SG1L, #0
st_mu_run:
  dec V_MUN
  bset V_SGC, #1
  j st_out
st_mu_off:
  bclr V_SGC, #1
st_out:
  mov r0, V_SGC
  and r0, #3
  j eq, st_set
  or r0, #0x80
st_set:
  mov SGC, r0
  ret

; ------------------------------------------------------------------ step
vm_step:
  clr V_NSPR
vs_trim:
  mov r0, V_POOL
  cmp r0, #0
  j eq, vs_go
  dec r0
  clr r4
  mov r5, r0
  mov r1, V_ACT(rr4)
  cmp r1, #0
  j ne, vs_go
  mov V_POOL, r0
  j vs_trim
vs_go:
  clr V_I
vs_loop:
  mov r0, V_I
  cmp r0, V_POOL
  j uge, vs_done
  clr r4
  mov r5, r0
  mov r1, V_ACT(rr4)
  cmp r1, #0
  j eq, vs_next
  mov V_S, r0
  mov r5, V_TYPE(rr4)
  sll r5
  movw rr0, nano_bp_update(rr4)
  cmpw rr0, #0xFFFF
  j eq, vs_next
  call prog_addr
  call run
vs_next:
  inc V_I
  j vs_loop
vs_done:
  ret

; ------------------------------------------------------------------ VM
; Runs P-code at V_PC for entity V_S until RET at this call depth, DESTROY
; or DESTROY_ALL. Each instruction is four bytes: op, a, b, c.
run:
  push V_CBASE
  mov V_CBASE, V_CSP
run_next:
  movw rr14, V_PC
  mov r0, (rr14)+
  mov r1, (rr14)+
  mov r2, (rr14)+
  mov r3, (rr14)+
  movw V_PC, rr14
  mov V_A, r1
  mov V_B, r2
  mov V_C, r3
  cmp r0, #NANO_OPS
  j uge, run_next
  clr r4
  mov r5, r0
  addw rr4, rr4
  movw rr4, nano_jumptab(rr4)
  jmp rr4
run_exit:
  pop V_CBASE
  ret

; rr0 = R[b], rr2 = R[c], R[a] = rr0 (rr4 is the pointer)
vr_b:
  mov r5, V_B
  sll r5
  or r5, #VR
  clr r4
  movw rr0, @rr4
  ret
vr_c:
  mov r5, V_C
  sll r5
  or r5, #VR
  clr r4
  movw rr2, @rr4
  ret
vr_a:
  mov r5, V_A
  sll r5
  or r5, #VR
  clr r4
  movw rr0, @rr4
  ret
vr_a_store:
  mov r5, V_A
  sll r5
  or r5, #VR
  clr r4
  movw @rr4, rr0
  ret

; r6 = prop -> rr4 = &p[prop][V_S]
prop_ptr:
  mov r7, V_S
  cmp r7, #NENT
  j uge, pp_dummy
  sll r7
  mov r5, r6
  swap r5
  add r5, r7
  mov r4, #1
  ret
pp_dummy:
  movw rr4, #V_DUMMY
  ret

; rr0 = clamp(rr0, 0, rr2)
clamp:
  cmpw rr0, #0
  j ge, cl_hi
  movw rr0, #0
  ret
cl_hi:
  cmpw rr0, rr2
  j le, cl_done
  movw rr0, rr2
cl_done:
  ret

; rr2 = sign-extended C
sext_c:
  mov r3, V_C
  exts rr2
  ret

op_nop:
  j run_next

op_loadi:
  movw rr0, V_B
  call vr_a_store
  j run_next

op_mov:
  call vr_b
  call vr_a_store
  j run_next

op_add:
  call vr_b
  call vr_c
  addw rr0, rr2
  call vr_a_store
  j run_next

op_sub:
  call vr_b
  call vr_c
  subw rr0, rr2
  call vr_a_store
  j run_next

op_addi:
  call vr_b
  call sext_c
  addw rr0, rr2
  call vr_a_store
  j run_next

op_subi:
  call vr_b
  call sext_c
  subw rr0, rr2
  call vr_a_store
  j run_next

op_getprop:
  mov r6, V_B
  call prop_ptr
  movw rr0, @rr4
  call vr_a_store
  j run_next

op_setprop:
  call vr_b
  mov r6, V_A
  cmp r6, #1
  j ugt, sp_store
  movw rr2, #320
  cmp r6, #0
  j eq, sp_clamp
  movw rr2, #240
sp_clamp:
  call clamp
sp_store:
  mov r6, V_A
  call prop_ptr
  movw @rr4, rr0
  j run_next

op_setpos:
  call vr_b
  movw rr2, #320
  call clamp
  clr r6
  call prop_ptr
  movw @rr4, rr0
  call vr_c
  movw rr0, rr2
  movw rr2, #240
  call clamp
  mov r6, #1
  call prop_ptr
  movw @rr4, rr0
  j run_next

; rr0 = 1 when key V_B is set in r7
key_test:
  clr r0
  clr r1
  mov r5, V_B
  cmp r5, #7
  j uge, kt_done
  clr r4
  mov r2, nano_masks(rr4)
  and r2, r7
  j eq, kt_done
  mov r1, #1
kt_done:
  ret

nano_masks:
  .db 1, 2, 4, 8, 16, 32, 64, 128

op_keydown:
  mov r7, V_KEYS
  call key_test
  call vr_a_store
  j run_next

op_keypress:
  mov r7, V_PRESS
  call key_test
  call vr_a_store
  j run_next

; compares: R[a] = R[b] op R[c] (signed)
cmp_load:
  call vr_b
  call vr_c
  cmpw rr0, rr2
  ret
cmp_true:
  movw rr0, #1
  call vr_a_store
  j run_next
cmp_false:
  movw rr0, #0
  call vr_a_store
  j run_next

op_cmplt:
  call cmp_load
  j lt, cmp_true
  j cmp_false
op_cmpgt:
  call cmp_load
  j gt, cmp_true
  j cmp_false
op_cmpeq:
  call cmp_load
  j eq, cmp_true
  j cmp_false
op_cmpne:
  call cmp_load
  j ne, cmp_true
  j cmp_false
op_cmple:
  call cmp_load
  j le, cmp_true
  j cmp_false
op_cmpge:
  call cmp_load
  j ge, cmp_true
  j cmp_false

op_jmp:
  movw rr0, V_B
  call prog_addr
  j run_next

op_jmpfalse:
  call vr_a
  cmpw rr0, #0
  j eq, op_jmp
  j run_next

op_call:
  mov r5, V_CSP
  cmp r5, #16
  j uge, op_jmp
  sll r5
  clr r4
  movw rr0, V_PC
  movw V_CSTK(rr4), rr0
  inc V_CSP
  j op_jmp

op_ret:
  mov r0, V_CSP
  cmp r0, V_CBASE
  j ule, run_exit
  dec V_CSP
  mov r5, V_CSP
  sll r5
  clr r4
  movw rr0, V_CSTK(rr4)
  movw V_PC, rr0
  j run_next

op_destroy:
  mov r5, V_S
  cmp r5, #NENT
  j uge, run_exit
  clr r4
  clr r0
  mov V_ACT(rr4), r0
  j run_exit

op_destroyall:
  movw rr4, #V_ACT
  clr r0
  mov r6, #NENT
da_loop:
  mov (rr4)+, r0
  dbnz r6, da_loop
  j run_exit

op_clearscene:
  clr r4
  clr r5
  clr r0
cs_loop:
  cmp r5, #NENT
  j uge, run_next
  cmp r5, V_S
  j eq, cs_next
  mov V_ACT(rr4), r0
cs_next:
  inc r5
  j cs_loop

; destroy every entity of type A; ends the event if the current one died
op_destroyent:
  clr r12
  mov r5, V_S
  cmp r5, #NENT
  j uge, de_scan
  clr r4
  mov r0, V_ACT(rr4)
  cmp r0, #0
  j eq, de_scan
  mov r0, V_TYPE(rr4)
  cmp r0, V_A
  j ne, de_scan
  mov r12, #1
de_scan:
  clr r4
  clr r5
de_loop:
  cmp r5, #NENT
  j uge, de_done
  mov r0, V_TYPE(rr4)
  cmp r0, V_A
  j ne, de_next
  clr r0
  mov V_ACT(rr4), r0
de_next:
  inc r5
  j de_loop
de_done:
  cmp r12, #0
  j ne, run_exit
  j run_next

; spawn(type A, x R[b], y R[c])
op_spawn:
  clr r4
  clr r5
sp_find:
  cmp r5, #NENT
  j uge, run_next
  mov r0, V_ACT(rr4)
  cmp r0, #0
  j eq, sp_found
  inc r5
  j sp_find
sp_found:
  mov V_SLOT, r5
  mov r0, r5
  inc r0
  cmp r0, V_POOL
  j ule, sp_pool_ok
  mov V_POOL, r0
sp_pool_ok:
  mov r0, #1
  mov V_ACT(rr4), r0
  mov r0, V_A
  mov V_TYPE(rr4), r0
  sll r5
  clr r0
  clr r1
  movw V_P+32(rr4), rr0
  movw V_P+48(rr4), rr0
  movw V_P+64(rr4), rr0
  movw V_P+80(rr4), rr0
  call vr_b
  movw rr2, #320
  call clamp
  clr r4
  mov r5, V_SLOT
  sll r5
  movw V_P(rr4), rr0
  call vr_c
  movw rr0, rr2
  movw rr2, #240
  call clamp
  clr r4
  mov r5, V_SLOT
  sll r5
  movw V_P+16(rr4), rr0
  ; create event
  clr r4
  mov r5, V_A
  sll r5
  movw rr0, nano_bp_create(rr4)
  cmpw rr0, #0xFFFF
  j eq, run_next
  cmp V_DEPTH, #8
  j uge, run_next
  inc V_DEPTH
  pushw V_PC
  push V_S
  mov V_S, V_SLOT
  call prog_addr
  call run
  pop V_S
  popw V_PC
  dec V_DEPTH
  j run_next

; R[a] = collision(current, type B): 14-pixel box
op_collision:
  clr r12
co_loop:
  cmp r12, V_POOL
  j uge, co_false
  cmp r12, V_S
  j eq, co_next
  clr r4
  mov r5, r12
  mov r0, V_ACT(rr4)
  cmp r0, #0
  j eq, co_next
  mov r0, V_TYPE(rr4)
  cmp r0, V_B
  j ne, co_next
  sll r5
  clr r6
  mov r7, V_S
  sll r7
  movw rr0, V_P(rr4)
  movw rr2, V_P(rr6)
  subw rr2, rr0
  call abs_rr2
  cmpw rr2, #14
  j ge, co_next
  movw rr0, V_P+16(rr4)
  movw rr2, V_P+16(rr6)
  subw rr2, rr0
  call abs_rr2
  cmpw rr2, #14
  j ge, co_next
  movw rr0, #1
  j co_store
co_next:
  inc r12
  j co_loop
co_false:
  movw rr0, #0
co_store:
  call vr_a_store
  j run_next

abs_rr2:
  cmpw rr2, #0
  j ge, ab_done
  com r2
  com r3
  incw rr2
ab_done:
  ret

op_loadvar:
  mov r5, V_B
  sll r5
  add r5, #V_VARS
  clr r4
  movw rr0, @rr4
  call vr_a_store
  j run_next

op_storevar:
  call vr_b
  mov r5, V_A
  sll r5
  add r5, #V_VARS
  clr r4
  movw @rr4, rr0
  j run_next

op_drawtext:
  clr r4
  mov r5, V_A
  sll r5
  movw rr0, nano_text_tab(rr4)
  movw V_SP, rr0
  call vr_b
  movw V_TX, rr0
  call vr_c
  movw V_TY, rr2
  call text_at
  j run_next

op_drawvar:
  mov r5, V_A
  sll r5
  add r5, #V_VARS
  clr r4
  movw rr0, @rr4
  call itoa
  call vr_b
  movw V_TX, rr0
  call vr_c
  movw V_TY, rr2
  call text_at
  j run_next

op_drawsprite:
  call vr_b
  movw V_T1, rr0
  call vr_c
  movw V_T2, rr2
  clr V_T3
  call vr_a
  mov r0, r1
  call stage_sprite
  j run_next

; move x by +-C when key B is held
op_moveleft:
  mov r7, V_KEYS
  call key_test
  cmpw rr0, #0
  j eq, run_next
  call sext_c
  clr r6
  call prop_ptr
  movw rr0, @rr4
  subw rr0, rr2
  j mv_store

op_moveright:
  mov r7, V_KEYS
  call key_test
  cmpw rr0, #0
  j eq, run_next
  call sext_c
  clr r6
  call prop_ptr
  movw rr0, @rr4
  addw rr0, rr2
  j mv_store

op_movebyv0:
  mov r6, #4
  call prop_ptr
  movw rr2, @rr4
  clr r6
  call prop_ptr
  movw rr0, @rr4
  addw rr0, rr2
; rr4 = &p0[s], rr0 = new x
mv_store:
  movw rr2, #320
  call clamp
  movw @rr4, rr0
  j run_next

; rr0 = next xorshift value (uses r5-r7)
random:
  movw rr0, V_RND
  mov r5, r0
  mov r6, r1
  srl r5                        ; carry = hi bit 0
  rrc r6                        ; r6 = (hi << 7) | (lo >> 1)
  clr r7
  rrc r7                        ; r7 = lo << 7
  xor r0, r6                    ; x ^= x << 7
  xor r1, r7
  mov r6, r0
  srl r6
  xor r1, r6                    ; x ^= x >> 9
  xor r0, r1                    ; x ^= x << 8
  cmpw rr0, #0
  j ne, rn_ok
  movw rr0, #1
rn_ok:
  movw V_RND, rr0
  ret

; p[a][s] = low R[b] + random % (R[c] - R[b] + 1)
op_randomprop:
  call vr_b
  movw V_T0, rr0
  call vr_c
  cmpw rr2, rr0
  j le, rp_low
  subw rr2, rr0
  incw rr2
  call random
  and r0, #0x7F
  cmp r2, #0
  j ne, rp_sub
  div rr0, rr2                  ; r2 = random % r3
  clr r0
  mov r1, r2
  j rp_have
rp_sub:
  cmpw rr0, rr2
  j ult, rp_have
  subw rr0, rr2
  j rp_sub
rp_have:
  addw rr0, V_T0
  j rp_store
rp_low:
  movw rr0, V_T0
rp_store:
  mov r6, V_A
  call prop_ptr
  movw @rr4, rr0
  j run_next

op_randomseed:
  call vr_a
  xorw rr0, V_RND
  cmpw rr0, #0
  j ne, rs_ok
  movw rr0, #1
rs_ok:
  movw V_RND, rr0
  j run_next

; PLAY_SOUND id: the asset's note list, or the built-in beep
op_playsound:
  clr r4
  mov r5, V_A
  cmp r5, #16
  j uge, ps_beep
  sll r5
  movw rr0, nano_sfx_tab(rr4)
  cmpw rr0, #0
  j ne, ps_set
ps_beep:
  movw rr0, #nano_beep
ps_set:
  movw V_FXP, rr0
  clr V_FXN
  j run_next

; PLAY_MUSIC id: loop the asset's note list (no asset: keep silent)
op_playmusic:
  clr r4
  mov r5, V_A
  cmp r5, #16
  j uge, run_next
  sll r5
  movw rr0, nano_mus_tab(rr4)
  cmpw rr0, #0
  j eq, run_next
  movw V_MUP, rr0
  movw V_MUB, rr0
  clr V_MUN
  j run_next

op_stopmusic:
  movw V_MUP, #0
  j run_next

op_stopfx:
  movw V_FXP, #0
  j run_next

code_end:

; generated tables: jump table, program, events, texts, HUD, sprite map, sheet
.include "gamecom_data.s"
