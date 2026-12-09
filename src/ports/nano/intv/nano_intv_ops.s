; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - CP1610 P-code operations for the Intellivision kernel.

; (dispatch table moved to the end of this file)

op_nop:
  b run_next

op_loadi:
  mvi V_B, r0
  swap r0
  mvi V_C, r1
  addr r1, r0
  mvi V_A, r1
  mvii #V_R0, r2
  addr r1, r2
  mvo@ r0, r2
  b run_next

op_mov:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_A, r1
  mvii #V_R0, r2
  addr r1, r2
  mvo@ r0, r2
  b run_next

op_add:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvo r0, V_T0
  mvi V_C, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r1
  mvi V_T0, r0
  addr r1, r0
  b op_arith_store

op_sub:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvo r0, V_T0
  mvi V_C, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r1
  mvi V_T0, r0
  subr r1, r0
op_arith_store:
  mvi V_A, r1
  mvii #V_R0, r2
  addr r1, r2
  mvo@ r0, r2
  b run_next

op_addi:
  mvi V_C, r0
  andi #0x80, r0
  beq addi_pos
  mvii #0xff00, r0
  mvi V_C, r1
  addr r1, r0
  b addi_have
addi_pos:
  mvi V_C, r0
addi_have:
  mvo r0, V_T1
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_T1, r1
  addr r1, r0
  b op_arith_store

op_subi:
  mvi V_C, r0
  andi #0x80, r0
  beq subi_pos
  mvii #0xff00, r0
  mvi V_C, r1
  addr r1, r0
  b subi_have
subi_pos:
  mvi V_C, r0
subi_have:
  mvo r0, V_T1
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_T1, r1
  subr r1, r0
  b op_arith_store

op_getprop:
  mvi V_B, r1
  sll r1, 2
  mvii #V_P0, r2
  addr r2, r1
  mvi V_S, r2
  addr r2, r1
  mvi@ r1, r0
  b op_arith_store

op_setprop:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_A, r1
  sll r1, 2
  mvii #V_P0, r2
  addr r2, r1
  mvi V_S, r2
  addr r2, r1
  mvo@ r0, r1
  b run_next

op_keydown:
  mvi V_B, r1
  mvii #1, r0
keyd_shift:
  andr r1, r1
  beq keyd_mask
  sll r0, 1
  decr r1
  b keyd_shift
keyd_mask:
  mvi V_KEYS, r1
  andr r1, r0
  beq keyd_zero
  mvii #1, r0
  b keyd_store
keyd_zero:
  mvii #0, r0
keyd_store:
  b op_arith_store

op_keypress:
  mvi V_B, r1
  mvii #1, r0
keyp_shift:
  andr r1, r1
  beq keyp_mask
  sll r0, 1
  decr r1
  b keyp_shift
keyp_mask:
  mvi V_PRESS, r1
  andr r1, r0
  beq keyp_zero
  mvii #1, r0
  b keyp_store
keyp_zero:
  mvii #0, r0
keyp_store:
  b op_arith_store

; --- compares ---
cmp_true:
  mvii #1, r0
  b cmp_store
cmp_false:
  mvii #0, r0
cmp_store:
  mvi V_T0, r1
  mvo@ r0, r1
  b run_next

; --- flow ---
op_cmplt:
  jsr r5, cmp_prep
  cmpi #0, r0
  blt cmp_true
  b cmp_false
op_cmpgt:
  jsr r5, cmp_prep
  cmpi #0, r0
  bgt cmp_true
  b cmp_false
op_cmpeq:
  jsr r5, cmp_prep
  cmpi #0, r0
  beq cmp_true
  b cmp_false
op_cmpne:
  jsr r5, cmp_prep
  cmpi #0, r0
  bneq cmp_true
  b cmp_false
op_cmple:
  jsr r5, cmp_prep
  cmpi #0, r0
  ble cmp_true
  b cmp_false
op_cmpge:
  jsr r5, cmp_prep
  cmpi #0, r0
  bge cmp_true
  b cmp_false

cmp_prep:
  mvi V_A, r1
  mvii #V_R0, r2
  addr r1, r2
  mvo r2, V_T0
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_C, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r1
  subr r1, r0
  jr r5

op_jmp:
  mvi V_B, r0
  swap r0
  mvi V_C, r1
  addr r1, r0
  sll r0, 1
  mvii #nano_prog, r1
  addr r1, r0
  mvo r0, V_PC
  movr r0, r4
  b run_next

op_jmpfalse:
  mvi V_A, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  andr r0, r0
  beq op_jmp
  b run_next

; --- spawn ---
op_spawn:
  mvii #0, r5
spawn_find:
  mvi V_POOL, r0
  cmpr r0, r5
  bge spawn_extend
  mvii #V_ACTIVE, r1
  addr r5, r1
  mvi@ r1, r0
  beq spawn_found
  incr r5
  b spawn_find
spawn_extend:
  mvi V_POOL, r5
  cmpi #4, r5
  bge spawn_done
spawn_found:
  movr r5, r0
  mvo r0, V_T2
  mvii #V_ACTIVE, r1
  addr r0, r1
  mvii #1, r2
  mvo@ r2, r1
  mvii #V_TYPE, r1
  mvi V_T2, r0
  addr r0, r1
  mvi V_A, r2
  mvo@ r2, r1
  mvi V_T2, r0
  incr r0
  mvi V_POOL, r1
  cmpr r1, r0
  ble spawn_pool_ok
  mvo r0, V_POOL
spawn_pool_ok:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvii #V_P0, r1
  mvi V_T2, r2
  addr r2, r1
  mvo@ r0, r1
  mvi V_C, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvii #V_P1, r1
  mvi V_T2, r2
  addr r2, r1
  mvo@ r0, r1
  mvii #0, r0
  mvii #V_P2, r1
  mvi V_T2, r2
  addr r2, r1
  mvo@ r0, r1
  mvii #V_P3, r1
  mvi V_T2, r2
  addr r2, r1
  mvo@ r0, r1
  mvii #V_P4, r1
  mvi V_T2, r2
  addr r2, r1
  mvo@ r0, r1
  mvii #V_P5, r1
  mvi V_T2, r2
  addr r2, r1
  mvo@ r0, r1
  mvi V_A, r0
  mvii #nano_bp_create, r1
  addr r0, r1
  mvi@ r1, r2
  mvii #0xffff, r3
  cmpr r3, r2
  beq spawn_done
  mvi V_DEPTH, r0
  cmpi #2, r0
  bge spawn_done
  pshr r4
  mvi V_S, r0
  pshr r0
  mvi V_T2, r0
  mvo r0, V_S
  mvi V_DEPTH, r0
  incr r0
  mvo r0, V_DEPTH
  sll r2, 1
  mvii #nano_prog, r0
  addr r0, r2
  mvo r2, V_PC
  jsr r4, run
  mvi V_DEPTH, r0
  decr r0
  mvo r0, V_DEPTH
  pulr r0
  mvo r0, V_S
  pulr r4
  b run_next
spawn_done:
  b run_next

; --- variables ---
op_loadvar:
  mvi V_B, r1
  mvii #V_VARS, r2
  addr r1, r2
  mvi@ r2, r0
  b op_arith_store

op_storevar:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_A, r1
  mvii #V_VARS, r2
  addr r1, r2
  mvo@ r0, r2
  b run_next

op_ret:
  pulr r7
  jr r7

; --- destroy the current entity ---
op_destroy:
  mvii #V_ACTIVE, r1
  mvi V_S, r0
  addr r0, r1
  mvii #0, r0
  mvo@ r0, r1
  b run_next

; --- destroy every entity of type A ---
op_destroyent:
  mvii #0, r5
de_loop:
  mvi V_POOL, r0
  cmpr r0, r5
  bge de_done
  mvii #V_TYPE, r1
  addr r5, r1
  mvi@ r1, r0
  mvi V_A, r1
  cmpr r1, r0
  bneq de_next
  mvii #V_ACTIVE, r1
  addr r5, r1
  mvii #0, r0
  mvo@ r0, r1
de_next:
  incr r5
  b de_loop
de_done:
  b run_next

; --- destroy every active entity ---
op_destroyall:
  mvii #0, r5
da_loop:
  mvi V_POOL, r0
  cmpr r0, r5
  bge da_done
  mvii #V_ACTIVE, r1
  addr r5, r1
  mvii #0, r0
  mvo@ r0, r1
  incr r5
  b da_loop
da_done:
  b run_next

; --- COLLISION(type): 14-pixel box test against the current entity ---
op_collision:
  mvii #0, r5
coll_loop:
  mvi V_POOL, r0
  cmpr r0, r5
  bge coll_false
  mvi V_S, r0
  cmpr r0, r5
  beq coll_next
  mvii #V_ACTIVE, r1
  addr r5, r1
  mvi@ r1, r0
  beq coll_next
  mvii #V_TYPE, r1
  addr r5, r1
  mvi@ r1, r0
  mvi V_B, r1
  cmpr r1, r0
  bneq coll_next
  ; |p0[s] - p0[i]| < 14
  mvi V_S, r2
  mvii #V_P0, r1
  addr r2, r1
  mvi@ r1, r0
  mvii #V_P0, r1
  addr r5, r1
  mvi@ r1, r2
  subr r2, r0
  blt coll_dx_neg
  b coll_dx_abs
coll_dx_neg:
  comr r0
  incr r0
coll_dx_abs:
  cmpi #14, r0
  bge coll_next
  ; |p1[s] - p1[i]| < 14
  mvi V_S, r2
  mvii #V_P1, r1
  addr r2, r1
  mvi@ r1, r0
  mvii #V_P1, r1
  addr r5, r1
  mvi@ r1, r2
  subr r2, r0
  blt coll_dy_neg
  b coll_dy_abs
coll_dy_neg:
  comr r0
  incr r0
coll_dy_abs:
  cmpi #14, r0
  bge coll_next
  mvii #1, r0
  b op_arith_store
coll_next:
  incr r5
  b coll_loop
coll_false:
  mvii #0, r0
  b op_arith_store

; --- RANDOM_PROP: p[a][s] = low + random(high - low) ---
op_randomprop:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvo r0, V_T0          ; low
  mvi V_C, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r1
  mvi V_T0, r0
  cmpr r0, r1           ; r1 - r0
  bgt rp_range
  b rp_low
rp_range:
  subr r0, r1           ; span
  mvo r1, V_T1
  mvi V_RND, r0
  movr r0, r1
  sll r1, 2
  addr r1, r0
  incr r0
  mvo r0, V_RND
  andi #0xff, r0
  mvi V_T1, r1
rp_mod:
  cmpr r1, r0
  blt rp_mod_done
  subr r1, r0
  b rp_mod
rp_mod_done:
  mvi V_T0, r1
  addr r1, r0
  b rp_store
rp_low:
  mvi V_T0, r0
rp_store:
  mvo r0, V_T2
  mvi V_A, r0
  sll r0, 2
  mvii #V_P0, r1
  addr r0, r1
  mvi V_S, r0
  addr r0, r1
  mvi V_T2, r0
  mvo@ r0, r1
  b run_next

; --- PLAY_SOUND: short beep on PSG channel A ---
op_playsound:
  mvii #12, r0
  mvo r0, V_SND
  b run_next

; --- helper: R1 = BACKTAB cell for (R[b], R[c]) ---
; Preserves R3 (the text pointer); clobbers R0/R2.
calc_cell:
  mvi V_B, r0
  mvii #V_R0, r1
  addr r0, r1
  mvi@ r1, r0
  slr r0, 2
  slr r0, 2
  cmpi #20, r0
  blt cc_col_ok
  mvii #19, r0
cc_col_ok:
  mvo r0, V_T0
  mvi V_C, r0
  mvii #V_R0, r1
  addr r0, r1
  mvi@ r1, r0
  movr r0, r1
  addr r0, r1
  addr r0, r1
  slr r1, 2
  slr r1, 2
  slr r1, 2
  cmpi #11, r1
  blt cc_row_ok
  mvii #10, r1
cc_row_ok:
  movr r1, r2
  sll r2, 2
  movr r2, r1
  sll r1, 2
  addr r1, r2
  mvii #0x200, r1
  addr r2, r1
  mvi V_T0, r0
  addr r0, r1
  jr r5

; --- DRAW_TEXT: a = text index, R[b] = x, R[c] = y ---
op_drawtext:
  mvi V_A, r0
  mvii #nano_text_tab, r2
  addr r0, r2
  mvi@ r2, r3
  jsr r5, calc_cell
  mvii #20, r0
  mvi V_T0, r2
  subr r2, r0
  mvo r0, V_T1
dt_loop:
  mvi@ r3, r0
  incr r3
  cmpi #0x80, r0
  beq dt_done
  andr r0, r0
  beq dt_done
  cmpi #32, r0
  beq dt_space
  cmpi #65, r0
  blt dt_digit
  cmpi #91, r0
  bge dt_digit
  subi #65, r0
  addi #0x21, r0
  b dt_card
dt_digit:
  cmpi #48, r0
  blt dt_space
  cmpi #58, r0
  bge dt_space
  subi #48, r0
  addi #0x10, r0
  b dt_card
dt_space:
  mvii #0, r0
dt_card:
  sll r0, 2
  sll r0, 1
  addi #7, r0
  mvo@ r0, r1
  incr r1
  mvi V_T1, r0
  decr r0
  mvo r0, V_T1
  bneq dt_loop
dt_done:
  b run_next

; --- DRAW_VAR: a = variable index, R[b] = x, R[c] = y ---
; The digits are emitted inline (no nested subroutine) because the CP1610
; JR return path is fragile inside the P-code dispatch loop.
op_drawvar:
  jsr r5, calc_cell
  mvi V_A, r0
  mvii #V_VARS, r3
  addr r0, r3
  mvi@ r3, r2
  cmpi #1000, r2
  blt dv_ok
  mvii #999, r2
dv_ok:
  ; hundreds
  mvii #100, r3
  mvii #0, r0
dv_h:
  cmpr r3, r2
  blt dv_h_done
  subr r3, r2
  incr r0
  b dv_h
dv_h_done:
  mvo r0, V_T4
  ; tens
  mvii #10, r3
  mvii #0, r0
dv_t:
  cmpr r3, r2
  blt dv_t_done
  subr r3, r2
  incr r0
  b dv_t
dv_t_done:
  mvo r0, V_T5
  ; leading-zero suppression
  mvi V_T4, r0
  andr r0, r0
  bneq dv_all
  mvi V_T5, r0
  andr r0, r0
  bneq dv_last_two
  b dv_last_one
dv_all:
  mvi V_T4, r0
  addi #0x10, r0
  sll r0, 2
  sll r0, 1
  addi #7, r0
  mvo@ r0, r1
  incr r1
dv_last_two:
  mvi V_T5, r0
  addi #0x10, r0
  sll r0, 2
  sll r0, 1
  addi #7, r0
  mvo@ r0, r1
  incr r1
dv_last_one:
  addi #0x10, r2
  sll r2, 2
  sll r2, 1
  addi #7, r2
  mvo@ r2, r1
  incr r1
  b run_next

; --- SET_POSITION: p0[s] = R[b], p1[s] = R[c] ---
op_setpos:
  mvi V_B, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvii #V_P0, r1
  mvi V_S, r2
  addr r2, r1
  mvo@ r0, r1
  mvi V_C, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvii #V_P1, r1
  mvi V_S, r2
  addr r2, r1
  mvo@ r0, r1
  b run_next

; --- CLEAR_SCENE: destroy every entity except current ---
op_clearscene:
  mvii #0, r5
cs_loop:
  mvi V_POOL, r0
  cmpr r0, r5
  bge cs_done
  mvi V_S, r0
  cmpr r0, r5
  beq cs_next
  mvii #V_ACTIVE, r1
  addr r5, r1
  mvii #0, r0
  mvo@ r0, r1
cs_next:
  incr r5
  b cs_loop
cs_done:
  b run_next

; --- RANDOM_SEED: mix R[a] into V_RND ---
op_randseed:
  mvi V_A, r1
  mvii #V_R0, r2
  addr r1, r2
  mvi@ r2, r0
  mvi V_RND, r1
  xorr r1, r0
  bneq rs_nz
  mvii #1, r0
rs_nz:
  mvo r0, V_RND
  b run_next

; Dispatch table: the CPU indexes it directly (word addresses).
; build_nano.py patches these entries from the symbol table.
.org 0x55a0
jumptab:
  .dw op_nop, op_loadi, op_mov, op_add, op_sub, op_addi, op_subi
  .dw op_getprop, op_setprop, op_keydown, op_keypress, op_cmplt, op_cmpgt, op_cmpeq
  .dw op_jmp, op_jmpfalse, op_spawn, op_destroy, op_collision, op_nop, op_playsound
  .dw op_nop, op_nop, op_drawtext, op_nop, op_setpos, op_nop, op_nop
  .dw op_loadvar, op_storevar, op_drawvar, op_nop, op_nop, op_nop, op_ret
  .dw op_nop, op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
  .dw op_nop, op_nop, op_randomprop, op_nop, op_destroyent, op_destroyall, op_clearscene
  .dw op_nop, op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
  .dw op_nop, op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
  .dw op_nop, op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
  .dw op_nop, op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
  .dw op_nop, op_cmpne, op_cmple, op_cmpge, op_nop, op_nop, op_randseed
  .dw op_nop
