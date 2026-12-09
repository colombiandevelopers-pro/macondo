.include "hdr.asm"
.accu 16
.index 16
.16bit
.define __tccs_{WLA_FILENAME}_has_tiled_locals 0
.define __maco_floor_locals 2
.define __maco_ceil_locals 2
.define __maco_lerp_locals 6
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
cmp.w #1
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
cmp.w #1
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
.SECTION ".maco_mintext_0x4" SUPERFREE
.define __maco_min_ret 1
maco_min:
lda 3 + 1,s
sta.b tcc__r0
sec
sbc 5 + 1,s
bvc +
eor #$8000
+
bmi __local_15
__local_14:
lda 5 + 1,s
sta.b tcc__r0
__local_15:
__local_16:
__local_17:
rtl
.ENDS
.SECTION ".maco_maxtext_0x5" SUPERFREE
.define __maco_max_ret 1
maco_max:
lda 3 + 1,s
sta.b tcc__r0
sec
sbc 5 + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_18
+++
bra __local_19
__local_18:
lda 5 + 1,s
sta.b tcc__r0
__local_19:
__local_20:
__local_21:
rtl
.ENDS
.SECTION ".maco_clamptext_0x6" SUPERFREE
.define __maco_clamp_ret 1
maco_clamp:
lda 3 + 1,s
sta.b tcc__r0
sec
sbc 5 + 1,s
bvc +
eor #$8000
+
bpl __local_22
lda 5 + 1,s
sta.b tcc__r0
bra __local_23
__local_22:
lda.b tcc__r0
sec
sbc 7 + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_27
+++
bra __local_25
__local_24:
bra __local_27
__local_25:
lda 7 + 1,s
sta.b tcc__r0
__local_26:
__local_23:
__local_27:
rtl
.ENDS
.SECTION ".maco_floortext_0x7" SUPERFREE
.define __maco_floor_ret 1
maco_floor:
.ifgr __maco_floor_locals 0
tsa
sec
sbc #__maco_floor_locals
tas
.endif
lda 3 + __maco_floor_locals + 1,s
tax
lda.w #100
jsr.l tcc__div
lda.b tcc__r9
sta -2 + __maco_floor_locals + 1,s
lda 3 + __maco_floor_locals + 1,s
tax
lda.w #100
jsr.l tcc__div
txa
bne +
bra __local_29
+
lda 3 + __maco_floor_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bmi +
__local_28:
brl __local_29
+
lda -2 + __maco_floor_locals + 1,s
dec a
sta -2 + __maco_floor_locals + 1,s
__local_29:
lda -2 + __maco_floor_locals + 1,s
asl a
asl a
sta.b tcc__r10
asl a
asl a
asl a
sta.b tcc__r9
clc
adc.b tcc__r10
sta.b tcc__r10
lda.b tcc__r9
asl a
clc
adc.b tcc__r10
sta.b tcc__r0
__local_30:
.ifgr __maco_floor_locals 0
tsa
clc
adc #__maco_floor_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_ceiltext_0x8" SUPERFREE
.define __maco_ceil_ret 1
maco_ceil:
.ifgr __maco_ceil_locals 0
tsa
sec
sbc #__maco_ceil_locals
tas
.endif
lda 3 + __maco_ceil_locals + 1,s
tax
lda.w #100
jsr.l tcc__div
lda.b tcc__r9
sta -2 + __maco_ceil_locals + 1,s
lda 3 + __maco_ceil_locals + 1,s
tax
lda.w #100
jsr.l tcc__div
txa
bne +
bra __local_32
+
lda 3 + __maco_ceil_locals + 1,s
sec
sbc.w #0
beq ++
bvc +
eor #$8000
+
bpl +++
++
__local_31:
brl __local_32
+++
lda -2 + __maco_ceil_locals + 1,s
inc a
sta -2 + __maco_ceil_locals + 1,s
__local_32:
lda -2 + __maco_ceil_locals + 1,s
asl a
asl a
sta.b tcc__r10
asl a
asl a
asl a
sta.b tcc__r9
clc
adc.b tcc__r10
sta.b tcc__r10
lda.b tcc__r9
asl a
clc
adc.b tcc__r10
sta.b tcc__r0
__local_33:
.ifgr __maco_ceil_locals 0
tsa
clc
adc #__maco_ceil_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_abstext_0x9" SUPERFREE
.define __maco_abs_ret 1
maco_abs:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_34
stz.b tcc__r0
sec
lda.b tcc__r0
sbc 3 + 1,s
sta.b tcc__r0
bra __local_37
__local_34:
lda 3 + 1,s
sta.b tcc__r0
__local_35:
__local_36:
__local_37:
rtl
.ENDS
.SECTION ".maco_lerptext_0xa" SUPERFREE
.define __maco_lerp_ret 1
maco_lerp:
.ifgr __maco_lerp_locals 0
tsa
sec
sbc #__maco_lerp_locals
tas
.endif
lda 5 + __maco_lerp_locals + 1,s
sec
sbc 3 + __maco_lerp_locals + 1,s
sta -2 + __maco_lerp_locals + 1,s
tax
lda.w #100
jsr.l tcc__div
lda.b tcc__r9
sta -4 + __maco_lerp_locals + 1,s
lda -2 + __maco_lerp_locals + 1,s
tax
lda.w #100
jsr.l tcc__div
txa
sta -6 + __maco_lerp_locals + 1,s
lda -4 + __maco_lerp_locals + 1,s
sta.b tcc__r0
lda 7 + __maco_lerp_locals + 1,s
sta.b tcc__r9
lda.b tcc__r0
sta.b tcc__r10
jsr.l tcc__mul
sta.b tcc__r0
lda 3 + __maco_lerp_locals + 1,s
clc
adc.b tcc__r0
sta.b tcc__r1
lda -6 + __maco_lerp_locals + 1,s
sta.b tcc__r0
lda 7 + __maco_lerp_locals + 1,s
sta.b tcc__r9
lda.b tcc__r0
sta.b tcc__r10
jsr.l tcc__mul
tax
lda.w #100
jsr.l tcc__div
lda.b tcc__r9
clc
adc.b tcc__r1
sta.b tcc__r0
__local_38:
.ifgr __maco_lerp_locals 0
tsa
clc
adc #__maco_lerp_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_lengthtext_0xb" SUPERFREE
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
bne __local_40
__local_39:
lda.w #0
bra __local_41
__local_40:
__local_43:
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
beq __local_42
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
inc a
sta -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
bra __local_43
__local_42:
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0
__local_41:
__local_44:
.ifgr __tccs_{WLA_FILENAME}_maco_str_length_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_length_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_copytext_0xc" SUPERFREE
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
bne __local_46
__local_45:
jmp.w __local_47
__local_46:
lda 9 + __maco_str_copy_locals + 1,s
ora 7 + __maco_str_copy_locals + 1,s
bne __local_49
__local_48:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0 + 0
sta 7 + __maco_str_copy_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_copy_locals + 1,s
__local_49:
__local_52:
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
beq __local_50
lda -2 + __maco_str_copy_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_50:
brl __local_51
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
jmp.w __local_52
__local_51:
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
__local_47:
.ifgr __maco_str_copy_locals 0
tsa
clc
adc #__maco_str_copy_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_lentext_0xd" SUPERFREE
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
__local_53:
rtl
.ENDS
.SECTION ".maco_str_findtext_0xe" SUPERFREE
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
bne __local_55
__local_54:
lda.w #0
sta.b tcc__r0
jmp.w __local_56
__local_55:
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_find_locals + 1,s
__local_60:
lda 5 + __maco_str_find_locals + 1,s
ora 3 + __maco_str_find_locals + 1,s
beq __local_57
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
__local_57:
brl __local_58
+
bra __local_59
__local_68:
lda -2 + __maco_str_find_locals + 1,s
inc a
sta -2 + __maco_str_find_locals + 1,s
bra __local_60
__local_59:
stz.b tcc__r0
lda.b tcc__r0
sta -4 + __maco_str_find_locals + 1,s
__local_64:
lda -4 + __maco_str_find_locals + 1,s
sec
sbc -6 + __maco_str_find_locals + 1,s
bvc +
eor #$8000
+
bmi +
jmp.w __local_62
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
__local_61:
brl __local_62
+
__local_65:
lda -4 + __maco_str_find_locals + 1,s
inc a
sta -4 + __maco_str_find_locals + 1,s
jmp.w __local_64
__local_63:
bra __local_65
__local_62:
lda -4 + __maco_str_find_locals + 1,s
cmp -6 + __maco_str_find_locals + 1,s
beq +
jmp.w __local_68
+
lda -2 + __maco_str_find_locals + 1,s
sta.b tcc__r0
bra __local_67
__local_66:
jmp.w __local_68
__local_58:
lda.w #65535
sta.b tcc__r0
__local_56:
__local_67:
__local_69:
.ifgr __maco_str_find_locals 0
tsa
clc
adc #__maco_str_find_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tonumtext_0xf" SUPERFREE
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
bne __local_71
__local_70:
lda.w #0
jmp.w __local_72
__local_71:
__local_76:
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
beq __local_74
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
__local_73:
brl __local_74
+
bra __local_75
__local_74:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_76
__local_75:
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
beq __local_78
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
__local_77:
brl __local_78
+
bra __local_79
__local_78:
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
__local_79:
__local_85:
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
jmp.w __local_81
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
__local_80:
brl __local_81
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
bra __local_84
+
tya
bne __local_83
lda.b tcc__r0
cmp.w #32767
beq ++
bcs +
++
__local_82:
brl __local_84
+
__local_83:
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
__local_84:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_85
__local_81:
lda -6 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_86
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
bra __local_87
__local_86:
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
bra __local_89
__local_87:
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
__local_88:
__local_72:
__local_89:
.ifgr __maco_str_tonum_locals 0
tsa
clc
adc #__maco_str_tonum_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_append_inttext_0x10" SUPERFREE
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
bmi __local_90
jmp.w __local_91
__local_90:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_92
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
bra __local_93
__local_92:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_93:
__local_96:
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
beq __local_94
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #7
bvc +
eor #$8000
+
bmi +
__local_94:
brl __local_95
+
jmp.w __local_96
__local_95:
__local_99:
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_97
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
__local_97:
brl __local_98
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
jmp.w __local_99
__local_98:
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
__local_91:
.ifgr __tccs_{WLA_FILENAME}_maco_str_append_int_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_append_int_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tostrtext_0x11" SUPERFREE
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
bne __local_101
__local_100:
bra __local_102
__local_101:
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
__local_102:
.ifgr __maco_str_tostr_locals 0
tsa
clc
adc #__maco_str_tostr_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_subtext_0x12" SUPERFREE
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
bne __local_104
__local_103:
jmp.w __local_105
__local_104:
lda 9 + __maco_str_sub_locals + 1,s
ora 7 + __maco_str_sub_locals + 1,s
bne __local_107
__local_106:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1 + 0
sta 7 + __maco_str_sub_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_sub_locals + 1,s
__local_107:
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
bpl __local_108
stz.b tcc__r0
lda.b tcc__r0
sta 11 + __maco_str_sub_locals + 1,s
__local_108:
lda 11 + __maco_str_sub_locals + 1,s
sec
sbc -2 + __maco_str_sub_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_109
+++
lda -2 + __maco_str_sub_locals + 1,s
sta 11 + __maco_str_sub_locals + 1,s
__local_109:
lda 13 + __maco_str_sub_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_110
stz.b tcc__r0
lda.b tcc__r0
sta 13 + __maco_str_sub_locals + 1,s
__local_110:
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
bpl __local_111
lda 13 + __maco_str_sub_locals + 1,s
sta -4 + __maco_str_sub_locals + 1,s
__local_111:
lda -4 + __maco_str_sub_locals + 1,s
sec
sbc.w #127
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_112
+++
lda.w #127
sta -4 + __maco_str_sub_locals + 1,s
__local_112:
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __maco_str_sub_locals + 1,s
__local_115:
sec
sbc -4 + __maco_str_sub_locals + 1,s
bvc +
eor #$8000
+
bmi __local_114
brl __local_113
__local_116:
lda -6 + __maco_str_sub_locals + 1,s
inc a
sta -6 + __maco_str_sub_locals + 1,s
bra __local_115
__local_114:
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
jmp.w __local_116
__local_113:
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
__local_105:
.ifgr __maco_str_sub_locals 0
tsa
clc
adc #__maco_str_sub_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_splittext_0x13" SUPERFREE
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
bne __local_118
__local_117:
jmp.w __local_119
__local_118:
lda 9 + __maco_str_split_locals + 1,s
ora 7 + __maco_str_split_locals + 1,s
bne __local_121
__local_120:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2 + 0
sta 7 + __maco_str_split_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_split_locals + 1,s
__local_121:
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
bne __local_123
__local_122:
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
jmp.w __local_124
__local_123:
__local_128:
lda -4 + __maco_str_split_locals + 1,s
sec
sbc 15 + __maco_str_split_locals + 1,s
bvc +
eor #$8000
+
bmi +
brl __local_125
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
bpl __local_126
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
bra __local_127
__local_126:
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
jmp.w __local_128
__local_125:
__local_127:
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
bpl __local_129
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
__local_129:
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
__local_119:
__local_124:
.ifgr __maco_str_split_locals 0
tsa
clc
adc #__maco_str_split_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_formattext_0x14" SUPERFREE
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
bne __local_131
__local_130:
jmp.w __local_132
__local_131:
lda 9 + __maco_str_format_locals + 1,s
ora 7 + __maco_str_format_locals + 1,s
bne __local_134
__local_133:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3 + 0
sta 7 + __maco_str_format_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_format_locals + 1,s
__local_134:
__local_148:
__local_149:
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
beq __local_135
lda -2 + __maco_str_format_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_135:
brl __local_136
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
bne __local_138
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
__local_137:
brl __local_138
+
jmp.w __local_139
__local_138:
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
jmp.w __local_143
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
__local_140:
jmp.w __local_143
+
bra __local_142
__local_141:
jmp.w __local_143
__local_139:
__local_142:
lda 15 + __maco_str_format_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_144
lda -4 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_144:
brl __local_145
+
bra __local_146
__local_145:
lda 11 + __maco_str_format_locals + 1,s
bra __local_147
__local_146:
lda 13 + __maco_str_format_locals + 1,s
__local_147:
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
jmp.w __local_148
__local_143:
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
jmp.w __local_149
__local_136:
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
__local_132:
.ifgr __maco_str_format_locals 0
tsa
clc
adc #__maco_str_format_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_xtext_0x15" SUPERFREE
.define __maco_clamp_x_ret 1
maco_clamp_x:
lda 3 + 1,s
sta.b tcc__r0
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_150
lda.w #0
sta.b tcc__r0
jmp.w __local_151
__local_150:
jsr.l tccs_{WLA_FILENAME}_has_tiled
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_152
lda 3 + 1,s
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_155
+++
lda.w #640
sta.b tcc__r0
bra __local_154
__local_153:
bra __local_155
__local_152:
lda 3 + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_156
+++
lda.w #320
sta.b tcc__r0
bra __local_157
__local_156:
__local_155:
lda 3 + 1,s
sta.b tcc__r0
__local_151:
__local_154:
__local_157:
__local_158:
rtl
.ENDS
.SECTION ".maco_clamp_ytext_0x16" SUPERFREE
.define __maco_clamp_y_ret 1
maco_clamp_y:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_159
lda.w #0
sta.b tcc__r0
bra __local_160
__local_159:
lda 3 + 1,s
sec
sbc.w #240
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_161
+++
lda.w #240
sta.b tcc__r0
bra __local_162
__local_161:
lda 3 + 1,s
sta.b tcc__r0
__local_160:
__local_162:
__local_163:
rtl
.ENDS
.SECTION ".maco_spawntext_0x17" SUPERFREE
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
__local_166:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_165
brl __local_164
__local_168:
__local_172:
sep #$20
lda -1 + __maco_spawn_locals + 1,s
inc a
sta -1 + __maco_spawn_locals + 1,s
rep #$20
bra __local_166
__local_165:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_167
bra __local_168
__local_167:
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
bmi __local_169
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_pool_count + 0
rep #$20
__local_169:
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
bpl __local_171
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
__local_170:
bra __local_171
jmp.w __local_172
__local_164:
__local_171:
.ifgr __maco_spawn_locals 0
tsa
clc
adc #__maco_spawn_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_collisiontext_0x18" SUPERFREE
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
__local_175:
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
bmi __local_174
brl __local_173
__local_180:
__local_182:
__local_184:
__local_186:
sep #$20
lda -1 + __maco_collision_locals + 1,s
inc a
sta -1 + __maco_collision_locals + 1,s
rep #$20
bra __local_175
__local_174:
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
bne __local_180
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_177
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_176:
__local_177:
jmp.w __local_180
+
bra __local_179
__local_178:
jmp.w __local_180
__local_179:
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
bcc __local_181
jmp.w __local_182
__local_181:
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
bcc __local_183
jmp.w __local_184
__local_183:
lda.w #1
sta.b tcc__r0
bra __local_185
jmp.w __local_186
__local_173:
lda.w #0
sta.b tcc__r0
__local_185:
__local_187:
.ifgr __maco_collision_locals 0
tsa
clc
adc #__maco_collision_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_typetext_0x19" SUPERFREE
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
bra __local_190
+
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_188:
bra __local_190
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
__local_189:
brl __local_190
+
lda #1
bra +
__local_190:
lda #0
+
sep #$20
sta -2 + __maco_destroy_type_locals + 1,s
rep #$20
lda.w #0
sep #$20
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
__local_193:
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
bmi __local_192
brl __local_191
__local_195:
sep #$20
lda -1 + __maco_destroy_type_locals + 1,s
inc a
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
bra __local_193
__local_192:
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
bne __local_195
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_194:
bra __local_195
__local_191:
lda -2 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_196:
.ifgr __maco_destroy_type_locals 0
tsa
clc
adc #__maco_destroy_type_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_alltext_0x1a" SUPERFREE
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
__local_199:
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
bmi __local_198
brl __local_197
__local_200:
sep #$20
lda -1 + __maco_destroy_all_locals + 1,s
inc a
sta -1 + __maco_destroy_all_locals + 1,s
rep #$20
bra __local_199
__local_198:
lda -1 + __maco_destroy_all_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
bra __local_200
__local_197:
.ifgr __maco_destroy_all_locals 0
tsa
clc
adc #__maco_destroy_all_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clear_scenetext_0x1b" SUPERFREE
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
brl __local_201
+++
lda.w #32
sep #$20
sta -2 + __maco_clear_scene_locals + 1,s
rep #$20
__local_201:
lda.w #0
sep #$20
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
__local_204:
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
bmi __local_203
brl __local_202
__local_206:
sep #$20
lda -1 + __maco_clear_scene_locals + 1,s
inc a
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
bra __local_204
__local_203:
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq __local_206
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_205:
bra __local_206
__local_202:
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
.SECTION ".maco_draw_backgroundtext_0x1c" SUPERFREE
.define __maco_draw_background_ret 0
maco_draw_background:
lda 4 + 1,s
and.w #$00FF
cmp.w #4
bcc __local_207
jmp.w __local_208
__local_207:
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
brl __local_209
+++
lda 4 + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_background_count + 0
rep #$20
__local_209:
lda 4 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_211
__local_210:
lda 3 + 1,s
and.w #$00FF
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_211:
__local_208:
rtl
.ENDS
.SECTION ".maco_clear_backgroundtext_0x1d" SUPERFREE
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
__local_214:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_213
brl __local_212
__local_215:
sep #$20
lda -1 + __maco_clear_background_locals + 1,s
inc a
sta -1 + __maco_clear_background_locals + 1,s
rep #$20
bra __local_214
__local_213:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
bra __local_215
__local_212:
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
.SECTION ".maco_set_tilemaptext_0x1e" SUPERFREE
.define __maco_set_tilemap_ret 0
maco_set_tilemap:
lda 3 + 1,s
and.w #$00FF
cmp.w #2
bcs __local_217
__local_216:
lda.w #0
sep #$20
lda 3 + 1,s
sta.w maco_platform_level + 0
rep #$20
lda.w #1
sep #$20
sta.w maco_tilemap_enabled + 0
rep #$20
__local_217:
rtl
.ENDS
.SECTION ".maco_load_resourcetext_0x1f" SUPERFREE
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
bpl __local_219
__local_218:
lda 3 + 1,s
and.w #$00FF
tax
lda.w #1
sep #$20
sta.l maco_res,x
rep #$20
__local_219:
rtl
.ENDS
.SECTION ".maco_unload_resourcetext_0x20" SUPERFREE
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
jmp.w __local_223
+
lda 3 + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_222
__local_220:
__local_221:
jmp.w __local_223
__local_222:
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
__local_223:
rtl
.ENDS
.SECTION ".maco_resource_unloadedtext_0x21" SUPERFREE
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
brl __local_224
+
lda.w maco_background_id + 0
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne __local_225
lda.w #0
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_225:
lda.w #0
sep #$20
sta -1 + __maco_resource_unloaded_locals + 1,s
rep #$20
__local_228:
lda -1 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_227
brl __local_226
__local_230:
sep #$20
lda -1 + __maco_resource_unloaded_locals + 1,s
inc a
sta -1 + __maco_resource_unloaded_locals + 1,s
rep #$20
bra __local_228
__local_227:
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
bne __local_230
lda -1 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
__local_229:
bra __local_230
__local_226:
__local_224:
lda 4 + __maco_resource_unloaded_locals + 1,s
and.w #$00FF
cmp #6
bne __local_231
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
__local_231:
.ifgr __maco_resource_unloaded_locals 0
tsa
clc
adc #__maco_resource_unloaded_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_random_rangetext_0x22" SUPERFREE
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
brl __local_232
+++
lda 3 + __maco_random_range_locals + 1,s
sta.b tcc__r0
jmp.w __local_233
__local_232:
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
bne __local_234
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
bra __local_235
__local_234:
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
__local_233:
__local_235:
__local_236:
.ifgr __maco_random_range_locals 0
tsa
clc
adc #__maco_random_range_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_random_seedtext_0x23" SUPERFREE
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
bne __local_238
__local_237:
lda.w #1
sta.l tccs_{WLA_FILENAME}_random_state + 0
__local_238:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_change_leveltext_0x24" SUPERFREE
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
bcc __local_239
lda.w #0
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_239:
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
__local_242:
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
bmi __local_241
brl __local_240
__local_246:
__local_253:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_242
__local_241:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_243
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_243:
bra __local_246
+
bra __local_245
__local_244:
bra __local_246
__local_245:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_247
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
bne __local_249
__local_248:
lda.w #1
bra __local_250
__local_249:
lda.w #65535
__local_250:
sta.b [tcc__r1]
jmp.w __local_253
__local_247:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_253
+
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_252:
__local_251:
jmp.w __local_253
__local_240:
lda.w #0
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_256:
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sec
sbc.w #3
bvc +
eor #$8000
+
bmi __local_255
brl __local_254
__local_257:
sep #$20
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_256
__local_255:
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
jmp.w __local_257
__local_254:
.ifgr __tccs_{WLA_FILENAME}_change_level_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_change_level_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_platform_physicstext_0x25" SUPERFREE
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
beq __local_258
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
dec a
dec a
sta.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_258:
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
beq __local_259
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
inc a
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_259:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_260
lda.w #8
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_260:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #632
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_261
+++
lda.w #632
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_261:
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
bra __local_263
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
__local_262:
brl __local_263
+
lda.w #65526
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_263:
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_264
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_264:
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
brl __local_265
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
bne __local_267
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
__local_266:
brl __local_267
+
bra __local_268
__local_267:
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
__local_265:
__local_268:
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
brl __local_269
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
__local_269:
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
bmi __local_270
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
__local_270:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
__local_273:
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
bmi __local_272
brl __local_271
__local_277:
__local_285:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
bra __local_273
__local_272:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_274
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_274:
bra __local_277
+
bra __local_276
__local_275:
bra __local_277
__local_276:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_278
+
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p4,x
sta -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_280
__local_279:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta -10 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p4,x
__local_280:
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
bpl __local_281
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta.l maco_p4,x
__local_281:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #600
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_285
+++
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #65535
sta.l maco_p4,x
__local_282:
jmp.w __local_285
__local_278:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_285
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
__local_284:
__local_283:
jmp.w __local_285
__local_271:
.ifgr __tccs_{WLA_FILENAME}_platform_physics_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_platform_physics_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_find_playertext_0x26" SUPERFREE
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
__local_288:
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
bmi __local_287
brl __local_286
__local_293:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
rep #$20
bra __local_288
__local_287:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_290
__local_289:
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
__local_290:
bra __local_293
+
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
bra __local_292
__local_291:
jmp.w __local_293
__local_286:
lda.w #255
sta.b tcc__r0
__local_292:
__local_294:
.ifgr __tccs_{WLA_FILENAME}_find_player_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_find_player_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_step_frametext_0x27" SUPERFREE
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
__local_298:
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_295
lda.w maco_pool_count + 0
and.w #$00FF
dec a
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_297
__local_296:
sep #$20
dec.w maco_pool_count + 0
rep #$20
bra __local_298
__local_295:
__local_297:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_299
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_299:
brl __local_300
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
__local_300:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
__local_303:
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
bmi __local_302
brl __local_301
__local_306:
__local_314:
__local_315:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
bra __local_303
__local_302:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_305
__local_304:
bra __local_306
__local_305:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_311
+
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_307:
jmp.w __local_311
+
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_308:
bra __local_311
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_309:
bra __local_311
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_310:
brl __local_311
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_313
__local_312:
jmp.w __local_314
__local_311:
__local_313:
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
jmp.w __local_315
__local_301:
.ifgr __tccs_{WLA_FILENAME}_step_frame_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_step_frame_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_active_counttext_0x28" SUPERFREE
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
__local_318:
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
bmi __local_317
brl __local_316
__local_320:
sep #$20
lda -1 + __maco_active_count_locals + 1,s
inc a
sta -1 + __maco_active_count_locals + 1,s
rep #$20
bra __local_318
__local_317:
lda -1 + __maco_active_count_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_319
sep #$20
lda -2 + __maco_active_count_locals + 1,s
inc a
sta -2 + __maco_active_count_locals + 1,s
rep #$20
__local_319:
bra __local_320
__local_316:
lda -2 + __maco_active_count_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_321:
.ifgr __maco_active_count_locals 0
tsa
clc
adc #__maco_active_count_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_render_frametext_0x29" SUPERFREE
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
brl __local_322
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
sta.b tcc__r0
cmp #255
beq __local_325
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_324
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_323:
__local_324:
brl __local_325
+
bra __local_326
__local_325:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
__local_326:
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
brl __local_327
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
bpl __local_328
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_328:
lda -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_329
+++
lda.w #320
sta -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_329:
__local_327:
__local_322:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
__local_332:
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
bmi __local_331
brl __local_330
__local_335:
__local_339:
__local_343:
__local_353:
__local_356:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
bra __local_332
__local_331:
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_334
__local_333:
bra __local_335
__local_334:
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
jmp.w __local_339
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
__local_336:
jmp.w __local_339
+++
bra __local_338
__local_337:
jmp.w __local_339
__local_338:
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
beq __local_340
lda -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
dec a
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_342
__local_340:
__local_341:
jmp.w __local_343
__local_342:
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
bne __local_345
__local_344:
__local_345:
__local_346:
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
beq __local_347
lda -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_347:
lda -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
jmp.w __local_351
+
lda -8 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #352
beq +++
bvc +
eor #$8000
+
bmi +++
__local_348:
bra __local_351
+++
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
__local_349:
bra __local_351
+
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #272
beq +++
bvc +
eor #$8000
+
bmi +++
__local_350:
brl __local_351
+++
bra __local_352
__local_351:
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_353
__local_352:
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_355
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp.w #2
beq +++
bcc +++
__local_354:
brl __local_355
+++
lda -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #8
sta -10 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_355:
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
jmp.w __local_356
__local_330:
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
.SECTION ".maco_background_ready_layertext_0x2a" SUPERFREE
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
bcc __local_357
lda.w #0
sta.b tcc__r0
jmp.w __local_358
__local_357:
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
beq __local_360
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
__local_359:
brl __local_360
+++
bra __local_361
__local_360:
lda.w #0
sta.b tcc__r0
jmp.w __local_362
__local_361:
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
beq __local_363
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
__local_363:
brl __local_364
+
lda #1
bra +
__local_364:
lda #0
+
and.w #255
sta.b tcc__r0
__local_358:
__local_362:
__local_365:
.ifgr __maco_background_ready_layer_locals 0
tsa
clc
adc #__maco_background_ready_layer_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_background_readytext_0x2b" SUPERFREE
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
__local_366:
rtl
.ENDS
.SECTION ".maco_native_starttext_0x2c" SUPERFREE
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
__local_369:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_368
brl __local_367
__local_370:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_369
__local_368:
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
bra __local_370
__local_367:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_native_start_locals + 1,s
__local_373:
cmp.w #1
bcc __local_372
brl __local_371
__local_374:
lda -4 + __maco_native_start_locals + 1,s
inc a
sta -4 + __maco_native_start_locals + 1,s
bra __local_373
__local_372:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l tccs_{WLA_FILENAME}_maco_array_cells,x
bra __local_374
__local_371:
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
__local_377:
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
bmi __local_376
brl __local_375
__local_379:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_377
__local_376:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_378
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
__local_378:
bra __local_379
__local_375:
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
.SECTION ".maco_native_frametext_0x2d" SUPERFREE
.define __maco_native_frame_ret 0
maco_native_frame:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
rtl
.ENDS
.SECTION ".maco_runtext_0x2e" SUPERFREE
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
__local_382:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_381
brl __local_380
__local_383:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_382
__local_381:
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
bra __local_383
__local_380:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_run_locals + 1,s
__local_386:
cmp.w #1
bcc __local_385
brl __local_384
__local_387:
lda -4 + __maco_run_locals + 1,s
inc a
sta -4 + __maco_run_locals + 1,s
bra __local_386
__local_385:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l tccs_{WLA_FILENAME}_maco_array_cells,x
bra __local_387
__local_384:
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
__local_390:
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
bmi __local_389
brl __local_388
__local_392:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_390
__local_389:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_391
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
__local_391:
bra __local_392
__local_388:
jsr.l plat_begin_frame
jsr.l maco_event_world
__local_393:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
bra __local_393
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
tccs_{WLA_FILENAME}_maco_array_cells dsb 2
.ENDS
