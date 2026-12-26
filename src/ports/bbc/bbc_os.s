; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; BBC Micro MOS helpers for the Macondo native port.
.export _bbc_init_video
.export _bbc_wait_vsync
.export _bbc_oswrch
.ifdef MACONDO_DISC_EXTERNAL_ASSETS
.export _bbc_load_spill_files
.endif
.code

_bbc_oswrch:
    jmp $ffee

.ifdef MACONDO_DISC_EXTERNAL_ASSETS
; Load DFS file "EXT" directly into $0400 and "ASSETS" into $5800 (then copied
; to $0E00). Executed once at startup before Mode 5 video clears $5800.
_bbc_load_spill_files:
    lda #$ff
    ldx #<_ext_osfile_blk
    ldy #>_ext_osfile_blk
    jsr $ffdd
    lda #$ff
    ldx #<_ast_osfile_blk
    ldy #>_ast_osfile_blk
    jsr $ffdd
    ; Copy exact $08A0 bytes (8 full pages + 160 bytes) from $5800 to $0E00
    ; so BSSRAM ($16A0-$18FF) is never overwritten.
    ldx #8
    ldy #0
@copy_loop:
@src_hi = * + 2
    lda $5800,y
@dst_hi = * + 2
    sta $0e00,y
    iny
    bne @copy_loop
    inc @src_hi
    inc @dst_hi
    dex
    bne @copy_loop
    ldy #0
@tail_loop:
    lda $6000,y
    sta $1600,y
    iny
    cpy #$a0
    bne @tail_loop
    ; Reset self-modified hi bytes.
    lda #$58
    sta @src_hi
    lda #$0e
    sta @dst_hi
    rts
.data
_ext_osfile_blk:
    .word _ext_name
    .dword $00000400
    .dword 0
    .dword 0
    .dword 0
_ast_osfile_blk:
    .word _ast_name
    .dword $00005800
    .dword 0
    .dword 0
    .dword 0
.rodata
_ext_name:
    .byte "EXT", $0d
_ast_name:
    .byte "ASSETS", $0d
.code
.endif

; VDU 22,5 selects MODE 5; VDU 23,1,0... hides the hardware cursor; VDU 19 remaps colours.
_bbc_init_video:
    lda #22
    jsr $ffee
    lda #5
    jsr $ffee
    lda #23
    jsr $ffee
    lda #1
    jsr $ffee
    ldx #8
@cur:
    lda #0
    jsr $ffee
    dex
    bne @cur
    ldx #0
@ink:
    lda #19
    jsr $ffee
    txa
    jsr $ffee
    lda _bbc_ink_table,x
    jsr $ffee
    lda #0
    jsr $ffee
    jsr $ffee
    jsr $ffee
    inx
    cpx #4
    bne @ink
    rts

; OSBYTE 19 waits for the next vertical sync.
_bbc_wait_vsync:
    lda #19
    ldx #0
    ldy #0
    jmp $fff4

.rodata
_bbc_ink_table:
    .byte 0, 4, 6, 7
