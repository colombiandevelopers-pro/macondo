; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - Vectrex kernel and cartridge entry point.
; Vector shapes are drawn with the documented Vectrex BIOS entry points; no
; BIOS code or data is included in this file.

        org     $0000
        include "vectrex.inc"
        include "nano_defs.inc"

; ---------------------------------------------------------------- cartridge
        fcb     $67,$20
        fcc     "GCE 2026"
        fcb     $80
        fdb     music
        fdb     $F850
        fdb     $20C8
        fcc     "NANO VECTREX"
        fcb     $80,$00

; ---------------------------------------------------------------- entry
start:
        lds     #Vec_Default_Stk
        jsr     nano_init
frame:
        jsr     Wait_Recal
        jsr     nano_read_keys
        jsr     nano_step
        jsr     nano_render
        bra     frame

music:
        fdb     $FEE8
        fdb     $FEB6
        fcb     $00,$80
        fcb     $00,$80

; ---------------------------------------------------------------- init
nano_init:
        clr     nano_pool
        clr     nano_csp
        clr     nano_depth
        clr     nano_qcount
        clr     nano_beep
        ldd     #$79F5
        std     nano_rnd
        lda     #$FF
        sta     nano_s
        ldx     #nano_active
        ldb     #24
zi_loop:
        clr     ,x+
        decb
        bne     zi_loop
        ldx     #nano_r
        ldb     #32
zr_loop:
        clr     ,x+
        decb
        bne     zr_loop
        ldx     #nano_var_init
        ldy     #nano_vars
        ldd     ,x
        std     ,y
        ldd     2,x
        std     2,y
        ldd     4,x
        std     4,y
        ldd     6,x
        std     6,y
        ldd     8,x
        std     8,y
        ldd     10,x
        std     10,y
        ldd     12,x
        std     12,y
        ldd     14,x
        std     14,y
        ldd     16,x
        std     16,y
        ldd     18,x
        std     18,y
        ldd     20,x
        std     20,y
        ldd     22,x
        std     22,y
        ldd     24,x
        std     24,y
        ldd     26,x
        std     26,y
        ldd     28,x
        std     28,y
        ldd     30,x
        std     30,y
        ldd     nano_entry
        cmpd    #$FFFF
        beq     zi_done
        lslb
        rola
        lslb
        rola
        addd    #nano_prog
        std     nano_pc
        lda     #$FF
        sta     nano_s
        jsr     nano_run
zi_done:
        clr     nano_qcount
        rts

; ---------------------------------------------------------------- input
nano_read_keys:
        jsr     Joy_Digital
        jsr     Read_Btns
        clr     nano_keys
        clr     nano_press
        lda     Vec_Joy_1_X
        cmpa    #-24
        bge     rk_right
        lda     nano_keys
        ora     #1
        sta     nano_keys
rk_right:
        lda     Vec_Joy_1_X
        cmpa    #24
        ble     rk_up
        lda     nano_keys
        ora     #2
        sta     nano_keys
rk_up:
        lda     Vec_Joy_1_Y
        cmpa    #24
        ble     rk_down
        lda     nano_keys
        ora     #4
        sta     nano_keys
rk_down:
        lda     Vec_Joy_1_Y
        cmpa    #-24
        bge     rk_fire
        lda     nano_keys
        ora     #8
        sta     nano_keys
rk_fire:
        lda     Vec_Btn_State
        bita    #1
        beq     rk_enter
        lda     nano_keys
        ora     #16
        sta     nano_keys
rk_enter:
        lda     Vec_Btn_State
        bita    #8
        beq     rk_press
        lda     nano_keys
        ora     #64
        sta     nano_keys
rk_press:
        lda     Vec_Buttons
        bita    #1
        beq     rk_p2
        lda     nano_press
        ora     #16
        sta     nano_press
rk_p2:
        lda     Vec_Buttons
        bita    #8
        beq     rk_done
        lda     nano_press
        ora     #64
        sta     nano_press
rk_done:
        rts

; ---------------------------------------------------------------- step
; Calls the update event of every active entity, mirroring step_frame() in
; src/ports/native/maco_core.c (trailing free slots are trimmed first).
nano_step:
trim_loop:
        lda     nano_pool
        beq     trim_done
        deca
        sta     nano_t0
        ldx     #nano_active
        ldb     nano_t0
        abx
        lda     ,x
        bne     trim_done
        lda     nano_t0
        sta     nano_pool
        bra     trim_loop
trim_done:
        clr     nano_frame
step_loop:
        lda     nano_frame
        cmpa    nano_pool
        bhs     step_done
        ldx     #nano_active
        ldb     nano_frame
        abx
        lda     ,x
        beq     step_next
        lda     nano_frame
        sta     nano_s
        ldx     #nano_type
        ldb     nano_frame
        abx
        ldb     ,x
        ldx     #nano_bp_update
        abx
        ldb     ,x
        cmpb    #$FF
        beq     step_next
        clra
        lslb
        rola
        lslb
        rola
        addd    #nano_prog
        std     nano_pc
        jsr     nano_run
step_next:
        inc     nano_frame
        bra     step_loop
step_done:
        rts

; ---------------------------------------------------------------- render
nano_render:
        clr     nano_frame
rloop:
        lda     nano_frame
        cmpa    nano_pool
        bhs     rdone
        ldx     #nano_active
        ldb     nano_frame
        abx
        lda     ,x
        beq     rnext
        ldx     #nano_p2
        ldb     nano_frame
        lslb
        abx
        ldd     ,x
        cmpd    #0
        ble     rnext
        std     nano_cc
        ldx     #nano_p0
        ldb     nano_frame
        lslb
        abx
        ldd     ,x
        std     nano_t1
        ldx     #nano_p1
        ldb     nano_frame
        lslb
        abx
        ldd     ,x
        std     nano_t2
        jsr     nano_draw_shape
rnext:
        inc     nano_frame
        bra     rloop
rdone:
        clr     nano_frame
qloop:
        lda     nano_frame
        cmpa    nano_qcount
        bhs     qdone
        jsr     nano_qptr
        lda     ,x
        sta     nano_op
        ldd     2,x
        std     nano_t0
        ldd     4,x
        std     nano_t1
        ldd     6,x
        std     nano_t2
        lda     nano_op
        cmpa    #2
        beq     qvar
        cmpa    #1
        beq     qtext
        ldd     nano_t0
        std     nano_cc
        jsr     nano_draw_shape
        bra     qnext
qvar:
        ldd     nano_t1
        pshs    d
        ldx     #nano_vars
        ldd     nano_t0
        lslb
        rola
        leax    d,x
        ldd     ,x
        jsr     nano_itoa
        puls    d
        std     nano_t1
        jsr     nano_text_at
        bra     qnext
qtext:
        ldd     nano_t0
        jsr     nano_text_ptr
        jsr     nano_text_at
qnext:
        inc     nano_frame
        bra     qloop
qdone:
        jsr     nano_draw_hud
        clr     nano_qcount
        lda     nano_beep
        beq     rend_done
        clr     nano_beep
rend_done:
        rts

; X = &queue[nano_frame]
nano_qptr:
        ldb     nano_frame
        clra
        lslb
        rola
        lslb
        rola
        lslb
        rola
        addd    #nano_queue
        tfr     d,x
        rts

; D = text index -> X = pointer to the string
nano_text_ptr:
        lslb
        rola
        addd    #nano_text_tab
        tfr     d,x
        ldx     ,x
        rts

; X = string, nano_t1 = x, nano_t2 = y
nano_text_at:
        pshs    x
        jsr     nano_to_vec
        pshs    d
        jsr     Reset0Ref
        lda     #$7F
        sta     <VIA_t1_cnt_lo
        lda     #-6
        sta     Vec_Text_Height
        lda     #42
        sta     Vec_Text_Width
        jsr     Intensity_5F
        puls    d
        puls    x
        tfr     x,u
        jsr     Print_Str_d
        rts

; Game coordinates -> Vectrex beam offsets. A = y offset, B = x offset.
nano_to_vec:
        ldd     nano_t1
        subd    #160
        asra
        rorb
        stb     nano_t3
        ldd     #120
        subd    nano_t2
        asra
        rorb
        tfr     b,a
        ldb     nano_t3
        rts

; nano_cc = graph, nano_t1 = x, nano_t2 = y
nano_draw_shape:
        jsr     nano_to_vec
        std     nano_vec
        lda     nano_cc+1
        pshs    a
        jsr     Reset0Ref
        lda     #$7F
        sta     <VIA_t1_cnt_lo
        ldd     nano_vec
        jsr     Moveto_d
        jsr     Intensity_5F
        clr     >Vec_Misc_Count
        puls    a
        cmpa    #1
        beq     shape_diamond
        cmpa    #2
        beq     shape_square
        lda     #0
        ldb     #3
        jsr     Draw_Line_d
        lda     #0
        ldb     #-3
        jsr     Draw_Line_d
        rts
shape_diamond:
        lda     #0
        ldb     #20
        jsr     Draw_Line_d
        lda     #-20
        ldb     #-20
        jsr     Draw_Line_d
        lda     #20
        ldb     #-20
        jsr     Draw_Line_d
        lda     #0
        ldb     #20
        jsr     Draw_Line_d
        rts
shape_square:
        lda     #12
        ldb     #12
        jsr     Moveto_d
        lda     #0
        ldb     #-24
        jsr     Draw_Line_d
        lda     #-24
        ldb     #0
        jsr     Draw_Line_d
        lda     #0
        ldb     #24
        jsr     Draw_Line_d
        lda     #24
        ldb     #0
        jsr     Draw_Line_d
        rts

; ---------------------------------------------------------------- HUD
nano_draw_hud:
        clr     nano_frame
hud_loop:
        lda     nano_frame
        cmpa    nano_hud_count
        bhs     hud_done
        ldb     nano_frame
        clra
        lslb
        rola
        lslb
        rola
        addd    #nano_hud
        tfr     d,x
        lda     ,x
        sta     nano_op
        lda     1,x
        sta     nano_aa
        ldd     2,x
        std     nano_t1
        ldd     4,x
        std     nano_t2
        lda     nano_op
        cmpa    #2
        beq     hud_var
        cmpa    #1
        beq     hud_text
        bra     hud_next
hud_text:
        ldb     nano_aa
        clra
        jsr     nano_text_ptr
        jsr     nano_text_at
        bra     hud_next
hud_var:
        ldd     nano_t1
        pshs    d
        ldx     #nano_vars
        ldb     nano_aa
        clra
        lslb
        rola
        leax    d,x
        ldd     ,x
        jsr     nano_itoa
        puls    d
        std     nano_t1
        jsr     nano_text_at
hud_next:
        inc     nano_frame
        bra     hud_loop
hud_done:
        rts

; ---------------------------------------------------------------- integer text
; D = signed value -> X = nano_strbuf, terminated with $80.
nano_itoa:
        std     nano_t3
        ldx     #nano_strbuf
        ldd     nano_t3
        tsta
        bpl     itoa_pos
        lda     #'-'
        sta     ,x+
        ldd     #0
        subd    nano_t3
        std     nano_t3
itoa_pos:
        clr     nano_t0
        ldy     #nano_digits
itoa_digit:
        ldd     ,y
        beq     itoa_finish
        ldd     #0
        std     nano_t1
itoa_sub:
        ldd     nano_t3
        cmpd    ,y
        blo     itoa_emit
        subd    ,y
        std     nano_t3
        ldd     nano_t1
        addd    #1
        std     nano_t1
        bra     itoa_sub
itoa_emit:
        ldd     nano_t1
        bne     itoa_write
        lda     nano_t0
        bne     itoa_write
        ldd     ,y
        cmpd    #1
        bne     itoa_next
itoa_write:
        lda     #1
        sta     nano_t0
        ldb     nano_t1+1
        addb    #48
        tfr     b,a
        sta     ,x+
itoa_next:
        leay    2,y
        bra     itoa_digit
itoa_finish:
        lda     #' '
        sta     ,x+
        lda     #$80
        sta     ,x
        ldx     #nano_strbuf
        rts

nano_digits:
        fdb     10000,1000,100,10,1,0

        include "nano_vm.s"
        include "nano_vm2.s"
        include "nano_data.s"
