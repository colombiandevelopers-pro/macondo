.include "hdr.asm"
.accu 16
.index 16
.16bit
.BASE $80
.define __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals 1
.define __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals 6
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
.define __maco_random_range_locals 2
.define __tccs_{WLA_FILENAME}_change_level_locals 12
.define __tccs_{WLA_FILENAME}_platform_physics_locals 16
.define __tccs_{WLA_FILENAME}_find_player_locals 1
.define __tccs_{WLA_FILENAME}_step_frame_locals 2
.define __maco_active_count_locals 2
.define __tccs_{WLA_FILENAME}_render_frame_locals 48
.define __maco_background_ready_layer_locals 2
.define __maco_native_start_locals 4
.define __maco_run_locals 4
.SECTION ".tccs_{WLA_FILENAME}_maco_queue_script_spritetext_0x0" SUPERFREE
.define __tccs_{WLA_FILENAME}_maco_queue_script_sprite_ret 0
tccs_{WLA_FILENAME}_maco_queue_script_sprite:
.ifgr __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals
tas
.endif
lda.w maco_script_sprites + 0
and.w #$00FF
cmp.w #255
bcs __local_0
sep #$20
inc.w maco_script_sprites + 0
rep #$20
__local_0:
lda.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
and.w #$00FF
cmp.w #64
bcs +
brl __local_1
+
lda 9 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_2
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_2:
+
__local_3:
lda.w #0
sep #$20
lda 8 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
pha
rep #$20
lda 7 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
pha
lda 7 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
pha
lda.w #0
sep #$20
lda 8 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
pha
rep #$20
jsr.l plat_draw_sprite
tsa
clc
adc #6
tas
jmp.w __local_4
__local_1:
lda.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
and.w #$00FF
sta.b tcc__r0
sta.b tcc__r1
lda.b tcc__r0h
inc.b tcc__r0
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
lda.b tcc__r1
sta -1 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
rep #$20
lda -1 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
lda 3 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
sta.l tccs_{WLA_FILENAME}_maco_script_graph,x
rep #$20
lda -1 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
lda 8 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
sta.l tccs_{WLA_FILENAME}_maco_script_flip,x
rep #$20
lda -1 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
lda 9 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
sta.l tccs_{WLA_FILENAME}_maco_script_is_world,x
rep #$20
lda -1 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
and.w #$00FF
asl a
tax
lda 4 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
sta.l tccs_{WLA_FILENAME}_maco_script_x,x
lda -1 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
and.w #$00FF
asl a
sta.b tcc__r0
lda.w #tccs_{WLA_FILENAME}_maco_script_y + 0
ldx.b tcc__r0
clc
adc.b tcc__r0
lda 6 + __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals + 1,s
sta.l tccs_{WLA_FILENAME}_maco_script_y,x
__local_4:
.ifgr __tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_queue_script_sprite_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_draw_spritetext_0x1" SUPERFREE
.define __maco_draw_sprite_ret 0
maco_draw_sprite:
sep #$20
lda #0
pha
rep #$20
lda.w #0
sep #$20
lda 9 + 1,s
pha
rep #$20
lda 8 + 1,s
pha
lda 8 + 1,s
pha
lda.w #0
sep #$20
lda 9 + 1,s
pha
rep #$20
jsr.l tccs_{WLA_FILENAME}_maco_queue_script_sprite
tsa
clc
adc #7
tas
rtl
.ENDS
.SECTION ".maco_draw_sprite_worldtext_0x2" SUPERFREE
.define __maco_draw_sprite_world_ret 0
maco_draw_sprite_world:
sep #$20
lda #1
pha
rep #$20
lda.w #0
sep #$20
lda 9 + 1,s
pha
rep #$20
lda 8 + 1,s
pha
lda 8 + 1,s
pha
lda.w #0
sep #$20
lda 9 + 1,s
pha
rep #$20
jsr.l tccs_{WLA_FILENAME}_maco_queue_script_sprite
tsa
clc
adc #7
tas
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_flush_script_spritestext_0x3" SUPERFREE
.define __tccs_{WLA_FILENAME}_maco_flush_script_sprites_ret 0
tccs_{WLA_FILENAME}_maco_flush_script_sprites:
.ifgr __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals 0
tsa
sec
sbc #__tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals
tas
.endif
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
rep #$20
__local_7:
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
sec
sbc.b tcc__r1
bvc +
eor #$8000
+
bmi __local_6
brl __local_5
__local_10:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
rep #$20
bra __local_7
__local_6:
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
asl a
tax
lda.l tccs_{WLA_FILENAME}_maco_script_x,x
sta -4 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
asl a
tax
lda.l tccs_{WLA_FILENAME}_maco_script_y,x
sta -6 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
tax
lda.l tccs_{WLA_FILENAME}_maco_script_is_world,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_8
lda 5 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_8:
brl __local_9
+
lda -4 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
sec
sbc 3 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
sta -4 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
__local_9:
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
tax
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.w #:tccs_{WLA_FILENAME}_maco_script_flip
sta.b tcc__r2h
lda.w #tccs_{WLA_FILENAME}_maco_script_flip + 0
clc
adc.b tcc__r0
sta.b tcc__r2
lda.w #0
sep #$20
lda.b [tcc__r2]
pha
rep #$20
lda -5 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
pha
lda -1 + __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals + 1,s
pha
lda.w #0
sep #$20
lda.l tccs_{WLA_FILENAME}_maco_script_graph,x
pha
rep #$20
jsr.l plat_draw_sprite
tsa
clc
adc #6
tas
jmp.w __local_10
__local_5:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
rep #$20
.ifgr __tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_flush_script_sprites_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_array_loadtext_0x4" SUPERFREE
.define __maco_array_load_ret 1
maco_array_load:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_12
clc
adc 3 + 1,s
cmp.w #57
bcc +
__local_11:
brl __local_12
+
bra __local_13
__local_12:
lda.w #0
sta.b tcc__r0
bra __local_14
__local_13:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda.l maco_array_cells,x
sta.b tcc__r0
__local_14:
__local_15:
rtl
.ENDS
.SECTION ".maco_array_storetext_0x5" SUPERFREE
.define __maco_array_store_ret 0
maco_array_store:
lda 7 + 1,s
cmp 5 + 1,s
bcs __local_19
clc
adc 3 + 1,s
cmp.w #57
bcc +
__local_16:
bra __local_19
+
bra __local_18
__local_17:
bra __local_19
__local_18:
lda 7 + 1,s
clc
adc 3 + 1,s
asl a
tax
lda 9 + 1,s
sta.l maco_array_cells,x
__local_19:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_has_tiledtext_0x6" SUPERFREE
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
bcc __local_20
lda.w #0
sta.b tcc__r0
jmp.w __local_21
__local_20:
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
beq __local_22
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
__local_22:
brl __local_23
+
lda #1
bra +
__local_23:
lda #0
+
and.w #255
sta.b tcc__r0
__local_21:
__local_24:
.ifgr __tccs_{WLA_FILENAME}_has_tiled_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_has_tiled_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamptext_0x7" SUPERFREE
.define __maco_clamp_ret 1
maco_clamp:
lda 3 + 1,s
sta.b tcc__r0
sec
sbc 5 + 1,s
bvc +
eor #$8000
+
bpl __local_25
lda 5 + 1,s
sta.b tcc__r0
bra __local_26
__local_25:
lda.b tcc__r0
sec
sbc 7 + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_30
+++
bra __local_28
__local_27:
bra __local_30
__local_28:
lda 7 + 1,s
sta.b tcc__r0
__local_29:
__local_26:
__local_30:
rtl
.ENDS
.SECTION ".maco_abstext_0x8" SUPERFREE
.define __maco_abs_ret 1
maco_abs:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_31
stz.b tcc__r0
sec
lda.b tcc__r0
sbc 3 + 1,s
sta.b tcc__r0
bra __local_34
__local_31:
lda 3 + 1,s
sta.b tcc__r0
__local_32:
__local_33:
__local_34:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_lengthtext_0x9" SUPERFREE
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
bne __local_36
__local_35:
lda.w #0
bra __local_37
__local_36:
__local_39:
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
beq __local_38
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
inc a
sta -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
bra __local_39
__local_38:
lda -2 + __tccs_{WLA_FILENAME}_maco_str_length_locals + 1,s
sta.b tcc__r0
__local_37:
__local_40:
.ifgr __tccs_{WLA_FILENAME}_maco_str_length_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_length_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_copytext_0xa" SUPERFREE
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
bne __local_42
__local_41:
jmp.w __local_43
__local_42:
lda 9 + __maco_str_copy_locals + 1,s
ora 7 + __maco_str_copy_locals + 1,s
bne __local_45
__local_44:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}0 + 0
sta 7 + __maco_str_copy_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_copy_locals + 1,s
__local_45:
__local_48:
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
beq __local_46
lda -2 + __maco_str_copy_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_46:
brl __local_47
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
jmp.w __local_48
__local_47:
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
__local_43:
.ifgr __maco_str_copy_locals 0
tsa
clc
adc #__maco_str_copy_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_lentext_0xb" SUPERFREE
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
__local_49:
rtl
.ENDS
.SECTION ".maco_str_findtext_0xc" SUPERFREE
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
bne __local_51
__local_50:
lda.w #0
sta.b tcc__r0
jmp.w __local_52
__local_51:
stz.b tcc__r0
lda.b tcc__r0
sta -2 + __maco_str_find_locals + 1,s
__local_56:
lda 5 + __maco_str_find_locals + 1,s
ora 3 + __maco_str_find_locals + 1,s
beq __local_53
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
__local_53:
brl __local_54
+
bra __local_55
__local_64:
lda -2 + __maco_str_find_locals + 1,s
inc a
sta -2 + __maco_str_find_locals + 1,s
bra __local_56
__local_55:
stz.b tcc__r0
lda.b tcc__r0
sta -4 + __maco_str_find_locals + 1,s
__local_60:
lda -4 + __maco_str_find_locals + 1,s
sec
sbc -6 + __maco_str_find_locals + 1,s
bvc +
eor #$8000
+
bmi +
jmp.w __local_58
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
__local_57:
brl __local_58
+
__local_61:
lda -4 + __maco_str_find_locals + 1,s
inc a
sta -4 + __maco_str_find_locals + 1,s
jmp.w __local_60
__local_59:
bra __local_61
__local_58:
lda -4 + __maco_str_find_locals + 1,s
cmp -6 + __maco_str_find_locals + 1,s
beq +
jmp.w __local_64
+
lda -2 + __maco_str_find_locals + 1,s
sta.b tcc__r0
bra __local_63
__local_62:
jmp.w __local_64
__local_54:
lda.w #65535
sta.b tcc__r0
__local_52:
__local_63:
__local_65:
.ifgr __maco_str_find_locals 0
tsa
clc
adc #__maco_str_find_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tonumtext_0xd" SUPERFREE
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
bne __local_67
__local_66:
lda.w #0
jmp.w __local_68
__local_67:
__local_72:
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
beq __local_70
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
__local_69:
brl __local_70
+
bra __local_71
__local_70:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_72
__local_71:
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
cmp #45
bne +
__local_73:
brl __local_74
+
bra __local_75
__local_74:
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
__local_75:
__local_81:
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
jmp.w __local_77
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
__local_76:
brl __local_77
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
bra __local_80
+
tya
bne __local_79
lda.b tcc__r0
cmp.w #32767
beq ++
bcs +
++
__local_78:
brl __local_80
+
__local_79:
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
__local_80:
lda 3 + __maco_str_tonum_locals + 1,s
inc a
sta 3 + __maco_str_tonum_locals + 1,s
jmp.w __local_81
__local_77:
lda -6 + __maco_str_tonum_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_82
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
bra __local_83
__local_82:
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
bra __local_85
__local_83:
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
__local_84:
__local_68:
__local_85:
.ifgr __maco_str_tonum_locals 0
tsa
clc
adc #__maco_str_tonum_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_maco_str_append_inttext_0xe" SUPERFREE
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
bmi __local_86
jmp.w __local_87
__local_86:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_88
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
bra __local_89
__local_88:
lda 11 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_89:
stz.b tcc__r0
lda.b tcc__r0
sta -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_92:
sec
sbc.w #4
bvc +
eor #$8000
+
bmi __local_91
brl __local_90
__local_98:
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
inc a
sta -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bra __local_92
__local_91:
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
asl a
tax
lda.l tccs__FUNC_tccs_{WLA_FILENAME}_maco_str_append_int_powers,x
sta -18 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
lda.w #48
sep #$20
sta -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
rep #$20
__local_94:
lda -16 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
cmp -18 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bcc __local_93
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
bra __local_94
__local_93:
lda -19 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
and.w #$00FF
xba
xba
bpl +
ora.w #$ff00
+
cmp #48
bne __local_96
lda -12 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_95:
brl __local_96
+
jmp.w __local_98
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
__local_97:
jmp.w __local_98
__local_90:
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
stz.b tcc__r0
lda.b tcc__r0
sta -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
__local_102:
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
sec
sbc -10 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bvc +
eor #$8000
+
bmi +
jmp.w __local_100
+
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
__local_99:
brl __local_100
+
bra __local_101
__local_103:
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
inc a
sta -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
bra __local_102
__local_101:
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
stz.b tcc__r1h
tsa
clc
adc #(-7 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1)
sta.b tcc__r1
lda -14 + __tccs_{WLA_FILENAME}_maco_str_append_int_locals + 1,s
clc
adc.b tcc__r1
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
jmp.w __local_103
__local_100:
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
__local_87:
.ifgr __tccs_{WLA_FILENAME}_maco_str_append_int_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_maco_str_append_int_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_tostrtext_0xf" SUPERFREE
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
bne __local_105
__local_104:
bra __local_106
__local_105:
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
__local_106:
.ifgr __maco_str_tostr_locals 0
tsa
clc
adc #__maco_str_tostr_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_subtext_0x10" SUPERFREE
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
bne __local_108
__local_107:
jmp.w __local_109
__local_108:
lda 9 + __maco_str_sub_locals + 1,s
ora 7 + __maco_str_sub_locals + 1,s
bne __local_111
__local_110:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}1 + 0
sta 7 + __maco_str_sub_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_sub_locals + 1,s
__local_111:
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
bpl __local_112
stz.b tcc__r0
lda.b tcc__r0
sta 11 + __maco_str_sub_locals + 1,s
__local_112:
lda 11 + __maco_str_sub_locals + 1,s
sec
sbc -2 + __maco_str_sub_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_113
+++
lda -2 + __maco_str_sub_locals + 1,s
sta 11 + __maco_str_sub_locals + 1,s
__local_113:
lda 13 + __maco_str_sub_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_114
stz.b tcc__r0
lda.b tcc__r0
sta 13 + __maco_str_sub_locals + 1,s
__local_114:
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
bpl __local_115
lda 13 + __maco_str_sub_locals + 1,s
sta -4 + __maco_str_sub_locals + 1,s
__local_115:
lda -4 + __maco_str_sub_locals + 1,s
sec
sbc.w #127
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_116
+++
lda.w #127
sta -4 + __maco_str_sub_locals + 1,s
__local_116:
stz.b tcc__r0
lda.b tcc__r0
sta -6 + __maco_str_sub_locals + 1,s
__local_119:
sec
sbc -4 + __maco_str_sub_locals + 1,s
bvc +
eor #$8000
+
bmi __local_118
brl __local_117
__local_120:
lda -6 + __maco_str_sub_locals + 1,s
inc a
sta -6 + __maco_str_sub_locals + 1,s
bra __local_119
__local_118:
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
jmp.w __local_120
__local_117:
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
__local_109:
.ifgr __maco_str_sub_locals 0
tsa
clc
adc #__maco_str_sub_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_splittext_0x11" SUPERFREE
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
bne __local_122
__local_121:
jmp.w __local_123
__local_122:
lda 9 + __maco_str_split_locals + 1,s
ora 7 + __maco_str_split_locals + 1,s
bne __local_125
__local_124:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}2 + 0
sta 7 + __maco_str_split_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_split_locals + 1,s
__local_125:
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
bne __local_127
__local_126:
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
jmp.w __local_128
__local_127:
__local_132:
lda -4 + __maco_str_split_locals + 1,s
sec
sbc 15 + __maco_str_split_locals + 1,s
bvc +
eor #$8000
+
bmi +
brl __local_129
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
bpl __local_130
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
bra __local_131
__local_130:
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
jmp.w __local_132
__local_129:
__local_131:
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
bpl __local_133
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
__local_133:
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
__local_123:
__local_128:
.ifgr __maco_str_split_locals 0
tsa
clc
adc #__maco_str_split_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_str_formattext_0x12" SUPERFREE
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
bne __local_135
__local_134:
jmp.w __local_136
__local_135:
lda 9 + __maco_str_format_locals + 1,s
ora 7 + __maco_str_format_locals + 1,s
bne __local_138
__local_137:
lda.w #:tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3
sta.b tcc__r0h
lda.w #tccs_{WLA_FILENAME}_L.{WLA_FILENAME}3 + 0
sta 7 + __maco_str_format_locals + 1,s
lda.b tcc__r0h
sta 9 + __maco_str_format_locals + 1,s
__local_138:
__local_152:
__local_153:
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
beq __local_139
lda -2 + __maco_str_format_locals + 1,s
sec
sbc.w #127
bvc +
eor #$8000
+
bmi +
__local_139:
brl __local_140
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
bne __local_142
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
__local_141:
brl __local_142
+
jmp.w __local_143
__local_142:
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
jmp.w __local_147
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
__local_144:
jmp.w __local_147
+
bra __local_146
__local_145:
jmp.w __local_147
__local_143:
__local_146:
lda 15 + __maco_str_format_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_148
lda -4 + __maco_str_format_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_148:
brl __local_149
+
bra __local_150
__local_149:
lda 11 + __maco_str_format_locals + 1,s
bra __local_151
__local_150:
lda 13 + __maco_str_format_locals + 1,s
__local_151:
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
jmp.w __local_152
__local_147:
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
jmp.w __local_153
__local_140:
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
__local_136:
.ifgr __maco_str_format_locals 0
tsa
clc
adc #__maco_str_format_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_xtext_0x13" SUPERFREE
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
bpl __local_154
lda.w #0
sta.b tcc__r0
jmp.w __local_155
__local_154:
jsr.l tccs_{WLA_FILENAME}_has_tiled
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
brl __local_156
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
brl __local_157
+++
bra __local_158
__local_157:
lda.w #640
bra __local_159
__local_158:
lda.w maco_world_width + 0
__local_159:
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
bra __local_162
+++
lda -2 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
bra __local_161
__local_160:
bra __local_162
__local_156:
lda 3 + __maco_clamp_x_locals + 1,s
sec
sbc.w #320
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_163
+++
lda.w #320
sta.b tcc__r0
bra __local_164
__local_163:
__local_162:
lda 3 + __maco_clamp_x_locals + 1,s
sta.b tcc__r0
__local_155:
__local_161:
__local_164:
__local_165:
.ifgr __maco_clamp_x_locals 0
tsa
clc
adc #__maco_clamp_x_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clamp_ytext_0x14" SUPERFREE
.define __maco_clamp_y_ret 1
maco_clamp_y:
lda 3 + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_166
lda.w #0
sta.b tcc__r0
bra __local_167
__local_166:
lda 3 + 1,s
sec
sbc.w #240
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_168
+++
lda.w #240
sta.b tcc__r0
bra __local_169
__local_168:
lda 3 + 1,s
sta.b tcc__r0
__local_167:
__local_169:
__local_170:
rtl
.ENDS
.SECTION ".maco_spawntext_0x15" SUPERFREE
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
__local_173:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_172
brl __local_171
__local_175:
__local_179:
sep #$20
lda -1 + __maco_spawn_locals + 1,s
inc a
sta -1 + __maco_spawn_locals + 1,s
rep #$20
bra __local_173
__local_172:
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_174
bra __local_175
__local_174:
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
bmi __local_176
lda -1 + __maco_spawn_locals + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_pool_count + 0
rep #$20
__local_176:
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
bpl __local_178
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
__local_177:
bra __local_178
jmp.w __local_179
__local_171:
__local_178:
.ifgr __maco_spawn_locals 0
tsa
clc
adc #__maco_spawn_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_collisiontext_0x16" SUPERFREE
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
__local_182:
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
bmi __local_181
brl __local_180
__local_187:
__local_189:
__local_191:
__local_193:
sep #$20
lda -1 + __maco_collision_locals + 1,s
inc a
sta -1 + __maco_collision_locals + 1,s
rep #$20
bra __local_182
__local_181:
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
jmp.w __local_187
+
lda -3 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_184
lda -1 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_collision_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_183:
__local_184:
jmp.w __local_187
+
bra __local_186
__local_185:
jmp.w __local_187
__local_186:
lda -8 + __maco_collision_locals + 1,s
sec
sbc -12 + __maco_collision_locals + 1,s
sta -6 + __maco_collision_locals + 1,s
clc
adc.w #13
cmp.w #27
bcc __local_188
jmp.w __local_189
__local_188:
lda -10 + __maco_collision_locals + 1,s
sec
sbc -14 + __maco_collision_locals + 1,s
sta -6 + __maco_collision_locals + 1,s
clc
adc.w #13
cmp.w #27
bcc __local_190
jmp.w __local_191
__local_190:
lda.w #1
sta.b tcc__r0
bra __local_192
jmp.w __local_193
__local_180:
lda.w #0
sta.b tcc__r0
__local_192:
__local_194:
.ifgr __maco_collision_locals 0
tsa
clc
adc #__maco_collision_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_typetext_0x17" SUPERFREE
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
bra __local_197
+
lda 4 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_195:
bra __local_197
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
__local_196:
brl __local_197
+
lda #1
bra +
__local_197:
lda #0
+
sep #$20
sta -2 + __maco_destroy_type_locals + 1,s
rep #$20
lda.w #0
sep #$20
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
__local_200:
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
bmi __local_199
brl __local_198
__local_202:
sep #$20
lda -1 + __maco_destroy_type_locals + 1,s
inc a
sta -1 + __maco_destroy_type_locals + 1,s
rep #$20
bra __local_200
__local_199:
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
bne __local_202
lda -1 + __maco_destroy_type_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_201:
bra __local_202
__local_198:
lda -2 + __maco_destroy_type_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_203:
.ifgr __maco_destroy_type_locals 0
tsa
clc
adc #__maco_destroy_type_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_destroy_alltext_0x18" SUPERFREE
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
__local_206:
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
bmi __local_205
brl __local_204
__local_207:
sep #$20
lda -1 + __maco_destroy_all_locals + 1,s
inc a
sta -1 + __maco_destroy_all_locals + 1,s
rep #$20
bra __local_206
__local_205:
lda -1 + __maco_destroy_all_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
bra __local_207
__local_204:
.ifgr __maco_destroy_all_locals 0
tsa
clc
adc #__maco_destroy_all_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_clear_scenetext_0x19" SUPERFREE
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
brl __local_208
+++
lda.w #32
sep #$20
sta -2 + __maco_clear_scene_locals + 1,s
rep #$20
__local_208:
lda.w #0
sep #$20
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
__local_211:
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
bmi __local_210
brl __local_209
__local_213:
sep #$20
lda -1 + __maco_clear_scene_locals + 1,s
inc a
sta -1 + __maco_clear_scene_locals + 1,s
rep #$20
bra __local_211
__local_210:
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __maco_clear_scene_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
beq __local_213
lda -1 + __maco_clear_scene_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_212:
bra __local_213
__local_209:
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
.SECTION ".maco_draw_backgroundtext_0x1a" SUPERFREE
.define __maco_draw_background_ret 0
maco_draw_background:
lda 4 + 1,s
and.w #$00FF
cmp.w #4
bcc __local_214
jmp.w __local_215
__local_214:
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
brl __local_216
+++
lda 4 + 1,s
and.w #$00FF
inc a
and.w #255
sep #$20
sta.w maco_background_count + 0
rep #$20
__local_216:
lda 4 + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_218
__local_217:
lda 3 + 1,s
and.w #$00FF
sep #$20
sta.w maco_background_id + 0
rep #$20
__local_218:
__local_215:
rtl
.ENDS
.SECTION ".maco_clear_backgroundtext_0x1b" SUPERFREE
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
__local_221:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
cmp.w #4
bcc __local_220
brl __local_219
__local_222:
sep #$20
lda -1 + __maco_clear_background_locals + 1,s
inc a
sta -1 + __maco_clear_background_locals + 1,s
rep #$20
bra __local_221
__local_220:
lda -1 + __maco_clear_background_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_background_ids,x
rep #$20
bra __local_222
__local_219:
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
.SECTION ".maco_set_tilemaptext_0x1c" SUPERFREE
.define __maco_set_tilemap_ret 0
maco_set_tilemap:
lda 3 + 1,s
and.w #$00FF
cmp.w #2
bcs __local_224
__local_223:
lda.w #0
sep #$20
lda 3 + 1,s
sta.w maco_platform_level + 0
rep #$20
lda.w #1
sep #$20
sta.w maco_tilemap_enabled + 0
rep #$20
__local_224:
rtl
.ENDS
.SECTION ".maco_load_resourcetext_0x1d" SUPERFREE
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
bpl __local_226
__local_225:
lda 3 + 1,s
and.w #$00FF
tax
lda.w #1
sep #$20
sta.l maco_res,x
rep #$20
__local_226:
rtl
.ENDS
.SECTION ".maco_random_rangetext_0x1e" SUPERFREE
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
brl __local_227
+++
lda 3 + __maco_random_range_locals + 1,s
sta.b tcc__r0
jmp.w __local_228
__local_227:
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
bne __local_229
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
bra __local_230
__local_229:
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
__local_228:
__local_230:
__local_231:
.ifgr __maco_random_range_locals 0
tsa
clc
adc #__maco_random_range_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_random_seedtext_0x1f" SUPERFREE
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
bne __local_233
__local_232:
lda.w #1
sta.l tccs_{WLA_FILENAME}_random_state + 0
__local_233:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_change_leveltext_0x20" SUPERFREE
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
bcc __local_234
lda.w #0
sep #$20
sta -5 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_234:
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
__local_237:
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
bmi __local_236
brl __local_235
__local_241:
__local_248:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_237
__local_236:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_238
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_238:
bra __local_241
+
bra __local_240
__local_239:
bra __local_241
__local_240:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_242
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
bne __local_244
__local_243:
lda.w #1
bra __local_245
__local_244:
lda.w #65535
__local_245:
sta.b [tcc__r1]
jmp.w __local_248
__local_242:
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_248
+
lda -1 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
tax
lda.w #0
sep #$20
sta.l maco_active,x
rep #$20
__local_247:
__local_246:
jmp.w __local_248
__local_235:
lda.w #0
sep #$20
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
__local_251:
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
and.w #$00FF
sec
sbc.w #3
bvc +
eor #$8000
+
bmi __local_250
brl __local_249
__local_252:
sep #$20
lda -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
inc a
sta -3 + __tccs_{WLA_FILENAME}_change_level_locals + 1,s
rep #$20
bra __local_251
__local_250:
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
jmp.w __local_252
__local_249:
.ifgr __tccs_{WLA_FILENAME}_change_level_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_change_level_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_platform_physicstext_0x21" SUPERFREE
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
brl __local_253
+++
bra __local_254
__local_253:
lda.w #640
bra __local_255
__local_254:
lda.w maco_world_width + 0
__local_255:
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
beq __local_256
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
dec a
dec a
sta.b tcc__r0
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_256:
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
beq __local_257
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
inc a
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_257:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_258
lda.w #8
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_258:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_259
+++
lda -16 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_259:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
beq ++
bvc +
eor #$8000
+
bpl +++
++
bra __local_261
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
__local_260:
brl __local_261
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_261:
lda -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
bvc +
eor #$8000
+
bpl __local_263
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
__local_262:
brl __local_263
+
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta -6 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_263:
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
brl __local_264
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
bne __local_266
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
__local_265:
brl __local_266
+
bra __local_267
__local_266:
lda.w #65526
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_264:
__local_267:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #8
bvc +
eor #$8000
+
bpl __local_268
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
__local_268:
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
brl __local_269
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
bne __local_271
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
__local_270:
brl __local_271
+
bra __local_272
__local_271:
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
jmp.w __local_273
__local_269:
__local_272:
lda -12 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl +
brl __local_274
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
bne __local_276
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
__local_275:
brl __local_276
+
bra __local_277
__local_276:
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
__local_274:
__local_277:
__local_273:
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
brl __local_278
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
__local_278:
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
bmi __local_279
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
__local_279:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
__local_282:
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
bmi __local_281
brl __local_280
__local_286:
__local_294:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
rep #$20
bra __local_282
__local_281:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_283
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda 3 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
sta.b tcc__r1
lda.b tcc__r0
cmp.b tcc__r1
bne +
__local_283:
bra __local_286
+
bra __local_285
__local_284:
bra __local_286
__local_285:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #1
beq +
brl __local_287
+
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.l maco_p4,x
sta -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_289
__local_288:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta -14 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sta.l maco_p4,x
__local_289:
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
bpl __local_290
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #1
sta.l maco_p4,x
__local_290:
lda -8 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
sec
sbc.w #600
beq ++
bvc +
eor #$8000
+
bpl +++
++
jmp.w __local_294
+++
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
asl a
tax
lda.w #65535
sta.l maco_p4,x
__local_291:
jmp.w __local_294
__local_287:
lda -1 + __tccs_{WLA_FILENAME}_platform_physics_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_294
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
__local_293:
__local_292:
jmp.w __local_294
__local_280:
.ifgr __tccs_{WLA_FILENAME}_platform_physics_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_platform_physics_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_find_playertext_0x22" SUPERFREE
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
__local_297:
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
bmi __local_296
brl __local_295
__local_302:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
rep #$20
bra __local_297
__local_296:
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_299
__local_298:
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
__local_299:
bra __local_302
+
lda -1 + __tccs_{WLA_FILENAME}_find_player_locals + 1,s
and.w #$00FF
sta.b tcc__r0
bra __local_301
__local_300:
jmp.w __local_302
__local_295:
lda.w #255
sta.b tcc__r0
__local_301:
__local_303:
.ifgr __tccs_{WLA_FILENAME}_find_player_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_find_player_locals
tas
.endif
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_step_frametext_0x23" SUPERFREE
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
__local_307:
lda.w maco_pool_count + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_304
lda.w maco_pool_count + 0
and.w #$00FF
dec a
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_306
__local_305:
sep #$20
dec.w maco_pool_count + 0
rep #$20
bra __local_307
__local_304:
__local_306:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_308
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_308:
brl __local_309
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
__local_309:
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
__local_312:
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
bmi __local_311
brl __local_310
__local_315:
__local_323:
__local_324:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
rep #$20
bra __local_312
__local_311:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_314
__local_313:
bra __local_315
__local_314:
lda -1 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
cmp #2
beq +
jmp.w __local_320
+
lda -2 + __tccs_{WLA_FILENAME}_step_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_316:
jmp.w __local_320
+
lda.w maco_tilemap_enabled + 0
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_317:
bra __local_320
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
__local_318:
bra __local_320
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne +
__local_319:
brl __local_320
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_322
__local_321:
jmp.w __local_323
__local_320:
__local_322:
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
jmp.w __local_324
__local_310:
.ifgr __tccs_{WLA_FILENAME}_step_frame_locals 0
tsa
clc
adc #__tccs_{WLA_FILENAME}_step_frame_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_active_counttext_0x24" SUPERFREE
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
__local_327:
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
bmi __local_326
brl __local_325
__local_329:
sep #$20
lda -1 + __maco_active_count_locals + 1,s
inc a
sta -1 + __maco_active_count_locals + 1,s
rep #$20
bra __local_327
__local_326:
lda -1 + __maco_active_count_locals + 1,s
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_328
sep #$20
lda -2 + __maco_active_count_locals + 1,s
inc a
sta -2 + __maco_active_count_locals + 1,s
rep #$20
__local_328:
bra __local_329
__local_325:
lda -2 + __maco_active_count_locals + 1,s
and.w #$00FF
sta.b tcc__r0
__local_330:
.ifgr __maco_active_count_locals 0
tsa
clc
adc #__maco_active_count_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_sprite_limittext_0x25" SUPERFREE
.define __maco_sprite_limit_ret 1
maco_sprite_limit:
lda.w #32
sta.b tcc__r0
__local_331:
rtl
.ENDS
.SECTION ".tccs_{WLA_FILENAME}_render_frametext_0x26" SUPERFREE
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
brl __local_332
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
sta.b tcc__r0
cmp #255
beq __local_335
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_active,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_334
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
tax
lda.l maco_type,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq +
__local_333:
__local_334:
brl __local_335
+
bra __local_336
__local_335:
jsr.l tccs_{WLA_FILENAME}_find_player
sep #$20
lda.b tcc__r0
sta.w tccs_{WLA_FILENAME}_player + 0
rep #$20
__local_336:
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
cmp #255
bne +
brl __local_337
+
lda.w tccs_{WLA_FILENAME}_player + 0
and.w #$00FF
asl a
tax
lda.l maco_p0,x
sec
sbc.w #128
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
bvc +
eor #$8000
+
bpl __local_338
stz.b tcc__r0
lda.b tcc__r0
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_338:
lda.w maco_world_width + 0
sec
sbc.w #640
beq ++
bvc +
eor #$8000
+
bpl +++
++
brl __local_339
+++
bra __local_340
__local_339:
lda.w #640
bra __local_341
__local_340:
lda.w maco_world_width + 0
__local_341:
sec
sbc.w #256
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
brl __local_342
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
brl __local_343
+++
bra __local_344
__local_343:
lda.w #640
bra __local_345
__local_344:
lda.w maco_world_width + 0
__local_345:
sec
sbc.w #256
sta -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_342:
__local_337:
__local_332:
lda.w #0
sep #$20
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
rep #$20
lda -41 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
pha
jsr.l tccs_{WLA_FILENAME}_maco_flush_script_sprites
tsa
clc
adc #3
tas
lda.w #0
sep #$20
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
__local_348:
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
bmi __local_347
brl __local_346
__local_351:
__local_355:
__local_359:
__local_369:
__local_371:
__local_374:
sep #$20
lda -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
inc a
sta -1 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
rep #$20
bra __local_348
__local_347:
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
bne __local_350
__local_349:
jmp.w __local_351
__local_350:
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
jmp.w __local_355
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
__local_352:
jmp.w __local_355
+++
bra __local_354
__local_353:
jmp.w __local_355
__local_354:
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
beq __local_356
lda -3 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
dec a
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_358
__local_356:
__local_357:
jmp.w __local_359
__local_358:
lda -14 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
bne __local_361
__local_360:
__local_361:
__local_362:
lda -16 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #0
sta -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_363
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc -42 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sta -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_363:
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
jmp.w __local_367
+
lda -44 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #288
beq +++
bvc +
eor #$8000
+
bmi +++
__local_364:
bra __local_367
+++
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #-32
bvc +
eor #$8000
+
bpl +
__local_365:
bra __local_367
+
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #256
beq +++
bvc +
eor #$8000
+
bmi +++
__local_366:
brl __local_367
+++
bra __local_368
__local_367:
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_369
__local_368:
lda -4 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sec
sbc.w #32
bvc +
eor #$8000
+
bmi __local_370
sep #$20
inc.w maco_culled_sprites + 0
rep #$20
jmp.w __local_371
__local_370:
lda -2 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_372
lda -6 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
and.w #$00FF
cmp.w #2
beq +++
bcc +++
__local_372:
brl __local_373
+++
lda -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
sec
sbc.w #8
sta -46 + __tccs_{WLA_FILENAME}_render_frame_locals + 1,s
__local_373:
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
jmp.w __local_374
__local_346:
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
.SECTION ".maco_background_ready_layertext_0x27" SUPERFREE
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
bcc __local_375
lda.w #0
sta.b tcc__r0
jmp.w __local_376
__local_375:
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
beq __local_378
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
__local_377:
brl __local_378
+++
bra __local_379
__local_378:
lda.w #0
sta.b tcc__r0
jmp.w __local_380
__local_379:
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
beq __local_381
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
__local_381:
brl __local_382
+
lda #1
bra +
__local_382:
lda #0
+
and.w #255
sta.b tcc__r0
__local_376:
__local_380:
__local_383:
.ifgr __maco_background_ready_layer_locals 0
tsa
clc
adc #__maco_background_ready_layer_locals
tas
.endif
rtl
.ENDS
.SECTION ".maco_background_readytext_0x28" SUPERFREE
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
__local_384:
rtl
.ENDS
.SECTION ".maco_native_starttext_0x29" SUPERFREE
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
__local_387:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_386
brl __local_385
__local_388:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_387
__local_386:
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
bra __local_388
__local_385:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_native_start_locals + 1,s
__local_391:
cmp.w #57
bcc __local_390
brl __local_389
__local_392:
lda -4 + __maco_native_start_locals + 1,s
inc a
sta -4 + __maco_native_start_locals + 1,s
bra __local_391
__local_390:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_array_cells,x
bra __local_392
__local_389:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
sta.w maco_script_sprites + 0
sta.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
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
__local_395:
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
bmi __local_394
brl __local_393
__local_397:
sep #$20
lda -1 + __maco_native_start_locals + 1,s
inc a
sta -1 + __maco_native_start_locals + 1,s
rep #$20
bra __local_395
__local_394:
lda -1 + __maco_native_start_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_396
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
__local_396:
bra __local_397
__local_393:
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
.SECTION ".maco_native_frametext_0x2a" SUPERFREE
.define __maco_native_frame_ret 0
maco_native_frame:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
rtl
.ENDS
.SECTION ".maco_runtext_0x2b" SUPERFREE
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
__local_400:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
cmp.w #32
bcc __local_399
brl __local_398
__local_401:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_400
__local_399:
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
bra __local_401
__local_398:
lda.w #0
sep #$20
sta.w maco_pool_count + 0
rep #$20
sta -4 + __maco_run_locals + 1,s
__local_404:
cmp.w #57
bcc __local_403
brl __local_402
__local_405:
lda -4 + __maco_run_locals + 1,s
inc a
sta -4 + __maco_run_locals + 1,s
bra __local_404
__local_403:
asl a
tax
stz.b tcc__r0
lda.b tcc__r0
sta.l maco_array_cells,x
bra __local_405
__local_402:
lda.w #0
sep #$20
sta.w tccs_{WLA_FILENAME}_spawn_depth + 0
sta.w maco_script_sprites + 0
sta.w tccs_{WLA_FILENAME}_maco_script_queue_count + 0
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
__local_408:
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
bmi __local_407
brl __local_406
__local_410:
sep #$20
lda -1 + __maco_run_locals + 1,s
inc a
sta -1 + __maco_run_locals + 1,s
rep #$20
bra __local_408
__local_407:
lda -1 + __maco_run_locals + 1,s
and.w #$00FF
tax
lda.l maco_res,x
and.w #$00FF
sta.b tcc__r0
lda.b tcc__r0 ; DON'T OPTIMIZE
beq __local_409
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
__local_409:
bra __local_410
__local_406:
jsr.l plat_begin_frame
jsr.l maco_event_world
__local_411:
jsr.l tccs_{WLA_FILENAME}_step_frame
jsr.l tccs_{WLA_FILENAME}_render_frame
jsr.l plat_begin_frame
bra __local_411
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
tccs_{WLA_FILENAME}_random_state dsb 2
tccs_{WLA_FILENAME}_enemy_positions dsb 8
tccs_{WLA_FILENAME}_coin_positions dsb 24
tccs__FUNC_tccs_{WLA_FILENAME}_maco_str_append_int_powers dsb 8
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.db $f5,$79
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
tccs_{WLA_FILENAME}_maco_script_graph dsb 64
tccs_{WLA_FILENAME}_maco_script_flip dsb 64
tccs_{WLA_FILENAME}_maco_script_is_world dsb 64
tccs_{WLA_FILENAME}_maco_script_x dsb 128
tccs_{WLA_FILENAME}_maco_script_y dsb 128
tccs_{WLA_FILENAME}_maco_script_queue_count dsb 1
maco_array_cells dsb 114
maco_world_width dsb 2
.ENDS
