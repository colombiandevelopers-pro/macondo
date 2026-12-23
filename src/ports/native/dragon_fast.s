* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
* Dragon 32/64 hot paths for plat_dragon.c (LWTOOLS lwasm syntax, CMOC ABI).
*
* PMODE 4 bitmap: 32 bytes per scanline, 8 pixels per byte (bit 7 leftmost).
* Parameters travel in C globals (declared in plat_dragon.c) to keep the
* routines free of stack-argument handling. U (CMOC frame pointer) and every
* other register used here are preserved.

        SECTION code

* Interrupts off and 6809 state for the bare-metal runtime.
        EXPORT _drg_di
_drg_di:
        ORCC    #$50
        RTS

* Enable IRQ (FIRQ stays masked).
        EXPORT _drg_ei
_drg_ei:
        ANDCC   #$EF
        RTS

* Draw tile drg_tile (8 bytes at drg_tbase + tile * 8) at drg_dst, stride 32.
        EXPORT _drg_cell
_drg_cell:
        PSHS    A,B,X,Y
        LDB     _drg_tile
        CLRA
        ASLB
        ROLA
        ASLB
        ROLA
        ASLB
        ROLA
        ADDD    _drg_tbase
        TFR     D,X
        LDY     _drg_dst
        LDA     ,X+
        STA     ,Y
        LDA     ,X+
        STA     32,Y
        LDA     ,X+
        STA     64,Y
        LDA     ,X+
        STA     96,Y
        LEAY    128,Y
        LDA     ,X+
        STA     ,Y
        LDA     ,X+
        STA     32,Y
        LDA     ,X+
        STA     64,Y
        LDA     ,X
        STA     96,Y
        PULS    A,B,X,Y
        RTS

* Bring one view column up to date: drg_rows tiles at drg_src are compared
* with the shadow at drg_shd; each changed tile is stored in the shadow and
* drawn from drg_dst downwards (one 8-line cell per row).
        EXPORT _drg_sync_col
_drg_sync_col:
        PSHS    A,B,X,Y,U
        LDX     _drg_src
        LDU     _drg_shd
        LDY     _drg_dst
        LDB     _drg_rows
        PSHS    B
sc_row:
        LDA     ,X+
        CMPA    ,U+
        BEQ     sc_same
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
        ADDD    _drg_tbase
        TFR     D,X
        LDA     ,X+
        STA     ,Y
        LDA     ,X+
        STA     32,Y
        LDA     ,X+
        STA     64,Y
        LDA     ,X+
        STA     96,Y
        LEAY    128,Y
        LDA     ,X+
        STA     ,Y
        LDA     ,X+
        STA     32,Y
        LDA     ,X+
        STA     64,Y
        LDA     ,X
        STA     96,Y
        PULS    X
        LEAY    128,Y
        BRA     sc_next
sc_same:
        LEAY    256,Y
sc_next:
        DEC     ,S
        BNE     sc_row
        LEAS    1,S
        PULS    A,B,X,Y,U
        RTS

* OR-drawn sprite blit with pixel-exact horizontal placement.
*   drg_src   first row: 2 bytes per row (bit 7 of the first byte = leftmost)
*   drg_dst   screen address of byte column c (first of three) on the top row
*   drg_save  3 bytes per row receive the screen bytes under the sprite
*   drg_rows  number of rows, drg_fac = 1 << (8 - shift) (1 for shift 0, with
*             the caller using column c-1), drg_flags bit k = column c+k is on screen
* MUL fac * byte gives (byte >> shift, byte << (8 - shift)) in A:B.  The
* factor is patched into the LDB # operands (the code runs from RAM).
* PMODE 4 sprites sit mostly on the black sky, so the sprite is ORed in
* without a mask (about 130 cycles per row on the unclipped path).
        EXPORT _drg_sprite
_drg_sprite:
        PSHS    A,B,X,Y,U
        LDB     _drg_fac
        STB     spf1+1
        STB     spf2+1
        STB     spf3+1
        STB     spf4+1
        LDU     _drg_src
        LDY     _drg_dst
        LDX     _drg_save
        LDA     _drg_flags
        CMPA    #7
        BNE     sp_clip
sp_fast:
        LDA     ,U
spf1:   LDB     #0
        MUL
        STB     _drg_t
        LDB     ,Y
        STB     ,X
        ORA     ,Y
        STA     ,Y
        LDA     1,U
spf2:   LDB     #0
        MUL
        ORA     _drg_t
        STB     _drg_t
        LDB     1,Y
        STB     1,X
        ORA     1,Y
        STA     1,Y
        LDB     2,Y
        STB     2,X
        ORB     _drg_t
        STB     2,Y
        LEAU    2,U
        LEAY    32,Y
        LEAX    3,X
        DEC     _drg_rows
        BNE     sp_fast
        PULS    A,B,X,Y,U
        RTS
sp_clip:
        LDA     ,U
spf3:   LDB     #0
        MUL
        STA     _drg_t
        STB     _drg_t+1
        LDA     1,U
spf4:   LDB     #0
        MUL
        ORA     _drg_t+1
        STA     _drg_t+1
        STB     _drg_t+2
        LEAU    2,U
        LDA     _drg_flags
        BITA    #1
        BEQ     sc_k1
        LDB     ,Y
        STB     ,X
        ORB     _drg_t
        STB     ,Y
sc_k1:
        BITA    #2
        BEQ     sc_k2
        LDB     1,Y
        STB     1,X
        ORB     _drg_t+1
        STB     1,Y
sc_k2:
        BITA    #4
        BEQ     sc_k3
        LDB     2,Y
        STB     2,X
        ORB     _drg_t+2
        STB     2,Y
sc_k3:
        LEAY    32,Y
        LEAX    3,X
        DEC     _drg_rows
        BNE     sp_clip
        PULS    A,B,X,Y,U
        RTS

* Put back the bytes saved by drg_sprite (drg_save, drg_dst, drg_rows, drg_flags).
        EXPORT _drg_unsprite
_drg_unsprite:
        PSHS    A,B,X,Y
        LDX     _drg_save
        LDY     _drg_dst
us_row:
        LDB     _drg_flags
        BITB    #1
        BEQ     us_1
        LDA     ,X
        STA     ,Y
us_1:
        BITB    #2
        BEQ     us_2
        LDA     1,X
        STA     1,Y
us_2:
        BITB    #4
        BEQ     us_3
        LDA     2,X
        STA     2,Y
us_3:
        LEAX    3,X
        LEAY    32,Y
        DEC     _drg_rows
        BNE     us_row
        PULS    A,B,X,Y
        RTS

* Fill drg_words 16-bit words at drg_dst with drg_fillw.
        EXPORT _drg_fill
_drg_fill:
        PSHS    A,B,X,Y
        LDX     _drg_dst
        LDY     _drg_words
        LDD     _drg_fillw
fl_loop:
        STD     ,X++
        LEAY    -1,Y
        BNE     fl_loop
        PULS    A,B,X,Y
        RTS

* Field-sync IRQ (PIA0 CB1, 50 Hz PAL): count ticks.  Installed at the RAM
* IRQ hook $010C by plat_init.  Reading $FF02 acknowledges the interrupt.
        EXPORT _drg_irq
_drg_irq:
        LDA     $FF02
        LDD     _drg_ticks
        ADDD    #1
        STD     _drg_ticks
        RTI

* Wait for the next field tick.  drg_elapsed = ticks since the previous call
* (1 = on time).  While waiting, drg_period (loops per half period, 0 =
* silence) clocks a square wave on the 6-bit DAC ($FF20 bits 2..7).  A late
* frame still plays drg_burst half periods so the tone does not vanish while
* the game is busy.
        EXPORT _drg_wait_vsync
_drg_wait_vsync:
        PSHS    A,B,X,Y
        LDD     _drg_ticks
        CMPD    _drg_last
        BEQ     wv_wait
        LDY     _drg_period
        BEQ     wv_done
        LDB     _drg_burst
        CLRA
wv_burst:
        EORA    #$7C
        STA     $FF20
        TFR     Y,X
wv_bdly:
        LEAX    -1,X
        BNE     wv_bdly
        DECB
        BNE     wv_burst
        BRA     wv_done
wv_wait:
        LDY     _drg_period
        BEQ     wv_silent
        CLRA
wv_tone:
        EORA    #$7C
        STA     $FF20
        TFR     Y,X
wv_dly:
        LEAX    -1,X
        BNE     wv_dly
        LDX     _drg_ticks
        CMPX    _drg_last
        BEQ     wv_tone
        BRA     wv_done
wv_silent:
        LDD     _drg_ticks
        CMPD    _drg_last
        BEQ     wv_silent
wv_done:
        LDD     _drg_ticks
        SUBD    _drg_last
        STB     _drg_elapsed
        ADDD    _drg_last
        STD     _drg_last
        PULS    A,B,X,Y
        RTS

        IMPORT _drg_tile
        IMPORT _drg_tbase
        IMPORT _drg_dst
        IMPORT _drg_src
        IMPORT _drg_shd
        IMPORT _drg_save
        IMPORT _drg_rows
        IMPORT _drg_fac
        IMPORT _drg_flags
        IMPORT _drg_t
        IMPORT _drg_words
        IMPORT _drg_fillw
        IMPORT _drg_elapsed
        IMPORT _drg_ticks
        IMPORT _drg_last
        IMPORT _drg_period
        IMPORT _drg_burst
        END
