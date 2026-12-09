; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano interpreter, part 2: entities, variables, drawing queue and
; randomness. See nano_vm.s for the dispatch loop.

; ------------------------------------------------------------------ spawn
op_spawn:
        lda     nano_aa
        sta     nano_t0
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
        ldd     ,x
        std     nano_t2
        jsr     nano_spawn
        lbra    next

nano_spawn:
        clr     nano_i
spawn_find:
        lda     nano_i
        cmpa    #NENT
        lbhs    spawn_ret
        ldx     #nano_active
        ldb     nano_i
        abx
        lda     ,x
        beq     spawn_found
        inc     nano_i
        bra     spawn_find
spawn_found:
        lda     nano_i
        inca
        cmpa    nano_pool
        bls     spawn_pool_ok
        sta     nano_pool
spawn_pool_ok:
        ldx     #nano_gen
        ldb     nano_i
        abx
        inc     ,x
        ldx     #nano_active
        ldb     nano_i
        abx
        lda     #1
        sta     ,x
        ldx     #nano_type
        ldb     nano_i
        abx
        lda     nano_t0
        sta     ,x
        ; p0 = clamp_x(t1)
        ldd     nano_t1
        cmpd    #0
        bge     spawn_x0
        ldd     #0
spawn_x0:
        cmpd    #320
        ble     spawn_x1
        ldd     #320
spawn_x1:
        std     nano_t1
        ldx     #nano_p0
        ldb     nano_i
        lslb
        abx
        ldd     nano_t1
        std     ,x
        ; p1 = clamp_y(t2)
        ldd     nano_t2
        cmpd    #0
        bge     spawn_y0
        ldd     #0
spawn_y0:
        cmpd    #240
        ble     spawn_y1
        ldd     #240
spawn_y1:
        std     nano_t2
        ldx     #nano_p1
        ldb     nano_i
        lslb
        abx
        ldd     nano_t2
        std     ,x
        ; p2..p5 = 0
        ldx     #nano_p2
        ldb     nano_i
        lslb
        abx
        ldd     #0
        std     ,x
        ldx     #nano_p3
        ldb     nano_i
        lslb
        abx
        std     ,x
        ldx     #nano_p4
        ldb     nano_i
        lslb
        abx
        std     ,x
        ldx     #nano_p5
        ldb     nano_i
        lslb
        abx
        std     ,x
        ; create event, when defined and depth allows
        lda     nano_depth
        cmpa    #8
        bhs     spawn_ret
        ldx     #nano_bp_create
        ldb     nano_t0
        abx
        ldb     ,x
        cmpb    #$FF
        beq     spawn_ret
        clra
        lslb
        rola
        lslb
        rola
        addd    #nano_prog
        std     nano_t3
        lda     nano_s
        pshs    a
        ldd     nano_pc
        pshs    d
        inc     nano_depth
        lda     nano_i
        sta     nano_s
        ldd     nano_t3
        std     nano_pc
        jsr     nano_run
        dec     nano_depth
        puls    d
        std     nano_pc
        puls    a
        sta     nano_s
spawn_ret:
        rts

; ------------------------------------------------------------------ destroy
op_destroy:
        ldx     #nano_active
        ldb     nano_s
        abx
        clr     ,x
        rts

op_destroyent:
        lda     nano_aa
        sta     nano_t0
        clr     nano_t1
        lda     nano_s
        cmpa    #$FF
        beq     de_clear
        ldx     #nano_active
        ldb     nano_s
        abx
        lda     ,x
        beq     de_clear
        ldx     #nano_type
        ldb     nano_s
        abx
        lda     ,x
        cmpa    nano_t0
        bne     de_clear
        lda     #1
        sta     nano_t1
de_clear:
        clr     nano_i
de_loop:
        lda     nano_i
        cmpa    nano_pool
        bhs     de_done
        ldx     #nano_type
        ldb     nano_i
        abx
        lda     ,x
        cmpa    nano_t0
        bne     de_next
        ldx     #nano_active
        ldb     nano_i
        abx
        clr     ,x
de_next:
        inc     nano_i
        bra     de_loop
de_done:
        lda     nano_t1
        beq     de_cont
        rts
de_cont:
        lbra    next

op_destroyall:
        clr     nano_i
da_loop:
        lda     nano_i
        cmpa    nano_pool
        bhs     da_done
        ldx     #nano_active
        ldb     nano_i
        abx
        clr     ,x
        inc     nano_i
        bra     da_loop
da_done:
        rts

op_clearscene:
        clr     nano_i
cs_loop:
        lda     nano_i
        cmpa    nano_pool
        bhs     cs_done
        cmpa    nano_s
        beq     cs_next
        ldx     #nano_active
        ldb     nano_i
        abx
        clr     ,x
cs_next:
        inc     nano_i
        bra     cs_loop
cs_done:
        lbra    next

; ------------------------------------------------------------------ collision
op_collision:
        jsr     nano_reg_x
        stx     nano_t3
        clr     nano_i
coll_loop:
        lda     nano_i
        cmpa    nano_pool
        bhs     coll_zero
        cmpa    nano_s
        beq     coll_next
        ldx     #nano_active
        ldb     nano_i
        abx
        lda     ,x
        beq     coll_next
        ldx     #nano_type
        ldb     nano_i
        abx
        lda     ,x
        cmpa    nano_bb
        bne     coll_next
        ; |p0[s]-p0[i]| < 14
        ldb     nano_s
        lslb
        ldx     #nano_p0
        abx
        ldd     ,x
        std     nano_t0
        ldb     nano_i
        lslb
        ldx     #nano_p0
        abx
        ldd     nano_t0
        subd    ,x
        jsr     nano_abs_d
        cmpd    #14
        bge     coll_next
        ; |p1[s]-p1[i]| < 14
        ldb     nano_s
        lslb
        ldx     #nano_p1
        abx
        ldd     ,x
        std     nano_t0
        ldb     nano_i
        lslb
        ldx     #nano_p1
        abx
        ldd     nano_t0
        subd    ,x
        jsr     nano_abs_d
        cmpd    #14
        bge     coll_next
        ldd     #1
        bra     coll_store
coll_next:
        inc     nano_i
        bra     coll_loop
coll_zero:
        ldd     #0
coll_store:
        ldx     nano_t3
        std     ,x
        lbra    next

; ------------------------------------------------------------------ variables
op_loadvar:
        jsr     nano_reg_x
        stx     nano_t2
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_vars
        tfr     d,x
        ldd     ,x
        ldx     nano_t2
        std     ,x
        lbra    next

op_storevar:
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_aa
        clra
        lslb
        rola
        addd    #nano_vars
        tfr     d,x
        ldd     nano_t1
        std     ,x
        lbra    next

; ------------------------------------------------------------------ draw queue
; nano_t0 = kind (1 text, 2 integer, 3 shape), nano_t1 = id/graph,
; nano_t2 = x, nano_t3 = y.
nano_qadd:
        lda     nano_qcount
        cmpa    #16
        bhs     qadd_done
        ldb     nano_qcount
        clra
        lslb
        rola
        lslb
        rola
        lslb
        rola
        addd    #nano_queue
        tfr     d,x
        lda     nano_t0
        sta     ,x
        ldd     nano_t1
        std     2,x
        ldd     nano_t2
        std     4,x
        ldd     nano_t3
        std     6,x
        inc     nano_qcount
qadd_done:
        rts

op_drawtext:
        lda     #1
        sta     nano_t0
        lda     nano_aa
        sta     nano_t1
        clr     nano_t1+1
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t2
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t3
        jsr     nano_qadd
        lbra    next

op_drawvar:
        lda     #2
        sta     nano_t0
        lda     nano_aa
        sta     nano_t1
        clr     nano_t1+1
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t2
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t3
        jsr     nano_qadd
        lbra    next

op_drawsprite:
        lda     #3
        sta     nano_t0
        ldb     nano_aa
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t1
        ldb     nano_bb
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t2
        ldb     nano_cc
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        std     nano_t3
        jsr     nano_qadd
        lbra    next

op_playsound:
        ; A short, deterministic click keeps the demos lively without needing
        ; an asset pipeline. The Vectrex beep is generated by the platform.
        lda     nano_aa
        sta     nano_beep
        lbra    next

; ------------------------------------------------------------------ movement
op_moveleft:
        lda     nano_bb
        cmpa    #7
        lbhs    next
        ldx     #nano_masks
        ldb     nano_bb
        abx
        lda     nano_keys
        anda    ,x
        lbeq    next
        ldb     nano_cc
        sex
        std     nano_t0
        ldx     #nano_p0
        ldb     nano_s
        lslb
        abx
        ldd     ,x
        subd    nano_t0
        cmpd    #0
        bge     ml_pos
        ldd     #0
ml_pos:
        cmpd    #320
        ble     ml_ok
        ldd     #320
ml_ok:
        std     ,x
        lbra    next

op_moveright:
        lda     nano_bb
        cmpa    #7
        lbhs    next
        ldx     #nano_masks
        ldb     nano_bb
        abx
        lda     nano_keys
        anda    ,x
        lbeq    next
        ldb     nano_cc
        sex
        std     nano_t0
        ldx     #nano_p0
        ldb     nano_s
        lslb
        abx
        ldd     ,x
        addd    nano_t0
        cmpd    #0
        bge     mr_pos
        ldd     #0
mr_pos:
        cmpd    #320
        ble     mr_ok
        ldd     #320
mr_ok:
        std     ,x
        lbra    next

op_movebyv0:
        ldx     #nano_p4
        ldb     nano_s
        lslb
        abx
        ldd     ,x
        std     nano_t0
        ldx     #nano_p0
        ldb     nano_s
        lslb
        abx
        ldd     ,x
        addd    nano_t0
        cmpd    #0
        bge     mb_pos
        ldd     #0
mb_pos:
        cmpd    #320
        ble     mb_ok
        ldd     #320
mb_ok:
        std     ,x
        lbra    next

; ------------------------------------------------------------------ randomness
op_randomprop:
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
        ldd     ,x
        std     nano_t2
        jsr     nano_rand_range
        std     nano_t1
        ; p_a[s]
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

op_randomseed:
        ldb     nano_aa
        clra
        lslb
        rola
        addd    #nano_r
        tfr     d,x
        ldd     ,x
        eora    nano_rnd
        eorb    nano_rnd+1
        std     nano_rnd
        cmpd    #0
        bne     rs_done
        ldd     #1
        std     nano_rnd
rs_done:
        lbra    next

; D = low + (rnd % span)
nano_rand_range:
        ldd     nano_t2
        cmpd    nano_t1
        ble     rr_low
        ; xorshift: rnd ^= rnd<<7
        ldd     nano_rnd
        std     nano_t3
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        eora    nano_t3
        eorb    nano_t3+1
        std     nano_rnd
        ; rnd ^= rnd>>9
        std     nano_t3
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        lsra
        rorb
        eora    nano_t3
        eorb    nano_t3+1
        std     nano_rnd
        ; rnd ^= rnd<<8
        std     nano_t3
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        lslb
        rola
        eora    nano_t3
        eorb    nano_t3+1
        std     nano_rnd
        ; span = high - low + 1
        ldd     nano_t2
        subd    nano_t1
        addd    #1
        std     nano_t3
        ; remainder of the low byte by the span (small ranges in Nano games)
        ldb     nano_rnd+1
        clra
rr_mod:
        cmpd    nano_t3
        blo     rr_mod_done
        subd    nano_t3
        bra     rr_mod
rr_mod_done:
        addd    nano_t1
        rts
rr_low:
        ldd     nano_t1
        rts

; D = D % X (unsigned 16-bit restoring division); returns remainder in D.
nano_umod:
        std     nano_t0
        stx     nano_t2
        clr     nano_t1
        clr     nano_t1+1
        clr     nano_t3
        clr     nano_t3+1
        ldx     #16
umod_loop:
        lsl     nano_t0+1
        rol     nano_t0
        rol     nano_t1+1
        rol     nano_t1
        lsl     nano_t3+1
        rol     nano_t3
        ldd     nano_t1
        cmpd    nano_t2
        blo     umod_nosub
        subd    nano_t2
        std     nano_t1
        lda     nano_t3+1
        ora     #1
        sta     nano_t3+1
umod_nosub:
        leax    -1,x
        bne     umod_loop
        ldd     nano_t1
        rts
