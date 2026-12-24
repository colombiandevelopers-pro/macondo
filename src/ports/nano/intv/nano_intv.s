; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - Intellivision CP1610 kernel + P-code interpreter.
; Original code. Header/STIC/vblank follow the documented cartridge layout.

.cp1610

; ---- cartridge header ($5000) ----
.define BIDECLE(a) .dw (a) & 0xff, (a) >> 8
.org 0x57ff
.dw 0x0000
.org 0x5000
rom_header:
  BIDECLE(zero)      ; MOB picture base
  BIDECLE(zero)      ; process table
  BIDECLE(main)      ; program start
  BIDECLE(zero)      ; background picture base
  BIDECLE(ones)      ; GRAM pictures
  BIDECLE(title)     ; cartridge title
  .dw 0x03c0         ; flags
zero:
  .dw 0, 0           ; border control, color-stack mode
ones:
  ; Colour-stack 0 must be non-zero while the EXEC builds the title
  ; screen; the ISR switches it to black once the game starts.
  .dw 1, 7, 3, 5, 6  ; color stack 0..3 + border
title:
  .dw 107, 'N', 'A', 'N', 'O', 0
; The EXEC runs the code that follows the title string before its title
; screen finishes.  Like the classic cartridges, we take over completely:
; clear the EXEC's in-progress scratch/system RAM and never return.

; ---- Nano state ----
; Interrupts are off, so the whole system RAM is ours.  State lives at
; $02F0-$0319 and the interpreter stack starts at $0340.
; The IntelliVision BACKTAB occupies $0200-$02EF, so the runtime state starts
; at $02F0.  R0-R15 are 16 words; the state ends at $033A and the interpreter
; stack starts at $0340.
.define V_R0     0x02f0
.define V_P0     0x0300
.define V_P1     0x0304
.define V_P2     0x0308
.define V_P3     0x030c
.define V_P4     0x0310
.define V_P5     0x0314
.define V_ACTIVE 0x0318
.define V_TYPE   0x031c
.define V_VARS   0x0320
.define V_PC     0x0324
.define V_S      0x0325
.define V_KEYS   0x0326
.define V_PRESS  0x0327
.define V_RND    0x0328
.define V_POOL   0x0329
.define V_DEPTH  0x032a
.define V_A      0x032b
.define V_B      0x032c
.define V_C      0x032d
.define V_OP     0x032e
.define V_T0     0x032f
.define V_T1     0x0330
.define V_T2     0x0331
.define V_I      0x0332
.define V_FLAG   0x0333
.define V_CNT    0x0334
.define V_OLD    0x0335
.define V_USER   0x0336
.define V_SND    0x0337
.define V_T3     0x0338
.define V_T4     0x0339
.define V_T5     0x033a
.define V_VBL    0x033b

main:
  ; Stop the EXEC interrupt wrapper before it can redraw its title state.
  dis
  ; The EXEC was interrupted part-way through its title screen.  Wipe the
  ; scratch and system RAM it was using (this includes BACKTAB and our own
  ; state area), exactly as a normal cartridge takeover does.
  mvii #0x0100, r1
  mvii #0, r0
  mvii #0x025e, r2          ; $0100-$035D
clear_all:
  mvo@ r0, r1
  incr r1                  ; R1 is not auto-incremented by MVO@
  decr r2
  bneq clear_all
  ; Interpreter stack, well clear of the state at $02F0-$0319.
  mvii #0x0340, r6
  ; static "NANO" banner on the bottom row
  mvii #(0x200 + 11 * 20 + 12), r1
  mvii #((0x2e << 3) | 7), r0
  mvo@ r0, r1
  incr r1
  mvii #((0x21 << 3) | 7), r0
  mvo@ r0, r1
  incr r1
  mvii #((0x2e << 3) | 7), r0
  mvo@ r0, r1
  incr r1
  mvii #((0x2f << 3) | 7), r0
  mvo@ r0, r1
  ; init state
  mvii #0, r0
  mvo r0, V_POOL
  mvo r0, V_DEPTH
  mvo r0, V_FLAG
  mvo r0, V_CNT
  mvo r0, V_OLD
  mvo r0, V_PRESS
  mvo r0, V_USER
  mvo r0, V_SND
  ; AY-3-8914 PSG is directly memory-mapped at $01F0-$01FF on Intellivision:
  ; $01F0 = ch A period lo, $01F4 = ch A period hi, $01F8 = channel enable
  ; (active-low bits 0..2 tone, 3..5 noise; 0x3E = tone A only), $01FB = vol A.
  mvii #0x00fe, r0
  mvo r0, 0x01f0
  mvii #0x0000, r0
  mvo r0, 0x01f4
  mvii #0x003e, r0
  mvo r0, 0x01f8
  mvii #0x0000, r0
  mvo r0, 0x01fb
  mvii #0x79f5, r0
  mvo r0, V_RND
  ; vars from nano_var_init (4 words)
  mvii #nano_var_init, r1
  mvii #V_VARS, r2
  mvii #4, r3
var_loop:
  mvi@ r1, r0
  incr r1
  mvo@ r0, r2
  incr r2
  decr r3
  bneq var_loop
  ; world event
  mvi nano_entry, r0
  mvii #0xffff, r1
  cmpr r1, r0
  beq no_world
world_run:
  mvi nano_entry, r0
  sll r0, 1
  mvii #nano_prog, r1
  addr r1, r0
  mvo r0, V_PC
  jsr r4, run
no_world:
  ; Hook the EXEC's RAM interrupt vector ($0100/$0101) so every frame runs
  ; right at the start of STIC vertical blank (full BACKTAB access, no dropped
  ; rows or mid-frame tearing).
  mvii #vbl_isr, r0
  movr r0, r1
  andi #0x00ff, r1
  mvo r1, 0x0100
  swap r0
  andi #0x00ff, r0
  mvo r0, 0x0101
  mvii #0, r0
  mvo r0, V_VBL
  eis
frame_loop:
  mvii #0, r0
  mvo r0, V_VBL
wait_vbl:
  mvi V_VBL, r0
  andr r0, r0
  beq wait_vbl
  jsr r4, read_keys
  ; Colour-stack mode with a black background and a black border.
  mvii #0, r0
  mvo r0, 0x0021
  mvo r0, 0x0028
  mvo r0, 0x002c
  mvii #7, r0
  mvo r0, 0x0029
  mvii #3, r0
  mvo r0, 0x002a
  mvii #5, r0
  mvo r0, 0x002b
  ; draw the player/ball
  jsr r4, render
  ; Attract mode fires automatically until the player touches the pad.
  mvi V_USER, r1
  andr r1, r1
  bneq no_auto
  mvi V_CNT, r0
  incr r0
  cmpi #180, r0
  bneq no_fire
  mvii #0, r0
  mvii #16, r1
  mvo r1, V_PRESS
no_fire:
  mvo r0, V_CNT
no_auto:
  jsr r4, vm_step
  jsr r4, draw_hud
  jsr r4, sound
  mvii #0, r0
  mvo r0, V_PRESS
  b frame_loop

vbl_isr:
  mvii #1, r0
  mvo r0, 0x0020
  mvo r0, V_VBL
  jr r5

; ---- render every active entity as a GROM card ----
; graph 1 -> 'O', 2 -> 'X', 3 -> 'S' (white).  The playfield is cleared
; each frame; the HUD row below is drawn afterwards.
render:
  mvii #0x200, r1
  mvii #0, r0
  mvii #220, r2
clear_play:
  mvo@ r0, r1
  incr r1
  decr r2
  bneq clear_play
  mvii #0, r5
rend_loop:
  mvi V_POOL, r0
  cmpr r0, r5
  bge render_done
  mvii #V_ACTIVE, r1
  addr r5, r1
  mvi@ r1, r0
  beq rend_next
  mvii #V_P2, r1
  addr r5, r1
  mvi@ r1, r0
  beq rend_next
  ; pick a card from the graph id
  cmpi #2, r0
  beq card_two
  cmpi #3, r0
  beq card_three
  mvii #0x2f, r2          ; graph 1 -> 'O'
  b card_ok
card_two:
  mvii #0x38, r2          ; graph 2 -> 'X'
  b card_ok
card_three:
  mvii #0x33, r2          ; graph 3 -> 'S'
card_ok:
  sll r2, 2
  sll r2, 1
  addi #7, r2
  mvo r2, V_T3
  ; col = x >> 4, clamped to 0..19
  mvii #V_P0, r1
  addr r5, r1
  mvi@ r1, r0
  slr r0, 2
  slr r0, 2
  cmpi #20, r0
  blt rcol_ok
  mvii #19, r0
rcol_ok:
  movr r0, r3
  ; row = (3*y) >> 6, clamped to 0..10
  mvii #V_P1, r1
  addr r5, r1
  mvi@ r1, r0
  movr r0, r1
  addr r0, r1
  addr r0, r1
  slr r1, 2
  slr r1, 2
  slr r1, 2
  cmpi #11, r1
  blt rrow_ok
  mvii #10, r1
rrow_ok:
  movr r1, r2
  sll r2, 2
  movr r2, r1
  sll r1, 2
  addr r1, r2
  mvii #0x200, r0
  addr r2, r0
  addr r3, r0
  mvi V_T3, r1
  movr r0, r2
  mvo@ r1, r2
rend_next:
  incr r5
  b rend_loop
render_done:
  jr r4

; ---- score bar on the bottom row ----
draw_hud:
  mvii #(0x200 + 11 * 20), r1
  mvii #0, r0
  mvii #10, r2
hud_clear:
  mvo@ r0, r1
  incr r1
  decr r2
  bneq hud_clear
  mvi V_VARS, r2
  cmpi #10, r2
  blt hud_cap
  mvii #10, r2
hud_cap:
  mvii #(0x200 + 11 * 20), r1
  mvii #0x17f, r0
hud_draw:
  andr r2, r2
  beq hud_done
  mvo@ r0, r1
  incr r1
  decr r2
  b hud_draw
hud_done:
  jr r4

; ---- one-channel beep ----
; V_SND counts down; while it is non-zero channel A plays at volume 12.
sound:
  mvi V_SND, r0
  andr r0, r0
  beq snd_off
  decr r0
  mvo r0, V_SND
  mvii #0x003e, r1
  mvo r1, 0x01f8
  mvii #12, r1
  mvo r1, 0x01fb
  jr r4
snd_off:
  mvii #0, r1
  mvo r1, 0x01fb
  jr r4

; ---- read the hand controllers ----
; $01FE = right controller, $01FF = left, active low.  Bits seen from
; freeintv: up=$04 down=$01 left=$08 right=$02; action buttons $A0/$60/$C0.
read_keys:
  mvi 0x01ff, r0
  and 0x01fe, r0
  xori #0x00ff, r0
  mvi V_KEYS, r3
  mvii #0, r1
  movr r0, r2
  andi #0x08, r2
  beq rk_no_left
  xori #0x01, r1
rk_no_left:
  movr r0, r2
  andi #0x02, r2
  beq rk_no_right
  xori #0x02, r1
rk_no_right:
  movr r0, r2
  andi #0x04, r2
  beq rk_no_up
  xori #0x04, r1
rk_no_up:
  movr r0, r2
  andi #0x01, r2
  beq rk_no_down
  xori #0x08, r1
rk_no_down:
  movr r0, r2
  andi #0xE0, r2
  cmpi #0xA0, r2
  beq rk_fire
  cmpi #0x60, r2
  beq rk_fire
  cmpi #0xC0, r2
  beq rk_fire
  b rk_no_fire
rk_fire:
  xori #0x10, r1
rk_no_fire:
  cmpi #0x28, r0
  bneq rk_no_enter
  xori #0x40, r1
rk_no_enter:
  comr r3
  andr r1, r3
  mvo r3, V_PRESS
  mvo r1, V_KEYS
  andr r1, r1
  beq rk_done
  mvii #1, r0
  mvo r0, V_USER
rk_done:
  jr r4

; ---- step: run each active entity's update ----
vm_step:
  pshr r4                  ; run() uses R4 for the P-code PC
  mvii #0, r0
  mvo r0, V_I
step_loop:
  mvi V_I, r0
  mvi V_POOL, r1
  cmpr r1, r0
  bge step_done
  mvii #V_ACTIVE, r1
  addr r0, r1
  mvi@ r1, r2
  andr r2, r2
  beq step_next
  mvo r0, V_S
  mvii #V_TYPE, r1
  addr r0, r1
  mvi@ r1, r1
  mvii #nano_bp_update, r2
  addr r1, r2
  mvi@ r2, r1
  mvii #0xffff, r3
  cmpr r3, r1
  beq step_next
  sll r1, 1
  mvii #nano_prog, r2
  addr r2, r1
  mvo r1, V_PC
  jsr r4, run
step_next:
  mvi V_I, r0
  incr r0
  mvo r0, V_I
  b step_loop
step_done:
  pulr r4
  jr r4

; ---- fetch/dispatch ----
run:
  pshr r4
  mvi V_PC, r4
run_next:
  mvi@ r4, r0
  mvi@ r4, r1
  mvo r4, V_PC
  movr r0, r2
  swap r2
  andi #0xff, r2
  mvo r2, V_OP
  andi #0xff, r0
  mvo r0, V_A
  movr r1, r2
  swap r2
  andi #0xff, r2
  mvo r2, V_B
  andi #0xff, r1
  mvo r1, V_C
  mvi V_OP, r0
  ; CP1610 addresses are word addresses and jumptab holds one word per
  ; handler, so the opcode indexes the table directly.  The table lives at
  ; a fixed address so the assembler cannot mis-resolve this reference.
  mvii #0x55a0, r1
  addr r0, r1
  mvi@ r1, r2
  movr r2, r7
  jr r7

.include "nano_intv_ops.s"
.include "intv_data.s"
