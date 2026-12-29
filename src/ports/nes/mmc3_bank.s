; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; MMC3 fixed-bank primitives. GPL-2.0. The automatic data-only profile uses
; initialization and data switching; cross-bank calls remain experimental.
; Link CODE, BSS and ZEROPAGE into
; permanently mapped regions. NMI/IRQ and all their callees must stay fixed and
; must NEVER write $8000/$8001 or invoke these routines.
;
; _maco_mmc3_init: A=initial code bank, X=initial data bank. Call at startup
; before enabling NMI. Uses PRG mode 0: R6 at $8000, R7 at $A000.
; _maco_mmc3_call: A=code bank, X/Y=16-bit target address in $8000-$9FFF.
; Restores the caller's code bank after return, including nested calls, and
; preserves the callee's A/X return. Up to eight calls may be nested. Overflow
; sets the sticky error byte and returns A/X=0 without invoking the target.
; This low-level ABI is not the cc65 C calling convention: generated C thunks
; must marshal arguments and must handle overflow before it can be used.
; _maco_mmc3_set_data: A=data bank for $A000-$BFFF; pointers into this window
; are invalidated by the next data-bank change. Data banks are not saved by
; _maco_mmc3_call. This routine is deliberately not interrupt-reentrant.
.setcpu "6502"
.export _maco_mmc3_init, _maco_mmc3_call, _maco_mmc3_set_data
.export _maco_nes_mmc3_init
.export _maco_mmc3_irq_arm, _maco_mmc3_irq_disable, _maco_mmc3_irq_ack
.export _maco_mmc3_current_code_bank, _maco_mmc3_depth
.export _maco_mmc3_overflow, _maco_mmc3_switching
.ifdef MACO_NES_CODE_BANKING
.export _maco_mmc3_data_enter, _maco_mmc3_data_leave, _maco_mmc3_call_event
.export _maco_mmc3_data_depth
.exportzp _maco_mmc3_event_arg
.endif

.segment "ZEROPAGE"
call_ptr: .res 2
target_bank: .res 1
initial_data_bank: .res 1
.ifdef MACO_NES_CODE_BANKING
_maco_mmc3_event_arg: .res 1
.endif

.segment "BSS"
_maco_mmc3_current_code_bank: .res 1
current_data_bank: .res 1
_maco_mmc3_depth: .res 1
_maco_mmc3_overflow: .res 1
_maco_mmc3_switching: .res 1
bank_stack: .res 8
.ifdef MACO_NES_CODE_BANKING
_maco_mmc3_data_depth: .res 1
data_bank_stack: .res 16
.endif

.segment "CODE"
; Fixed-layout data-only export: R6 pins event code bank 0, R7 starts at 1.
; Initialize the 8 KiB CHR-RAM window as linear 1 KiB pages (MMC3 powers up
; with undefined bank registers) and select vertical nametable mirroring.
_maco_nes_mmc3_init:
    lda #0
    ldx #1
    jsr _maco_mmc3_init
    ldx #0
@chr:
    txa
    sta $8000
    lda chr_banks,x
    sta $8001
    inx
    cpx #6
    bne @chr
    lda #0
    sta $A000
    rts
chr_banks:
    .byte 0,2,4,5,6,7

_maco_mmc3_init:
    sta _maco_mmc3_current_code_bank
    stx initial_data_bank
    stx current_data_bank
    lda #0
    sta _maco_mmc3_depth
    sta _maco_mmc3_overflow
    sta _maco_mmc3_switching
.ifdef MACO_NES_CODE_BANKING
    sta _maco_mmc3_data_depth
.endif
    lda #6
    sta $8000
    lda _maco_mmc3_current_code_bank
    sta $8001
    lda #7
    sta $8000
    lda initial_data_bank
    sta $8001
    rts

_maco_mmc3_set_data:
    cmp current_data_bank
    beq @same_bank
    sta target_bank
    lda #1
    sta _maco_mmc3_switching
    lda #7
    sta $8000
    lda target_bank
    sta $8001
    sta current_data_bank
    lda #0
    sta _maco_mmc3_switching
@same_bank:
    rts

_maco_mmc3_call:
    sta target_bank
    stx call_ptr
    sty call_ptr+1
    ldx _maco_mmc3_depth
    cpx #8
    bcs overflow
    lda _maco_mmc3_current_code_bank
    sta bank_stack,x
    inc _maco_mmc3_depth
    lda #1
    sta _maco_mmc3_switching
    lda #6
    sta $8000
    lda target_bank
    sta $8001
    sta _maco_mmc3_current_code_bank
    lda #0
    sta _maco_mmc3_switching
    jsr bank_jump
    ; Preserve a cc65-style 16-bit return in A/X while restoring caller bank.
    pha
    txa
    pha
    dec _maco_mmc3_depth
    ldx _maco_mmc3_depth
    lda #1
    sta _maco_mmc3_switching
    lda #6
    sta $8000
    lda bank_stack,x
    sta $8001
    sta _maco_mmc3_current_code_bank
    lda #0
    sta _maco_mmc3_switching
    pla
    tax
    pla
    rts
overflow:
    lda #1
    sta _maco_mmc3_overflow
    lda #0
    tax
    rts
bank_jump:
    jmp (call_ptr)

.ifdef MACO_NES_CODE_BANKING
; Enter a bank in the $A000 window, saving the previous R7. A=bank.
; Returns A=1 on success, A=0 and sticky overflow on depth 16. Callers must
; not dereference the banked window after failure. Must execute from fixed code.
_maco_mmc3_data_enter:
    ldx _maco_mmc3_data_depth
    cpx #16
    bcs @overflow
    pha
    lda current_data_bank
    sta data_bank_stack,x
    inc _maco_mmc3_data_depth
    pla
    jsr _maco_mmc3_set_data
    lda #1
    rts
@overflow:
    lda #1
    sta _maco_mmc3_overflow
    lda #0
    rts

; Restore R7 after a matching successful enter. Returns A=1; underflow sets
; the sticky overflow indicator and returns A=0 without changing banks.
_maco_mmc3_data_leave:
    lda _maco_mmc3_data_depth
    beq @underflow
    dec _maco_mmc3_data_depth
    ldx _maco_mmc3_data_depth
    lda data_bank_stack,x
    jsr _maco_mmc3_set_data
    lda #1
    rts
@underflow:
    lda #1
    sta _maco_mmc3_overflow
    lda #0
    rts

; A=bank, X/Y=target address in $A000-$BFFF, event_arg=fastcall uint8 argument.
; A fixed-bank thunk must set event_arg before calling. The target must return
; before its R7 window is changed; any banked data read from inside it must run
; in a fixed helper that restores R7 before returning. Not interrupt-reentrant.
_maco_mmc3_call_event:
    stx call_ptr
    sty call_ptr+1
    jsr _maco_mmc3_data_enter
    beq @failed
    lda _maco_mmc3_event_arg
    jsr bank_jump
    pha
    txa
    pha
    jsr _maco_mmc3_data_leave
    pla
    tax
    pla
    rts
@failed:
    lda #0
    tax
    rts
.endif

; MMC3 scanline IRQ helpers (fixed bank).
; _maco_mmc3_irq_arm: A=scanline latch value (fires after A+1 rising A12 edges).
_maco_mmc3_irq_arm:
    sta $C000
    sta $C001
    sta $E001
    rts

; _maco_mmc3_irq_disable: disables and acknowledges any pending MMC3 IRQ.
_maco_mmc3_irq_disable:
    sta $E000
    rts

; _maco_mmc3_irq_ack: acknowledges an active MMC3 IRQ and re-enables next frame.
_maco_mmc3_irq_ack:
    sta $E000
    sta $E001
    rts
