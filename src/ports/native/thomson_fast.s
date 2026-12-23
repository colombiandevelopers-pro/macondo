* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
* Thomson MO5 hot paths for plat_thomson.c (LWTOOLS lwasm syntax, CMOC ABI).
*
* Video RAM $0000-$1F3F, 40 bytes per line: $A7C0 bit 0 = 1 maps the forme
* bank (pixels), 0 the couleur bank (high nybble = set-bit colour, low
* nybble = clear-bit colour).  Tiles are 16 bytes: 8 forme rows then 8
* colour rows.  Parameters travel in C globals (plat_thomson.c).

        SECTION code

        EXPORT _mo_di
_mo_di:
        ORCC    #$50
        RTS

* Draw tile mo_tile (16 bytes at mo_tbase + tile * 16) at mo_dst.
        EXPORT _mo_cell
_mo_cell:
        PSHS    A,B,X,Y
        LDB     _mo_tile
        CLRA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ADDD    _mo_tbase
        TFR     D,X
        LDY     _mo_dst
        BSR     mo_put_cell
        PULS    A,B,X,Y
        RTS

* X = tile data, Y = cell address; X advances 16, Y unchanged.
mo_put_cell:
        LDA     #1
        STA     $A7C0
        LDD     ,X++
        STA     ,Y
        STB     40,Y
        LDD     ,X++
        STA     80,Y
        STB     120,Y
        LEAY    160,Y
        LDD     ,X++
        STA     ,Y
        STB     40,Y
        LDD     ,X++
        STA     80,Y
        STB     120,Y
        CLR     $A7C0
        LDD     ,X++
        STB     -120,Y
        STA     -160,Y
        LDD     ,X++
        STA     -80,Y
        STB     -40,Y
        LDD     ,X++
        STA     ,Y
        STB     40,Y
        LDD     ,X++
        STA     80,Y
        STB     120,Y
        LEAY    -160,Y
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
        TFR     A,B
        CLRA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ADDD    _mo_tbase
        TFR     D,X
        BSR     mo_put_cell
        PULS    X
ms_next:
        LEAY    320,Y
        DEC     ,S
        BNE     ms_row
        LEAS    1,S
        PULS    A,B,X,Y,U
        RTS

* OR-drawn sprite with pixel-exact horizontal placement.
*   mo_src   first row: 3 bytes per row (data hi, data lo, ink << 4)
*   mo_dst   video address of byte column c (first of three) on the top row
*   mo_save  6 bytes per row (3 forme, 3 couleur) receive the bytes underneath
*   mo_rows, mo_fac = 1 << (8 - shift), mo_flags bit k = column c+k on screen
* Pass 1 (forme bank) ORs the shifted pixels and keeps them in mo_t (3 per
* row); pass 2 (couleur bank) gives every covered byte the row's ink as its
* set-bit colour and keeps the background colour.
* Save area: 9 bytes per row = 3 forme, 3 couleur, 3 shifted pixel bytes
* (the last three are only scratch for pass 2).
        EXPORT _mo_sprite
_mo_sprite:
        PSHS    A,B,X,Y,U
        LDB     _mo_fac
        STB     mof1+1
        STB     mof2+1
        LDA     #1
        STA     $A7C0
        LDU     _mo_src
        LDY     _mo_dst
        LDX     _mo_save
        LDB     _mo_rows
        STB     _mo_cnt
        LDA     _mo_flags
        STA     _mo_v+3
msp_row:
        LDA     ,U
mof1:   LDB     #0
        MUL
        STA     6,X
        STB     7,X
        LDA     1,U
mof2:   LDB     #0
        MUL
        ORA     7,X
        STA     7,X
        STB     8,X
        LEAU    3,U
        LDA     _mo_v+3
        CMPA    #7
        BNE     msp_clip
        LDB     ,Y
        STB     ,X
        ORB     6,X
        STB     ,Y
        LDB     1,Y
        STB     1,X
        ORB     7,X
        STB     1,Y
        LDB     2,Y
        STB     2,X
        ORB     8,X
        STB     2,Y
        BRA     msp_k3
msp_clip:
        BITA    #1
        BEQ     msp_k1
        LDB     ,Y
        STB     ,X
        ORB     6,X
        STB     ,Y
msp_k1:
        BITA    #2
        BEQ     msp_k2
        LDB     1,Y
        STB     1,X
        ORB     7,X
        STB     1,Y
msp_k2:
        BITA    #4
        BEQ     msp_k3
        LDB     2,Y
        STB     2,X
        ORB     8,X
        STB     2,Y
msp_k3:
        LEAY    40,Y
        LEAX    9,X
        DEC     _mo_cnt
        BNE     msp_row
* pass 2: couleur bank
        CLR     $A7C0
        LDU     _mo_src
        LDY     _mo_dst
        LDX     _mo_save
        LDB     _mo_rows
        STB     _mo_cnt
msc_row:
        LDA     2,U
        STA     _mo_v
        LEAU    3,U
        LDA     _mo_v+3
        BITA    #1
        BEQ     msc_k1
        LDB     ,Y
        STB     3,X
        TST     6,X
        BEQ     msc_k1
        ANDB    #$0F
        ORB     _mo_v
        STB     ,Y
msc_k1:
        BITA    #2
        BEQ     msc_k2
        LDB     1,Y
        STB     4,X
        TST     7,X
        BEQ     msc_k2
        ANDB    #$0F
        ORB     _mo_v
        STB     1,Y
msc_k2:
        BITA    #4
        BEQ     msc_k3
        LDB     2,Y
        STB     5,X
        TST     8,X
        BEQ     msc_k3
        ANDB    #$0F
        ORB     _mo_v
        STB     2,Y
msc_k3:
        LEAY    40,Y
        LEAX    9,X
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
        LEAX    9,X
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
        LEAX    9,X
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
        END
