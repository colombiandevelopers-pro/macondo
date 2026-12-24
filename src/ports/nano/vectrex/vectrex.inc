; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Vectrex BIOS entry points and RAM variables used by the Nano kernel.
; Addresses from the canonical VECTREX.I (Bruce Tomlin / Christopher Salomon).
; This file is data, not code: no BIOS ROM bytes are included.

Vec_Btn_State    equ $C80F
Vec_Prev_Btns    equ $C810
Vec_Buttons      equ $C811
Vec_Joy_1_X      equ $C81B
Vec_Joy_1_Y      equ $C81C
Vec_Misc_Count   equ $C823
Vec_Text_Height  equ $C82A
Vec_Text_Width   equ $C82B
Vec_Random_Seed  equ $C87D
Vec_Default_Stk  equ $CBEA

VIA_port_b       equ $D000
VIA_port_a       equ $D001
VIA_t1_cnt_lo    equ $D004
VIA_t1_cnt_hi    equ $D005
VIA_shift_reg    equ $D00A
VIA_cntl         equ $D00C
VIA_int_flags    equ $D00D

Wait_Recal       equ $F192
Read_Btns        equ $F1BA
Joy_Digital      equ $F1F8
Sound_Byte       equ $F256
Sound_Byte_x     equ $F259
Sound_Byte_raw   equ $F25B
Do_Sound         equ $F289
Intensity_5F     equ $F2A5
Intensity_7F     equ $F2A9
Intensity_a      equ $F2AB
Moveto_d         equ $F312
Moveto_d_7F      equ $F2FC
Reset0Ref        equ $F354
Print_Str_d      equ $F37A
Draw_Line_d      equ $F3DF
Draw_VLc         equ $F3CE
Random           equ $F517
