; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Original Pokemon Mini S1C88 blitters for the 96x64 PRC frame buffer.
;
; Frame-buffer layout: eight 8-pixel vertical bands of 96 bytes; byte x in
; band (y>>3) holds pixels y&7 in bits 0 (top) through 7 (bottom).  Sprites are
; stored by the asset compiler as eight pre-shifted vertical phases of three
; 16-byte band strips (48 bytes per phase).  Font glyphs are five vertical
; 8-bit columns plus three padding bytes.  Native maps are pre-cropped eight
; 640-byte bands, so a visible 96-pixel slice is 96 contiguous bytes per band.

$CASE ON

        EXTERN (DATA) _console_pokemini_font
        EXTERN (DATA) _maco_active
        EXTERN (DATA) _maco_p0
        EXTERN (DATA) _maco_p1
        EXTERN (DATA) _maco_p2
        EXTERN (DATA) _maco_p3
        EXTERN (DATA) _maco_type
        EXTERN (DATA) _maco_sprite_res
        EXTERN (DATA) _maco_sprite_max
        EXTERN (DATA) _maco_res
        EXTERN (DATA) _maco_drawn_sprites
        EXTERN (CODE) _plat_draw_sprite

COPYW   MACRO
        LD      BA,[IY]
        LD      [IX],BA
        ADD     IY,#2
        ADD     IX,#2
        ENDM

COPY4   MACRO
        COPYW
        COPYW
        COPYW
        COPYW
        ENDM

COPY16  MACRO
        COPY4
        COPY4
        COPY4
        COPY4
        ENDM

SPR2    MACRO dc, s0, s1, d1
        LD      A,[IY+s0]
        OR      A,[IX+dc]
        LD      [IX+dc],A
        LD      A,[IY+s1]
        OR      A,[IX+d1]
        LD      [IX+d1],A
        ENDM

SPR1    MACRO dc, s0
        LD      A,[IY+s0]
        OR      A,[IX+dc]
        LD      [IX+dc],A
        ENDM

CLR8    MACRO
        PUSH    BA
        PUSH    BA
        PUSH    BA
        PUSH    BA
        PUSH    BA
        PUSH    BA
        PUSH    BA
        PUSH    BA
        ENDM

CLR64   MACRO
        CLR8
        CLR8
        CLR8
        CLR8
        CLR8
        CLR8
        CLR8
        CLR8
        ENDM

        DEFSECT ".text_pm_helpers", CODE, FIT 8000H
        SECT ".text_pm_helpers"

;----------------------------------------------------------------------------
; void pm_fb_clear(void)
; Clear 768 bytes at $1000-$12FF using the hardware stack pointer as a fast
; 16-bit zero store: 384 PUSH BA operations fill $12FF down to $1000.
;----------------------------------------------------------------------------
        GLOBAL _pm_fb_clear
_pm_fb_clear:
        LD      HL,SP
        LD      BA,#0
        LD      SP,#01300H
        CLR64
        CLR64
        CLR64
        CLR64
        CLR64
        CLR64
        LD      SP,HL
        RET

;----------------------------------------------------------------------------
; void pm_blit_map(const uint8_t *bands)
; bands points at the horizontally cropped start of the first 640-byte map
; band. Copy 8 bands of 96 contiguous bytes to the frame buffer.
;----------------------------------------------------------------------------
        GLOBAL _pm_blit_map
_pm_blit_map:
        LD      YP,#0
        LD      XP,#0
        LD      IX,#01000H
        LD      L,#8
_pm_map_band:
        COPY16
        COPY16
        COPY16
        ADD     IY,#544
        DEC     L
        JRS     Z,_pm_map_done
        JRL     _pm_map_band
_pm_map_done:
        RET

;----------------------------------------------------------------------------
; void pm_blit_text(const char *text, uint16_t fb_offset)
; Only band-aligned rows are passed here; fb_offset = (y>>3)*96 + x.
;----------------------------------------------------------------------------
        GLOBAL _pm_blit_text
_pm_blit_text:
        LD      YP,#0
        LD      XP,#0
        LD      IX,BA
        ADD     IX,#01000H
_pm_text_loop:
        LD      A,[IY]
        INC     IY
        CP      A,#0
        JRS     Z,_pm_text_done
        SUB     A,#32
        LD      B,#0
        SLL     A
        RL      B
        SLL     A
        RL      B
        SLL     A
        RL      B
        LD      HL,#_console_pokemini_font
        ADD     HL,BA
        LD      A,[HL]
        OR      A,[IX]
        LD      [IX],A
        INC     HL
        LD      A,[HL]
        OR      A,[IX+1]
        LD      [IX+1],A
        INC     HL
        LD      A,[HL]
        OR      A,[IX+2]
        LD      [IX+2],A
        INC     HL
        LD      A,[HL]
        OR      A,[IX+3]
        LD      [IX+3],A
        INC     HL
        LD      A,[HL]
        OR      A,[IX+4]
        LD      [IX+4],A
        ADD     IX,#6
        JRL     _pm_text_loop
_pm_text_done:
        RET

;----------------------------------------------------------------------------
; void pm_blit_sprite16(const uint8_t *src, uint16_t fb_offset, uint16_t flags)
; flags low byte = vertical phase (0..7), high byte = horizontal flip (0/1).
; The caller guarantees the 16x16 sprite lies fully inside the 96x64 screen.
;----------------------------------------------------------------------------
        GLOBAL _pm_blit_sprite16
_pm_blit_sprite16:
        LD      YP,#0
        LD      XP,#0
        LD      IX,BA
        ADD     IX,#01000H
        LD      A,L
        CP      A,#0
        JRS     Z,_pm_ph_ready
_pm_ph_loop:
        ADD     IY,#48
        DEC     A
        JRS     NZ,_pm_ph_loop
_pm_ph_ready:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_phase_nonzero
        JRL     _pm_two_check
_pm_phase_nonzero:
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_three_unflipped
        JRL     _pm_three_flip

; Three bands, unflipped.
_pm_three_unflipped:
        SPR2    0, 0, 16, 96
        SPR2    1, 1, 17, 97
        SPR2    2, 2, 18, 98
        SPR2    3, 3, 19, 99
        SPR2    4, 4, 20, 100
        SPR2    5, 5, 21, 101
        SPR2    6, 6, 22, 102
        SPR2    7, 7, 23, 103
        SPR2    8, 8, 24, 104
        SPR2    9, 9, 25, 105
        SPR2    10, 10, 26, 106
        SPR2    11, 11, 27, 107
        SPR2    12, 12, 28, 108
        SPR2    13, 13, 29, 109
        SPR2    14, 14, 30, 110
        SPR2    15, 15, 31, 111
        ADD     IX,#192
        SPR1    0, 32
        SPR1    1, 33
        SPR1    2, 34
        SPR1    3, 35
        SPR1    4, 36
        SPR1    5, 37
        SPR1    6, 38
        SPR1    7, 39
        SPR1    8, 40
        SPR1    9, 41
        SPR1    10, 42
        SPR1    11, 43
        SPR1    12, 44
        SPR1    13, 45
        SPR1    14, 46
        SPR1    15, 47
        RET

; Three bands, horizontally flipped.
_pm_three_flip:
        SPR2    0, 15, 31, 96
        SPR2    1, 14, 30, 97
        SPR2    2, 13, 29, 98
        SPR2    3, 12, 28, 99
        SPR2    4, 11, 27, 100
        SPR2    5, 10, 26, 101
        SPR2    6, 9, 25, 102
        SPR2    7, 8, 24, 103
        SPR2    8, 7, 23, 104
        SPR2    9, 6, 22, 105
        SPR2    10, 5, 21, 106
        SPR2    11, 4, 20, 107
        SPR2    12, 3, 19, 108
        SPR2    13, 2, 18, 109
        SPR2    14, 1, 17, 110
        SPR2    15, 0, 16, 111
        ADD     IX,#192
        SPR1    0, 47
        SPR1    1, 46
        SPR1    2, 45
        SPR1    3, 44
        SPR1    4, 43
        SPR1    5, 42
        SPR1    6, 41
        SPR1    7, 40
        SPR1    8, 39
        SPR1    9, 38
        SPR1    10, 37
        SPR1    11, 36
        SPR1    12, 35
        SPR1    13, 34
        SPR1    14, 33
        SPR1    15, 32
        RET

_pm_two_check:
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_two_unflipped
        JRL     _pm_two_flip

; Two bands, unflipped (phase 0: sprite top is 8-pixel aligned).
_pm_two_unflipped:
        SPR2    0, 0, 16, 96
        SPR2    1, 1, 17, 97
        SPR2    2, 2, 18, 98
        SPR2    3, 3, 19, 99
        SPR2    4, 4, 20, 100
        SPR2    5, 5, 21, 101
        SPR2    6, 6, 22, 102
        SPR2    7, 7, 23, 103
        SPR2    8, 8, 24, 104
        SPR2    9, 9, 25, 105
        SPR2    10, 10, 26, 106
        SPR2    11, 11, 27, 107
        SPR2    12, 12, 28, 108
        SPR2    13, 13, 29, 109
        SPR2    14, 14, 30, 110
        SPR2    15, 15, 31, 111
        RET

_pm_two_flip:
        SPR2    0, 15, 31, 96
        SPR2    1, 14, 30, 97
        SPR2    2, 13, 29, 98
        SPR2    3, 12, 28, 99
        SPR2    4, 11, 27, 100
        SPR2    5, 10, 26, 101
        SPR2    6, 9, 25, 102
        SPR2    7, 8, 24, 103
        SPR2    8, 7, 23, 104
        SPR2    9, 6, 22, 105
        SPR2    10, 5, 21, 106
        SPR2    11, 4, 20, 107
        SPR2    12, 3, 19, 108
        SPR2    13, 2, 18, 109
        SPR2    14, 1, 17, 110
        SPR2    15, 0, 16, 111
        RET

;----------------------------------------------------------------------------
; PM render sprite-queue fast path (unrolled 8 slots)
; Called from maco_core render_frame. scroll_x in BA, tiled in HL.
; Mirrors the generic sprite culling/resource checks and queues each
; visible 16x16 sprite through plat_draw_sprite (graph A, x HL, y IX, flip YP).
;----------------------------------------------------------------------------
        GLOBAL _pm_queue_sprites
_pm_queue_sprites:
        LD      EP,#0
        LD      XP,#0
        LD      [_pm_q_scroll],BA
        LD      A,L
        LD      [_pm_q_tiled],A
        LD      A,[_maco_active+0]
        CP      A,#0
        JRS     NZ,_pm_q_act0
        JRL     _pm_q_end0
_pm_q_act0:
        LD      HL,[_maco_p2+0]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h00
        JRL     _pm_q_end0
_pm_q_h00:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok0
        JRL     _pm_q_end0
_pm_q_gok0:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax0
        JRS     Z,_pm_q_gmax0
        JRL     _pm_q_end0
_pm_q_gmax0:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res0
        JRL     _pm_q_end0
_pm_q_res0:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok0
        JRL     _pm_q_end0
_pm_q_resok0:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw0
        JRL     _pm_q_end0
_pm_q_draw0:
        LD      HL,[_maco_p0+0]
        LD      IX,[_maco_p1+0]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt0
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt0:
        LD      A,[_maco_p3+0]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+0]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end0:
        LD      A,[_maco_active+1]
        CP      A,#0
        JRS     NZ,_pm_q_act1
        JRL     _pm_q_end1
_pm_q_act1:
        LD      HL,[_maco_p2+2]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h01
        JRL     _pm_q_end1
_pm_q_h01:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok1
        JRL     _pm_q_end1
_pm_q_gok1:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax1
        JRS     Z,_pm_q_gmax1
        JRL     _pm_q_end1
_pm_q_gmax1:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res1
        JRL     _pm_q_end1
_pm_q_res1:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok1
        JRL     _pm_q_end1
_pm_q_resok1:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw1
        JRL     _pm_q_end1
_pm_q_draw1:
        LD      HL,[_maco_p0+2]
        LD      IX,[_maco_p1+2]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt1
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt1:
        LD      A,[_maco_p3+2]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+2]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end1:
        LD      A,[_maco_active+2]
        CP      A,#0
        JRS     NZ,_pm_q_act2
        JRL     _pm_q_end2
_pm_q_act2:
        LD      HL,[_maco_p2+4]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h02
        JRL     _pm_q_end2
_pm_q_h02:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok2
        JRL     _pm_q_end2
_pm_q_gok2:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax2
        JRS     Z,_pm_q_gmax2
        JRL     _pm_q_end2
_pm_q_gmax2:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res2
        JRL     _pm_q_end2
_pm_q_res2:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok2
        JRL     _pm_q_end2
_pm_q_resok2:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw2
        JRL     _pm_q_end2
_pm_q_draw2:
        LD      HL,[_maco_p0+4]
        LD      IX,[_maco_p1+4]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt2
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt2:
        LD      A,[_maco_p3+4]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+4]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end2:
        LD      A,[_maco_active+3]
        CP      A,#0
        JRS     NZ,_pm_q_act3
        JRL     _pm_q_end3
_pm_q_act3:
        LD      HL,[_maco_p2+6]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h03
        JRL     _pm_q_end3
_pm_q_h03:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok3
        JRL     _pm_q_end3
_pm_q_gok3:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax3
        JRS     Z,_pm_q_gmax3
        JRL     _pm_q_end3
_pm_q_gmax3:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res3
        JRL     _pm_q_end3
_pm_q_res3:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok3
        JRL     _pm_q_end3
_pm_q_resok3:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw3
        JRL     _pm_q_end3
_pm_q_draw3:
        LD      HL,[_maco_p0+6]
        LD      IX,[_maco_p1+6]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt3
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt3:
        LD      A,[_maco_p3+6]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+6]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end3:
        LD      A,[_maco_active+4]
        CP      A,#0
        JRS     NZ,_pm_q_act4
        JRL     _pm_q_end4
_pm_q_act4:
        LD      HL,[_maco_p2+8]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h04
        JRL     _pm_q_end4
_pm_q_h04:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok4
        JRL     _pm_q_end4
_pm_q_gok4:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax4
        JRS     Z,_pm_q_gmax4
        JRL     _pm_q_end4
_pm_q_gmax4:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res4
        JRL     _pm_q_end4
_pm_q_res4:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok4
        JRL     _pm_q_end4
_pm_q_resok4:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw4
        JRL     _pm_q_end4
_pm_q_draw4:
        LD      HL,[_maco_p0+8]
        LD      IX,[_maco_p1+8]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt4
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt4:
        LD      A,[_maco_p3+8]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+8]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end4:
        LD      A,[_maco_active+5]
        CP      A,#0
        JRS     NZ,_pm_q_act5
        JRL     _pm_q_end5
_pm_q_act5:
        LD      HL,[_maco_p2+10]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h05
        JRL     _pm_q_end5
_pm_q_h05:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok5
        JRL     _pm_q_end5
_pm_q_gok5:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax5
        JRS     Z,_pm_q_gmax5
        JRL     _pm_q_end5
_pm_q_gmax5:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res5
        JRL     _pm_q_end5
_pm_q_res5:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok5
        JRL     _pm_q_end5
_pm_q_resok5:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw5
        JRL     _pm_q_end5
_pm_q_draw5:
        LD      HL,[_maco_p0+10]
        LD      IX,[_maco_p1+10]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt5
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt5:
        LD      A,[_maco_p3+10]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+10]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end5:
        LD      A,[_maco_active+6]
        CP      A,#0
        JRS     NZ,_pm_q_act6
        JRL     _pm_q_end6
_pm_q_act6:
        LD      HL,[_maco_p2+12]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h06
        JRL     _pm_q_end6
_pm_q_h06:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok6
        JRL     _pm_q_end6
_pm_q_gok6:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax6
        JRS     Z,_pm_q_gmax6
        JRL     _pm_q_end6
_pm_q_gmax6:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res6
        JRL     _pm_q_end6
_pm_q_res6:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok6
        JRL     _pm_q_end6
_pm_q_resok6:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw6
        JRL     _pm_q_end6
_pm_q_draw6:
        LD      HL,[_maco_p0+12]
        LD      IX,[_maco_p1+12]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt6
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt6:
        LD      A,[_maco_p3+12]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+12]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end6:
        LD      A,[_maco_active+7]
        CP      A,#0
        JRS     NZ,_pm_q_act7
        JRL     _pm_q_end7
_pm_q_act7:
        LD      HL,[_maco_p2+14]
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_q_h07
        JRL     _pm_q_end7
_pm_q_h07:
        LD      A,L
        CP      A,#0
        JRS     NZ,_pm_q_gok7
        JRL     _pm_q_end7
_pm_q_gok7:
        CP      A,[_maco_sprite_max]
        JRS     C,_pm_q_gmax7
        JRS     Z,_pm_q_gmax7
        JRL     _pm_q_end7
_pm_q_gmax7:
        LD      B,#0
        LD      IX,#_maco_sprite_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_res7
        JRL     _pm_q_end7
_pm_q_res7:
        DEC     A
        LD      B,#0
        LD      IX,#_maco_res
        LD      XP,#0
        ADD     IX,BA
        LD      A,[IX]
        CP      A,#0
        JRS     NZ,_pm_q_resok7
        JRL     _pm_q_end7
_pm_q_resok7:
        LD      A,[_maco_drawn_sprites]
        CP      A,#8
        JRS     C,_pm_q_draw7
        JRL     _pm_q_end7
_pm_q_draw7:
        LD      HL,[_maco_p0+14]
        LD      IX,[_maco_p1+14]
        LD      A,[_pm_q_tiled]
        CP      A,#0
        JRS     Z,_pm_q_nt7
        LD      BA,[_pm_q_scroll]
        SUB     HL,BA
        SUB     IX,#152
_pm_q_nt7:
        LD      A,[_maco_p3+14]
        AND     A,#1
        LD      YP,A
        LD      A,[_maco_p2+14]
        CARL    _plat_draw_sprite
        LD      EP,#0
        LD      XP,#0
        LD      A,[_maco_drawn_sprites]
        INC     A
        LD      [_maco_drawn_sprites],A
_pm_q_end7:
        RET

;----------------------------------------------------------------------------
; PM fast collision (unrolled 8 slots)
; uint8_t maco_collision(uint8_t s in A, uint8_t type in L)
; Returns A=1 when an active entity of the given type lies within the
; 27x27-pixel overlap box around slot s, else A=0.
;----------------------------------------------------------------------------
        GLOBAL _maco_collision
_maco_collision:
        LD      EP,#0
        LD      [_pm_col_s],A
        LD      A,L
        LD      [_pm_col_type],A
        LD      A,[_pm_col_s]
        LD      B,#0
        SLL     A
        RL      B
        LD      IX,#_maco_p0
        LD      XP,#0
        ADD     IX,BA
        LD      HL,[IX]
        LD      [_pm_col_x],HL
        LD      IX,#_maco_p1
        LD      XP,#0
        ADD     IX,BA
        LD      HL,[IX]
        LD      [_pm_col_y],HL
        LD      A,[_maco_type+0]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty0
        JRL     _pm_col_end0
_pm_col_ty0:
        LD      A,[_maco_active+0]
        CP      A,#0
        JRS     NZ,_pm_col_ac0
        JRL     _pm_col_end0
_pm_col_ac0:
        LD      A,[_pm_col_s]
        CP      A,#0
        JRS     NZ,_pm_col_dx0
        JRL     _pm_col_end0
_pm_col_dx0:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+0]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h00
        JRL     _pm_col_end0
_pm_col_h00:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy0
        JRL     _pm_col_end0
_pm_col_dy0:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+0]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh00
        JRL     _pm_col_end0
_pm_col_yh00:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit0
        JRL     _pm_col_end0
_pm_col_hit0:
        LD      A,#1
        RET
_pm_col_end0:
        LD      A,[_maco_type+1]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty1
        JRL     _pm_col_end1
_pm_col_ty1:
        LD      A,[_maco_active+1]
        CP      A,#0
        JRS     NZ,_pm_col_ac1
        JRL     _pm_col_end1
_pm_col_ac1:
        LD      A,[_pm_col_s]
        CP      A,#1
        JRS     NZ,_pm_col_dx1
        JRL     _pm_col_end1
_pm_col_dx1:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+2]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h01
        JRL     _pm_col_end1
_pm_col_h01:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy1
        JRL     _pm_col_end1
_pm_col_dy1:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+2]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh01
        JRL     _pm_col_end1
_pm_col_yh01:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit1
        JRL     _pm_col_end1
_pm_col_hit1:
        LD      A,#1
        RET
_pm_col_end1:
        LD      A,[_maco_type+2]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty2
        JRL     _pm_col_end2
_pm_col_ty2:
        LD      A,[_maco_active+2]
        CP      A,#0
        JRS     NZ,_pm_col_ac2
        JRL     _pm_col_end2
_pm_col_ac2:
        LD      A,[_pm_col_s]
        CP      A,#2
        JRS     NZ,_pm_col_dx2
        JRL     _pm_col_end2
_pm_col_dx2:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+4]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h02
        JRL     _pm_col_end2
_pm_col_h02:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy2
        JRL     _pm_col_end2
_pm_col_dy2:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+4]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh02
        JRL     _pm_col_end2
_pm_col_yh02:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit2
        JRL     _pm_col_end2
_pm_col_hit2:
        LD      A,#1
        RET
_pm_col_end2:
        LD      A,[_maco_type+3]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty3
        JRL     _pm_col_end3
_pm_col_ty3:
        LD      A,[_maco_active+3]
        CP      A,#0
        JRS     NZ,_pm_col_ac3
        JRL     _pm_col_end3
_pm_col_ac3:
        LD      A,[_pm_col_s]
        CP      A,#3
        JRS     NZ,_pm_col_dx3
        JRL     _pm_col_end3
_pm_col_dx3:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+6]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h03
        JRL     _pm_col_end3
_pm_col_h03:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy3
        JRL     _pm_col_end3
_pm_col_dy3:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+6]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh03
        JRL     _pm_col_end3
_pm_col_yh03:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit3
        JRL     _pm_col_end3
_pm_col_hit3:
        LD      A,#1
        RET
_pm_col_end3:
        LD      A,[_maco_type+4]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty4
        JRL     _pm_col_end4
_pm_col_ty4:
        LD      A,[_maco_active+4]
        CP      A,#0
        JRS     NZ,_pm_col_ac4
        JRL     _pm_col_end4
_pm_col_ac4:
        LD      A,[_pm_col_s]
        CP      A,#4
        JRS     NZ,_pm_col_dx4
        JRL     _pm_col_end4
_pm_col_dx4:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+8]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h04
        JRL     _pm_col_end4
_pm_col_h04:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy4
        JRL     _pm_col_end4
_pm_col_dy4:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+8]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh04
        JRL     _pm_col_end4
_pm_col_yh04:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit4
        JRL     _pm_col_end4
_pm_col_hit4:
        LD      A,#1
        RET
_pm_col_end4:
        LD      A,[_maco_type+5]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty5
        JRL     _pm_col_end5
_pm_col_ty5:
        LD      A,[_maco_active+5]
        CP      A,#0
        JRS     NZ,_pm_col_ac5
        JRL     _pm_col_end5
_pm_col_ac5:
        LD      A,[_pm_col_s]
        CP      A,#5
        JRS     NZ,_pm_col_dx5
        JRL     _pm_col_end5
_pm_col_dx5:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+10]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h05
        JRL     _pm_col_end5
_pm_col_h05:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy5
        JRL     _pm_col_end5
_pm_col_dy5:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+10]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh05
        JRL     _pm_col_end5
_pm_col_yh05:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit5
        JRL     _pm_col_end5
_pm_col_hit5:
        LD      A,#1
        RET
_pm_col_end5:
        LD      A,[_maco_type+6]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty6
        JRL     _pm_col_end6
_pm_col_ty6:
        LD      A,[_maco_active+6]
        CP      A,#0
        JRS     NZ,_pm_col_ac6
        JRL     _pm_col_end6
_pm_col_ac6:
        LD      A,[_pm_col_s]
        CP      A,#6
        JRS     NZ,_pm_col_dx6
        JRL     _pm_col_end6
_pm_col_dx6:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+12]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h06
        JRL     _pm_col_end6
_pm_col_h06:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy6
        JRL     _pm_col_end6
_pm_col_dy6:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+12]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh06
        JRL     _pm_col_end6
_pm_col_yh06:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit6
        JRL     _pm_col_end6
_pm_col_hit6:
        LD      A,#1
        RET
_pm_col_end6:
        LD      A,[_maco_type+7]
        CP      A,[_pm_col_type]
        JRS     Z,_pm_col_ty7
        JRL     _pm_col_end7
_pm_col_ty7:
        LD      A,[_maco_active+7]
        CP      A,#0
        JRS     NZ,_pm_col_ac7
        JRL     _pm_col_end7
_pm_col_ac7:
        LD      A,[_pm_col_s]
        CP      A,#7
        JRS     NZ,_pm_col_dx7
        JRL     _pm_col_end7
_pm_col_dx7:
        LD      HL,[_pm_col_x]
        LD      BA,[_maco_p0+14]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_h07
        JRL     _pm_col_end7
_pm_col_h07:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_dy7
        JRL     _pm_col_end7
_pm_col_dy7:
        LD      HL,[_pm_col_y]
        LD      BA,[_maco_p1+14]
        SUB     HL,BA
        ADD     HL,#13
        LD      A,H
        CP      A,#0
        JRS     Z,_pm_col_yh07
        JRL     _pm_col_end7
_pm_col_yh07:
        LD      A,L
        CP      A,#27
        JRS     C,_pm_col_hit7
        JRL     _pm_col_end7
_pm_col_hit7:
        LD      A,#1
        RET
_pm_col_end7:
        LD      A,#0
        RET

        DEFSECT ".nbss", DATA, SHORT, CLEAR
        SECT ".nbss"
_pm_q_scroll:
        DS      2
_pm_q_tiled:
        DS      1
_pm_col_s:
        DS      1
_pm_col_type:
        DS      1
_pm_col_x:
        DS      2
_pm_col_y:
        DS      2

        END
