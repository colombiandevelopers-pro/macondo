* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
* CoCo 3 native runtime hot-path helpers (LWTOOLS lwasm syntax).
*
* CPU slot 3 (0x6000-0x7FFF) always holds the C globals and stack.
* Overlay helpers operate on CPU slots 0/1/2 mapped by backend.c:
*   - non-map double buffers: slot 0 = 160x192 stride-40 2bpp framebuffer
*   - map mode: slot 0/1 map pristine/back RAM pages; slots 1/2 map the
*     64-row (16 KiB) map buffer window for stride-256 overlay drawing.

        SECTION code_low

        EXPORT _coco_clear_fb
_coco_clear_fb:
        PSHS    X
        LDD     #0
        LDX     #$0000
clr_fb_loop:
        STD     ,X++
        STD     ,X++
        STD     ,X++
        STD     ,X++
        CMPX    #$1E00
        BNE     clr_fb_loop
        PULS    X
        RTS

        EXPORT _coco_fill_window
_coco_fill_window:
        PSHS    X
        LDB     _coco_fill_byte
        TFR     B,A
        LDX     #$2000
fill_win_loop:
        STD     ,X++
        STD     ,X++
        STD     ,X++
        STD     ,X++
        CMPX    #$6000
        BNE     fill_win_loop
        PULS    X
        RTS

* Copy 8192 bytes from CPU 0x0000 (slot 0 page) to 0x2000 (slot 1 page).
        EXPORT _coco_copy_8k
_coco_copy_8k:
        PSHS    A,B,X,Y,U
        LDX     #$0000
        LDY     #$2000
        LDU     #$1000
copy_8k_loop:
        LDD     ,X++
        STD     ,Y++
        LEAU    -1,U
        CMPU    #0
        BNE     copy_8k_loop
        PULS    A,B,X,Y,U
        RTS

* Copy a byte-aligned rectangle of coco_rect_words words x coco_rect_rows
* rows between CPU pointers coco_rect_src and coco_rect_dst.  After each row
* the pointer advances by coco_rect_delta = stride - width_bytes.
        EXPORT _coco_copy_rect
_coco_copy_rect:
        PSHS    A,B,X,Y,U
        LDX     _coco_rect_src
        LDY     _coco_rect_dst
copy_rect_row:
        LDB     _coco_rect_words
        CLRA
        TFR     D,U
copy_rect_word:
        LDD     ,X++
        STD     ,Y++
        LEAU    -1,U
        CMPU    #0
        BNE     copy_rect_word
        LDD     _coco_rect_delta
        LEAX    D,X
        LEAY    D,Y
        DEC     _coco_rect_rows
        BNE     copy_rect_row
        PULS    A,B,X,Y,U
        RTS

* Clear a byte-aligned rectangle of coco_rect_words words x coco_rect_rows
* rows at CPU pointer coco_rect_dst (for the non-map black background).
        EXPORT _coco_clear_rect
_coco_clear_rect:
        PSHS    A,B,Y,U
        LDY     _coco_rect_dst
clear_rect_row:
        LDB     _coco_rect_words
        CLRA
        TFR     D,U
        LDD     #0
clear_rect_word:
        STD     ,Y++
        LEAU    -1,U
        CMPU    #0
        BNE     clear_rect_word
        LDD     _coco_rect_delta
        LEAY    D,Y
        DEC     _coco_rect_rows
        BNE     clear_rect_row
        PULS    A,B,Y,U
        RTS

* Fast 8x8 monochrome text blitter.  coco_text_src points at a NUL-terminated
* printable ASCII string; coco_text_dst points at the first glyph cell and is
* 4-pixel aligned.  The generated 32-byte-per-glyph table stores, per row,
* val_hi, val_lo, mask_hi, mask_lo; text pixels are palette index 1 (white).
        EXPORT _coco_draw_text40
_coco_draw_text40:
        PSHS    A,B,X,Y,U
        LDX     _coco_text_src
        LDY     _coco_text_dst
text40_char:
        LDB     ,X+
        LBEQ    text40_done
        ANDB    #$7F
        CMPB    #32
        BLO     text40_space
        CMPB    #127
        BHS     text40_space
        SUBB    #32
        BRA     text40_calc
text40_space:
        CLRB
text40_calc:
        CLRA
        LSLB
        ROLA
        LSLB
        ROLA
        LSLB
        ROLA
        LSLB
        ROLA
        LSLB
        ROLA
        LEAU    _coco_font_lut,PCR
        LEAU    D,U
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    40,Y
        LEAY    -318,Y
        LBRA    text40_char
text40_done:
        PULS    A,B,X,Y,U
        RTS

        EXPORT _coco_draw_text256
_coco_draw_text256:
        PSHS    A,B,X,Y,U
        LDX     _coco_text_src
        LDY     _coco_text_dst
text256_char:
        LDB     ,X+
        LBEQ    text256_done
        ANDB    #$7F
        CMPB    #32
        BLO     text256_space
        CMPB    #127
        BHS     text256_space
        SUBB    #32
        BRA     text256_calc
text256_space:
        CLRB
text256_calc:
        CLRA
        LSLB
        ROLA
        LSLB
        ROLA
        LSLB
        ROLA
        LSLB
        ROLA
        LSLB
        ROLA
        LEAU    _coco_font_lut,PCR
        LEAU    D,U
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LDA     ,Y
        ANDA    2,U
        ORA     ,U
        STA     ,Y
        LDA     1,Y
        ANDA    3,U
        ORA     1,U
        STA     1,Y
        LEAU    4,U
        LEAY    $0100,Y
        LEAY    -2046,Y
        LBRA    text256_char
text256_done:
        PULS    A,B,X,Y,U
        RTS

* Fast 16x16 2bpp sprite blitter with transparency, H/V flip and 4-pixel
* aligned horizontal position.  coco_sprite_src points at the 64-byte image
* (stride 4), coco_sprite_dst at the top-left destination byte, and
* coco_sprite_flags selects: bit0 H flip, bit1 V flip, bit2 map stride 256.
* A zero source byte is fully transparent and skipped.  Non-zero bytes blend
* through the generated 256-byte keep-mask table.
        EXPORT _coco_draw_sprite16
_coco_draw_sprite16:
        PSHS    A,B,X,Y,U
        LDX     _coco_sprite_src
        TFR     X,U
        LDB     _coco_sprite_flags
        BITB    #2
        BEQ     sprite_no_vinit
        LEAU    60,U
sprite_no_vinit:
        LDY     _coco_sprite_dst
spr_loop:
        LDB     _coco_sprite_flags
        BITB    #1
        BNE     spr_hrow
spr_nrow:
        LDX     #_coco_mask_lut
        LDB     ,U
        BEQ     spr_n1
        STB     _coco_blend_tmp
        LDA     ,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     ,Y
spr_n1:
        LDB     1,U
        BEQ     spr_n2
        STB     _coco_blend_tmp
        LDA     1,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     1,Y
spr_n2:
        LDB     2,U
        BEQ     spr_n3
        STB     _coco_blend_tmp
        LDA     2,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     2,Y
spr_n3:
        LDB     3,U
        BEQ     spr_advance
        STB     _coco_blend_tmp
        LDA     3,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     3,Y
        BRA     spr_advance
spr_hrow:
        LDB     3,U
        LDX     #_coco_hflip_lut
        LDB     B,X
        BEQ     spr_h1
        STB     _coco_blend_tmp
        LDX     #_coco_mask_lut
        LDA     ,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     ,Y
spr_h1:
        LDB     2,U
        LDX     #_coco_hflip_lut
        LDB     B,X
        BEQ     spr_h2
        STB     _coco_blend_tmp
        LDX     #_coco_mask_lut
        LDA     1,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     1,Y
spr_h2:
        LDB     1,U
        LDX     #_coco_hflip_lut
        LDB     B,X
        BEQ     spr_h3
        STB     _coco_blend_tmp
        LDX     #_coco_mask_lut
        LDA     2,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     2,Y
spr_h3:
        LDB     ,U
        LDX     #_coco_hflip_lut
        LDB     B,X
        BEQ     spr_advance
        STB     _coco_blend_tmp
        LDX     #_coco_mask_lut
        LDA     3,Y
        ANDA    B,X
        ORA     _coco_blend_tmp
        STA     3,Y
spr_advance:
        LDB     _coco_sprite_flags
        BITB    #4
        BNE     spr_map_adv
        LEAY    40,Y
        BRA     spr_vadv
spr_map_adv:
        LEAY    $0100,Y
spr_vadv:
        BITB    #2
        BNE     spr_vback
        LEAU    4,U
        BRA     spr_next
spr_vback:
        LEAU    -4,U
spr_next:
        DEC     _coco_sprite_rows
        LBNE    spr_loop
        PULS    A,B,X,Y,U
        RTS

* Wait for the next PIA0 CB1 field-sync edge.  When a tone is active the
* otherwise idle wait time clocks a square wave on the PIA1 6-bit DAC
* (PA2-PA7).  A = 0xFC and 0x00 alternate; coco_audio_period is the 16-bit
* delay-loop count per half period (0 = silence).  Reading port B ($FF02)
* clears the latched CB1 flag before each frame; B then holds the control
* register read so A keeps the DAC level.
        EXPORT _coco_wait_vsync
_coco_wait_vsync:
        PSHS    A,B,X,Y
        LDB     $FF02
        LDY     _coco_audio_period
        CMPY    #0
        BEQ     wait_vsync_silent
        CLRA
wait_vsync_tone:
        EORA    #$FC
        STA     $FF20
        TFR     Y,X
tone_delay_loop:
        LEAX    -1,X
        CMPX    #0
        BNE     tone_delay_loop
        LDB     $FF03
        BPL     wait_vsync_tone
        PULS    A,B,X,Y
        RTS
wait_vsync_silent:
        LDB     $FF03
        BPL     wait_vsync_silent
        PULS    A,B,X,Y
        RTS

        IMPORT _coco_fill_byte
        IMPORT _coco_audio_period
        IMPORT _coco_font_lut
        IMPORT _coco_mask_lut
        IMPORT _coco_hflip_lut
        IMPORT _coco_rect_src
        IMPORT _coco_rect_dst
        IMPORT _coco_rect_words
        IMPORT _coco_rect_delta
        IMPORT _coco_rect_rows
        IMPORT _coco_text_src
        IMPORT _coco_text_dst
        IMPORT _coco_sprite_src
        IMPORT _coco_sprite_dst
        IMPORT _coco_sprite_flags
        IMPORT _coco_sprite_rows
        IMPORT _coco_blend_tmp
        END
