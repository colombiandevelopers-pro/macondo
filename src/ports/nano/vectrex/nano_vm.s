; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano P-code interpreter (Motorola 6809).
;
; The interpreter is deliberately small and original. It executes the same
; 4-byte words the Macondo compiler emits for every target (op,a,b,c) and
; shares the entity/property semantics documented in src/ports/native/
; maco_core.c. Only the operations listed in tools/build_nano.py are accepted
; by the build; anything else is rejected before a ROM is produced.

; ------------------------------------------------------------------ helpers
; X = &nano_r[index]
nano_reg_x:
        ldb     nano_aa
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        rts

nano_abs_d:
        tsta
        bpl     nano_abs_done
        coma
        comb
        addd    #1
nano_abs_done:
        rts

; D = D / 2, arithmetic
nano_asr_d:
        asra
        rorb
        rts

; ------------------------------------------------------------------ main loop
; Executes the event at nano_pc with entity nano_s until RET at depth 0.
nano_run:
next:
        ldx     nano_pc
        lda     ,x
        sta     nano_op
        lda     1,x
        sta     nano_aa
        lda     2,x
        sta     nano_bb
        lda     3,x
        sta     nano_cc
        ldd     2,x
        std     nano_imm
        leax    4,x
        stx     nano_pc

        ldb     nano_op
        cmpb    #84
        lbhs    next
        clra
        lslb
        rola
        ldx     #nano_jumptab
        ldx     d,x
        jmp     ,x

nano_jumptab:
        fdb     next, op_loadi, op_mov, op_add, op_sub, op_addi, op_subi
        fdb     op_getprop, op_setprop, op_keydown, op_keypress, op_cmplt, op_cmpgt, op_cmpeq
        fdb     op_jmp, op_jmpfalse, op_spawn, op_destroy, op_collision, next, op_playsound
        fdb     next, next, op_drawtext, next, op_setpos, next, next
        fdb     op_loadvar, op_storevar, op_drawvar, op_moveleft, op_moveright, op_movebyv0, op_ret
        fdb     next, next, next, next, next, next, next, next, next
        fdb     op_randomprop, next, op_destroyent, op_destroyall, op_clearscene
        fdb     next, next, next, next, next, next, next, next, next, next
        fdb     next, next, next, next, next, next, next, next, next, next
        fdb     next, next, next, next, next, next, next, next, next
        fdb     op_cmpne, op_cmple, op_cmpge, op_call, op_drawsprite, op_randomseed

; ------------------------------------------------------------------ registers
op_loadi:
        jsr     nano_reg_x
        ldd     nano_imm
        std     ,x
        lbra    next

op_mov:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        ldx     nano_t2
        std     ,x
        lbra    next

op_add:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     nano_t1
        addd    ,x
        ldx     nano_t2
        std     ,x
        lbra    next

op_sub:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     nano_t1
        subd    ,x
        ldx     nano_t2
        std     ,x
        lbra    next

op_addi:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_cc
        sex
        addd    nano_t1
        ldx     nano_t2
        std     ,x
        lbra    next

op_subi:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_cc
        sex
        std     nano_t0
        ldd     nano_t1
        subd    nano_t0
        ldx     nano_t2
        std     ,x
        lbra    next

; ------------------------------------------------------------------ compares
op_cmplt:
        lda     #0
        bra     cmp_common
op_cmpgt:
        lda     #1
        bra     cmp_common
op_cmpeq:
        lda     #2
        bra     cmp_common
op_cmpne:
        lda     #3
        bra     cmp_common
op_cmple:
        lda     #4
        bra     cmp_common
op_cmpge:
        lda     #5
cmp_common:
        sta     nano_t0
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,y
        ldd     nano_t1
        cmpd    ,y
        pshs    cc
        ldb     nano_t0
        cmpb    #0
        beq     sel_lt
        cmpb    #1
        beq     sel_gt
        cmpb    #2
        beq     sel_eq
        cmpb    #3
        beq     sel_ne
        cmpb    #4
        beq     sel_le
        bra     sel_ge
sel_lt:
        puls    cc
        blt     cmp_true
        bra     cmp_false
sel_gt:
        puls    cc
        bgt     cmp_true
        bra     cmp_false
sel_eq:
        puls    cc
        beq     cmp_true
        bra     cmp_false
sel_ne:
        puls    cc
        bne     cmp_true
        bra     cmp_false
sel_le:
        puls    cc
        ble     cmp_true
        bra     cmp_false
sel_ge:
        puls    cc
        bge     cmp_true
cmp_false:
        ldx     nano_t2
        ldd     #0
        std     ,x
        lbra    next
cmp_true:
        ldx     nano_t2
        ldd     #1
        std     ,x
        lbra    next

; ------------------------------------------------------------------ properties
op_getprop:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        addd    #nano_p0
        tfr     d,y
        ldb     nano_s
        clra
        lslb
        rola
        leay    d,y
        ldd     ,y
        ldx     nano_t2
        std     ,x
        lbra    next

op_setprop:
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        lda     nano_aa
        beq     setprop_x
        cmpa    #1
        beq     setprop_y
        bra     setprop_store
setprop_x:
        ldd     nano_t1
        cmpd    #0
        lbge    sp_x_pos
        ldd     #0
sp_x_pos:
        cmpd    #320
        lble    setprop_store_save
        ldd     #320
        bra     setprop_store_save
setprop_y:
        ldd     nano_t1
        cmpd    #0
        lbge    sp_y_pos
        ldd     #0
sp_y_pos:
        cmpd    #240
        lble    setprop_store_save
        ldd     #240
setprop_store_save:
        std     nano_t1
setprop_store:
        ldb     nano_aa
        clra
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        addd    #nano_p0
        tfr     d,y
        ldb     nano_s
        clra
        lslb
        rola
        leay    d,y
        ldd     nano_t1
        std     ,y
        lbra    next

op_setpos:
        ; x = r[b] clamped to 0..320
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        cmpd    #0
        lbge    setpos_x_pos
        ldd     #0
setpos_x_pos:
        cmpd    #320
        lble    setpos_x_ok
        ldd     #320
setpos_x_ok:
        std     nano_t1
        ; y = r[c] clamped to 0..240
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        cmpd    #0
        lbge    setpos_y_pos
        ldd     #0
setpos_y_pos:
        cmpd    #240
        lble    setpos_y_ok
        ldd     #240
setpos_y_ok:
        std     nano_t2
        ; p0[s]
        ldb     nano_s
        clra
        lslb
        rola
        addd    #nano_p0
        tfr     d,y
        ldd     nano_t1
        std     ,y
        ; p1[s]
        ldb     nano_s
        clra
        lslb
        rola
        addd    #nano_p1
        tfr     d,y
        ldd     nano_t2
        std     ,y
        lbra    next

; ------------------------------------------------------------------ input
op_keydown:
        lda     nano_bb
        cmpa    #7
        lbhs    key_zero
        ldx     #nano_masks
        ldb     nano_bb
        abx
        lda     nano_keys
        anda    ,x
        beq     key_zero
        ldd     #1
        bra     key_store
op_keypress:
        lda     nano_bb
        cmpa    #7
        bhs     key_zero
        ldx     #nano_masks
        ldb     nano_bb
        abx
        lda     nano_press
        anda    ,x
        beq     key_zero
        ldd     #1
        bra     key_store
key_zero:
        ldd     #0
key_store:
        std     nano_t1
        jsr     nano_reg_x
        ldd     nano_t1
        std     ,x
        lbra    next

nano_masks:
        fcb     1,2,4,8,16,32,64,128

; ------------------------------------------------------------------ control flow
op_jmp:
        ldd     nano_imm
        lslb
        rola
        lslb
        rola
        addd    #nano_prog
        std     nano_pc
        lbra    next

op_jmpfalse:
        jsr     nano_reg_x
        ldd     ,x
        lbne    next
        lbra    op_jmp

op_call:
        lda     nano_csp
        cmpa    #NCALL
        bhs     call_nostack
        ldb     #2
        mul
        addd    #nano_stack
        tfr     d,x
        ldd     nano_pc
        std     ,x
        inc     nano_csp
call_nostack:
        ldd     nano_imm
        lslb
        rola
        lslb
        rola
        addd    #nano_prog
        std     nano_pc
        lbra    next

op_ret:
        lda     nano_csp
        beq     ret_done
        deca
        sta     nano_csp
        ldb     #2
        mul
        addd    #nano_stack
        tfr     d,x
        ldd     ,x
        std     nano_pc
        lbra    next
ret_done:
        rts
