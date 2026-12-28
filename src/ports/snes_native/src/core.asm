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
.define __tccs_{WLA_FILENAME}_maco_str_append_int_locals 19
.define __maco_str_tostr_locals 2
.define __maco_str_sub_locals 6
.define __maco_str_split_locals 10
.define __maco_str_format_locals 6
.define __maco_clamp_x_locals 2
.define __maco_spawn_locals 12
.define __maco_collision_locals 32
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
.SECTION ".maco_draw_sprite_worldtext_0x1" SUPERFREE
.define __maco_draw_sprite_world_ret 0
maco_draw_sprite_world:
lda.w maco_script_sprites + 0
and.w #$00FF
cmp.w #255
bcs __local_1
sep #$20
inc.w maco_script_sprites + 0
rep #$20
__local_1:
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_2
__local_2:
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
.SECTION ".maco_array_loadtext_0x2" SUPERFREE
.define __maco_array_load_ret 1
maco_array_load:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_4
clc
adc 3 + 1,s
cmp.w #1
bcc +
__local_3:
brl __local_4
+
bra __local_5
__local_4:
lda.w #0
sta.b tcc__r0
bra __local_6
__local_5:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda.l maco_array_cells,x
sta.b tcc__r0
__local_6:
__local_7:
rtl
.ENDS
.SECTION ".maco_array_storetext_0x3" SUPERFREE
.define __maco_array_store_ret 0
maco_array_store:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_11
clc
adc 3 + 1,s
cmp.w #1
bcc +
__local_8:
bra __local_11
+
bra __local_10
__local_9:
bra __local_11
__local_10:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda 9 + 1,s
sta.l maco_array_cells,x
__local_11:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_has_tiledtext_0x4" SUPERFREE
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
bcc __local_12
lda.w #0
sta.b tcc__r0
jmp.w __local_13
__local_12:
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
beq __local_14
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
__local_14:
brl __local_15
+
lda #1
bra +
__local_15:
lda #0
+
and.w #255
sta.b tcc__r0
__local_13:
__local_16:
.ifgr __tccs_{WLA_FILENAME}_has_tiled_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_has_tiled_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_abstext_0x5" SUPERFREE
.define __maco_abs_ret 1
maco_abs:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_17
stz.b tcc__r0
sec
lda.b tcc__r0
sbc 3 + 1,s
sta.b tcc__r0
bra __local_20
__local_17:
lda 3 + 1,s
sta.b tcc__r0
__local_18:
__local_19:
__local_20:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_lengthtext_0x6" SUPERFREE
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
bne __local_22
__local_21:
lda.w #0
bra __local_23
__local_22:
__local_25:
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
beq __local_24
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
inc a
sta -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
bra __local_25
__local_24:
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0
__local_23:
__local_26:
.ifgr __tccs_{WLA_FILENAME}_maco_str_length_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_length_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_copytext_0x7" SUPERFREE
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
bne __local_28
__local_27:
jmp.w __local_29
__local_28:
lda 9 + __maco_str_copy_locals + 1,s
ora 7 + __maco_str_copy_locals + 1,s
bne __local_31
__local_30:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0 + 0
sta 7 + __maco_str_copy_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_copy_locals + 1,s
__local_31:
__local_34:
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
beq __local_32
lda -2 + __maco_str_copy_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_32:
brl __local_33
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
jmp.w __local_34
__local_33:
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
__local_29:
.ifgr __maco_str_copy_locals 0
tsa
clc
adc #__maco_str_copy_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_lentext_0x8" SUPERFREE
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
__local_35:
rtl
.ENDS
.SECTION ".maco_str_findtext_0x9" SUPERFREE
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
bne __local_37
__local_36:
lda.w #0
sta.b tcc__r0
jmp.w __local_38
__local_37:
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_find_locals + 1,s
__local_42:
lda 5 + __maco_str_find_locals + 1,s
ora 3 + __maco_str_find_locals + 1,s
beq __local_39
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
__local_39:
brl __local_40
+
bra __local_41
__local_50:
lda -2 + __maco_str_find_locals + 1,s
inc a
sta -2 + __maco_str_find_locals + 1,s
bra __local_42
__local_41:
stz.b tcc__r0
lda.b tcc__r0
sta -4 + __maco_str_find_locals + 1,s
__local_46:
lda -4 + __maco_str_find_locals + 1,s
sec
sbc -6 + __maco_str_find_locals + 1,s
bvc +
eor #$8000
+
bmi +
jmp.w __local_44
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
__local_43:
brl __local_44
+
__local_47:
lda -4 + __maco_str_find_locals + 1,s
inc a
sta -4 + __maco_str_find_locals + 1,s
jmp.w __local_46
__local_45:
bra __local_47
__local_44:
lda -4 + __maco_str_find_locals + 1,s
cmp -6 + __maco_str_find_locals + 1,s
beq +
jmp.w __local_50
+
lda -2 + __maco_str_find_locals + 1,s
sta.b tcc__r0
bra __local_49
__local_48:
jmp.w __local_50
__local_40:
lda.w #65535
sta.b tcc__r0
__local_38:
__local_49:
__local_51:
.ifgr __maco_str_find_locals 0
tsa
clc
adc #__maco_str_find_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tonumtext_0xa" SUPERFREE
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
bne __local_53
__local_52:
lda.w #0
jmp.w __local_54
__local_53:
__local_58:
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
beq __local_56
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
__local_55:
brl __local_56
+
bra __local_57
__local_56:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_58
__local_57:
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
beq __local_60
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
__local_59:
brl __local_60
+
bra __local_61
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
__local_61:
__local_67:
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
jmp.w __local_63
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
__local_62:
brl __local_63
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
bra __local_66
+
tya
bne __local_65
lda.b tcc__r0
cmp.w #32767
beq ++
bcs +
++
__local_64:
brl __local_66
+
__local_65:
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
__local_66:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_67
__local_63:
lda -6 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_68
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
bra __local_69
__local_68:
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
bra __local_71
__local_69:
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
__local_70:
__local_54:
__local_71:
.ifgr __maco_str_tonum_locals 0
tsa
clc
adc #__maco_str_tonum_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_append_inttext_0xb" SUPERFREE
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
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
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
bmi __local_72
jmp.w __local_73
__local_72:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_74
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
sta -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bra __local_75
__local_74:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_75:
stz.b tcc__r0
lda.b tcc__r0
sta -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_78:
sec
sbc.w #4
bvc +
eor #$8000
+
bmi __local_77
brl __local_76
__local_84:
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
inc a
sta -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bra __local_78
__local_77:
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
asl a
tax
lda.l tccs__FUNC_tccs_{WLA_FILENAME}_maco_str_append_int_powers,x
sta -18 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
lda.w #48
sep #$20
sta -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
rep #$20
__local_80:
lda -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
cmp -18 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bcc __local_79
sec
sbc -18 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
lda -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sta.b tcc__r0
inc.b tcc__r0
sep #$20
lda.b tcc__r0
sta -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
rep #$20
bra __local_80
__local_79:
lda -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #48
bne __local_82
lda -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_81:
brl __local_82
+
jmp.w __local_84
__local_82:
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
lda -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
sep #$20
sta.b [tcc__r0]
rep #$20
lda.w #1
sta -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_83:
jmp.w __local_84
__local_76:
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
lda -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
clc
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
__local_87:
lda -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_85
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
__local_85:
brl __local_86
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
jmp.w __local_87
__local_86:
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
__local_73:
.ifgr __tccs_{WLA_FILENAME}_maco_str_append_int_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_append_int_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tostrtext_0xc" SUPERFREE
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
bne __local_89
__local_88:
bra __local_90
__local_89:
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
__local_90:
.ifgr __maco_str_tostr_locals 0
tsa
clc
adc #__maco_str_tostr_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_subtext_0xd" SUPERFREE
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
bne __local_92
__local_91:
jmp.w __local_93
__local_92:
lda 9 + __maco_str_sub_locals + 1,s
ora 7 + __maco_str_sub_locals + 1,s
bne __local_95
__local_94:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1 + 0
sta 7 + __maco_str_sub_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_sub_locals + 1,s
__local_95:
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
bpl __local_96
stz.b tcc__r0
lda.b tcc__r0
sta 11 + __maco_str_sub_locals + 1,s
__local_96:
lda 11 + __maco_str_sub_locals + 1,s
sec
sbc -2 + __maco_str_sub_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_97
+++
lda -2 + __maco_str_sub_locals + 1,s
sta 11 + __maco_str_sub_locals + 1,s
__local_97:
lda 13 + __maco_str_sub_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_98
stz.b tcc__r0
lda.b tcc__r0
sta 13 + __maco_str_sub_locals + 1,s
__local_98:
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
bpl __local_99
lda 13 + __maco_str_sub_locals + 1,s
sta -4 + __maco_str_sub_locals + 1,s
__local_99:
lda -4 + __maco_str_sub_locals + 1,s
sec
sbc.w #127
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_100
+++
lda.w #127
sta -4 + __maco_str_sub_locals + 1,s
__local_100:
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __maco_str_sub_locals + 1,s
__local_103:
sec
sbc -4 + __maco_str_sub_locals + 1,s
bvc +
eor #$8000
+
bmi __local_102
brl __local_101
__local_104:
lda -6 + __maco_str_sub_locals + 1,s
inc a
sta -6 + __maco_str_sub_locals + 1,s
bra __local_103
__local_102:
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
jmp.w __local_104
__local_101:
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
__local_93:
.ifgr __maco_str_sub_locals 0
tsa
clc
adc #__maco_str_sub_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_splittext_0xe" SUPERFREE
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
bne __local_106
__local_105:
jmp.w __local_107
__local_106:
lda 9 + __maco_str_split_locals + 1,s
ora 7 + __maco_str_split_locals + 1,s
bne __local_109
__local_108:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2 + 0
sta 7 + __maco_str_split_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_split_locals + 1,s
__local_109:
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
bne __local_111
__local_110:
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
jmp.w __local_112
__local_111:
__local_116:
lda -4 + __maco_str_split_locals + 1,s
sec
sbc 15 + __maco_str_split_locals + 1,s
bvc +
eor #$8000
+
bmi +
brl __local_113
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
bpl __local_114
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
bra __local_115
__local_114:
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
jmp.w __local_116
__local_113:
__local_115:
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
bpl __local_117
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
__local_117:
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
__local_107:
__local_112:
.ifgr __maco_str_split_locals 0
tsa
clc
adc #__maco_str_split_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_formattext_0xf" SUPERFREE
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
bne __local_119
__local_118:
jmp.w __local_120
__local_119:
lda 9 + __maco_str_format_locals + 1,s
ora 7 + __maco_str_format_locals + 1,s
bne __local_122
__local_121:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3 + 0
sta 7 + __maco_str_format_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_format_locals + 1,s
__local_122:
__local_136:
__local_137:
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
beq __local_123
lda -2 + __maco_str_format_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_123:
brl __local_124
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
bne __local_126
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
__local_125:
brl __local_126
+
jmp.w __local_127
__local_126:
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
jmp.w __local_131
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
__local_128:
jmp.w __local_131
+
bra __local_130
__local_129:
jmp.w __local_131
__local_127:
__local_130:
lda 15 + __maco_str_format_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_132
lda -4 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_132:
brl __local_133
+
bra __local_134
__local_133:
lda 11 + __maco_str_format_locals + 1,s
bra __local_135
__local_134:
lda 13 + __maco_str_format_locals + 1,s
__local_135:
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
jmp.w __local_136
__local_131:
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
jmp.w __local_137
__local_124:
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
__local_120:
.ifgr __maco_str_format_locals 0
tsa
clc
adc #__maco_str_format_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_xtext_0x10" SUPERFREE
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
bpl __local_138
lda.w #0
sta.b tcc__r0
jmp.w __local_139
__local_138:
jsr.l tccs_{WLA_FILENAME}_has_tiled
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
brl __local_140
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
brl __local_141
+++
bra __local_142
__local_141:
lda.w #640
bra __local_143
__local_142:
lda.w maco_world_width + 0
__local_143:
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
bra __local_146
+++
lda -2 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
bra __local_145
__local_144:
bra __local_146
__local_140:
lda 3 + __maco_clamp_x_locals + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_147
+++
lda.w #320
sta.b tcc__r0
bra __local_148
__local_147:
__local_146:
lda 3 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
__local_139:
__local_145:
__local_148:
__local_149:
.ifgr __maco_clamp_x_locals 0
tsa
clc
adc #__maco_clamp_x_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_ytext_0x11" SUPERFREE
.define __maco_clamp_y_ret 1
maco_clamp_y:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_150
lda.w #0
sta.b tcc__r0
bra __local_151
__local_150:
lda 3 + 1,s
sec
sbc.w #240
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_152
+++
lda.w #240
sta.b tcc__r0
bra __local_153
__local_152:
lda 3 + 1,s
sta.b tcc__r0
__local_151:
__local_153:
__local_154:
rtl
.ENDS
.SECTION ".maco_spawntext_0x12" SUPERFREE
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
__local_157:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_156
brl __local_155
__local_159:
__local_163:
sep #$20
lda -1 + __maco_spawn_locals + 1,s
inc a
sta -1 + __maco_spawn_locals + 1,s
rep #$20
bra __local_157
__local_156:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_158
bra __local_159
__local_158:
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
bmi __local_160
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_pool_count + 0
rep #$20
__local_160:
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
bpl __local_162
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
__local_161:
bra __local_162
jmp.w __local_163
__local_155:
__local_162:
.ifgr __maco_spawn_locals 0
tsa
clc
adc #__maco_spawn_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_collisiontext_0x13" SUPERFREE
.define __maco_collision_ret 1
maco_collision:
.ifgr __maco_collision_locals 0
tsa
sec
sbc #__maco_collision_locals
tas
.endif
lda.w #:maco_type
sta.b tcc__r0h
lda.w #maco_type + 0
sta -20 + __maco_collision_locals + 1,s
lda.b tcc__r0h
sta -18 + __maco_collision_locals + 1,s
lda.w #:maco_active
sta.b tcc__r0h
lda.w #maco_active + 0
sta -24 + __maco_collision_locals + 1,s
lda.b tcc__r0h
sta -22 + __maco_collision_locals + 1,s
lda.w #:maco_p0
sta.b tcc__r0h
lda.w #maco_p0 + 0
sta -28 + __maco_collision_locals + 1,s
lda.b tcc__r0h
sta -26 + __maco_collision_locals + 1,s
lda.w #:maco_p1
sta.b tcc__r0h
lda.w #maco_p1 + 0
sta -32 + __maco_collision_locals + 1,s
lda.b tcc__r0h
sta -30 + __maco_collision_locals + 1,s
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sta -8 + __maco_collision_locals + 1,s
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p1,x
sta -10 + __maco_collision_locals + 1,s
lda.w #0
sep #$20
sta -1 + __maco_collision_locals + 1,s
rep #$20
__local_166:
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
bmi __local_165
brl __local_164
__local_171:
__local_173:
__local_175:
__local_177:
sep #$20
lda -1 + __maco_collision_locals + 1,s
inc a
sta -1 + __maco_collision_locals + 1,s
rep #$20
bra __local_166
__local_165:
lda -18 + __maco_collision_locals + 1,s
sta.b tcc__r0h
lda -20 + __maco_collision_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
lda.b tcc__r0
sta -20 + __maco_collision_locals + 1,s
lda.b [tcc__r1]
and.w #$00FF
sep #$20
sta -2 + __maco_collision_locals + 1,s
rep #$20
lda -22 + __maco_collision_locals + 1,s
sta.b tcc__r0h
lda -24 + __maco_collision_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
lda.b tcc__r0
sta -24 + __maco_collision_locals + 1,s
lda.b [tcc__r1]
and.w #$00FF
sep #$20
sta -3 + __maco_collision_locals + 1,s
rep #$20
lda -26 + __maco_collision_locals + 1,s
sta.b tcc__r0h
lda -28 + __maco_collision_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
inc.b tcc__r0
lda.b tcc__r0
sta -28 + __maco_collision_locals + 1,s
lda.b [tcc__r1]
sta -12 + __maco_collision_locals + 1,s
lda -30 + __maco_collision_locals + 1,s
sta.b tcc__r0h
lda -32 + __maco_collision_locals + 1,s
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
sta.b tcc__r1h
inc.b tcc__r0
inc.b tcc__r0
lda.b tcc__r0
sta -32 + __maco_collision_locals + 1,s
lda.b [tcc__r1]
sta -14 + __maco_collision_locals + 1,s
lda -2 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 4 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq +
jmp.w __local_171
+
lda -3 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_168
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_167:
__local_168:
jmp.w __local_171
+
bra __local_170
__local_169:
jmp.w __local_171
__local_170:
lda -8 + __maco_collision_locals + 1,s
sec
sbc -12 + __maco_collision_locals + 1,s
sta -6 + __maco_collision_locals + 1,s
clc
adc.w #13
cmp.w #27
bcc __local_172
jmp.w __local_173
__local_172:
lda -10 + __maco_collision_locals + 1,s
sec
sbc -14 + __maco_collision_locals + 1,s
sta -6 + __maco_collision_locals + 1,s
clc
adc.w #13
cmp.w #27
bcc __local_174
jmp.w __local_175
__local_174:
lda.w #1
sta.b tcc__r0
bra __local_176
jmp.w __local_177
__local_164:
lda.w #0
sta.b tcc__r0
__local_176:
__local_178:
.ifgr __maco_collision_locals 0
tsa
clc
adc #__maco_collision_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_typetext_0x14" SUPERFREE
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
bra __local_181
+
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_179:
bra __local_181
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
__local_180:
brl __local_181
+
lda #1
bra +
__local_181:
lda #0
+
sep #$20
sta -2 + __maco_destroy_type_locals + 1,s
rep #$20
lda.w #0
sep #$20
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
__local_184:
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
bmi __local_183
brl __local_182
__local_186:
sep #$20
lda -1 + __maco_destroy_type_locals + 1,s
inc a
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
bra __local_184
__local_183:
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
bne __local_186
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_185:
bra __local_186
__local_182:
lda -2 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_187:
.ifgr __maco_destroy_type_locals 0
tsa
clc
adc #__maco_destroy_type_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_alltext_0x15" SUPERFREE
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
__local_190:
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
bmi __local_189
brl __local_188
__local_191:
sep #$20
lda -1 + __maco_destroy_all_locals + 1,s
inc a
sta -1 + __maco_destroy_all_locals + 1,s
rep #$20
bra __local_190
__local_189:
lda -1 + __maco_destroy_all_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
bra __local_191
__local_188:
.ifgr __maco_destroy_all_locals 0
tsa
clc
adc #__maco_destroy_all_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clear_scenetext_0x16" SUPERFREE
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
brl __local_192
+++
lda.w #32
sep #$20
sta -2 + __maco_clear_scene_locals + 1,s
rep #$20
__local_192:
lda.w #0
sep #$20
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
__local_195:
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
bmi __local_194
brl __local_193
__local_197:
sep #$20
lda -1 + __maco_clear_scene_locals + 1,s
inc a
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
bra __local_195
__local_194:
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq __local_197
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_196:
bra __local_197
__local_193:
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
.SECTION ".maco_draw_backgroundtext_0x17" SUPERFREE
.define __maco_draw_background_ret 0
maco_draw_background:
lda 4 + 1,s
and.w #$00FF
cmp.w #4
bcc __local_198
jmp.w __local_199
__local_198:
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
brl __local_200
+++
lda 4 + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_background_count + 0
rep #$20
__local_200:
lda 4 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_202
__local_201:
lda 3 + 1,s
and.w #$00FF
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_202:
__local_199:
rtl
.ENDS
.SECTION ".maco_clear_backgroundtext_0x18" SUPERFREE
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
__local_205:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_204
brl __local_203
__local_206:
sep #$20
lda -1 + __maco_clear_background_locals + 1,s
inc a
sta -1 + __maco_clear_background_locals + 1,s
rep #$20
bra __local_205
__local_204:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
bra __local_206
__local_203:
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
.SECTION ".maco_set_tilemaptext_0x19" SUPERFREE
.define __maco_set_tilemap_ret 0
maco_set_tilemap:
lda 3 + 1,s
and.w #$00FF
cmp.w #2
bcs __local_208
__local_207:
lda.w #0
sep #$20
lda 3 + 1,s
sta.w maco_platform_level + 0
rep #$20
lda.w #1
sep #$20
sta.w maco_tilemap_enabled + 0
rep #$20
__local_208:
rtl
.ENDS
.SECTION ".maco_load_resourcetext_0x1a" SUPERFREE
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
bpl __local_210
__local_209:
lda 3 + 1,s
and.w #$00FF
tax
lda.w #1
sep #$20
sta.l maco_res,x
rep #$20
__local_210:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_change_leveltext_0x1b" SUPERFREE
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
bcc __local_211
lda.w #0
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_211:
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
__local_214:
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
bmi __local_213
brl __local_212
__local_218:
__local_225:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_214
__local_213:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_215
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_215:
bra __local_218
+
bra __local_217
__local_216:
bra __local_218
__local_217:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_219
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
bne __local_221
__local_220:
lda.w #1
bra __local_222
__local_221:
lda.w #65535
__local_222:
sta.b [tcc__r1]
jmp.w __local_225
__local_219:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_225
+
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_224:
__local_223:
jmp.w __local_225
__local_212:
lda.w #0
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_228:
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sec
sbc.w #3
bvc +
eor #$8000
+
bmi __local_227
brl __local_226
__local_229:
sep #$20
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_228
__local_227:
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
jmp.w __local_229
__local_226:
.ifgr __tccs_{WLA_FILENAME}_change_level_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_change_level_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_platform_physicstext_0x1c" SUPERFREE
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
brl __local_230
+++
bra __local_231
__local_230:
lda.w #640
bra __local_232
__local_231:
lda.w maco_world_width + 0
__local_232:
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
sbc -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_236
+++
lda -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_236:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_238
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
__local_237:
brl __local_238
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_238:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
bvc +
eor #$8000
+
bpl __local_240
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
__local_239:
brl __local_240
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_240:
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
brl __local_241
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
bne __local_243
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
__local_242:
brl __local_243
+
bra __local_244
__local_243:
lda.w #65526
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_241:
__local_244:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_245
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_245:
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
brl __local_246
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
bne __local_248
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
__local_247:
brl __local_248
+
bra __local_249
__local_248:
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
jmp.w __local_250
__local_246:
__local_249:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl +
brl __local_251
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
bne __local_253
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
__local_252:
brl __local_253
+
bra __local_254
__local_253:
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
__local_251:
__local_254:
__local_250:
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
brl __local_255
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
__local_255:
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
bmi __local_256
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
__local_256:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
__local_259:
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
bmi __local_258
brl __local_257
__local_263:
__local_271:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
bra __local_259
__local_258:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_260
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_260:
bra __local_263
+
bra __local_262
__local_261:
bra __local_263
__local_262:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_264
+
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p4,x
sta -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_266
__local_265:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p4,x
__local_266:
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
bpl __local_267
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta.l maco_p4,x
__local_267:
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #600
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_271
+++
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #65535
sta.l maco_p4,x
__local_268:
jmp.w __local_271
__local_264:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_271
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
__local_270:
__local_269:
jmp.w __local_271
__local_257:
.ifgr __tccs_{WLA_FILENAME}_platform_physics_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_platform_physics_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_find_playertext_0x1d" SUPERFREE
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
__local_274:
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
bmi __local_273
brl __local_272
__local_279:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
rep #$20
bra __local_274
__local_273:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_276
__local_275:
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
__local_276:
bra __local_279
+
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
bra __local_278
__local_277:
jmp.w __local_279
__local_272:
lda.w #255
sta.b tcc__r0
__local_278:
__local_280:
.ifgr __tccs_{WLA_FILENAME}_find_player_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_find_player_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_step_frametext_0x1e" SUPERFREE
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
__local_284:
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_281
lda.w maco_pool_count + 0
and.w #$00FF
dec a
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_283
__local_282:
sep #$20
dec.w maco_pool_count + 0
rep #$20
bra __local_284
__local_281:
__local_283:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_285
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_285:
brl __local_286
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
__local_286:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
__local_289:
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
bmi __local_288
brl __local_287
__local_292:
__local_300:
__local_301:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
bra __local_289
__local_288:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_291
__local_290:
bra __local_292
__local_291:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_297
+
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_293:
jmp.w __local_297
+
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_294:
bra __local_297
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_295:
bra __local_297
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_296:
brl __local_297
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_299
__local_298:
jmp.w __local_300
__local_297:
__local_299:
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
jmp.w __local_301
__local_287:
.ifgr __tccs_{WLA_FILENAME}_step_frame_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_step_frame_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_active_counttext_0x1f" SUPERFREE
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
__local_304:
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
bmi __local_303
brl __local_302
__local_306:
sep #$20
lda -1 + __maco_active_count_locals + 1,s
inc a
sta -1 + __maco_active_count_locals + 1,s
rep #$20
bra __local_304
__local_303:
lda -1 + __maco_active_count_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_305
sep #$20
lda -2 + __maco_active_count_locals + 1,s
inc a
sta -2 + __maco_active_count_locals + 1,s
rep #$20
__local_305:
bra __local_306
__local_302:
lda -2 + __maco_active_count_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_307:
.ifgr __maco_active_count_locals 0
tsa
clc
adc #__maco_active_count_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_sprite_limittext_0x20" SUPERFREE
.define __maco_sprite_limit_ret 1
maco_sprite_limit:
lda.w #32
sta.b tcc__r0
__local_308:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_render_frametext_0x21" SUPERFREE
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
brl __local_309
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
sta.b tcc__r0
cmp #255
beq __local_312
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_311
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_310:
__local_311:
brl __local_312
+
bra __local_313
__local_312:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
__local_313:
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
brl __local_314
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
bpl __local_315
stz.b tcc__r0
lda.b tcc__r0
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_315:
lda.w maco_world_width + 0
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_316
+++
bra __local_317
__local_316:
lda.w #640
bra __local_318
__local_317:
lda.w maco_world_width + 0
__local_318:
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
brl __local_319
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
brl __local_320
+++
bra __local_321
__local_320:
lda.w #640
bra __local_322
__local_321:
lda.w maco_world_width + 0
__local_322:
sec
sbc.w #320
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_319:
__local_314:
__local_309:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
__local_325:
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
bmi __local_324
brl __local_323
__local_328:
__local_332:
__local_336:
__local_346:
__local_348:
__local_351:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
bra __local_325
__local_324:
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
bne __local_327
__local_326:
jmp.w __local_328
__local_327:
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
jmp.w __local_332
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
__local_329:
jmp.w __local_332
+++
bra __local_331
__local_330:
jmp.w __local_332
__local_331:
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
beq __local_333
lda -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
dec a
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_335
__local_333:
__local_334:
jmp.w __local_336
__local_335:
lda -14 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_338
__local_337:
__local_338:
__local_339:
lda -16 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
sta -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_340
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_340:
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
jmp.w __local_344
+
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #352
beq +++
bvc +
eor #$8000
+
bmi +++
__local_341:
bra __local_344
+++
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
__local_342:
bra __local_344
+
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #272
beq +++
bvc +
eor #$8000
+
bmi +++
__local_343:
brl __local_344
+++
bra __local_345
__local_344:
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_346
__local_345:
lda -4 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_347
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_348
__local_347:
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_349
lda -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
cmp.w #2
beq +++
bcc +++
__local_349:
brl __local_350
+++
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #8
sta -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_350:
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
jmp.w __local_351
__local_323:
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
.SECTION ".maco_background_ready_layertext_0x22" SUPERFREE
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
bcc __local_352
lda.w #0
sta.b tcc__r0
jmp.w __local_353
__local_352:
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
beq __local_355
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
__local_354:
brl __local_355
+++
bra __local_356
__local_355:
lda.w #0
sta.b tcc__r0
jmp.w __local_357
__local_356:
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
beq __local_358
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
__local_358:
brl __local_359
+
lda #1
bra +
__local_359:
lda #0
+
and.w #255
sta.b tcc__r0
__local_353:
__local_357:
__local_360:
.ifgr __maco_background_ready_layer_locals 0
tsa
clc
adc #__maco_background_ready_layer_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_background_readytext_0x23" SUPERFREE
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
__local_361:
rtl
.ENDS
.SECTION ".maco_native_starttext_0x24" SUPERFREE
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
__local_364:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_363
brl __local_362
__local_365:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_364
__local_363:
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
bra __local_365
__local_362:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_native_start_locals + 1,s
__local_368:
cmp.w #1
bcc __local_367
brl __local_366
__local_369:
lda -4 + __maco_native_start_locals + 1,s
inc a
sta -4 + __maco_native_start_locals + 1,s
bra __local_368
__local_367:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_array_cells,x
bra __local_369
__local_366:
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
__local_372:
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
bmi __local_371
brl __local_370
__local_374:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_372
__local_371:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_373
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
__local_373:
bra __local_374
__local_370:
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
.SECTION ".maco_native_frametext_0x25" SUPERFREE
.define __maco_native_frame_ret 0
maco_native_frame:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
rtl
.ENDS
.SECTION ".maco_runtext_0x26" SUPERFREE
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
__local_377:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_376
brl __local_375
__local_378:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_377
__local_376:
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
bra __local_378
__local_375:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_run_locals + 1,s
__local_381:
cmp.w #1
bcc __local_380
brl __local_379
__local_382:
lda -4 + __maco_run_locals + 1,s
inc a
sta -4 + __maco_run_locals + 1,s
bra __local_381
__local_380:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_array_cells,x
bra __local_382
__local_379:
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
__local_385:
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
bmi __local_384
brl __local_383
__local_387:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_385
__local_384:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_386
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
__local_386:
bra __local_387
__local_383:
jsr.l plat_begin_frame
jsr.l maco_event_world
__local_388:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
bra __local_388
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
tccs__FUNC_tccs_{WLA_FILENAME}_maco_str_append_int_powers dsb 8
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.db $be,$0,$a4,$1,$a0,$0,$ae,$1
.db $70,$0,$c8,$0,$2c,$1,$88,$0,$8,$2,$c8,$0,$60,$0,$c8,$0,$0,$1,$78,$0,$f4,$1,$88,$0
.db $10,$27,$e8,$3,$64,$0,$a,$0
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
maco_array_cells dsb 2
maco_world_width dsb 2
.ENDS
