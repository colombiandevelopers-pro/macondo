; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Standalone MMC3 bank-switch/NMI probe. Not the production runtime.
; Fixed RAM: counters used by the Mesen test. Mapper state is in module BSS.
.setcpu "6502"
.import _maco_mmc3_init, _maco_mmc3_call, _maco_mmc3_set_data
.import _maco_mmc3_current_code_bank, _maco_mmc3_depth
.import _maco_mmc3_switching, _maco_mmc3_overflow
.import _maco_mmc3_data_enter, _maco_mmc3_data_leave
.import _maco_mmc3_data_depth, _probe_outer_thunk
.importzp c_sp
.export _probe_read_bank
loops = $0200
errors = $0201
nmis = $0202
nmi_nested = $0206
nmi_switching = $0207
overflow_test = $0208
nmi_event = $020E
data_guard_test = $020F
guard_counter = $0210

.segment "HEADER"
.byte $4E,$45,$53,$1A,4,0,$41,0,0,0,0,0,0,0,0,0

.segment "BANK0"
.byte $A0
bank0_entry:
    lda $8000
    cmp #$A0
    bne fail0
    lda #1
    ldx #<bank1_entry
    ldy #>bank1_entry
    jsr _maco_mmc3_call
    cmp #$5A
    bne fail0
    cpx #$A5
    bne fail0
    lda $8000
    cmp #$A0
    bne fail0
    lda _maco_mmc3_current_code_bank
    cmp #0
    bne fail0
    rts
fail0:
    lda #1
    sta errors
    rts

.segment "BANK1"
.byte $B1
bank1_entry:
    lda $8000
    cmp #$B1
    bne fail1
    lda #4
    jsr _maco_mmc3_set_data
    lda $A000
    cmp #$D4
    bne fail1
    lda #3
    jsr _maco_mmc3_set_data
    lda $A000
    cmp #$D3
    bne fail1
    lda #$5A
    ldx #$A5
    rts
fail1:
    lda #2
    sta errors
    rts

; Recursively enter the same bank up to depth 8, then exercise the guard at 9.
bank1_recursive:
    lda _maco_mmc3_depth
    cmp #8
    beq deepest_call
    lda #1
    ldx #<bank1_recursive
    ldy #>bank1_recursive
    jsr _maco_mmc3_call
    cmp #$5A
    bne recursive_failed
    cpx #$A5
    bne recursive_failed
    lda $8000
    cmp #$B1
    bne recursive_failed
    lda #$5A
    ldx #$A5
    rts
deepest_call:
    lda #0
    ldx #<bank0_entry
    ldy #>bank0_entry
    jsr _maco_mmc3_call
    cmp #0
    bne recursive_failed
    cpx #0
    bne recursive_failed
    lda _maco_mmc3_overflow
    cmp #1
    bne recursive_failed
    lda #$5A
    ldx #$A5
    rts
recursive_failed:
    lda #6
    sta errors
    lda #0
    tax
    rts

.segment "BANK2"
.byte $C2
.segment "BANK3"
.byte $D3
.segment "BANK4"
.byte $D4
.segment "BANK5"
.byte $D5

.segment "FIXED"
reset:
    sei
    cld
    ldx #$FF
    txs
    lda #0
    sta c_sp
    lda #$08
    sta c_sp+1
    lda #0
    sta $2000
    sta $2001
    sta loops
    sta errors
    sta nmis
    sta nmi_nested
    sta nmi_switching
    sta overflow_test
    sta nmi_event
    sta data_guard_test
    ; PRG mode 0: R6=$8000, R7=$A000, last two banks fixed.
    lda #2
    ldx #3
    jsr _maco_mmc3_init
    ; Perform eight real nested calls and verify the ninth is rejected.
    lda #1
    ldx #<bank1_recursive
    ldy #>bank1_recursive
    jsr _maco_mmc3_call
    cmp #$5A
    bne init_failed
    cpx #$A5
    bne init_failed
    lda _maco_mmc3_depth
    bne init_failed
    lda _maco_mmc3_overflow
    cmp #1
    bne init_failed
    lda _maco_mmc3_current_code_bank
    cmp #2
    bne init_failed
    lda $8000
    cmp #$C2
    bne init_failed
    lda #1
    sta overflow_test
    lda #0
    sta _maco_mmc3_overflow
    jsr probe_data_guard
    cmp #1
    bne init_failed
    sta data_guard_test
    jmp init_done
init_failed:
    lda #5
    sta errors
init_done:
    lda #0
    sta _maco_mmc3_depth
    sta _maco_mmc3_overflow
    bit $2002
wait_vblank:
    bit $2002
    bpl wait_vblank
    lda #$80
    sta $2000                 ; permit NMI during bank switches
main_loop:
    lda #0
    ldx #<bank0_entry
    ldy #>bank0_entry
    jsr _maco_mmc3_call
    lda _maco_mmc3_current_code_bank
    cmp #2
    bne failed
    lda _maco_mmc3_depth
    bne failed
    lda _maco_mmc3_overflow
    bne failed
    lda $8000
    cmp #$C2
    bne failed
    ; cc65 fastcall event in R7 bank 3 calls another in bank 4, which
    ; temporarily reads bank 5 through fixed code and must regain its bank.
    lda #$21
    jsr _probe_outer_thunk
    lda $0209
    cmp #$21
    bne failed
    lda $020A
    cmp #$43
    bne failed
    lda $020B
    cmp #$5A
    bne failed
    lda $020C
    cmp #$D5
    bne failed
    lda $020D
    cmp #$D4
    bne failed
    lda _maco_mmc3_data_depth
    bne failed
    lda $A000
    cmp #$D3
    bne failed
    inc loops
    jmp main_loop
failed:
    lda #3
    sta errors
    jmp main_loop

; Enter 16 data windows, reject a 17th, then restore all 16.
probe_data_guard:
    lda #16
    sta guard_counter
@enter:
    lda #3
    jsr _maco_mmc3_data_enter
    cmp #1
    bne @bad
    dec guard_counter
    bne @enter
    lda #3
    jsr _maco_mmc3_data_enter
    cmp #0
    bne @bad
    lda _maco_mmc3_overflow
    cmp #1
    bne @bad
    lda #16
    sta guard_counter
@leave:
    jsr _maco_mmc3_data_leave
    cmp #1
    bne @bad
    dec guard_counter
    bne @leave
    lda _maco_mmc3_data_depth
    bne @bad
    lda $A000
    cmp #$D3
    bne @bad
    lda #0
    sta _maco_mmc3_overflow
    jsr _maco_mmc3_data_leave
    cmp #0
    bne @bad
    lda _maco_mmc3_overflow
    cmp #1
    bne @bad
    lda #0
    sta _maco_mmc3_overflow
    lda #1
    rts
@bad:
    lda #0
    rts

; Reads A=$bank within fixed code, restoring the caller's R7 before returning.
_probe_read_bank:
    jsr _maco_mmc3_data_enter
    beq read_failed
    lda $A000
    pha
    jsr _maco_mmc3_data_leave
    pla
    rts
read_failed:
    lda #7
    sta errors
    lda #0
    rts

; Mapper calls live in src/ports/nes/mmc3_bank.s in the fixed bank.
nmi:
    pha
    inc nmis
    lda _maco_mmc3_depth
    beq :+
    inc nmi_nested
:
    lda _maco_mmc3_switching
    beq :+
    inc nmi_switching
:
    lda _maco_mmc3_data_depth
    beq :+
    inc nmi_event
:
    pla
    rti
irq:
    rti
.segment "VECTORS"
.word nmi,reset,irq
