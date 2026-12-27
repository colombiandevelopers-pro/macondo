.include "hdr.asm"
.accu 16
.index 16
.16bit
.BASE $80
.define __tccs_{WLA_FILENAME}_has_tiled_locals 1
.define __tccs_{WLA_FILENAME}_maco_str_length_locals 2
.define __maco_str_copy_locals 2
.define __maco_str_find_locals 6
.define __maco_str_tonum_locals 24
.define __tccs_{WLA_FILENAME}_maco_str_append_int_locals 12
.define __maco_str_tostr_locals 2
.define __maco_str_sub_locals 6
.define __maco_str_split_locals 10
.define __maco_str_format_locals 6
.define __maco_clamp_x_locals 2
.define __maco_spawn_locals 12
.define __maco_destroy_type_locals 2
.define __maco_destroy_all_locals 1
.define __maco_clear_scene_locals 2
.define __maco_clear_background_locals 1
.define __tccs_{WLA_FILENAME}_change_level_locals 12
.define __tccs_{WLA_FILENAME}_platform_physics_locals 16
.define __tccs_{WLA_FILENAME}_find_player_locals 1
.define __tccs_{WLA_FILENAME}_step_frame_locals 2
.define __maco_active_count_locals 2
.define __tccs_{WLA_FILENAME}_render_frame_locals 48
.define __maco_background_ready_layer_locals 2
.define __maco_native_start_locals 4
.define __maco_run_locals 4
.SECTION ".maco_draw_spritetext_0x0" SUPERFREE
.define __maco_draw_sprite_ret 0
maco_draw_sprite:
lda.w maco_script_sprites + 0
and.w #$00FF
cmp.w #255
bcs __local_0
sep #$20
inc.w maco_script_sprites + 0
rep #$20
__local_0:
lda.w #0
sep #$20
lda 8 + 1,s
pha
rep #$20
lda 7 + 1,s
pha
lda 7 + 1,s
pha
lda.w #0
sep #$20
lda 8 + 1,s
pha
rep #$20
jsr.l plat_draw_sprite
tsa
clc
adc #6
tas
rtl
.ENDS
.SECTION ".maco_array_loadtext_0x1" SUPERFREE
.define __maco_array_load_ret 1
maco_array_load:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_2
clc
adc 3 + 1,s
cmp.w #144
bcc +
__local_1:
brl __local_2
+
bra __local_3
__local_2:
lda.w #0
sta.b tcc__r0
bra __local_4
__local_3:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda.l maco_array_cells,x
sta.b tcc__r0
__local_4:
__local_5:
rtl
.ENDS
.SECTION ".maco_array_storetext_0x2" SUPERFREE
.define __maco_array_store_ret 0
maco_array_store:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_9
clc
adc 3 + 1,s
cmp.w #144
bcc +
__local_6:
bra __local_9
+
bra __local_8
__local_7:
bra __local_9
__local_8:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda 9 + 1,s
sta.l maco_array_cells,x
__local_9:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_has_tiledtext_0x3" SUPERFREE
.define __tccs_{WLA_FILENAME}_has_tiled_ret 1
tccs_{WLA_FILENAME}_has_tiled:
.ifgr __tccs_{WLA_FILENAME}_has_tiled_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_has_tiled_locals
tas
.endif
lda.w maco_platform_level + 0
and.w #$00FF
cmp.w #1
bcc __local_10
lda.w #0
sta.b tcc__r0
jmp.w __local_11
__local_10:
lda.w maco_platform_level + 0
and.w #$00FF
sta.b tcc__r0
lda.w #maco_map_res + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda.w #0
sep #$20
lda.l maco_map_res,x
sta -1 + __tccs_{WLA_FILENAME}_has_tiled_locals + 1,s
rep #$20
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_12
lda -1 + __tccs_{WLA_FILENAME}_has_tiled_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w #maco_res + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_12:
brl __local_13
+
lda #1
bra +
__local_13:
lda #0
+
and.w #255
sta.b tcc__r0
__local_11:
__local_14:
.ifgr __tccs_{WLA_FILENAME}_has_tiled_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_has_tiled_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_lengthtext_0x4" SUPERFREE
.define __tccs_{WLA_FILENAME}_maco_str_length_ret 1
tccs_{WLA_FILENAME}_maco_str_length:
.ifgr __tccs_{WLA_FILENAME}_maco_str_length_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_maco_str_length_locals
tas
.endif
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
lda 5 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
ora 3 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
bne __local_16
__local_15:
lda.w #0
bra __local_17
__local_16:
__local_19:
lda 5 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0h
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
clc
adc 3 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r1
lda.b tcc__r1 ; DON'T OPTIMIZE
beq __local_18
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
inc a
sta -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
bra __local_19
__local_18:
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0
__local_17:
__local_20:
.ifgr __tccs_{WLA_FILENAME}_maco_str_length_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_length_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_copytext_0x5" SUPERFREE
.define __maco_str_copy_ret 0
maco_str_copy:
.ifgr __maco_str_copy_locals 0
tsa
sec
sbc #__maco_str_copy_locals
tas
.endif
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_copy_locals + 1,s
lda 5 + __maco_str_copy_locals + 1,s
ora 3 + __maco_str_copy_locals + 1,s
bne __local_22
__local_21:
jmp.w __local_23
__local_22:
lda 9 + __maco_str_copy_locals + 1,s
ora 7 + __maco_str_copy_locals + 1,s
bne __local_25
__local_24:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0 + 0
sta 7 + __maco_str_copy_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_copy_locals + 1,s
__local_25:
__local_28:
lda 9 + __maco_str_copy_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_copy_locals + 1,s
clc
adc 7 + __maco_str_copy_locals + 1,s
sta.b tcc__r0
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r1
lda.b tcc__r1 ; DON'T OPTIMIZE
beq __local_26
lda -2 + __maco_str_copy_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_26:
brl __local_27
+
lda 5 + __maco_str_copy_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_copy_locals + 1,s
clc
adc 3 + __maco_str_copy_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_copy_locals + 1,s
sta.b tcc__r1h
lda -2 + __maco_str_copy_locals + 1,s
clc
adc 7 + __maco_str_copy_locals + 1,s
sta.b tcc__r1
lda.b [tcc__r1]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sep #$20
sta.b [tcc__r0]
rep #$20
lda -2 + __maco_str_copy_locals + 1,s
inc a
sta -2 + __maco_str_copy_locals + 1,s
jmp.w __local_28
__local_27:
lda 5 + __maco_str_copy_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_copy_locals + 1,s
clc
adc 3 + __maco_str_copy_locals + 1,s
sta.b tcc__r0
lda.w #0
sep #$20
sta.b [tcc__r0]
rep #$20
__local_23:
.ifgr __maco_str_copy_locals 0
tsa
clc
adc #__maco_str_copy_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_lentext_0x6" SUPERFREE
.define __maco_str_len_ret 1
maco_str_len:
lda 3 + 1,s
sta.b tcc__r0
lda 5 + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_length
tsa
clc
adc #4
tas
__local_29:
rtl
.ENDS
.SECTION ".maco_str_findtext_0x7" SUPERFREE
.define __maco_str_find_ret 1
maco_str_find:
.ifgr __maco_str_find_locals 0
tsa
sec
sbc #__maco_str_find_locals
tas
.endif
lda 7 + __maco_str_find_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_find_locals + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_length
tsa
clc
adc #4
tas
lda.b tcc__r0
sta -6 + __maco_str_find_locals + 1,s
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_31
__local_30:
lda.w #0
sta.b tcc__r0
jmp.w __local_32
__local_31:
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_find_locals + 1,s
__local_36:
lda 5 + __maco_str_find_locals + 1,s
ora 3 + __maco_str_find_locals + 1,s
beq __local_33
lda 5 + __maco_str_find_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_find_locals + 1,s
clc
adc 3 + __maco_str_find_locals + 1,s
sta.b tcc__r0
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r1
lda.b tcc__r1 ; DON'T OPTIMIZE
bne +
__local_33:
brl __local_34
+
bra __local_35
__local_44:
lda -2 + __maco_str_find_locals + 1,s
inc a
sta -2 + __maco_str_find_locals + 1,s
bra __local_36
__local_35:
stz.b tcc__r0
lda.b tcc__r0
sta -4 + __maco_str_find_locals + 1,s
__local_40:
lda -4 + __maco_str_find_locals + 1,s
sec
sbc -6 + __maco_str_find_locals + 1,s
bvc +
eor #$8000
+
bmi +
jmp.w __local_38
+
lda -4 + __maco_str_find_locals + 1,s
clc
adc -2 + __maco_str_find_locals + 1,s
sta.b tcc__r0
lda 3 + __maco_str_find_locals + 1,s
sta.b tcc__r1
lda 5 + __maco_str_find_locals + 1,s
sta.b tcc__r1h
clc
lda.b tcc__r1
adc.b tcc__r0
sta.b tcc__r1
lda 9 + __maco_str_find_locals + 1,s
sta.b tcc__r0h
lda -4 + __maco_str_find_locals + 1,s
clc
adc 7 + __maco_str_find_locals + 1,s
sta.b tcc__r0
lda.b [tcc__r1]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r2
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r1
lda.b tcc__r2
cmp.b tcc__r1
beq +
__local_37:
brl __local_38
+
__local_41:
lda -4 + __maco_str_find_locals + 1,s
inc a
sta -4 + __maco_str_find_locals + 1,s
jmp.w __local_40
__local_39:
bra __local_41
__local_38:
lda -4 + __maco_str_find_locals + 1,s
cmp -6 + __maco_str_find_locals + 1,s
beq +
jmp.w __local_44
+
lda -2 + __maco_str_find_locals + 1,s
sta.b tcc__r0
bra __local_43
__local_42:
jmp.w __local_44
__local_34:
lda.w #65535
sta.b tcc__r0
__local_32:
__local_43:
__local_45:
.ifgr __maco_str_find_locals 0
tsa
clc
adc #__maco_str_find_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tonumtext_0x8" SUPERFREE
.define __maco_str_tonum_ret 1
maco_str_tonum:
.ifgr __maco_str_tonum_locals 0
tsa
sec
sbc #__maco_str_tonum_locals
tas
.endif
stz.b tcc__r0
stz.b tcc__r1
lda.b tcc__r0
sta -4 + __maco_str_tonum_locals + 1,s
stz.b tcc__r2h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta.b tcc__r2
lda.b tcc__r1
sta.b [tcc__r2]
sta -6 + __maco_str_tonum_locals + 1,s
lda 5 + __maco_str_tonum_locals + 1,s
ora 3 + __maco_str_tonum_locals + 1,s
bne __local_47
__local_46:
lda.w #0
jmp.w __local_48
__local_47:
__local_52:
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #32
beq __local_50
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #9
bne +
__local_49:
brl __local_50
+
bra __local_51
__local_50:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_52
__local_51:
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #43
beq __local_54
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #45
bne +
__local_53:
brl __local_54
+
bra __local_55
__local_54:
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
ldx #1
sec
sbc #45
tay
beq +
dex
+
txa
sta -6 + __maco_str_tonum_locals + 1,s
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
__local_55:
__local_61:
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sec
sbc.w #48
bvc +
eor #$8000
+
bpl +
jmp.w __local_57
+
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sec
sbc.w #57
beq +++
bvc +
eor #$8000
+
bmi +++
__local_56:
brl __local_57
+++
lda -4 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
stz.b tcc__r1h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta.b tcc__r1
lda.b [tcc__r1]
sta.b tcc__r2
lda.w #10
sta.b tcc__r1
stz.b tcc__r3
lda.b tcc__r0
sta.b tcc__r9
stz.b tcc__r9h
lda.b tcc__r1
sta.b tcc__r10
stz.b tcc__r10h
jsr.l tcc__mull
stx.b tcc__r4
sty.b tcc__r5
lda.b tcc__r3
sta.b tcc__r9
lda.b tcc__r0
sta.b tcc__r10
jsr.l tcc__mul
sta.b tcc__r0
lda.b tcc__r1
sta.b tcc__r9
lda.b tcc__r2
sta.b tcc__r10
jsr.l tcc__mul
clc
adc.b tcc__r0
clc
adc.b tcc__r4
sta.b tcc__r4
lda 3 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sec
sbc.w #48
sta.b tcc__r1
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
+
sta.b tcc__r0
clc
lda.b tcc__r5
adc.b tcc__r1
sta.b tcc__r5
lda.b tcc__r4
adc.b tcc__r0
sta.b tcc__r4
lda.b tcc__r5
sta -4 + __maco_str_tonum_locals + 1,s
stz.b tcc__r0h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta.b tcc__r0
lda.b tcc__r4
sta.b [tcc__r0]
lda -4 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
stz.b tcc__r1h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta.b tcc__r1
lda.b [tcc__r1]
ldx #1
sec
sbc.w #0
tay
bvc +
eor #$8000
+
bpl +++
++
dex
+++
txa
bne +
bra __local_60
+
tya
bne __local_59
lda.b tcc__r0
cmp.w #32767
beq ++
bcs +
++
__local_58:
brl __local_60
+
__local_59:
lda.w #32767
stz.b tcc__r1
sta -4 + __maco_str_tonum_locals + 1,s
stz.b tcc__r2h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta.b tcc__r2
lda.b tcc__r1
sta.b [tcc__r2]
__local_60:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_61
__local_57:
lda -6 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_62
stz.b tcc__r0
lda.b tcc__r0
sta -8 + __maco_str_tonum_locals + 1,s
sta -10 + __maco_str_tonum_locals + 1,s
stz.b tcc__r0h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta.b tcc__r0
lda.b [tcc__r0]
sta.b tcc__r1
lda -8 + __maco_str_tonum_locals + 1,s
sec
sbc -4 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda -10 + __maco_str_tonum_locals + 1,s
sbc.b tcc__r1
sta.b tcc__r2
bra __local_63
__local_62:
lda -4 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
stz.b tcc__r1h
tsa
clc
adc #(-4 + __maco_str_tonum_locals + 1) + 2
sta -16 + __maco_str_tonum_locals + 1,s
lda.b tcc__r1h
sta -14 + __maco_str_tonum_locals + 1,s
lda -16 + __maco_str_tonum_locals + 1,s
sta.b tcc__r10
lda -14 + __maco_str_tonum_locals + 1,s
sta.b tcc__r10h
lda.b [tcc__r10]
bra __local_65
__local_63:
lda.b tcc__r0
sta -20 + __maco_str_tonum_locals + 1,s
lda.b tcc__r2
sta -18 + __maco_str_tonum_locals + 1,s
stz.b tcc__r1h
tsa
clc
adc #(-20 + __maco_str_tonum_locals + 1) + 2
sta -24 + __maco_str_tonum_locals + 1,s
lda.b tcc__r1h
sta -22 + __maco_str_tonum_locals + 1,s
lda -24 + __maco_str_tonum_locals + 1,s
sta.b tcc__r10
lda -22 + __maco_str_tonum_locals + 1,s
sta.b tcc__r10h
lda.b [tcc__r10]
__local_64:
__local_48:
__local_65:
.ifgr __maco_str_tonum_locals 0
tsa
clc
adc #__maco_str_tonum_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_append_inttext_0x9" SUPERFREE
.define __tccs_{WLA_FILENAME}_maco_str_append_int_ret 0
tccs_{WLA_FILENAME}_maco_str_append_int:
.ifgr __tccs_{WLA_FILENAME}_maco_str_append_int_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_maco_str_append_int_locals
tas
.endif
stz.b tcc__r0
lda.b tcc__r0
sta -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
lda 7 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda 9 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
sec
sbc.w #127
bvc +
eor #$8000
+
bmi __local_66
jmp.w __local_67
__local_66:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_68
lda.b [tcc__r0]
sta.b tcc__r2
inc a
sta.b [tcc__r0]
lda 3 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda 5 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0h
clc
lda.b tcc__r0
adc.b tcc__r2
sta.b tcc__r0
lda.w #45
sep #$20
sta.b [tcc__r0]
rep #$20
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
inc a
sta.b tcc__r0
lda.w #0
sec
sbc.b tcc__r0
inc a
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bra __local_69
__local_68:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_69:
__local_72:
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r1
inc a
sta -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
stz.b tcc__r0h
tsa
clc
adc #(-7 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1)
clc
adc.b tcc__r1
sta.b tcc__r0
lda -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
tax
lda.w #10
jsr.l tcc__udiv
clc
txa
adc.w #48
xba
and #$ff00
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
cmp #$8000
ror a
+
sep #$20
sta.b [tcc__r0]
rep #$20
lda -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
tax
lda.w #10
jsr.l tcc__udiv
lda.b tcc__r9
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_70
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #7
bvc +
eor #$8000
+
bmi +
__local_70:
brl __local_71
+
jmp.w __local_72
__local_71:
__local_75:
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_73
lda 7 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda 9 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_73:
brl __local_74
+
lda.b [tcc__r0]
sta.b tcc__r2
inc a
sta.b [tcc__r0]
lda 3 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda 5 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0h
clc
lda.b tcc__r0
adc.b tcc__r2
sta.b tcc__r0
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
dec a
sta -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
stz.b tcc__r2h
tsa
clc
adc #(-7 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1)
clc
adc -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r2
lda.b [tcc__r2]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sep #$20
sta.b [tcc__r0]
rep #$20
jmp.w __local_75
__local_74:
lda 7 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda 9 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0h
lda 5 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r1h
lda.b [tcc__r0]
clc
adc 3 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r1
lda.w #0
sep #$20
sta.b [tcc__r1]
rep #$20
__local_67:
.ifgr __tccs_{WLA_FILENAME}_maco_str_append_int_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_append_int_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tostrtext_0xa" SUPERFREE
.define __maco_str_tostr_ret 0
maco_str_tostr:
.ifgr __maco_str_tostr_locals 0
tsa
sec
sbc #__maco_str_tostr_locals
tas
.endif
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_tostr_locals + 1,s
lda 3 + __maco_str_tostr_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_tostr_locals + 1,s
ora 3 + __maco_str_tostr_locals + 1,s
bne __local_77
__local_76:
bra __local_78
__local_77:
lda 5 + __maco_str_tostr_locals + 1,s
sta.b tcc__r0h
lda.w #0
sep #$20
sta.b [tcc__r0]
rep #$20
lda 7 + __maco_str_tostr_locals + 1,s
pha
stz.b tcc__r0h
tsa
clc
adc #(0 + __maco_str_tostr_locals + 1)
pei (tcc__r0h)
pha
lda 9 + __maco_str_tostr_locals + 1,s
sta.b tcc__r0
lda 11 + __maco_str_tostr_locals + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_append_int
tsa
clc
adc #10
tas
__local_78:
.ifgr __maco_str_tostr_locals 0
tsa
clc
adc #__maco_str_tostr_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_subtext_0xb" SUPERFREE
.define __maco_str_sub_ret 0
maco_str_sub:
.ifgr __maco_str_sub_locals 0
tsa
sec
sbc #__maco_str_sub_locals
tas
.endif
lda 5 + __maco_str_sub_locals + 1,s
ora 3 + __maco_str_sub_locals + 1,s
bne __local_80
__local_79:
jmp.w __local_81
__local_80:
lda 9 + __maco_str_sub_locals + 1,s
ora 7 + __maco_str_sub_locals + 1,s
bne __local_83
__local_82:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1 + 0
sta 7 + __maco_str_sub_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_sub_locals + 1,s
__local_83:
lda 7 + __maco_str_sub_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_sub_locals + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_length
tsa
clc
adc #4
tas
lda.b tcc__r0
sta -2 + __maco_str_sub_locals + 1,s
lda 11 + __maco_str_sub_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_84
stz.b tcc__r0
lda.b tcc__r0
sta 11 + __maco_str_sub_locals + 1,s
__local_84:
lda 11 + __maco_str_sub_locals + 1,s
sec
sbc -2 + __maco_str_sub_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_85
+++
lda -2 + __maco_str_sub_locals + 1,s
sta 11 + __maco_str_sub_locals + 1,s
__local_85:
lda 13 + __maco_str_sub_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_86
stz.b tcc__r0
lda.b tcc__r0
sta 13 + __maco_str_sub_locals + 1,s
__local_86:
lda -2 + __maco_str_sub_locals + 1,s
sec
sbc 11 + __maco_str_sub_locals + 1,s
sta -4 + __maco_str_sub_locals + 1,s
lda 13 + __maco_str_sub_locals + 1,s
sec
sbc -4 + __maco_str_sub_locals + 1,s
bvc +
eor #$8000
+
bpl __local_87
lda 13 + __maco_str_sub_locals + 1,s
sta -4 + __maco_str_sub_locals + 1,s
__local_87:
lda -4 + __maco_str_sub_locals + 1,s
sec
sbc.w #127
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_88
+++
lda.w #127
sta -4 + __maco_str_sub_locals + 1,s
__local_88:
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __maco_str_sub_locals + 1,s
__local_91:
sec
sbc -4 + __maco_str_sub_locals + 1,s
bvc +
eor #$8000
+
bmi __local_90
brl __local_89
__local_92:
lda -6 + __maco_str_sub_locals + 1,s
inc a
sta -6 + __maco_str_sub_locals + 1,s
bra __local_91
__local_90:
lda 5 + __maco_str_sub_locals + 1,s
sta.b tcc__r0h
lda -6 + __maco_str_sub_locals + 1,s
clc
adc 3 + __maco_str_sub_locals + 1,s
sta.b tcc__r0
lda -6 + __maco_str_sub_locals + 1,s
clc
adc 11 + __maco_str_sub_locals + 1,s
sta.b tcc__r1
lda 7 + __maco_str_sub_locals + 1,s
sta.b tcc__r2
lda 9 + __maco_str_sub_locals + 1,s
sta.b tcc__r2h
clc
lda.b tcc__r2
adc.b tcc__r1
sta.b tcc__r2
lda.b [tcc__r2]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sep #$20
sta.b [tcc__r0]
rep #$20
jmp.w __local_92
__local_89:
lda 5 + __maco_str_sub_locals + 1,s
sta.b tcc__r0h
lda -4 + __maco_str_sub_locals + 1,s
clc
adc 3 + __maco_str_sub_locals + 1,s
sta.b tcc__r0
lda.w #0
sep #$20
sta.b [tcc__r0]
rep #$20
__local_81:
.ifgr __maco_str_sub_locals 0
tsa
clc
adc #__maco_str_sub_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_splittext_0xc" SUPERFREE
.define __maco_str_split_ret 0
maco_str_split:
.ifgr __maco_str_split_locals 0
tsa
sec
sbc #__maco_str_split_locals
tas
.endif
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_split_locals + 1,s
sta -4 + __maco_str_split_locals + 1,s
lda 5 + __maco_str_split_locals + 1,s
ora 3 + __maco_str_split_locals + 1,s
bne __local_94
__local_93:
jmp.w __local_95
__local_94:
lda 9 + __maco_str_split_locals + 1,s
ora 7 + __maco_str_split_locals + 1,s
bne __local_97
__local_96:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2 + 0
sta 7 + __maco_str_split_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_split_locals + 1,s
__local_97:
lda 11 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 13 + __maco_str_split_locals + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_length
tsa
clc
adc #4
tas
lda.b tcc__r0
sta -6 + __maco_str_split_locals + 1,s
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_99
__local_98:
lda 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_split_locals + 1,s
pha
pei (tcc__r0)
lda 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_split_locals + 1,s
pha
pei (tcc__r0)
jsr.l maco_str_copy
tsa
clc
adc #8
tas
jmp.w __local_100
__local_99:
__local_104:
lda -4 + __maco_str_split_locals + 1,s
sec
sbc 15 + __maco_str_split_locals + 1,s
bvc +
eor #$8000
+
bmi +
brl __local_101
+
lda 9 + __maco_str_split_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_split_locals + 1,s
clc
adc 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 11 + __maco_str_split_locals + 1,s
sta.b tcc__r1
lda 13 + __maco_str_split_locals + 1,s
pha
pei (tcc__r1)
pei (tcc__r0h)
pei (tcc__r0)
jsr.l maco_str_find
tsa
clc
adc #8
tas
lda.b tcc__r0
sta -8 + __maco_str_split_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_102
lda 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_split_locals + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_length
tsa
clc
adc #4
tas
lda.b tcc__r0
sta -2 + __maco_str_split_locals + 1,s
bra __local_103
__local_102:
lda -6 + __maco_str_split_locals + 1,s
clc
adc -8 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda -2 + __maco_str_split_locals + 1,s
clc
adc.b tcc__r0
sta -2 + __maco_str_split_locals + 1,s
lda -4 + __maco_str_split_locals + 1,s
inc a
sta -4 + __maco_str_split_locals + 1,s
jmp.w __local_104
__local_101:
__local_103:
lda 9 + __maco_str_split_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_split_locals + 1,s
clc
adc 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 11 + __maco_str_split_locals + 1,s
sta.b tcc__r1
lda 13 + __maco_str_split_locals + 1,s
pha
pei (tcc__r1)
pei (tcc__r0h)
pei (tcc__r0)
jsr.l maco_str_find
tsa
clc
adc #8
tas
lda.b tcc__r0
sta -10 + __maco_str_split_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_105
lda 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_split_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_split_locals + 1,s
clc
adc.b tcc__r0
pei (tcc__r0h)
pha
jsr.l tccs_{WLA_FILENAME}_maco_str_length
tsa
clc
adc #4
tas
lda.b tcc__r0
sta -10 + __maco_str_split_locals + 1,s
__local_105:
lda 9 + __maco_str_split_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_split_locals + 1,s
clc
adc 7 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda -10 + __maco_str_split_locals + 1,s
pha
pea.w 0
pei (tcc__r0h)
pei (tcc__r0)
lda 11 + __maco_str_split_locals + 1,s
sta.b tcc__r0
lda 13 + __maco_str_split_locals + 1,s
pha
pei (tcc__r0)
jsr.l maco_str_sub
tsa
clc
adc #12
tas
__local_95:
__local_100:
.ifgr __maco_str_split_locals 0
tsa
clc
adc #__maco_str_split_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_formattext_0xd" SUPERFREE
.define __maco_str_format_ret 0
maco_str_format:
.ifgr __maco_str_format_locals 0
tsa
sec
sbc #__maco_str_format_locals
tas
.endif
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_format_locals + 1,s
sta -4 + __maco_str_format_locals + 1,s
lda 5 + __maco_str_format_locals + 1,s
ora 3 + __maco_str_format_locals + 1,s
bne __local_107
__local_106:
jmp.w __local_108
__local_107:
lda 9 + __maco_str_format_locals + 1,s
ora 7 + __maco_str_format_locals + 1,s
bne __local_110
__local_109:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3 + 0
sta 7 + __maco_str_format_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_format_locals + 1,s
__local_110:
__local_124:
__local_125:
lda 7 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r1
lda.b tcc__r1 ; DON'T OPTIMIZE
beq __local_111
lda -2 + __maco_str_format_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_111:
brl __local_112
+
lda 7 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #123
bne __local_114
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
lda 7 + __maco_str_format_locals + 1,s
inc a
sta.b tcc__r0
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #125
beq +
__local_113:
brl __local_114
+
jmp.w __local_115
__local_114:
lda 7 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #37
beq +
jmp.w __local_119
+
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
lda 7 + __maco_str_format_locals + 1,s
inc a
sta.b tcc__r0
lda.b [tcc__r0]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #100
beq +
__local_116:
jmp.w __local_119
+
bra __local_118
__local_117:
jmp.w __local_119
__local_115:
__local_118:
lda 15 + __maco_str_format_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_120
lda -4 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_120:
brl __local_121
+
bra __local_122
__local_121:
lda 11 + __maco_str_format_locals + 1,s
bra __local_123
__local_122:
lda 13 + __maco_str_format_locals + 1,s
__local_123:
sta -6 + __maco_str_format_locals + 1,s
pha
stz.b tcc__r0h
tsa
clc
adc #(0 + __maco_str_format_locals + 1)
pei (tcc__r0h)
pha
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda 11 + __maco_str_format_locals + 1,s
pha
pei (tcc__r0)
jsr.l tccs_{WLA_FILENAME}_maco_str_append_int
tsa
clc
adc #10
tas
lda 7 + __maco_str_format_locals + 1,s
inc a
inc a
sta 7 + __maco_str_format_locals + 1,s
lda -4 + __maco_str_format_locals + 1,s
inc a
sta -4 + __maco_str_format_locals + 1,s
jmp.w __local_124
__local_119:
lda -2 + __maco_str_format_locals + 1,s
sta.b tcc__r1
inc a
sta -2 + __maco_str_format_locals + 1,s
lda 3 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda 5 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
clc
lda.b tcc__r0
adc.b tcc__r1
sta.b tcc__r0
lda 9 + __maco_str_format_locals + 1,s
sta.b tcc__r1h
lda 7 + __maco_str_format_locals + 1,s
sta.b tcc__r1
sta.b tcc__r2
lda.b tcc__r1h
sta.b tcc__r2h
inc.b tcc__r1
lda.b tcc__r1
sta 7 + __maco_str_format_locals + 1,s
lda.b [tcc__r2]
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sep #$20
sta.b [tcc__r0]
rep #$20
jmp.w __local_125
__local_112:
lda 5 + __maco_str_format_locals + 1,s
sta.b tcc__r0h
lda -2 + __maco_str_format_locals + 1,s
clc
adc 3 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda.w #0
sep #$20
sta.b [tcc__r0]
rep #$20
__local_108:
.ifgr __maco_str_format_locals 0
tsa
clc
adc #__maco_str_format_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_xtext_0xe" SUPERFREE
.define __maco_clamp_x_ret 1
maco_clamp_x:
.ifgr __maco_clamp_x_locals 0
tsa
sec
sbc #__maco_clamp_x_locals
tas
.endif
lda 3 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_126
lda.w #0
sta.b tcc__r0
jmp.w __local_127
__local_126:
jsr.l tccs_{WLA_FILENAME}_has_tiled
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
brl __local_128
+
lda.w maco_world_width + 0
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_129
+++
bra __local_130
__local_129:
lda.w #640
bra __local_131
__local_130:
lda.w maco_world_width + 0
__local_131:
sta -2 + __maco_clamp_x_locals + 1,s
lda 3 + __maco_clamp_x_locals + 1,s
sec
sbc -2 + __maco_clamp_x_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_134
+++
lda -2 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
bra __local_133
__local_132:
bra __local_134
__local_128:
lda 3 + __maco_clamp_x_locals + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_135
+++
lda.w #320
sta.b tcc__r0
bra __local_136
__local_135:
__local_134:
lda 3 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
__local_127:
__local_133:
__local_136:
__local_137:
.ifgr __maco_clamp_x_locals 0
tsa
clc
adc #__maco_clamp_x_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_ytext_0xf" SUPERFREE
.define __maco_clamp_y_ret 1
maco_clamp_y:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_138
lda.w #0
sta.b tcc__r0
bra __local_139
__local_138:
lda 3 + 1,s
sec
sbc.w #240
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_140
+++
lda.w #240
sta.b tcc__r0
bra __local_141
__local_140:
lda 3 + 1,s
sta.b tcc__r0
__local_139:
__local_141:
__local_142:
rtl
.ENDS
.SECTION ".maco_spawntext_0x10" SUPERFREE
.define __maco_spawn_ret 0
maco_spawn:
.ifgr __maco_spawn_locals 0
tsa
sec
sbc #__maco_spawn_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __maco_spawn_locals + 1,s
rep #$20
__local_145:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_144
brl __local_143
__local_147:
__local_151:
sep #$20
lda -1 + __maco_spawn_locals + 1,s
inc a
sta -1 + __maco_spawn_locals + 1,s
rep #$20
bra __local_145
__local_144:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_146
bra __local_147
__local_146:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_148
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_pool_count + 0
rep #$20
__local_148:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.l maco_gen,x
and.w #$00FF
sta.b tcc__r0
inc.b tcc__r0
sep #$20
lda.b tcc__r0
sta.l maco_gen,x
rep #$20
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
asl a
sta.b tcc__r0
lda.w #:maco_p0
sta.b tcc__r1h
lda.w #maco_p0 + 0
clc
adc.b tcc__r0
sta.b tcc__r1
lda 4 + __maco_spawn_locals + 1,s
pha
lda.b tcc__r1
sta -6 + __maco_spawn_locals + 1,s
lda.b tcc__r1h
sta -4 + __maco_spawn_locals + 1,s
jsr.l maco_clamp_x
pla
lda -8 + __maco_spawn_locals + 1,s
sta.b tcc__r1
lda -6 + __maco_spawn_locals + 1,s
sta.b tcc__r1h
lda.b tcc__r0
sta.b [tcc__r1]
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
asl a
sta.b tcc__r0
lda.w #:maco_p1
sta.b tcc__r1h
lda.w #maco_p1 + 0
clc
adc.b tcc__r0
sta.b tcc__r1
lda 6 + __maco_spawn_locals + 1,s
pha
lda.b tcc__r1
sta -10 + __maco_spawn_locals + 1,s
lda.b tcc__r1h
sta -8 + __maco_spawn_locals + 1,s
jsr.l maco_clamp_y
pla
lda -12 + __maco_spawn_locals + 1,s
sta.b tcc__r1
lda -10 + __maco_spawn_locals + 1,s
sta.b tcc__r1h
lda.b tcc__r0
sta.b [tcc__r1]
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_p2,x
sep #$20
lda -1 + __maco_spawn_locals + 1,s
rep #$20
asl a
tax
lda.b tcc__r0
sta.l maco_p3,x
sep #$20
lda -1 + __maco_spawn_locals + 1,s
rep #$20
asl a
tax
lda.b tcc__r0
sta.l maco_p4,x
sep #$20
lda -1 + __maco_spawn_locals + 1,s
rep #$20
asl a
tax
lda.b tcc__r0
sta.l maco_p5,x
sep #$20
lda -1 + __maco_spawn_locals + 1,s
rep #$20
asl a
tax
lda.b tcc__r0
sta.l maco_vy,x
sep #$20
lda -1 + __maco_spawn_locals + 1,s
rep #$20
tax
lda.w #0
sep #$20
lda 3 + __maco_spawn_locals + 1,s
sta.l maco_type,x
rep #$20
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.w #1
sep #$20
sta.l maco_active,x
rep #$20
lda.w tccs_{WLA_FILENAME}_spawn_depth + 0
and.w #$00FF
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_150
sep #$20
inc.w tccs_{WLA_FILENAME}_spawn_depth + 0
rep #$20
lda.w #0
sep #$20
lda -1 + __maco_spawn_locals + 1,s
pha
rep #$20
jsr.l maco_event_create
tsa
clc
adc #1
tas
lda.w tccs_{WLA_FILENAME}_spawn_depth + 0
and.w #$00FF
sta.b tcc__r0
dec.b tcc__r0
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
rep #$20
__local_149:
bra __local_150
jmp.w __local_151
__local_143:
__local_150:
.ifgr __maco_spawn_locals 0
tsa
clc
adc #__maco_spawn_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_typetext_0x11" SUPERFREE
.define __maco_destroy_type_ret 1
maco_destroy_type:
.ifgr __maco_destroy_type_locals 0
tsa
sec
sbc #__maco_destroy_type_locals
tas
.endif
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
cmp #255
bne +
bra __local_154
+
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_152:
bra __local_154
+
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq +
__local_153:
brl __local_154
+
lda #1
bra +
__local_154:
lda #0
+
sep #$20
sta -2 + __maco_destroy_type_locals + 1,s
rep #$20
lda.w #0
sep #$20
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
__local_157:
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_156
brl __local_155
__local_159:
sep #$20
lda -1 + __maco_destroy_type_locals + 1,s
inc a
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
bra __local_157
__local_156:
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne __local_159
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_158:
bra __local_159
__local_155:
lda -2 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_160:
.ifgr __maco_destroy_type_locals 0
tsa
clc
adc #__maco_destroy_type_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_alltext_0x12" SUPERFREE
.define __maco_destroy_all_ret 0
maco_destroy_all:
.ifgr __maco_destroy_all_locals 0
tsa
sec
sbc #__maco_destroy_all_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __maco_destroy_all_locals + 1,s
rep #$20
__local_163:
lda -1 + __maco_destroy_all_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_162
brl __local_161
__local_164:
sep #$20
lda -1 + __maco_destroy_all_locals + 1,s
inc a
sta -1 + __maco_destroy_all_locals + 1,s
rep #$20
bra __local_163
__local_162:
lda -1 + __maco_destroy_all_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
bra __local_164
__local_161:
.ifgr __maco_destroy_all_locals 0
tsa
clc
adc #__maco_destroy_all_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clear_scenetext_0x13" SUPERFREE
.define __maco_clear_scene_ret 0
maco_clear_scene:
.ifgr __maco_clear_scene_locals 0
tsa
sec
sbc #__maco_clear_scene_locals
tas
.endif
lda.w #0
sep #$20
lda.w maco_pool_count + 0
sta -2 + __maco_clear_scene_locals + 1,s
rep #$20
lda -2 + __maco_clear_scene_locals + 1,s
and.w #$00FF
cmp.w #32
beq ++
bcs +++
++
brl __local_165
+++
lda.w #32
sep #$20
sta -2 + __maco_clear_scene_locals + 1,s
rep #$20
__local_165:
lda.w #0
sep #$20
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
__local_168:
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda -2 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_167
brl __local_166
__local_170:
sep #$20
lda -1 + __maco_clear_scene_locals + 1,s
inc a
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
bra __local_168
__local_167:
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq __local_170
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_169:
bra __local_170
__local_166:
lda.w #0
sep #$20
sta.w maco_tilemap_enabled + 0
sta.w maco_platform_level + 0
rep #$20
jsr.l maco_clear_background
jsr.l plat_clear_scene
.ifgr __maco_clear_scene_locals 0
tsa
clc
adc #__maco_clear_scene_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_draw_backgroundtext_0x14" SUPERFREE
.define __maco_draw_background_ret 0
maco_draw_background:
lda 4 + 1,s
and.w #$00FF
cmp.w #4
bcc __local_171
jmp.w __local_172
__local_171:
lda 4 + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
lda 3 + 1,s
sta.l maco_background_ids,x
rep #$20
lda 4 + 1,s
and.w #$00FF
inc a
and.w #255
sta.b tcc__r0
lda.w maco_background_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_173
+++
lda 4 + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_background_count + 0
rep #$20
__local_173:
lda 4 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_175
__local_174:
lda 3 + 1,s
and.w #$00FF
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_175:
__local_172:
rtl
.ENDS
.SECTION ".maco_clear_backgroundtext_0x15" SUPERFREE
.define __maco_clear_background_ret 0
maco_clear_background:
.ifgr __maco_clear_background_locals 0
tsa
sec
sbc #__maco_clear_background_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __maco_clear_background_locals + 1,s
rep #$20
__local_178:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_177
brl __local_176
__local_179:
sep #$20
lda -1 + __maco_clear_background_locals + 1,s
inc a
sta -1 + __maco_clear_background_locals + 1,s
rep #$20
bra __local_178
__local_177:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
bra __local_179
__local_176:
lda.w #0
sep #$20
sta.w maco_background_count + 0
sta.w maco_background_id + 0
rep #$20
.ifgr __maco_clear_background_locals 0
tsa
clc
adc #__maco_clear_background_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_set_tilemaptext_0x16" SUPERFREE
.define __maco_set_tilemap_ret 0
maco_set_tilemap:
lda 3 + 1,s
and.w #$00FF
cmp.w #1
bcs __local_181
__local_180:
lda.w #0
sep #$20
lda 3 + 1,s
sta.w maco_platform_level + 0
rep #$20
lda.w #1
sep #$20
sta.w maco_tilemap_enabled + 0
rep #$20
__local_181:
rtl
.ENDS
.SECTION ".maco_load_resourcetext_0x17" SUPERFREE
.define __maco_load_resource_ret 0
maco_load_resource:
lda 3 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.l maco_asset_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bpl __local_183
__local_182:
lda 3 + 1,s
and.w #$00FF
tax
lda.w #1
sep #$20
sta.l maco_res,x
rep #$20
__local_183:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_change_leveltext_0x18" SUPERFREE
.define __tccs_{WLA_FILENAME}_change_level_ret 0
tccs_{WLA_FILENAME}_change_level:
.ifgr __tccs_{WLA_FILENAME}_change_level_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_change_level_locals
tas
.endif
lda.w #0
sep #$20
sta -2 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
lda.w maco_platform_level + 0
rep #$20
inc a
and.w #255
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
lda -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
cmp.w #1
bcc __local_184
lda.w #0
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_184:
lda -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
sep #$20
sta.w maco_platform_level + 0
lda.b tcc__r0
sta -4 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #32
sta.l maco_p0,x
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #200
sta.l maco_p1,x
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_vy,x
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_187:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_186
brl __local_185
__local_191:
__local_198:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_187
__local_186:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_188
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_188:
bra __local_191
+
bra __local_190
__local_189:
bra __local_191
__local_190:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_192
+
lda -2 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
inc.b tcc__r0
sep #$20
lda.b tcc__r0
sta -2 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
lda.b tcc__r1
and.w #1
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
tax
lda -4 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
and.w #1
asl a
asl a
sta.b tcc__r0
lda.w #:tccs_{WLA_FILENAME}_enemy_positions
sta.b tcc__r2h
lda.w #tccs_{WLA_FILENAME}_enemy_positions + 0
clc
adc.b tcc__r0
sta.b tcc__r2
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
clc
adc.b tcc__r2
sta.b tcc__r2
lda.b [tcc__r2]
sta.l maco_p0,x
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #200
sta.l maco_p1,x
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
sta.b tcc__r0
lda.w #:maco_p4
sta.b tcc__r1h
lda.w #maco_p4 + 0
clc
adc.b tcc__r0
sta.b tcc__r1
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r1
sta -12 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
lda.b tcc__r1h
sta -10 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_194
__local_193:
lda.w #1
bra __local_195
__local_194:
lda.w #65535
__local_195:
sta.b [tcc__r1]
jmp.w __local_198
__local_192:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_198
+
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_197:
__local_196:
jmp.w __local_198
__local_185:
lda.w #0
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_201:
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sec
sbc.w #3
bvc +
eor #$8000
+
bmi __local_200
brl __local_199
__local_202:
sep #$20
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_201
__local_200:
lda -4 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
and.w #1
asl a
asl a
sta.b tcc__r10
asl a
clc
adc.b tcc__r10
sta.b tcc__r0
lda.w #:tccs_{WLA_FILENAME}_coin_positions
sta.b tcc__r1h
lda.w #tccs_{WLA_FILENAME}_coin_positions + 0
clc
adc.b tcc__r0
sta.b tcc__r1
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
asl a
clc
adc.b tcc__r1
sta.b tcc__r1
lda -4 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
and.w #1
asl a
asl a
sta.b tcc__r10
asl a
clc
adc.b tcc__r10
sta.b tcc__r0
lda.w #:tccs_{WLA_FILENAME}_coin_positions
sta.b tcc__r2h
lda.w #tccs_{WLA_FILENAME}_coin_positions + 0
clc
adc.b tcc__r0
sta.b tcc__r2
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
asl a
asl a
clc
adc.b tcc__r2
inc a
inc a
sta.b tcc__r2
lda.b [tcc__r2]
pha
lda.b [tcc__r1]
pha
sep #$20
lda #2
pha
rep #$20
jsr.l maco_spawn
tsa
clc
adc #5
tas
jmp.w __local_202
__local_199:
.ifgr __tccs_{WLA_FILENAME}_change_level_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_change_level_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_platform_physicstext_0x19" SUPERFREE
.define __tccs_{WLA_FILENAME}_platform_physics_ret 0
tccs_{WLA_FILENAME}_platform_physics:
.ifgr __tccs_{WLA_FILENAME}_platform_physics_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_platform_physics_locals
tas
.endif
lda.w #0
sep #$20
lda.w maco_platform_level + 0
sta -2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
lda.w maco_world_width + 0
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_203
+++
bra __local_204
__local_203:
lda.w #640
bra __local_205
__local_204:
lda.w maco_world_width + 0
__local_205:
sec
sbc.w #8
sta -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p1,x
sta -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sep #$20
lda #0
pha
rep #$20
jsr.l maco_key_down
tsa
clc
adc #1
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_206
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
dec a
dec a
sta.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_206:
sep #$20
lda #1
pha
rep #$20
jsr.l maco_key_down
tsa
clc
adc #1
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_207
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
inc a
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_207:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_208
lda.w #8
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_208:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_209
+++
lda -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_209:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_211
+++
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #6
sta.b tcc__r0
lda -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_210:
brl __local_211
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_211:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
bvc +
eor #$8000
+
bpl __local_213
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #6
sta.b tcc__r0
lda -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_212:
brl __local_213
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_213:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p0,x
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_vy,x
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sep #$20
lda #4
pha
rep #$20
jsr.l maco_key_pressed
tsa
clc
adc #1
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
brl __local_214
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #4
sta.b tcc__r0
lda -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #9
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_216
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #4
sta.b tcc__r0
lda -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #9
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_215:
brl __local_216
+
bra __local_217
__local_216:
lda.w #65526
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_214:
__local_217:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_218
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_218:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bmi +
brl __local_219
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #4
sta.b tcc__r0
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_221
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #4
sta.b tcc__r0
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_220:
brl __local_221
+
bra __local_222
__local_221:
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
and.w #65520
clc
adc.w #24
sta -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
stz.b tcc__r0
lda.b tcc__r0
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
jmp.w __local_223
__local_219:
__local_222:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl +
brl __local_224
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #4
sta.b tcc__r0
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #8
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_226
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #4
sta.b tcc__r0
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #8
pha
pei (tcc__r0)
lda.w #0
sep #$20
lda 2 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l plat_solid
tsa
clc
adc #5
tas
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_225:
brl __local_226
+
bra __local_227
__local_226:
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #8
and.w #65520
sec
sbc.w #8
sta -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
stz.b tcc__r0
lda.b tcc__r0
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_224:
__local_227:
__local_223:
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_vy,x
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p1,x
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #240
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_228
+++
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #32
sta.l maco_p0,x
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #200
sta.l maco_p1,x
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_vy,x
__local_228:
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sec
sbc -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
bvc +
eor #$8000
+
bmi __local_229
lda.w #0
sep #$20
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l tccs_{WLA_FILENAME}_change_level
tsa
clc
adc #1
tas
__local_229:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
__local_232:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_231
brl __local_230
__local_236:
__local_244:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
bra __local_232
__local_231:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_233
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_233:
bra __local_236
+
bra __local_235
__local_234:
bra __local_236
__local_235:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_237
+
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p4,x
sta -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_239
__local_238:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p4,x
__local_239:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sta.b tcc__r0
lda -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.b tcc__r0
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p0,x
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #48
bvc +
eor #$8000
+
bpl __local_240
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta.l maco_p4,x
__local_240:
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #600
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_244
+++
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #65535
sta.l maco_p4,x
__local_241:
jmp.w __local_244
__local_237:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_244
+
lda.w #0
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
rep #$20
jsr.l maco_event_update
tsa
clc
adc #1
tas
__local_243:
__local_242:
jmp.w __local_244
__local_230:
.ifgr __tccs_{WLA_FILENAME}_platform_physics_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_platform_physics_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_find_playertext_0x1a" SUPERFREE
.define __tccs_{WLA_FILENAME}_find_player_ret 1
tccs_{WLA_FILENAME}_find_player:
.ifgr __tccs_{WLA_FILENAME}_find_player_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_find_player_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
rep #$20
__local_247:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_246
brl __local_245
__local_252:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
rep #$20
bra __local_247
__local_246:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_249
__local_248:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w #maco_active + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_249:
bra __local_252
+
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
bra __local_251
__local_250:
jmp.w __local_252
__local_245:
lda.w #255
sta.b tcc__r0
__local_251:
__local_253:
.ifgr __tccs_{WLA_FILENAME}_find_player_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_find_player_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_step_frametext_0x1b" SUPERFREE
.define __tccs_{WLA_FILENAME}_step_frame_ret 0
tccs_{WLA_FILENAME}_step_frame:
.ifgr __tccs_{WLA_FILENAME}_step_frame_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_step_frame_locals
tas
.endif
jsr.l tccs_{WLA_FILENAME}_has_tiled
sep #$20
lda.b tcc__r0
sta -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
__local_257:
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_254
lda.w maco_pool_count + 0
and.w #$00FF
dec a
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_256
__local_255:
sep #$20
dec.w maco_pool_count + 0
rep #$20
bra __local_257
__local_254:
__local_256:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_258
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_258:
brl __local_259
+
lda.w #0
sep #$20
lda.w tccs_{WLA_FILENAME}_player + 0
pha
rep #$20
jsr.l tccs_{WLA_FILENAME}_platform_physics
tsa
clc
adc #1
tas
__local_259:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
__local_262:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_261
brl __local_260
__local_265:
__local_273:
__local_274:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
bra __local_262
__local_261:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_264
__local_263:
bra __local_265
__local_264:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_270
+
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_266:
jmp.w __local_270
+
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_267:
bra __local_270
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_268:
bra __local_270
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_269:
brl __local_270
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_272
__local_271:
jmp.w __local_273
__local_270:
__local_272:
lda.w #0
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
pha
rep #$20
jsr.l maco_event_update
tsa
clc
adc #1
tas
jmp.w __local_274
__local_260:
.ifgr __tccs_{WLA_FILENAME}_step_frame_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_step_frame_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_active_counttext_0x1c" SUPERFREE
.define __maco_active_count_ret 1
maco_active_count:
.ifgr __maco_active_count_locals 0
tsa
sec
sbc #__maco_active_count_locals
tas
.endif
lda.w #0
sep #$20
sta -2 + __maco_active_count_locals + 1,s
sta -1 + __maco_active_count_locals + 1,s
rep #$20
__local_277:
lda -1 + __maco_active_count_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_276
brl __local_275
__local_279:
sep #$20
lda -1 + __maco_active_count_locals + 1,s
inc a
sta -1 + __maco_active_count_locals + 1,s
rep #$20
bra __local_277
__local_276:
lda -1 + __maco_active_count_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_278
sep #$20
lda -2 + __maco_active_count_locals + 1,s
inc a
sta -2 + __maco_active_count_locals + 1,s
rep #$20
__local_278:
bra __local_279
__local_275:
lda -2 + __maco_active_count_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_280:
.ifgr __maco_active_count_locals 0
tsa
clc
adc #__maco_active_count_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_sprite_limittext_0x1d" SUPERFREE
.define __maco_sprite_limit_ret 1
maco_sprite_limit:
lda.w #32
sta.b tcc__r0
__local_281:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_render_frametext_0x1e" SUPERFREE
.define __tccs_{WLA_FILENAME}_render_frame_ret 0
tccs_{WLA_FILENAME}_render_frame:
.ifgr __tccs_{WLA_FILENAME}_render_frame_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_render_frame_locals
tas
.endif
jsr.l tccs_{WLA_FILENAME}_has_tiled
sep #$20
lda.b tcc__r0
sta -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
lda.w #:maco_type
sta.b tcc__r0h
lda.w #maco_type + 0
sta -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0h
sta -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.w #:maco_active
sta.b tcc__r0h
lda.w #maco_active + 0
sta -24 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0h
sta -22 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.w #:maco_p3
sta.b tcc__r0h
lda.w #maco_p3 + 0
sta -28 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0h
sta -26 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.w #:maco_p0
sta.b tcc__r0h
lda.w #maco_p0 + 0
sta -32 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0h
sta -30 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.w #:maco_p1
sta.b tcc__r0h
lda.w #maco_p1 + 0
sta -36 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0h
sta -34 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.w #:maco_p2
sta.b tcc__r0h
lda.w #maco_p2 + 0
sta -40 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0h
sta -38 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
stz.b tcc__r0
lda.b tcc__r0
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sep #$20
lda.w maco_script_sprites + 0
sta.w maco_drawn_sprites + 0
rep #$20
lda.w #0
sep #$20
sta.w maco_script_sprites + 0
sta.w maco_culled_sprites + 0
sta -4 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
brl __local_282
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
sta.b tcc__r0
cmp #255
beq __local_285
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_284
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_283:
__local_284:
brl __local_285
+
bra __local_286
__local_285:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
__local_286:
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
brl __local_287
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sec
sbc.w #160
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_288
stz.b tcc__r0
lda.b tcc__r0
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_288:
lda.w maco_world_width + 0
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_289
+++
bra __local_290
__local_289:
lda.w #640
bra __local_291
__local_290:
lda.w maco_world_width + 0
__local_291:
sec
sbc.w #320
sta.b tcc__r0
lda -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.b tcc__r0
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_292
+++
lda.w maco_world_width + 0
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_293
+++
bra __local_294
__local_293:
lda.w #640
bra __local_295
__local_294:
lda.w maco_world_width + 0
__local_295:
sec
sbc.w #320
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_292:
__local_287:
__local_282:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
__local_298:
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_297
brl __local_296
__local_301:
__local_305:
__local_309:
__local_319:
__local_321:
__local_324:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
bra __local_298
__local_297:
lda -22 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0h
lda -24 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
lda.b tcc__r0
sta -24 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b [tcc__r1]
and.w #$00FF
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
lda -26 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0h
lda -28 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
inc.b tcc__r0
lda.b tcc__r0
sta -28 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b [tcc__r1]
sta -20 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0h
lda -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
lda.b tcc__r0
sta -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b [tcc__r1]
and.w #$00FF
sep #$20
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
lda -30 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0h
lda -32 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
inc.b tcc__r0
lda.b tcc__r0
sta -32 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b [tcc__r1]
sta -14 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -34 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0h
lda -36 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
inc.b tcc__r0
lda.b tcc__r0
sta -36 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b [tcc__r1]
sta -16 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -38 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0h
lda -40 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
inc.b tcc__r0
lda.b tcc__r0
sta -40 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b [tcc__r1]
sta -18 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -5 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_300
__local_299:
jmp.w __local_301
__local_300:
lda -18 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -48 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_305
+++
lda.l maco_sprite_max + 0
and.w #$00FF
sta.b tcc__r0
lda -48 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.b tcc__r0
beq +++
bvc +
eor #$8000
+
bmi +++
__local_302:
jmp.w __local_305
+++
bra __local_304
__local_303:
jmp.w __local_305
__local_304:
lda -48 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
tax
lda.l maco_sprite_res,x
and.w #$00FF
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
lda -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_306
lda -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
dec a
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_308
__local_306:
__local_307:
jmp.w __local_309
__local_308:
lda -14 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_311
__local_310:
__local_311:
__local_312:
lda -16 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
sta -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_313
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_313:
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
jmp.w __local_317
+
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #352
beq +++
bvc +
eor #$8000
+
bmi +++
__local_314:
bra __local_317
+++
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
__local_315:
bra __local_317
+
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #272
beq +++
bvc +
eor #$8000
+
bmi +++
__local_316:
brl __local_317
+++
bra __local_318
__local_317:
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_319
__local_318:
lda -4 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_320
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_321
__local_320:
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_322
lda -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
cmp.w #2
beq +++
bcc +++
__local_322:
brl __local_323
+++
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #8
sta -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_323:
lda -48 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #255
sta.b tcc__r0
lda -20 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #1
and.w #255
sep #$20
pha
rep #$20
lda -45 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
lda -41 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
sep #$20
lda.b tcc__r0
pha
rep #$20
jsr.l plat_draw_sprite
tsa
clc
adc #6
tas
sep #$20
lda -4 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc a
sta -4 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc.w maco_drawn_sprites + 0
rep #$20
jmp.w __local_324
__local_296:
jsr.l maco_draw_hud
lda -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
lda.w #0
sep #$20
lda 0 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
rep #$20
jsr.l plat_end_frame
tsa
clc
adc #3
tas
.ifgr __tccs_{WLA_FILENAME}_render_frame_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_render_frame_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_background_ready_layertext_0x1f" SUPERFREE
.define __maco_background_ready_layer_ret 1
maco_background_ready_layer:
.ifgr __maco_background_ready_layer_locals 0
tsa
sec
sbc #__maco_background_ready_layer_locals
tas
.endif
lda 3 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_325
lda.w #0
sta.b tcc__r0
jmp.w __local_326
__local_325:
lda 3 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w #maco_background_ids + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda.w #0
sep #$20
lda.l maco_background_ids,x
sta -1 + __maco_background_ready_layer_locals + 1,s
rep #$20
lda -1 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_328
lda -1 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.l maco_sprite_max + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
beq +++
bvc +
eor #$8000
+
bmi +++
__local_327:
brl __local_328
+++
bra __local_329
__local_328:
lda.w #0
sta.b tcc__r0
jmp.w __local_330
__local_329:
lda -1 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w #maco_sprite_res + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda.w #0
sep #$20
lda.l maco_sprite_res,x
sta -2 + __maco_background_ready_layer_locals + 1,s
rep #$20
lda -2 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_331
lda -2 + __maco_background_ready_layer_locals + 1,s
and.w #$00FF
dec a
sta.b tcc__r0
lda.w #maco_res + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_331:
brl __local_332
+
lda #1
bra +
__local_332:
lda #0
+
and.w #255
sta.b tcc__r0
__local_326:
__local_330:
__local_333:
.ifgr __maco_background_ready_layer_locals 0
tsa
clc
adc #__maco_background_ready_layer_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_background_readytext_0x20" SUPERFREE
.define __maco_background_ready_ret 1
maco_background_ready:
sep #$20
lda #0
pha
rep #$20
jsr.l maco_background_ready_layer
tsa
clc
adc #1
tas
__local_334:
rtl
.ENDS
.SECTION ".maco_native_starttext_0x21" SUPERFREE
.define __maco_native_start_ret 0
maco_native_start:
.ifgr __maco_native_start_locals 0
tsa
sec
sbc #__maco_native_start_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __maco_native_start_locals + 1,s
rep #$20
__local_337:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_336
brl __local_335
__local_338:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_337
__local_336:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
lda -1 + __maco_native_start_locals + 1,s
rep #$20
tax
lda.w #0
sep #$20
sta.l maco_gen,x
lda -1 + __maco_native_start_locals + 1,s
rep #$20
tax
lda.w #0
sep #$20
sta.l maco_type,x
rep #$20
bra __local_338
__local_335:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_native_start_locals + 1,s
__local_341:
cmp.w #144
bcc __local_340
brl __local_339
__local_342:
lda -4 + __maco_native_start_locals + 1,s
inc a
sta -4 + __maco_native_start_locals + 1,s
bra __local_341
__local_340:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_array_cells,x
bra __local_342
__local_339:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
sta.w maco_script_sprites + 0
sta.w maco_platform_level + 0
sta.w maco_tilemap_enabled + 0
rep #$20
jsr.l maco_clear_background
lda.w #255
sep #$20
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
jsr.l maco_init_vars
jsr.l plat_init
lda.w #0
sep #$20
sta -1 + __maco_native_start_locals + 1,s
rep #$20
__local_345:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.l maco_asset_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_344
brl __local_343
__local_347:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_345
__local_344:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_346
lda.w #0
sep #$20
lda -1 + __maco_native_start_locals + 1,s
pha
rep #$20
jsr.l maco_load_resource
tsa
clc
adc #1
tas
__local_346:
bra __local_347
__local_343:
jsr.l plat_begin_frame
jsr.l maco_event_world
.ifgr __maco_native_start_locals 0
tsa
clc
adc #__maco_native_start_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_native_frametext_0x22" SUPERFREE
.define __maco_native_frame_ret 0
maco_native_frame:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
rtl
.ENDS
.SECTION ".maco_runtext_0x23" SUPERFREE
.define __maco_run_ret 0
maco_run:
.ifgr __maco_run_locals 0
tsa
sec
sbc #__maco_run_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __maco_run_locals + 1,s
rep #$20
__local_350:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_349
brl __local_348
__local_351:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_350
__local_349:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
lda -1 + __maco_run_locals + 1,s
rep #$20
tax
lda.w #0
sep #$20
sta.l maco_gen,x
lda -1 + __maco_run_locals + 1,s
rep #$20
tax
lda.w #0
sep #$20
sta.l maco_type,x
rep #$20
bra __local_351
__local_348:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_run_locals + 1,s
__local_354:
cmp.w #144
bcc __local_353
brl __local_352
__local_355:
lda -4 + __maco_run_locals + 1,s
inc a
sta -4 + __maco_run_locals + 1,s
bra __local_354
__local_353:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_array_cells,x
bra __local_355
__local_352:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
sta.w maco_script_sprites + 0
sta.w maco_platform_level + 0
sta.w maco_tilemap_enabled + 0
rep #$20
jsr.l maco_clear_background
lda.w #255
sep #$20
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
jsr.l maco_init_vars
jsr.l plat_init
lda.w #0
sep #$20
sta -1 + __maco_run_locals + 1,s
rep #$20
__local_358:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.l maco_asset_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_357
brl __local_356
__local_360:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_358
__local_357:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_359
lda.w #0
sep #$20
lda -1 + __maco_run_locals + 1,s
pha
rep #$20
jsr.l maco_load_resource
tsa
clc
adc #1
tas
__local_359:
bra __local_360
__local_356:
jsr.l plat_begin_frame
jsr.l maco_event_world
__local_361:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
bra __local_361
.ifgr __maco_run_locals 0
tsa
clc
adc #__maco_run_locals
tas
.endif
rtl
.ENDS
.BASE $00
.RAMSECTION "ram{WLA_FILENAME}.data" APPENDTO "globram.data"
tccs_{WLA_FILENAME}_enemy_positions dsb 8
tccs_{WLA_FILENAME}_coin_positions dsb 24
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.db $be,$0,$a4,$1,$a0,$0,$ae,$1
.db $70,$0,$c8,$0,$2c,$1,$88,$0,$8,$2,$c8,$0,$60,$0,$c8,$0,$0,$1,$78,$0,$f4,$1,$88,$0
.ENDS
.SECTION ".rodata" SUPERFREE
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0: .db $0
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1: .db $0
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2: .db $0
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3: .db $0
.ENDS



.BASE $00
.RAMSECTION ".bss" BANK $7e SLOT 2
maco_p0 dsb 64
maco_p1 dsb 64
maco_p2 dsb 64
maco_p3 dsb 64
maco_p4 dsb 64
maco_p5 dsb 64
maco_vy dsb 64
maco_active dsb 32
maco_type dsb 32
maco_gen dsb 32
maco_pool_count dsb 1
maco_drawn_sprites dsb 1
maco_culled_sprites dsb 1
maco_tilemap_enabled dsb 1
maco_platform_level dsb 1
maco_background_id dsb 1
maco_background_ids dsb 4
maco_background_count dsb 1
tccs_{WLA_FILENAME}_spawn_depth dsb 1
tccs_{WLA_FILENAME}_player dsb 1
maco_script_sprites dsb 1
maco_array_cells dsb 288
maco_world_width dsb 2
.ENDS
