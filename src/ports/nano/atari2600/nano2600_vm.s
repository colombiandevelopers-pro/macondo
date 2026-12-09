; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - 6502 P-code interpreter for the Atari 2600.
; Fixed 4-byte words (op, a, b, c); big-endian 16-bit immediates.

run:
next:
        ldy     #0
        lda     (PC),y
        sta     OPCODE
        iny
        lda     (PC),y
        sta     AA
        iny
        lda     (PC),y
        sta     BB
        iny
        lda     (PC),y
        sta     CC
        clc
        lda     PC
        adc     #4
        sta     PC
        lda     PC+1
        adc     #0
        sta     PC+1
        lda     OPCODE
        cmp     #85
        bcs     bad_op
        asl     a
        tax
        lda     jumptab,x
        sta     PTR
        lda     jumptab+1,x
        sta     PTR+1
        jmp     (PTR)
bad_op:
        lda     #19
        sta     V0
        rts

jumptab:
        .word   op_nop          ; 0
        .word   op_loadi        ; 1
        .word   op_mov          ; 2
        .word   op_add          ; 3
        .word   op_sub          ; 4
        .word   op_addi         ; 5
        .word   op_subi         ; 6
        .word   op_getprop      ; 7
        .word   op_setprop      ; 8
        .word   op_keydown      ; 9
        .word   op_keypress     ; 10
        .word   op_cmplt        ; 11
        .word   op_cmpgt        ; 12
        .word   op_cmpeq        ; 13
        .word   op_jmp          ; 14
        .word   op_jmpfalse     ; 15
        .word   op_spawn        ; 16
        .word   op_destroy      ; 17
        .word   op_collision    ; 18
        .word   op_nop          ; 19 add_score
        .word   op_playsound    ; 20 play_sound
        .word   op_nop          ; 21 set_font
        .word   op_nop          ; 22 set_text_color
        .word   op_nop          ; 23 draw_text
        .word   op_nop          ; 24 draw_score
        .word   op_setpos       ; 25
        .word   op_nop          ; 26 inc_score
        .word   op_nop          ; 27 draw_score_text
        .word   op_loadvar      ; 28
        .word   op_storevar     ; 29
        .word   op_nop          ; 30 draw_var
        .word   op_moveleft     ; 31
        .word   op_moveright    ; 32
        .word   op_movebyv0     ; 33
        .word   op_ret          ; 34
        .word   op_nop          ; 35 play_music
        .word   op_nop          ; 36 draw_background
        .word   op_nop          ; 37 set_fade_color
        .word   op_nop          ; 38 fade_in
        .word   op_nop          ; 39 fade_out
        .word   op_nop          ; 40 save_var
        .word   op_nop          ; 41 restore_var
        .word   op_nop          ; 42 set_string
        .word   op_nop          ; 43 copy_var
        .word   op_randomprop   ; 44
        .word   op_nop          ; 45 respawn_collision
        .word   op_destroyent   ; 46
        .word   op_destroyall   ; 47
        .word   op_clearscene   ; 48
        .word   op_nop          ; 49 set_tilemap
        .word   op_nop          ; 50 clear_tilemap
        .word   op_nop          ; 51 clear_background
        .word   op_nop          ; 52 stop_sfx
        .word   op_nop          ; 53 stop_music
        .word   op_nop          ; 54 load_resource
        .word   op_nop          ; 55 unload_resource
        .word   op_nop          ; 56 resource_ready
        .word   op_nop, op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
        .word   op_nop, op_nop, op_nop, op_nop, op_nop, op_nop
        .word   op_nop          ; 63
        .word   op_nop          ; 64
        .word   op_nop          ; 65
        .word   op_nop          ; 66
        .word   op_nop          ; 67
        .word   op_nop          ; 68
        .word   op_nop          ; 69
        .word   op_nop          ; 70 mul
        .word   op_nop          ; 71 div
        .word   op_nop          ; 72 mod
        .word   op_nop          ; 73
        .word   op_nop          ; 74
        .word   op_nop          ; 75
        .word   op_nop          ; 76
        .word   op_nop          ; 77
        .word   op_cmpne        ; 78
        .word   op_cmple        ; 79
        .word   op_cmpge        ; 80
        .word   op_nop          ; 81 call
        .word   op_nop          ; 82 draw_sprite
        .word   op_randomseed   ; 83
        .word   op_nop          ; 84 set_mode

op_nop:
        jmp     next
op_playsound:
        lda     AA
        beq     ps_done
        lda     #24
        sta     SND
ps_done:
        jmp     next
op_ret:
        rts

; ------------------------------------------------------------------ registers
op_loadi:
        lda     CC
        sta     TMP
        lda     BB
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next
op_mov:
        lda     BB
        jsr     load_reg
        lda     AA
        jsr     store_reg
        jmp     next

op_add:
        lda     BB
        jsr     load_reg
        lda     TMP
        sta     TMP2
        lda     TMP+1
        sta     TMP2+1
        lda     CC
        jsr     load_reg
        clc
        lda     TMP2
        adc     TMP
        sta     TMP
        lda     TMP2+1
        adc     TMP+1
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next
op_sub:
        lda     BB
        jsr     load_reg
        lda     TMP
        sta     TMP2
        lda     TMP+1
        sta     TMP2+1
        lda     CC
        jsr     load_reg
        sec
        lda     TMP2
        sbc     TMP
        sta     TMP
        lda     TMP2+1
        sbc     TMP+1
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next

op_addi:
        lda     CC
        sta     TMP2
        lda     #0
        sta     TMP2+1
        lda     CC
        bpl     addi_pos
        lda     #$FF
        sta     TMP2+1
addi_pos:
        lda     BB
        jsr     load_reg
        clc
        lda     TMP
        adc     TMP2
        sta     TMP
        lda     TMP+1
        adc     TMP2+1
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next
op_subi:
        lda     CC
        sta     TMP2
        lda     #0
        sta     TMP2+1
        lda     CC
        bpl     subi_pos
        lda     #$FF
        sta     TMP2+1
subi_pos:
        lda     BB
        jsr     load_reg
        sec
        lda     TMP
        sbc     TMP2
        sta     TMP
        lda     TMP+1
        sbc     TMP2+1
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next

; ------------------------------------------------------------------ properties
op_getprop:
        lda     BB
        jsr     load_prop
        lda     AA
        jsr     store_reg
        jmp     next
op_setprop:
        lda     BB
        jsr     load_reg
        lda     AA
        cmp     #0
        beq     setprop_x
        cmp     #1
        beq     setprop_y
setprop_store:
        lda     AA
        jsr     store_prop
        jmp     next
setprop_x:
        jsr     clamp_x
        jmp     setprop_store
setprop_y:
        jsr     clamp_y
        jmp     setprop_store

op_setpos:
        lda     BB
        jsr     load_reg
        jsr     clamp_x
        lda     #0
        jsr     store_prop
        lda     CC
        jsr     load_reg
        jsr     clamp_y
        lda     #1
        jsr     store_prop
        jmp     next

; ------------------------------------------------------------------ input
op_keydown:
        lda     BB
        jsr     key_test_down
        jmp     key_store
op_keypress:
        lda     BB
        jsr     key_test_press
key_store:
        sta     TMP
        lda     #0
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next

key_test_down:
        cmp     #7
        bcs     kt_zero
        tax
        lda     #1
        cpx     #0
        beq     kt_and_down
kt_shift_down:
        asl     a
        dex
        bne     kt_shift_down
kt_and_down:
        and     KEYS
        beq     kt_zero
        lda     #1
        rts
key_test_press:
        cmp     #7
        bcs     kt_zero
        tax
        lda     #1
        cpx     #0
        beq     kt_and_press
kt_shift_press:
        asl     a
        dex
        bne     kt_shift_press
kt_and_press:
        and     PRESS
        beq     kt_zero
        lda     #1
        rts
kt_zero:
        lda     #0
        rts

; ------------------------------------------------------------------ compares
op_cmplt:
        jsr     cmp_setup
        cmp     #$FF
        beq     cmp_true
        jmp     cmp_false
op_cmpgt:
        jsr     cmp_setup
        cmp     #1
        beq     cmp_true
        jmp     cmp_false
op_cmpeq:
        jsr     cmp_setup
        cmp     #0
        beq     cmp_true
        jmp     cmp_false
op_cmpne:
        jsr     cmp_setup
        cmp     #0
        bne     cmp_true
        jmp     cmp_false
op_cmple:
        jsr     cmp_setup
        cmp     #1
        bne     cmp_true
        jmp     cmp_false
op_cmpge:
        jsr     cmp_setup
        cmp     #$FF
        bne     cmp_true
cmp_false:
        lda     #0
        jmp     cmp_store
cmp_true:
        lda     #1
cmp_store:
        sta     TMP
        lda     #0
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next

cmp_setup:
        lda     BB
        jsr     load_reg
        lda     TMP
        sta     TMP2            ; b low
        lda     TMP+1
        sta     TMP2+1          ; b high
        lda     CC
        jsr     load_reg        ; TMP = c
        lda     TMP2+1
        eor     #$80
        sta     IMM
        lda     TMP+1
        eor     #$80
        cmp     IMM             ; c' - b'
        bcc     cmp_greater     ; c' < b' => b > c
        bne     cmp_less        ; c' > b' => b < c
        lda     TMP2
        cmp     TMP
        beq     cmp_equal
        bcs     cmp_greater
        jmp     cmp_less
cmp_greater:
        lda     #1
        rts
cmp_less:
        lda     #$FF
        rts
cmp_equal:
        lda     #0
        rts

; ------------------------------------------------------------------ flow
op_jmp:
        jsr     calc_target
        jmp     next
op_jmpfalse:
        lda     AA
        jsr     load_reg
        lda     TMP
        ora     TMP+1
        beq     jf_do
        jmp     next
jf_do:
        jsr     calc_target
        jmp     next

calc_target:
        lda     CC
        sta     TMP
        lda     BB
        sta     TMP+1
        asl     TMP
        rol     TMP+1
        asl     TMP
        rol     TMP+1
        clc
        lda     TMP
        adc     #<nano_prog
        sta     PC
        lda     TMP+1
        adc     #>nano_prog
        sta     PC+1
        rts

; ------------------------------------------------------------------ entities
op_spawn:
        lda     AA
        sta     IMM             ; type
        lda     BB
        jsr     load_reg
        lda     TMP
        sta     PTR             ; x low
        lda     TMP+1
        sta     PTR+1           ; x high
        lda     CC
        jsr     load_reg
        lda     TMP
        sta     TMP2            ; y low
        lda     TMP+1
        sta     TMP2+1          ; y high
        ; find a free slot
        lda     ACTIVE
        beq     spawn_slot0
        lda     ACTIVE+1
        beq     spawn_slot1
        jmp     next
spawn_slot0:
        lda     #0
        jmp     spawn_found
spawn_slot1:
        lda     #1
spawn_found:
        sta     PTR2            ; slot
        clc
        adc     #1
        cmp     POOL
        bcc     spawn_pool_ok
        sta     POOL
spawn_pool_ok:
        ldx     PTR2
        inc     GEN,x
        lda     #1
        sta     ACTIVE,x
        lda     IMM
        sta     TYPE,x
        ; p0 = clamp_x(x)
        lda     PTR
        sta     TMP
        lda     PTR+1
        sta     TMP+1
        jsr     clamp_x
        ldx     PTR2
        txa
        asl     a
        tax
        lda     TMP
        sta     P0,x
        lda     TMP+1
        sta     P0+1,x
        ; p1 = clamp_y(y)
        lda     TMP2
        sta     TMP
        lda     TMP2+1
        sta     TMP+1
        jsr     clamp_y
        ldx     PTR2
        txa
        asl     a
        clc
        adc     #4
        tax
        lda     TMP
        sta     P0,x
        lda     TMP+1
        sta     P0+1,x
        ; p2..p5 = 0
        ldx     PTR2
        txa
        asl     a
        clc
        adc     #8
        tax
        lda     #0
        sta     P0,x
        sta     P0+1,x
        inx
        inx
        inx
        inx
        sta     P0,x
        sta     P0+1,x
        inx
        inx
        inx
        inx
        sta     P0,x
        sta     P0+1,x
        inx
        inx
        inx
        inx
        sta     P0,x
        sta     P0+1,x
        ; save the caller's S/PC in the slot for this depth
        ldx     DEPTH
        lda     S
        sta     SAVE_S,x
        txa
        asl     a
        tax
        lda     PC
        sta     SAVE_PC,x
        lda     PC+1
        sta     SAVE_PC+1,x
        lda     PTR2
        sta     S
        ; create event, when defined and depth allows
        lda     DEPTH
        cmp     #2
        bcs     spawn_restore
        ldx     IMM
        lda     nano_bp_create,x
        cmp     #$FF
        beq     spawn_restore
        sta     TMP
        lda     #0
        sta     TMP+1
        asl     TMP
        rol     TMP+1
        asl     TMP
        rol     TMP+1
        inc     DEPTH
        clc
        lda     TMP
        adc     #<nano_prog
        sta     PC
        lda     TMP+1
        adc     #>nano_prog
        sta     PC+1
        jsr     run
        dec     DEPTH
spawn_restore:
        ldx     DEPTH
        lda     SAVE_S,x
        sta     S
        txa
        asl     a
        tax
        lda     SAVE_PC,x
        sta     PC
        lda     SAVE_PC+1,x
        sta     PC+1
        jmp     next

op_destroy:
        ldx     S
        lda     #0
        sta     ACTIVE,x
        rts

op_collision:
        lda     #0
        sta     IMM
coll_loop:
        lda     IMM
        cmp     POOL
        bcs     coll_zero
        cmp     S
        beq     coll_next
        tax
        lda     ACTIVE,x
        beq     coll_next
        lda     TYPE,x
        cmp     BB
        bne     coll_next
        ; dx = p0[s] - p0[i]
        lda     S
        asl     a
        tax
        lda     P0,x
        sta     TMP
        lda     P0+1,x
        sta     TMP+1
        lda     IMM
        asl     a
        tax
        sec
        lda     TMP
        sbc     P0,x
        sta     TMP
        lda     TMP+1
        sbc     P0+1,x
        sta     TMP+1
        jsr     abs16
        lda     TMP+1
        bne     coll_next
        lda     TMP
        cmp     #14
        bcs     coll_next
        ; dy
        lda     S
        asl     a
        tax
        lda     P0+4,x
        sta     TMP
        lda     P0+5,x
        sta     TMP+1
        lda     IMM
        asl     a
        tax
        sec
        lda     TMP
        sbc     P0+4,x
        sta     TMP
        lda     TMP+1
        sbc     P0+5,x
        sta     TMP+1
        jsr     abs16
        lda     TMP+1
        bne     coll_next
        lda     TMP
        cmp     #14
        bcs     coll_next
        lda     #1
        jmp     coll_store
coll_next:
        inc     IMM
        jmp     coll_loop
coll_zero:
        lda     #0
coll_store:
        sta     TMP
        lda     #0
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next

op_destroyent:
        lda     #0
        sta     IMM
de_loop:
        lda     IMM
        cmp     POOL
        bcs     de_done
        tax
        lda     TYPE,x
        cmp     AA
        bne     de_next
        lda     #0
        sta     ACTIVE,x
de_next:
        inc     IMM
        jmp     de_loop
de_done:
        ldx     S
        lda     TYPE,x
        cmp     AA
        bne     de_continue
        lda     ACTIVE,x
        beq     de_continue
        rts
de_continue:
        jmp     next

op_destroyall:
        lda     #0
        sta     IMM
da_loop:
        lda     IMM
        cmp     POOL
        bcs     da_done
        tax
        lda     #0
        sta     ACTIVE,x
        inc     IMM
        jmp     da_loop
da_done:
        rts

op_clearscene:
        lda     #0
        sta     IMM
cs_loop:
        lda     IMM
        cmp     POOL
        bcs     cs_done
        cmp     S
        beq     cs_next
        tax
        lda     #0
        sta     ACTIVE,x
cs_next:
        inc     IMM
        jmp     cs_loop
cs_done:
        jmp     next

; ------------------------------------------------------------------ variables
op_loadvar:
        lda     BB
        asl     a
        tax
        lda     V0,x
        sta     TMP
        lda     V0+1,x
        sta     TMP+1
        lda     AA
        jsr     store_reg
        jmp     next
op_storevar:
        lda     BB
        jsr     load_reg
        lda     AA
        asl     a
        tax
        lda     TMP
        sta     V0,x
        lda     TMP+1
        sta     V0+1,x
        jmp     next

; ------------------------------------------------------------------ movement
op_moveleft:
        lda     BB
        jsr     key_test_down
        beq     ml_done
        ldx     S
        txa
        asl     a
        tax
        lda     P0,x
        sta     TMP
        lda     P0+1,x
        sta     TMP+1
        lda     CC
        jsr     sign_extend
        sec
        lda     TMP
        sbc     TMP2
        sta     TMP
        lda     TMP+1
        sbc     TMP2+1
        sta     TMP+1
        jsr     clamp_x
        ldx     S
        txa
        asl     a
        tax
        lda     TMP
        sta     P0,x
        lda     TMP+1
        sta     P0+1,x
ml_done:
        jmp     next

op_moveright:
        lda     BB
        jsr     key_test_down
        beq     mr_done
        ldx     S
        txa
        asl     a
        tax
        lda     P0,x
        sta     TMP
        lda     P0+1,x
        sta     TMP+1
        lda     CC
        jsr     sign_extend
        clc
        lda     TMP
        adc     TMP2
        sta     TMP
        lda     TMP+1
        adc     TMP2+1
        sta     TMP+1
        jsr     clamp_x
        ldx     S
        txa
        asl     a
        tax
        lda     TMP
        sta     P0,x
        lda     TMP+1
        sta     P0+1,x
mr_done:
        jmp     next

op_movebyv0:
        ldx     S
        txa
        asl     a
        tax
        lda     P0,x
        sta     TMP
        lda     P0+1,x
        sta     TMP+1
        lda     P0+16,x
        sta     TMP2
        lda     P0+17,x
        sta     TMP2+1
        clc
        lda     TMP
        adc     TMP2
        sta     TMP
        lda     TMP+1
        adc     TMP2+1
        sta     TMP+1
        jsr     clamp_x
        ldx     S
        txa
        asl     a
        tax
        lda     TMP
        sta     P0,x
        lda     TMP+1
        sta     P0+1,x
        jmp     next

; A -> TMP2 (sign-extended)
sign_extend:
        sta     TMP2
        lda     #0
        sta     TMP2+1
        lda     TMP2
        bpl     se_done
        lda     #$FF
        sta     TMP2+1
se_done:
        rts

; ------------------------------------------------------------------ randomness
op_randomprop:
        lda     BB
        jsr     load_reg
        lda     TMP
        sta     IMM             ; low
        lda     CC
        jsr     load_reg
        lda     TMP
        sta     TMP2            ; high
        lda     IMM
        sta     TMP             ; low
        jsr     random_range
        lda     AA
        jsr     store_prop
        jmp     next

op_randomseed:
        lda     AA
        jsr     load_reg
        lda     TMP
        eor     RND
        sta     RND
        lda     TMP+1
        eor     RND+1
        sta     RND+1
        lda     RND
        ora     RND+1
        bne     rs_done
        lda     #1
        sta     RND
rs_done:
        jmp     next

; TMP=low, TMP2=high -> TMP=result
random_range:
        lda     TMP2
        cmp     TMP
        bcc     rr_low
        beq     rr_low
        sec
        sbc     TMP
        sta     PTR
        inc     PTR
        lda     RND
        asl     a
        rol     RND+1
        bcc     rr_noeor
        eor     #$1D
rr_noeor:
        sta     RND
rr_mod:
        cmp     PTR
        bcc     rr_done
        sbc     PTR
        jmp     rr_mod
rr_done:
        clc
        adc     TMP
        sta     TMP
        lda     #0
        sta     TMP+1
        rts
rr_low:
        lda     #0
        sta     TMP+1
        rts
