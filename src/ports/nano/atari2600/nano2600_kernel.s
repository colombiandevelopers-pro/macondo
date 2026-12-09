; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Macondo Nano - Atari 2600 kernel (6507/6502).
; Original code; no SDK kernel is copied. Display is a 12-row playfield grid,
; the simplest reliable TIA mode for a Nano game.

        .segment "CODE"

start:
        sei
        cld
        ldx     #$FF
        txs
        jsr     nano_init
main_loop:
        jsr     start_frame
        jsr     read_keys
        jsr     nano_step
        jsr     nano_render
        jsr     nano_sound
        jsr     end_frame
        jmp     main_loop

; ------------------------------------------------------------------ init
nano_init:
        ; clear runtime RAM $80-$D3 (the stack at $D4-$FF is live)
        ldx     #$53
        lda     #0
init_clear:
        sta     $80,x
        dex
        bpl     init_clear
        lda     #0
        sta     POOL
        sta     DEPTH
        lda     #$F5
        sta     RND
        lda     #$79
        sta     RND+1
        lda     #0
        sta     SND
        ; var init (4 words)
        ldx     #0
init_vars:
        lda     nano_var_init,x
        sta     V0,x
        inx
        cpx     #8
        bne     init_vars
        ; world event
        lda     nano_entry
        cmp     #$FF
        bne     init_world
        lda     nano_entry+1
        cmp     #$FF
        beq     init_done
init_world:
        lda     #0
        sta     S
        jsr     set_pc_entry
        jsr     run
init_done:
        rts

; PC = prog + entry*4
set_pc_entry:
        lda     nano_entry
        sta     TMP
        lda     nano_entry+1
        sta     TMP+1
entry_mul:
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

; ------------------------------------------------------------------ input
; KEYS: bit0 left, bit1 right, bit2 up, bit3 down, bit4 fire, bit6 enter
read_keys:
        lda     KEYS
        sta     PREV
        lda     #0
        sta     KEYS
        lda     SWCHA
        and     #$40
        bne     rk_right
        lda     KEYS
        ora     #1
        sta     KEYS
rk_right:
        lda     SWCHA
        and     #$80
        bne     rk_up
        lda     KEYS
        ora     #2
        sta     KEYS
rk_up:
        lda     SWCHA
        and     #$10
        bne     rk_down
        lda     KEYS
        ora     #4
        sta     KEYS
rk_down:
        lda     SWCHA
        and     #$20
        bne     rk_fire
        lda     KEYS
        ora     #8
        sta     KEYS
rk_fire:
        lda     INPT4           ; bit 7 low = joystick fire pressed
        and     #$80
        bne     rk_enter
        lda     KEYS
        ora     #16
        sta     KEYS
rk_enter:
        lda     SWCHB
        and     #$02           ; console SELECT acts as "enter"
        bne     rk_edge
        lda     KEYS
        ora     #64
        sta     KEYS
rk_edge:
        lda     PREV
        eor     #$FF
        and     KEYS
        sta     PRESS
        rts

; ------------------------------------------------------------------ step
nano_step:
trim_loop:
        lda     POOL
        beq     trim_done
        tax
        dex
        lda     ACTIVE,x
        bne     trim_done
        stx     POOL
        jmp     trim_loop
trim_done:
        ; entity 0
        ldx     #0
        lda     ACTIVE,x
        beq     step_e1
        stx     S
        lda     TYPE,x
        tax
        lda     nano_bp_update,x
        cmp     #$FF
        beq     step_e1
        jsr     start_update
step_e1:
        ldx     #1
        lda     ACTIVE,x
        beq     step_done
        stx     S
        lda     TYPE,x
        tax
        lda     nano_bp_update,x
        cmp     #$FF
        beq     step_done
        jsr     start_update
step_done:
        rts

start_update:
        sta     TMP
        lda     #0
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
        jsr     run
        rts

; ------------------------------------------------------------------ render
; Record up to two entities in playfield grid coordinates.
nano_render:
        lda     #$FF
        sta     SY0
        sta     SY1
        lda     ACTIVE
        beq     render_e1
        lda     P0+8            ; p2[0] low
        beq     render_e1
        jsr     col0
        sta     SX0
        jsr     row0
        sta     SY0
render_e1:
        lda     ACTIVE+1
        beq     render_done
        lda     P0+10           ; p2[1] low
        beq     render_done
        jsr     col1
        sta     SX1
        jsr     row1
        sta     SY1
render_done:
        rts

col0:   lda     P0+1
        sta     TMP
        lda     P0
        sta     TMP+1
        jmp     col_shift
col1:   lda     P0+3
        sta     TMP
        lda     P0+2
        sta     TMP+1
col_shift:
        lsr     TMP
        ror     TMP+1
        lsr     TMP
        ror     TMP+1
        lsr     TMP
        ror     TMP+1
        lsr     TMP
        ror     TMP+1
        lda     TMP+1
        cmp     #20
        bcc     col_ok
        lda     #19
col_ok: rts
row0:   lda     P0+4
        jmp     row_shift
row1:   lda     P0+6
row_shift:
        lsr     a
        lsr     a
        lsr     a
        lsr     a
        cmp     #12
        bcc     row_ok
        lda     #11
row_ok: rts

; ------------------------------------------------------------------ sound
; PLAY_SOUND sets SND; while it counts down channel 0 plays a short tone.
nano_sound:
        lda     SND
        beq     sound_off
        dec     SND
        lda     #$06
        sta     AUDC0
        lda     #$0D
        sta     AUDF0
        lda     #$0F
        sta     AUDV0
        rts
sound_off:
        lda     #0
        sta     AUDV0
        rts

; ------------------------------------------------------------------ display
start_frame:
        lda     #2
        sta     VSYNC
        sta     WSYNC
        sta     WSYNC
        sta     WSYNC
        lda     #0
        sta     VSYNC
        lda     #95
        sta     TIM64T
        rts

end_frame:
wait_vb:
        lda     TIMINT
        beq     wait_vb
        sta     WSYNC
        lda     #0
        sta     VBLANK
        lda     #$0E
        sta     COLUPF
        ldy     #0
ef_row:
        jsr     set_row
        ldx     #8
ef_line:
        sta     WSYNC
        dex
        bne     ef_line
        iny
        cpy     #12
        bne     ef_row
        lda     #2
        sta     VBLANK
        lda     #99
        sta     TIM64T
wait_os:
        lda     TIMINT
        beq     wait_os
        rts

; Build PF0/PF1/PF2 for row Y.
set_row:
        lda     #0
        sta     TMP
        sta     TMP2
        sta     IMM
        lda     SY0
        cmp     #$FF
        beq     sr_e1
        cpy     SY0
        bne     sr_e1
        lda     SX0
        jsr     set_bit
sr_e1:
        lda     SY1
        cmp     #$FF
        beq     sr_hud
        cpy     SY1
        bne     sr_hud
        lda     SX1
        jsr     set_bit
sr_hud:
        cpy     #0
        bne     sr_lives
        lda     V0              ; score
        jsr     hud_bar
sr_lives:
        cpy     #11
        bne     sr_write
        lda     V0+2            ; lives
        jsr     hud_bar
sr_write:
        lda     TMP
        sta     PF0
        lda     TMP2
        sta     PF1
        lda     IMM
        sta     PF2
        rts

; A = column 0..19; preserves X and Y
set_bit:
        txa
        pha
        tya
        pha
        cmp     #4
        bcs     sb_pf1
        clc
        adc     #4
        tax
        lda     #1
        jmp     sb_shift0
sb_pf1:
        cmp     #12
        bcs     sb_pf2
        sec
        sbc     #4
        tax
        lda     #1
        jmp     sb_shift1
sb_pf2:
        sec
        sbc     #12
        tax
        lda     #1
        jmp     sb_shift2
sb_shift0:
        cpx     #0
        beq     sb_or0
        asl     a
        dex
        jmp     sb_shift0
sb_or0:
        ora     TMP
        sta     TMP
        jmp     sb_exit
sb_shift1:
        cpx     #0
        beq     sb_or1
        asl     a
        dex
        jmp     sb_shift1
sb_or1:
        ora     TMP2
        sta     TMP2
        jmp     sb_exit
sb_shift2:
        cpx     #0
        beq     sb_or2
        asl     a
        dex
        jmp     sb_shift2
sb_or2:
        ora     IMM
        sta     IMM
sb_exit:
        pla
        tay
        pla
        tax
        rts

hud_bar:
        cmp     #20
        bcc     hb_ok
        lda     #19
hb_ok:
        sta     PTR
        ldx     #0
hb_loop:
        cpx     PTR
        bcs     hb_done
        txa
        jsr     set_bit
        inx
        jmp     hb_loop
hb_done:
        rts

; ------------------------------------------------------------------ helpers
; A = register index -> TMP
load_reg:
        asl     a
        tax
        lda     R0,x
        sta     TMP
        lda     R0+1,x
        sta     TMP+1
        rts

; A = register index, TMP = value
store_reg:
        asl     a
        tax
        lda     TMP
        sta     R0,x
        lda     TMP+1
        sta     R0+1,x
        rts

; A = property index, uses S -> TMP
load_prop:
        asl     a
        asl     a
        sta     PTR
        lda     S
        asl     a
        clc
        adc     PTR
        tax
        lda     P0,x
        sta     TMP
        lda     P0+1,x
        sta     TMP+1
        rts

; A = property index, uses S, TMP = value
store_prop:
        asl     a
        asl     a
        sta     PTR
        lda     S
        asl     a
        clc
        adc     PTR
        tax
        lda     TMP
        sta     P0,x
        lda     TMP+1
        sta     P0+1,x
        rts

; clamp TMP to 0..319
clamp_x:
        lda     TMP+1
        bmi     cx_zero
        cmp     #1
        bcc     cx_done
        bne     cx_max
        lda     TMP
        cmp     #$40
        bcc     cx_done
cx_max:
        lda     #$3F
        sta     TMP
        lda     #1
        sta     TMP+1
        rts
cx_zero:
        lda     #0
        sta     TMP
        sta     TMP+1
cx_done:
        rts

; clamp TMP to 0..239
clamp_y:
        lda     TMP+1
        bmi     cy_zero
        bne     cy_max
        lda     TMP
        cmp     #$F0
        bcc     cy_done
cy_max:
        lda     #$EF
        sta     TMP
        lda     #0
        sta     TMP+1
        rts
cy_zero:
        lda     #0
        sta     TMP
        sta     TMP+1
cy_done:
        rts

; |TMP| (16-bit)
abs16:
        lda     TMP+1
        bpl     abs_done
        sec
        lda     #0
        sbc     TMP
        sta     TMP
        lda     #0
        sbc     TMP+1
        sta     TMP+1
abs_done:
        rts
