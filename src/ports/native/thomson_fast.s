* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
* Thomson MO5 hot paths for plat_thomson.c (LWTOOLS lwasm syntax, CMOC ABI).
*
* Video RAM $0000-$1F3F, 40 bytes per line: $A7C0 bit 0 = 1 maps the forme
* bank (pixels), 0 the couleur bank (high nybble = set-bit colour, low
* nybble = clear-bit colour).  Tiles are looked up in a 2-byte index table:
* 8-byte forme blocks and 8-byte colour blocks deduplicated by the asset
* generator.  Parameters travel in C globals (plat_thomson.c).

        SECTION code

        EXPORT _mo_di
_mo_di:
        ORCC    #$50
        RTS

* Draw tile mo_tile at mo_dst.  Tiles are stored as 2-byte indices into
* 8-byte forme and colour blocks (deduplicated by make_thomson_assets.py).
        EXPORT _mo_cell
_mo_cell:
        PSHS    A,B,X,Y
        LDY     _mo_dst
        LDA     _mo_tile
        JSR     mo_draw_tile
        PULS    A,B,X,Y
        RTS

* A = tile index, Y = top-left cell address.  Preserves U, Y; clobbers A,B,X.
mo_draw_tile:
        PSHS    U
        TFR     A,B
        CLRA
        LSLB
        ROLA
        ADDD    _mo_ttable
        TFR     D,X
        LDD     ,X
        PSHS    A
        CLRA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ADDD    _mo_ctbase
        TFR     D,U
        PULS    B
        CLRA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ADDD    _mo_tbase
        TFR     D,X
        LDA     #1
        STA     $A7C0
        LDD     ,X
        STA     ,Y
        STB     40,Y
        LDD     2,X
        STA     80,Y
        STB     120,Y
        LEAY    160,Y
        LDD     4,X
        STA     ,Y
        STB     40,Y
        LDD     6,X
        STA     80,Y
        STB     120,Y
        CLR     $A7C0
        LDD     ,U
        STA     -160,Y
        STB     -120,Y
        LDD     2,U
        STA     -80,Y
        STB     -40,Y
        LDD     4,U
        STA     ,Y
        STB     40,Y
        LDD     6,U
        STA     80,Y
        STB     120,Y
        LEAY    -160,Y
        PULS    U
        RTS

* Bring one view column up to date (see dragon_fast.s drg_sync_col): mo_rows
* tiles at mo_src against the shadow at mo_shd, cells from mo_dst down.
        EXPORT _mo_sync_col
_mo_sync_col:
        PSHS    A,B,X,Y,U
        LDX     _mo_src
        LDU     _mo_shd
        LDY     _mo_dst
        LDB     _mo_rows
        PSHS    B
ms_row:
        LDA     ,X+
        CMPA    ,U+
        BEQ     ms_next
        STA     -1,U
        PSHS    X
        JSR     mo_draw_tile
        PULS    X
ms_next:
        LEAY    320,Y
        DEC     ,S
        BNE     ms_row
        LEAS    1,S
        PULS    A,B,X,Y,U
        RTS

* Advance the sprite row-index stream (_mo_sp) and return X = 3-byte row
* data pointer.  mo_flip selects the mirrored row via mo_revmap.
* Preserves U, Y; clobbers A,B,X.
mo_row_ptr:
        LDX     _mo_sp
        LDB     ,X+
        STX     _mo_sp
        TST     _mo_flip
        BEQ     mrp_nf
        LDX     _mo_revmap
        LDB     B,X
mrp_nf:
        LDX     _mo_srows
        LEAX    B,X
        LEAX    B,X
        LEAX    B,X
        RTS

* OR-drawn sprite with pixel-exact horizontal placement.
*   mo_sp    row-index stream (one byte per row, advanced by mo_row_ptr)
*   mo_srows 3 bytes per row (data hi, data lo, ink << 4)
*   mo_dst   video address of byte column c (first of three) on the top row
*   mo_save  6 bytes per row: 3 forme bytes saved in pass 1, then scratch
*            shifted bytes in offsets 3..5 (replaced by saved couleur bytes
*            in pass 2)
*   mo_rows, mo_fac = 1 << (8 - shift), mo_flags bit k = column c+k on screen
* Pass 1 (forme bank) ORs the shifted pixels and keeps them in offsets 3..5;
* pass 2 (couleur bank) tests those bytes, then saves the bytes underneath
* and gives every covered byte with pixels the row's ink as set-bit colour.
        EXPORT _mo_sprite
_mo_sprite:
        PSHS    A,B,X,Y,U
        LDB     _mo_fac
        STB     mof1+1
        STB     mof2+1
        LDA     #1
        STA     $A7C0
        LDU     _mo_save
        LDY     _mo_dst
        LDB     _mo_rows
        STB     _mo_cnt
        LDA     _mo_flags
        STA     _mo_v+3
        LDD     _mo_src
        STD     _mo_sp
msp_row:
        JSR     mo_row_ptr
        LDA     ,X
mof1:   LDB     #0
        MUL
        STA     _mo_v
        STB     _mo_v+1
        LDA     1,X
mof2:   LDB     #0
        MUL
        ORA     _mo_v+1
        STA     _mo_v+1
        STB     _mo_v+2
        LDA     _mo_v
        STA     3,U
        LDA     _mo_v+1
        STA     4,U
        LDA     _mo_v+2
        STA     5,U
        LDA     _mo_v+3
        CMPA    #7
        BNE     msp_clip
        LDB     ,Y
        STB     ,U
        ORB     _mo_v
        STB     ,Y
        LDB     1,Y
        STB     1,U
        ORB     _mo_v+1
        STB     1,Y
        LDB     2,Y
        STB     2,U
        ORB     _mo_v+2
        STB     2,Y
        BRA     msp_k3
msp_clip:
        BITA    #1
        BEQ     msp_k1
        LDB     ,Y
        STB     ,U
        ORB     _mo_v
        STB     ,Y
msp_k1:
        BITA    #2
        BEQ     msp_k2
        LDB     1,Y
        STB     1,U
        ORB     _mo_v+1
        STB     1,Y
msp_k2:
        BITA    #4
        BEQ     msp_k3
        LDB     2,Y
        STB     2,U
        ORB     _mo_v+2
        STB     2,Y
msp_k3:
        LEAY    40,Y
        LEAU    6,U
        DEC     _mo_cnt
        BNE     msp_row
* pass 2: couleur bank
        CLR     $A7C0
        LDU     _mo_save
        LDY     _mo_dst
        LDB     _mo_rows
        STB     _mo_cnt
        LDD     _mo_src
        STD     _mo_sp
msc_row:
        JSR     mo_row_ptr
        LDA     2,X
        STA     _mo_v
        LDA     _mo_v+3
        BITA    #1
        BEQ     msc_k1
        LDB     ,Y
        TST     3,U
        BEQ     msc_s1
        STB     3,U
        ANDB    #$0F
        ORB     _mo_v
        STB     ,Y
        BRA     msc_k1
msc_s1:
        STB     3,U
msc_k1:
        BITA    #2
        BEQ     msc_k2
        LDB     1,Y
        TST     4,U
        BEQ     msc_s2
        STB     4,U
        ANDB    #$0F
        ORB     _mo_v
        STB     1,Y
        BRA     msc_k2
msc_s2:
        STB     4,U
msc_k2:
        BITA    #4
        BEQ     msc_k3
        LDB     2,Y
        TST     5,U
        BEQ     msc_s3
        STB     5,U
        ANDB    #$0F
        ORB     _mo_v
        STB     2,Y
        BRA     msc_k3
msc_s3:
        STB     5,U
msc_k3:
        LEAY    40,Y
        LEAU    6,U
        DEC     _mo_cnt
        BNE     msc_row
        PULS    A,B,X,Y,U
        RTS

* Put back the bytes saved by mo_sprite (mo_save, mo_dst, mo_rows, mo_flags).
        EXPORT _mo_unsprite
_mo_unsprite:
        PSHS    A,B,X,Y
        LDA     #1
        STA     $A7C0
        LDX     _mo_save
        LDY     _mo_dst
        LDA     _mo_rows
        STA     _mo_cnt
        LDA     _mo_flags
mu_f:
        BITA    #1
        BEQ     mu_f1
        LDB     ,X
        STB     ,Y
mu_f1:
        BITA    #2
        BEQ     mu_f2
        LDB     1,X
        STB     1,Y
mu_f2:
        BITA    #4
        BEQ     mu_f3
        LDB     2,X
        STB     2,Y
mu_f3:
        LEAX    6,X
        LEAY    40,Y
        DEC     _mo_cnt
        BNE     mu_f
        CLR     $A7C0
        LDX     _mo_save
        LDY     _mo_dst
        LDB     _mo_rows
        STB     _mo_cnt
mu_c:
        BITA    #1
        BEQ     mu_c1
        LDB     3,X
        STB     ,Y
mu_c1:
        BITA    #2
        BEQ     mu_c2
        LDB     4,X
        STB     1,Y
mu_c2:
        BITA    #4
        BEQ     mu_c3
        LDB     5,X
        STB     2,Y
mu_c3:
        LEAX    6,X
        LEAY    40,Y
        DEC     _mo_cnt
        BNE     mu_c
        PULS    A,B,X,Y
        RTS

* Fill both video banks: forme with 0, couleur with mo_fillb (8000 bytes each).
        EXPORT _mo_fill
_mo_fill:
        PSHS    A,B,X
        LDA     #1
        STA     $A7C0
        LDX     #0
        LDD     #0
mf_f:
        STD     ,X++
        STD     ,X++
        CMPX    #8000
        BNE     mf_f
        CLR     $A7C0
        LDX     #0
        LDA     _mo_fillb
        TFR     A,B
mf_c:
        STD     ,X++
        STD     ,X++
        CMPX    #8000
        BNE     mf_c
        PULS    A,B,X
        RTS

* Wait for the start of the next vertical blank ($A7C3 bit 7 = 1 outside the
* 200 displayed lines): first for the display window, then for its end.
* mo_period (loops per half period, 0 = silence) toggles the buzzer
* ($A7C1 bit 0) while waiting; mo_waited = 1 when the frame ends inside a
* vertical blank (it missed the start of that blank: a late frame).
        EXPORT _mo_wait_vsync
_mo_wait_vsync:
        PSHS    A,B,X,Y
        CLR     _mo_waited
        LDY     _mo_period
        LDA     _mo_kbd
        LDB     $A7C3
        BPL     mw_b
        INC     _mo_waited
* Late frame: a short burst of the tone before waiting a whole field.
        CMPY    #0
        BEQ     mw_a
        LDB     _mo_burst
mw_bu:
        EORA    #1
        STA     $A7C1
        TFR     Y,X
mw_bud:
        LEAX    -1,X
        BNE     mw_bud
        DECB
        BNE     mw_bu
mw_a:
        LDB     $A7C3
        BPL     mw_disp
        CMPY    #0
        BEQ     mw_a
        EORA    #1
        STA     $A7C1
        TFR     Y,X
mw_ad:
        LEAX    -1,X
        BNE     mw_ad
        BRA     mw_a
mw_disp:
mw_b:
        LDB     $A7C3
        BMI     mw_done
        CMPY    #0
        BEQ     mw_b
        EORA    #1
        STA     $A7C1
        TFR     Y,X
mw_bd:
        LEAX    -1,X
        BNE     mw_bd
        BRA     mw_b
mw_done:
        ANDA    #$FE
        STA     _mo_kbd
        STA     $A7C1
        PULS    A,B,X,Y
        RTS

        IMPORT _mo_tile
        IMPORT _mo_tbase
        IMPORT _mo_ctbase
        IMPORT _mo_ttable
        IMPORT _mo_dst
        IMPORT _mo_src
        IMPORT _mo_shd
        IMPORT _mo_save
        IMPORT _mo_rows
        IMPORT _mo_fac
        IMPORT _mo_flags
        IMPORT _mo_v
        IMPORT _mo_cnt
        IMPORT _mo_fillb
        IMPORT _mo_period
        IMPORT _mo_kbd
        IMPORT _mo_waited
        IMPORT _mo_burst
        IMPORT _mo_flip
        IMPORT _mo_sp
        IMPORT _mo_srows
        IMPORT _mo_revmap
        END
