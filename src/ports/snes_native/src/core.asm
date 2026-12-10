.include "hdr.asm"
.accu 16
.index 16
.16bit
.define __tccs_{WLA_FILENAME}_has_tiled_locals 0
.define __tccs_{WLA_FILENAME}_maco_str_length_locals 2
.define __maco_str_copy_locals 2
.define __maco_str_find_locals 6
.define __maco_str_tonum_locals 24
.define __tccs_{WLA_FILENAME}_maco_str_append_int_locals 12
.define __maco_str_tostr_locals 2
.define __maco_str_sub_locals 6
.define __maco_str_split_locals 10
.define __maco_str_format_locals 6
.define __maco_spawn_locals 12
.define __maco_collision_locals 8
.define __maco_destroy_type_locals 2
.define __maco_destroy_all_locals 1
.define __maco_clear_scene_locals 2
.define __maco_clear_background_locals 1
.define __maco_resource_unloaded_locals 1
.define __maco_random_range_locals 2
.define __tccs_{WLA_FILENAME}_change_level_locals 12
.define __tccs_{WLA_FILENAME}_platform_physics_locals 10
.define __tccs_{WLA_FILENAME}_find_player_locals 1
.define __tccs_{WLA_FILENAME}_step_frame_locals 2
.define __maco_active_count_locals 2
.define __tccs_{WLA_FILENAME}_render_frame_locals 16
.define __maco_background_ready_layer_locals 2
.define __maco_native_start_locals 4
.define __maco_run_locals 4
.SECTION ".maco_draw_spritetext_0x0" SUPERFREE
.define __maco_draw_sprite_ret 0
maco_draw_sprite:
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
bcs __local_1
clc
adc 3 + 1,s
cmp.w #60
bcc +
__local_0:
brl __local_1
+
bra __local_2
__local_1:
lda.w #0
sta.b tcc__r0
bra __local_3
__local_2:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda.l tccs_{WLA_FILENAME}_maco_array_cells,x
sta.b tcc__r0
__local_3:
__local_4:
rtl
.ENDS
.SECTION ".maco_array_storetext_0x2" SUPERFREE
.define __maco_array_store_ret 0
maco_array_store:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_8
clc
adc 3 + 1,s
cmp.w #60
bcc +
__local_5:
bra __local_8
+
bra __local_7
__local_6:
bra __local_8
__local_7:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda 9 + 1,s
sta.l tccs_{WLA_FILENAME}_maco_array_cells,x
__local_8:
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
cmp.w #2
bcc __local_9
lda.w #0
sta.b tcc__r0
jmp.w __local_10
__local_9:
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_12
lda.w maco_platform_level + 0
and.w #$00FF
tax
lda.l maco_map_res,x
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
__local_11:
brl __local_12
+
lda #1
bra +
__local_12:
lda #0
+
and.w #255
sta.b tcc__r0
__local_10:
__local_13:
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
bne __local_15
__local_14:
lda.w #0
bra __local_16
__local_15:
__local_18:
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
beq __local_17
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
inc a
sta -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
bra __local_18
__local_17:
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0
__local_16:
__local_19:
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
bne __local_21
__local_20:
jmp.w __local_22
__local_21:
lda 9 + __maco_str_copy_locals + 1,s
ora 7 + __maco_str_copy_locals + 1,s
bne __local_24
__local_23:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0 + 0
sta 7 + __maco_str_copy_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_copy_locals + 1,s
__local_24:
__local_27:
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
beq __local_25
lda -2 + __maco_str_copy_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_25:
brl __local_26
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
jmp.w __local_27
__local_26:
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
__local_22:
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
__local_28:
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
bne __local_30
__local_29:
lda.w #0
sta.b tcc__r0
jmp.w __local_31
__local_30:
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_find_locals + 1,s
__local_35:
lda 5 + __maco_str_find_locals + 1,s
ora 3 + __maco_str_find_locals + 1,s
beq __local_32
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
__local_32:
brl __local_33
+
bra __local_34
__local_43:
lda -2 + __maco_str_find_locals + 1,s
inc a
sta -2 + __maco_str_find_locals + 1,s
bra __local_35
__local_34:
stz.b tcc__r0
lda.b tcc__r0
sta -4 + __maco_str_find_locals + 1,s
__local_39:
lda -4 + __maco_str_find_locals + 1,s
sec
sbc -6 + __maco_str_find_locals + 1,s
bvc +
eor #$8000
+
bmi +
jmp.w __local_37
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
__local_36:
brl __local_37
+
__local_40:
lda -4 + __maco_str_find_locals + 1,s
inc a
sta -4 + __maco_str_find_locals + 1,s
jmp.w __local_39
__local_38:
bra __local_40
__local_37:
lda -4 + __maco_str_find_locals + 1,s
cmp -6 + __maco_str_find_locals + 1,s
beq +
jmp.w __local_43
+
lda -2 + __maco_str_find_locals + 1,s
sta.b tcc__r0
bra __local_42
__local_41:
jmp.w __local_43
__local_33:
lda.w #65535
sta.b tcc__r0
__local_31:
__local_42:
__local_44:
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
bne __local_46
__local_45:
lda.w #0
jmp.w __local_47
__local_46:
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
cmp #32
beq __local_49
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
__local_48:
brl __local_49
+
bra __local_50
__local_49:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_51
__local_50:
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
beq __local_53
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
__local_52:
brl __local_53
+
bra __local_54
__local_53:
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
__local_54:
__local_60:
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
jmp.w __local_56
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
__local_55:
brl __local_56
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
bra __local_59
+
tya
bne __local_58
lda.b tcc__r0
cmp.w #32767
beq ++
bcs +
++
__local_57:
brl __local_59
+
__local_58:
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
__local_59:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_60
__local_56:
lda -6 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_61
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
bra __local_62
__local_61:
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
bra __local_64
__local_62:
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
__local_63:
__local_47:
__local_64:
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
bmi __local_65
jmp.w __local_66
__local_65:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_67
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
bra __local_68
__local_67:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_68:
__local_71:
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
beq __local_69
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #7
bvc +
eor #$8000
+
bmi +
__local_69:
brl __local_70
+
jmp.w __local_71
__local_70:
__local_74:
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_72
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
__local_72:
brl __local_73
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
jmp.w __local_74
__local_73:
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
__local_66:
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
bne __local_76
__local_75:
bra __local_77
__local_76:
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
__local_77:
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
bne __local_79
__local_78:
jmp.w __local_80
__local_79:
lda 9 + __maco_str_sub_locals + 1,s
ora 7 + __maco_str_sub_locals + 1,s
bne __local_82
__local_81:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1 + 0
sta 7 + __maco_str_sub_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_sub_locals + 1,s
__local_82:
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
bpl __local_83
stz.b tcc__r0
lda.b tcc__r0
sta 11 + __maco_str_sub_locals + 1,s
__local_83:
lda 11 + __maco_str_sub_locals + 1,s
sec
sbc -2 + __maco_str_sub_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_84
+++
lda -2 + __maco_str_sub_locals + 1,s
sta 11 + __maco_str_sub_locals + 1,s
__local_84:
lda 13 + __maco_str_sub_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_85
stz.b tcc__r0
lda.b tcc__r0
sta 13 + __maco_str_sub_locals + 1,s
__local_85:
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
bpl __local_86
lda 13 + __maco_str_sub_locals + 1,s
sta -4 + __maco_str_sub_locals + 1,s
__local_86:
lda -4 + __maco_str_sub_locals + 1,s
sec
sbc.w #127
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_87
+++
lda.w #127
sta -4 + __maco_str_sub_locals + 1,s
__local_87:
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __maco_str_sub_locals + 1,s
__local_90:
sec
sbc -4 + __maco_str_sub_locals + 1,s
bvc +
eor #$8000
+
bmi __local_89
brl __local_88
__local_91:
lda -6 + __maco_str_sub_locals + 1,s
inc a
sta -6 + __maco_str_sub_locals + 1,s
bra __local_90
__local_89:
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
jmp.w __local_91
__local_88:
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
__local_80:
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
bne __local_93
__local_92:
jmp.w __local_94
__local_93:
lda 9 + __maco_str_split_locals + 1,s
ora 7 + __maco_str_split_locals + 1,s
bne __local_96
__local_95:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2 + 0
sta 7 + __maco_str_split_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_split_locals + 1,s
__local_96:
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
bne __local_98
__local_97:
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
jmp.w __local_99
__local_98:
__local_103:
lda -4 + __maco_str_split_locals + 1,s
sec
sbc 15 + __maco_str_split_locals + 1,s
bvc +
eor #$8000
+
bmi +
brl __local_100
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
bpl __local_101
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
bra __local_102
__local_101:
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
jmp.w __local_103
__local_100:
__local_102:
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
bpl __local_104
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
__local_104:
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
__local_94:
__local_99:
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
bne __local_106
__local_105:
jmp.w __local_107
__local_106:
lda 9 + __maco_str_format_locals + 1,s
ora 7 + __maco_str_format_locals + 1,s
bne __local_109
__local_108:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3 + 0
sta 7 + __maco_str_format_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_format_locals + 1,s
__local_109:
__local_123:
__local_124:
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
beq __local_110
lda -2 + __maco_str_format_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_110:
brl __local_111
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
bne __local_113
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
__local_112:
brl __local_113
+
jmp.w __local_114
__local_113:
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
jmp.w __local_118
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
__local_115:
jmp.w __local_118
+
bra __local_117
__local_116:
jmp.w __local_118
__local_114:
__local_117:
lda 15 + __maco_str_format_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_119
lda -4 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_119:
brl __local_120
+
bra __local_121
__local_120:
lda 11 + __maco_str_format_locals + 1,s
bra __local_122
__local_121:
lda 13 + __maco_str_format_locals + 1,s
__local_122:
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
jmp.w __local_123
__local_118:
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
jmp.w __local_124
__local_111:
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
__local_107:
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
lda 3 + 1,s
sta.b tcc__r0
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_125
lda.w #0
sta.b tcc__r0
jmp.w __local_126
__local_125:
jsr.l tccs_{WLA_FILENAME}_has_tiled
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_127
lda 3 + 1,s
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_130
+++
lda.w #640
sta.b tcc__r0
bra __local_129
__local_128:
bra __local_130
__local_127:
lda 3 + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_131
+++
lda.w #320
sta.b tcc__r0
bra __local_132
__local_131:
__local_130:
lda 3 + 1,s
sta.b tcc__r0
__local_126:
__local_129:
__local_132:
__local_133:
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
bpl __local_134
lda.w #0
sta.b tcc__r0
bra __local_135
__local_134:
lda 3 + 1,s
sec
sbc.w #240
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_136
+++
lda.w #240
sta.b tcc__r0
bra __local_137
__local_136:
lda 3 + 1,s
sta.b tcc__r0
__local_135:
__local_137:
__local_138:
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
__local_141:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_140
brl __local_139
__local_143:
__local_147:
sep #$20
lda -1 + __maco_spawn_locals + 1,s
inc a
sta -1 + __maco_spawn_locals + 1,s
rep #$20
bra __local_141
__local_140:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_142
bra __local_143
__local_142:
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
bmi __local_144
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_pool_count + 0
rep #$20
__local_144:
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
bpl __local_146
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
__local_145:
bra __local_146
jmp.w __local_147
__local_139:
__local_146:
.ifgr __maco_spawn_locals 0
tsa
clc
adc #__maco_spawn_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_collisiontext_0x11" SUPERFREE
.define __maco_collision_ret 1
maco_collision:
.ifgr __maco_collision_locals 0
tsa
sec
sbc #__maco_collision_locals
tas
.endif
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sta -6 + __maco_collision_locals + 1,s
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p1,x
sta -8 + __maco_collision_locals + 1,s
lda.w #0
sep #$20
sta -1 + __maco_collision_locals + 1,s
rep #$20
__local_150:
lda -1 + __maco_collision_locals + 1,s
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
bmi __local_149
brl __local_148
__local_155:
__local_157:
__local_159:
__local_161:
sep #$20
lda -1 + __maco_collision_locals + 1,s
inc a
sta -1 + __maco_collision_locals + 1,s
rep #$20
bra __local_150
__local_149:
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda 4 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne __local_155
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_152
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_151:
__local_152:
jmp.w __local_155
+
bra __local_154
__local_153:
jmp.w __local_155
__local_154:
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
asl a
tax
lda -6 + __maco_collision_locals + 1,s
sta.b tcc__r0
lda.l maco_p0,x
sta.b tcc__r2
sec
lda.b tcc__r0
sbc.b tcc__r2
sta -4 + __maco_collision_locals + 1,s
clc
adc.w #13
cmp.w #27
bcc __local_156
jmp.w __local_157
__local_156:
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
asl a
tax
lda -8 + __maco_collision_locals + 1,s
sta.b tcc__r0
lda.l maco_p1,x
sta.b tcc__r2
sec
lda.b tcc__r0
sbc.b tcc__r2
sta -4 + __maco_collision_locals + 1,s
clc
adc.w #13
cmp.w #27
bcc __local_158
jmp.w __local_159
__local_158:
lda.w #1
sta.b tcc__r0
bra __local_160
jmp.w __local_161
__local_148:
lda.w #0
sta.b tcc__r0
__local_160:
__local_162:
.ifgr __maco_collision_locals 0
tsa
clc
adc #__maco_collision_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_typetext_0x12" SUPERFREE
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
bra __local_165
+
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_163:
bra __local_165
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
__local_164:
brl __local_165
+
lda #1
bra +
__local_165:
lda #0
+
sep #$20
sta -2 + __maco_destroy_type_locals + 1,s
rep #$20
lda.w #0
sep #$20
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
__local_168:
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
bmi __local_167
brl __local_166
__local_170:
sep #$20
lda -1 + __maco_destroy_type_locals + 1,s
inc a
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
bra __local_168
__local_167:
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
bne __local_170
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_169:
bra __local_170
__local_166:
lda -2 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_171:
.ifgr __maco_destroy_type_locals 0
tsa
clc
adc #__maco_destroy_type_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_alltext_0x13" SUPERFREE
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
__local_174:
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
bmi __local_173
brl __local_172
__local_175:
sep #$20
lda -1 + __maco_destroy_all_locals + 1,s
inc a
sta -1 + __maco_destroy_all_locals + 1,s
rep #$20
bra __local_174
__local_173:
lda -1 + __maco_destroy_all_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
bra __local_175
__local_172:
.ifgr __maco_destroy_all_locals 0
tsa
clc
adc #__maco_destroy_all_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clear_scenetext_0x14" SUPERFREE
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
brl __local_176
+++
lda.w #32
sep #$20
sta -2 + __maco_clear_scene_locals + 1,s
rep #$20
__local_176:
lda.w #0
sep #$20
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
__local_179:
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
bmi __local_178
brl __local_177
__local_181:
sep #$20
lda -1 + __maco_clear_scene_locals + 1,s
inc a
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
bra __local_179
__local_178:
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq __local_181
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_180:
bra __local_181
__local_177:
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
.SECTION ".maco_draw_backgroundtext_0x15" SUPERFREE
.define __maco_draw_background_ret 0
maco_draw_background:
lda 4 + 1,s
and.w #$00FF
cmp.w #4
bcc __local_182
jmp.w __local_183
__local_182:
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
brl __local_184
+++
lda 4 + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_background_count + 0
rep #$20
__local_184:
lda 4 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_186
__local_185:
lda 3 + 1,s
and.w #$00FF
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_186:
__local_183:
rtl
.ENDS
.SECTION ".maco_clear_backgroundtext_0x16" SUPERFREE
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
__local_189:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_188
brl __local_187
__local_190:
sep #$20
lda -1 + __maco_clear_background_locals + 1,s
inc a
sta -1 + __maco_clear_background_locals + 1,s
rep #$20
bra __local_189
__local_188:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
bra __local_190
__local_187:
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
.SECTION ".maco_set_tilemaptext_0x17" SUPERFREE
.define __maco_set_tilemap_ret 0
maco_set_tilemap:
lda 3 + 1,s
and.w #$00FF
cmp.w #2
bcs __local_192
__local_191:
lda.w #0
sep #$20
lda 3 + 1,s
sta.w maco_platform_level + 0
rep #$20
lda.w #1
sep #$20
sta.w maco_tilemap_enabled + 0
rep #$20
__local_192:
rtl
.ENDS
.SECTION ".maco_load_resourcetext_0x18" SUPERFREE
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
bpl __local_194
__local_193:
lda 3 + 1,s
and.w #$00FF
tax
lda.w #1
sep #$20
sta.l maco_res,x
rep #$20
__local_194:
rtl
.ENDS
.SECTION ".maco_unload_resourcetext_0x19" SUPERFREE
.define __maco_unload_resource_ret 0
maco_unload_resource:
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
bmi +
jmp.w __local_198
+
lda 3 + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_197
__local_195:
__local_196:
jmp.w __local_198
__local_197:
lda 3 + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_res,x
lda 3 + 1,s
rep #$20
tax
lda 3 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w #:maco_asset_types
sta.b tcc__r2h
lda.w #maco_asset_types + 0
clc
adc.b tcc__r0
sta.b tcc__r2
lda.w #0
sep #$20
lda.b [tcc__r2]
pha
rep #$20
lda.w #0
sep #$20
lda.l maco_asset_ids,x
pha
rep #$20
jsr.l maco_resource_unloaded
pla
__local_198:
rtl
.ENDS
.SECTION ".maco_resource_unloadedtext_0x1a" SUPERFREE
.define __maco_resource_unloaded_ret 0
maco_resource_unloaded:
.ifgr __maco_resource_unloaded_locals 0
tsa
sec
sbc #__maco_resource_unloaded_locals
tas
.endif
lda 4 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
cmp #1
beq +
brl __local_199
+
lda.w maco_background_id + 0
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne __local_200
lda.w #0
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_200:
lda.w #0
sep #$20
sta -1 + __maco_resource_unloaded_locals + 1,s
rep #$20
__local_203:
lda -1 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_202
brl __local_201
__local_205:
sep #$20
lda -1 + __maco_resource_unloaded_locals + 1,s
inc a
sta -1 + __maco_resource_unloaded_locals + 1,s
rep #$20
bra __local_203
__local_202:
lda -1 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
tax
lda.l maco_background_ids,x
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne __local_205
lda -1 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
__local_204:
bra __local_205
__local_201:
__local_199:
lda 4 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
cmp #6
bne __local_206
lda.w #0
sep #$20
lda 3 + __maco_resource_unloaded_locals + 1,s
pha
rep #$20
jsr.l plat_stop_music_if
tsa
clc
adc #1
tas
__local_206:
.ifgr __maco_resource_unloaded_locals 0
tsa
clc
adc #__maco_resource_unloaded_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_random_rangetext_0x1b" SUPERFREE
.define __maco_random_range_ret 1
maco_random_range:
.ifgr __maco_random_range_locals 0
tsa
sec
sbc #__maco_random_range_locals
tas
.endif
lda 5 + __maco_random_range_locals + 1,s
sec
sbc 3 + __maco_random_range_locals + 1,s
beq +++
bvc +
eor #$8000
+
bmi +++
brl __local_207
+++
lda 3 + __maco_random_range_locals + 1,s
sta.b tcc__r0
jmp.w __local_208
__local_207:
lda.l tccs_{WLA_FILENAME}_random_state + 0
asl a
asl a
asl a
asl a
asl a
asl a
asl a
+
sta.b tcc__r0
lda.l tccs_{WLA_FILENAME}_random_state + 0
eor.b tcc__r0
sta.l tccs_{WLA_FILENAME}_random_state + 0
lda.l tccs_{WLA_FILENAME}_random_state + 0
xba
and.w #$00ff
lsr a
+
sta.b tcc__r0
lda.l tccs_{WLA_FILENAME}_random_state + 0
eor.b tcc__r0
sta.l tccs_{WLA_FILENAME}_random_state + 0
lda.l tccs_{WLA_FILENAME}_random_state + 0
xba
and #$ff00
sta.b tcc__r0
lda.l tccs_{WLA_FILENAME}_random_state + 0
eor.b tcc__r0
sta.l tccs_{WLA_FILENAME}_random_state + 0
lda 5 + __maco_random_range_locals + 1,s
sec
sbc 3 + __maco_random_range_locals + 1,s
inc a
sta -2 + __maco_random_range_locals + 1,s
dec a
sta.b tcc__r0
lda -2 + __maco_random_range_locals + 1,s
and.b tcc__r0
cmp #0
bne __local_209
lda -2 + __maco_random_range_locals + 1,s
dec a
sta.b tcc__r0
lda.l tccs_{WLA_FILENAME}_random_state + 0
and.b tcc__r0
sta.b tcc__r1
lda 3 + __maco_random_range_locals + 1,s
clc
adc.b tcc__r1
sta.b tcc__r0
bra __local_210
__local_209:
lda.l tccs_{WLA_FILENAME}_random_state + 0
sta.b tcc__r0
lda -2 + __maco_random_range_locals + 1,s
ldx.b tcc__r0
jsr.l tcc__udiv
stx.b tcc__r0
lda 3 + __maco_random_range_locals + 1,s
clc
adc.b tcc__r0
sta.b tcc__r0
__local_208:
__local_210:
__local_211:
.ifgr __maco_random_range_locals 0
tsa
clc
adc #__maco_random_range_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_random_seedtext_0x1c" SUPERFREE
.define __maco_random_seed_ret 0
maco_random_seed:
lda 3 + 1,s
sta.b tcc__r0
lda.w #40503
sta.b tcc__r9
lda.b tcc__r0
sta.b tcc__r10
jsr.l tcc__mul
sta.b tcc__r0
lda.l tccs_{WLA_FILENAME}_random_state + 0
eor.b tcc__r0
sta.l tccs_{WLA_FILENAME}_random_state + 0
lda.l tccs_{WLA_FILENAME}_random_state + 0
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_213
__local_212:
lda.w #1
sta.l tccs_{WLA_FILENAME}_random_state + 0
__local_213:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_change_leveltext_0x1d" SUPERFREE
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
cmp.w #2
bcc __local_214
lda.w #0
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_214:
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
__local_217:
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
bmi __local_216
brl __local_215
__local_221:
__local_228:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_217
__local_216:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_218
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_218:
bra __local_221
+
bra __local_220
__local_219:
bra __local_221
__local_220:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_222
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
bne __local_224
__local_223:
lda.w #1
bra __local_225
__local_224:
lda.w #65535
__local_225:
sta.b [tcc__r1]
jmp.w __local_228
__local_222:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_228
+
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_227:
__local_226:
jmp.w __local_228
__local_215:
lda.w #0
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_231:
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sec
sbc.w #3
bvc +
eor #$8000
+
bmi __local_230
brl __local_229
__local_232:
sep #$20
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_231
__local_230:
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
jmp.w __local_232
__local_229:
.ifgr __tccs_{WLA_FILENAME}_change_level_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_change_level_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_platform_physicstext_0x1e" SUPERFREE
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
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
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
beq __local_233
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
dec a
dec a
sta.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_233:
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
beq __local_234
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
inc a
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_234:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_235
lda.w #8
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_235:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #632
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_236
+++
lda.w #632
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_236:
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p0,x
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_vy,x
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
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
bra __local_238
+
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p1,x
clc
adc.w #9
pha
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
pha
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
__local_237:
brl __local_238
+
lda.w #65526
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_238:
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_239
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_239:
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p1,x
sta.b tcc__r0
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.b tcc__r0
sta -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl +
brl __local_240
+
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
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
bne __local_242
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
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
__local_241:
brl __local_242
+
bra __local_243
__local_242:
lda -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.w #8
and.w #65520
sec
sbc.w #8
sta -4 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
stz.b tcc__r0
lda.b tcc__r0
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_240:
__local_243:
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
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
brl __local_244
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
__local_244:
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sec
sbc.w #632
bvc +
eor #$8000
+
bmi __local_245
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
__local_245:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
__local_248:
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
bmi __local_247
brl __local_246
__local_252:
__local_260:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
bra __local_248
__local_247:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_249
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_249:
bra __local_252
+
bra __local_251
__local_250:
bra __local_252
__local_251:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_253
+
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p4,x
sta -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_255
__local_254:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p4,x
__local_255:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sta.b tcc__r0
lda -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
clc
adc.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p0,x
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #48
bvc +
eor #$8000
+
bpl __local_256
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta.l maco_p4,x
__local_256:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #600
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_260
+++
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #65535
sta.l maco_p4,x
__local_257:
jmp.w __local_260
__local_253:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_260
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
__local_259:
__local_258:
jmp.w __local_260
__local_246:
.ifgr __tccs_{WLA_FILENAME}_platform_physics_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_platform_physics_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_find_playertext_0x1f" SUPERFREE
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
__local_263:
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
bmi __local_262
brl __local_261
__local_268:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
rep #$20
bra __local_263
__local_262:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_265
__local_264:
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
__local_265:
bra __local_268
+
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
bra __local_267
__local_266:
jmp.w __local_268
__local_261:
lda.w #255
sta.b tcc__r0
__local_267:
__local_269:
.ifgr __tccs_{WLA_FILENAME}_find_player_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_find_player_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_step_frametext_0x20" SUPERFREE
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
__local_273:
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_270
lda.w maco_pool_count + 0
and.w #$00FF
dec a
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_272
__local_271:
sep #$20
dec.w maco_pool_count + 0
rep #$20
bra __local_273
__local_270:
__local_272:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_274
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_274:
brl __local_275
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
__local_275:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
__local_278:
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
bmi __local_277
brl __local_276
__local_281:
__local_289:
__local_290:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
bra __local_278
__local_277:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_280
__local_279:
bra __local_281
__local_280:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_286
+
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_282:
jmp.w __local_286
+
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_283:
bra __local_286
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_284:
bra __local_286
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_285:
brl __local_286
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_288
__local_287:
jmp.w __local_289
__local_286:
__local_288:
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
jmp.w __local_290
__local_276:
.ifgr __tccs_{WLA_FILENAME}_step_frame_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_step_frame_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_active_counttext_0x21" SUPERFREE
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
__local_293:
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
bmi __local_292
brl __local_291
__local_295:
sep #$20
lda -1 + __maco_active_count_locals + 1,s
inc a
sta -1 + __maco_active_count_locals + 1,s
rep #$20
bra __local_293
__local_292:
lda -1 + __maco_active_count_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_294
sep #$20
lda -2 + __maco_active_count_locals + 1,s
inc a
sta -2 + __maco_active_count_locals + 1,s
rep #$20
__local_294:
bra __local_295
__local_291:
lda -2 + __maco_active_count_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_296:
.ifgr __maco_active_count_locals 0
tsa
clc
adc #__maco_active_count_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_render_frametext_0x22" SUPERFREE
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
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sep #$20
sta.w maco_drawn_sprites + 0
sta.w maco_culled_sprites + 0
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
brl __local_297
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
sta.b tcc__r0
cmp #255
beq __local_300
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_299
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_298:
__local_299:
brl __local_300
+
bra __local_301
__local_300:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
__local_301:
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
brl __local_302
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sec
sbc.w #160
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_303
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_303:
lda -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_304
+++
lda.w #320
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_304:
__local_302:
__local_297:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
__local_307:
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
bmi __local_306
brl __local_305
__local_310:
__local_314:
__local_318:
__local_328:
__local_331:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
bra __local_307
__local_306:
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_309
__local_308:
bra __local_310
__local_309:
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p2,x
sta -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_314
+++
lda.l maco_sprite_max + 0
and.w #$00FF
sta.b tcc__r0
lda -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.b tcc__r0
beq +++
bvc +
eor #$8000
+
bmi +++
__local_311:
jmp.w __local_314
+++
bra __local_313
__local_312:
jmp.w __local_314
__local_313:
lda -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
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
beq __local_315
lda -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
dec a
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_317
__local_315:
__local_316:
jmp.w __local_318
__local_317:
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sta -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
asl a
sta.b tcc__r0
lda.w #:maco_p1
sta.b tcc__r1h
lda.w #maco_p1 + 0
clc
adc.b tcc__r0
sta.b tcc__r1
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r1
sta -16 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r1h
sta -14 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_320
__local_319:
__local_320:
__local_321:
lda -16 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r10
lda -14 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta.b tcc__r10h
lda.b [tcc__r10]
sec
sbc.w #0
sta -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_322
lda -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_322:
lda -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
jmp.w __local_326
+
lda -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #352
beq +++
bvc +
eor #$8000
+
bmi +++
__local_323:
bra __local_326
+++
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
__local_324:
bra __local_326
+
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #272
beq +++
bvc +
eor #$8000
+
bmi +++
__local_325:
brl __local_326
+++
bra __local_327
__local_326:
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_328
__local_327:
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_330
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp.w #2
beq +++
bcc +++
__local_329:
brl __local_330
+++
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #8
sta -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_330:
lda -12 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #255
sta.b tcc__r0
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p3,x
and.w #1
and.w #255
sep #$20
pha
rep #$20
lda -9 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
lda -5 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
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
inc.w maco_drawn_sprites + 0
rep #$20
jmp.w __local_331
__local_305:
jsr.l maco_draw_hud
lda -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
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
.SECTION ".maco_background_ready_layertext_0x23" SUPERFREE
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
bcc __local_332
lda.w #0
sta.b tcc__r0
jmp.w __local_333
__local_332:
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
beq __local_335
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
__local_334:
brl __local_335
+++
bra __local_336
__local_335:
lda.w #0
sta.b tcc__r0
jmp.w __local_337
__local_336:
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
beq __local_338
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
__local_338:
brl __local_339
+
lda #1
bra +
__local_339:
lda #0
+
and.w #255
sta.b tcc__r0
__local_333:
__local_337:
__local_340:
.ifgr __maco_background_ready_layer_locals 0
tsa
clc
adc #__maco_background_ready_layer_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_background_readytext_0x24" SUPERFREE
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
__local_341:
rtl
.ENDS
.SECTION ".maco_native_starttext_0x25" SUPERFREE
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
__local_344:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_343
brl __local_342
__local_345:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_344
__local_343:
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
bra __local_345
__local_342:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_native_start_locals + 1,s
__local_348:
cmp.w #60
bcc __local_347
brl __local_346
__local_349:
lda -4 + __maco_native_start_locals + 1,s
inc a
sta -4 + __maco_native_start_locals + 1,s
bra __local_348
__local_347:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l tccs_{WLA_FILENAME}_maco_array_cells,x
bra __local_349
__local_346:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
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
__local_352:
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
bmi __local_351
brl __local_350
__local_354:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_352
__local_351:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_353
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
__local_353:
bra __local_354
__local_350:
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
.SECTION ".maco_native_frametext_0x26" SUPERFREE
.define __maco_native_frame_ret 0
maco_native_frame:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
rtl
.ENDS
.SECTION ".maco_runtext_0x27" SUPERFREE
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
__local_357:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_356
brl __local_355
__local_358:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_357
__local_356:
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
bra __local_358
__local_355:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_run_locals + 1,s
__local_361:
cmp.w #60
bcc __local_360
brl __local_359
__local_362:
lda -4 + __maco_run_locals + 1,s
inc a
sta -4 + __maco_run_locals + 1,s
bra __local_361
__local_360:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l tccs_{WLA_FILENAME}_maco_array_cells,x
bra __local_362
__local_359:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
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
__local_365:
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
bmi __local_364
brl __local_363
__local_367:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_365
__local_364:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_366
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
__local_366:
bra __local_367
__local_363:
jsr.l plat_begin_frame
jsr.l maco_event_world
__local_368:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
bra __local_368
.ifgr __maco_run_locals 0
tsa
clc
adc #__maco_run_locals
tas
.endif
rtl
.ENDS
.RAMSECTION "ram{WLA_FILENAME}.data" APPENDTO "globram.data"
tccs_{WLA_FILENAME}_random_state dsb 2
tccs_{WLA_FILENAME}_enemy_positions dsb 8
tccs_{WLA_FILENAME}_coin_positions dsb 24
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.db $f5,$79
.db $be,$0,$a4,$1,$a0,$0,$ae,$1
.db $70,$0,$c8,$0,$2c,$1,$88,$0,$8,$2,$c8,$0,$60,$0,$c8,$0,$0,$1,$78,$0,$f4,$1,$88,$0
.ENDS
.SECTION ".rodata" SUPERFREE
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0: .db $0
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1: .db $0
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2: .db $0
tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3: .db $0
.ENDS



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
tccs_{WLA_FILENAME}_maco_array_cells dsb 120
.ENDS
