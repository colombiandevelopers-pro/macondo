; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Original Macondo Z80 / YM2610 ADPCM-A driver. GPL-2.0.
; Six hardware channels: 0..4 effects, 5 looping music. NMI only enqueues
; escaped bytes, so it never interrupts a YM address/data register pair.
; ROM addresses are generated into sound_table.inc by the asset packager.
        org 0
        jp reset
        defs $38-$,0
        reti
        defs $66-$,0
nmi:
        push af
        push bc
        push hl
        in a,(0)
        out (0),a
        cp 3
        jp z,reset
        cp 1
        jp z,wait_in_ram
        cp 2
        jr z,bios_logo
        ld c,a
        ld a,(qhead)
        ld l,a
        ld h,$f8
        inc a
        and 127
        ld b,a
        ld a,(qtail)
        cp b
        jr z,queue_full
        ld (hl),c
        ld a,b
        ld (qhead),a
        ld a,(ack)
        xor $80
        ld (ack),a
        out (12),a
        jr nmi_done
queue_full:
        ld a,$7f
        out (12),a
        jr nmi_done
bios_logo:
        ld a,2
        out (12),a
nmi_done:
        pop hl
        pop bc
        pop af
        retn
reset:
        di
        ld sp,$ffdc
        xor a
        out (24),a
        ld hl,$f880
        ld b,32
clear_state:
        ld (hl),a
        inc hl
        djnz clear_state
        ld b,0
        ld c,$bf
        call write_b
        ld b,1
        ld c,$3f
        call write_b
        ld b,$1c
        ld c,$3f
        call write_a
        ld c,0
        call write_a
        ld a,3
        out (12),a
        xor a
        out (8),a
main:
        ld a,(qtail)
        ld c,a
        ld a,(qhead)
        cp c
        jr z,check_music
        ld l,c
        ld h,$f8
        ld c,(hl)
        ld a,(qtail)
        inc a
        and 127
        ld (qtail),a
        ld a,c
        call parse
check_music:
        ld a,(music_active)
        or a
        jr z,main
        in a,(6)
        and 32
        jr z,main
        ld a,5
        ld (channel),a
        ld a,(music_index)
        ld (sample_index),a
        ld hl,0
        ld (sample_offset),hl
        call play_sample
        jr main
parse:
        ld c,a
        ld a,(state)
        or a
        jr nz,parse_arg
        ld a,c
        cp $20
        jr z,new_command
        cp $21
        ret nz
new_command:
        ld (operation),a
        ld a,1
        ld (state),a
        ret
parse_arg:
        cp 1
        jr nz,parse_sample
        ld a,c
        sub $40
        cp 6
        jr nc,invalid
        ld (pchannel),a
        ld a,(operation)
        cp $21
        jr nz,need_sample
        ld a,(pchannel)
        ld (channel),a
        call stop_channel
        jr invalid
need_sample:
        ld a,2
        ld (state),a
        ret
parse_sample:
        cp 2
        jr nz,parse_offset
        ld a,c
        sub $50
        cp sample_count
        jr nc,invalid
        ld (psample),a
        ld hl,0
        ld (poffset),hl
        ld a,3
        ld (state),a
        ret
parse_offset:
        ld a,c
        sub $40
        cp 16
        jr nc,invalid
        ld c,a
        ld hl,(poffset)
        add hl,hl
        add hl,hl
        add hl,hl
        add hl,hl
        ld a,l
        or c
        ld l,a
        ld (poffset),hl
        ld a,(state)
        inc a
        ld (state),a
        cp 7
        ret nz
        ld (sample_offset),hl
        ld a,(pchannel)
        ld (channel),a
        ld a,(psample)
        ld (sample_index),a
        call play_sample
invalid:
        xor a
        ld (state),a
        ret
stop_channel:
        ld a,(channel)
        ld l,a
        ld h,0
        ld de,masks
        add hl,de
        ld a,(hl)
        ld (channel_bit),a
        or $80
        ld c,a
        ld b,0
        call write_b
        ld a,(channel)
        cp 5
        ret nz
        xor a
        ld (music_active),a
        ret
play_sample:
        call stop_channel
        ld a,(sample_index)
        ld l,a
        ld h,0
        add hl,hl
        add hl,hl
        ld de,sample_table
        add hl,de
        ld e,(hl)
        inc hl
        ld d,(hl)
        inc hl
        ld c,(hl)
        inc hl
        ld b,(hl)
        ld (sample_end),bc
        ld hl,(sample_offset)
        add hl,de
        ret c
        ld (sample_start),hl
        ex de,hl
        ld hl,(sample_end)
        or a
        sbc hl,de
        ret c
        ld b,$1c
        ld a,(channel_bit)
        ld c,a
        call write_a
        ld c,0
        call write_a
        ld a,(channel)
        add a,$10
        ld b,a
        ld a,(sample_start)
        ld c,a
        call write_b
        ld a,b
        add a,8
        ld b,a
        ld a,(sample_start+1)
        ld c,a
        call write_b
        ld a,b
        add a,8
        ld b,a
        ld a,(sample_end)
        ld c,a
        call write_b
        ld a,b
        add a,8
        ld b,a
        ld a,(sample_end+1)
        ld c,a
        call write_b
        ld a,(channel)
        add a,8
        ld b,a
        ld c,$df
        call write_b
        ld b,0
        ld a,(channel_bit)
        ld c,a
        call write_b
        ld a,(channel)
        cp 5
        ret nz
        ld a,(sample_index)
        ld (music_index),a
        ld a,1
        ld (music_active),a
        ret
write_a:
        push af
busy_a:
        in a,(4)
        and $80
        jr nz,busy_a
        ld a,b
        out (4),a
        nop
        nop
        nop
        nop
        ld a,c
        out (5),a
        pop af
        ret
write_b:
        push af
busy_b:
        in a,(4)
        and $80
        jr nz,busy_b
        ld a,b
        out (6),a
        nop
        nop
        nop
        nop
        ld a,c
        out (7),a
        pop af
        ret
wait_in_ram:
        ld b,0
        ld c,$bf
        call write_b
        ld hl,$013e
        ld ($ffe0),hl
        ld hl,$0cd3
        ld ($ffe2),hl
        ld hl,$45ed
        ld ($ffe4),hl
        ld hl,$1876
        ld ($fff0),hl
        ld a,$fd
        ld ($fff2),a
        ld sp,$ffdc
        ld hl,$fff0
        push hl
        jp $ffe0
masks:  db 1,2,4,8,16,32
qhead   equ $f880
qtail   equ $f881
ack     equ $f882
state   equ $f883
operation equ $f884
pchannel equ $f885
psample equ $f886
poffset equ $f888
channel equ $f88a
sample_index equ $f88b
sample_offset equ $f88c
music_active equ $f88e
music_index equ $f88f
sample_start equ $f890
sample_end equ $f892
channel_bit equ $f894
        include "sound_table.inc"
