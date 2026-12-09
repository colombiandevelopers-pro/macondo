; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Minimal SPC700 sound driver for the native Macondo SNES port.
;
; The 65816 uploads this program to $0200 with the IPL ROM, the sample
; directory to $0300 (DIR = $03) and BRR samples from $0400. Commands arrive
; through the APU ports; port 0 holds a sequence number that changes for each
; command and is echoed back once the command has been applied:
;   port1  bit 7 = voice (0 music, 1 effect), bits 0-6 = sample, $7F = key off
;   port2  pitch low byte, port3 pitch high byte

.MEMORYMAP
DEFAULTSLOT 0
SLOTSIZE $10000
SLOT 0 $0000
.ENDME

.ROMBANKSIZE $10000
.ROMBANKS 1

.DEFINE DSPADDR $F2
.DEFINE DSPDATA $F3
.DEFINE PORT0 $F4
.DEFINE PORT1 $F5
.DEFINE PORT2 $F6
.DEFINE PORT3 $F7
.DEFINE LAST $00
.DEFINE CMD $01
.DEFINE VBASE $02
.DEFINE VMASK $03

.BANK 0 SLOT 0
.ORGA $0200
.SECTION "Driver" FORCE

start:
        clrp
        mov x, #$EF
        mov sp, x
        mov DSPADDR, #$6C       ; FLG: no reset, unmuted, echo writes disabled
        mov DSPDATA, #$20
        mov DSPADDR, #$5D       ; sample directory at $0300
        mov DSPDATA, #$03
        mov DSPADDR, #$0C       ; master volume
        mov DSPDATA, #$7F
        mov DSPADDR, #$1C
        mov DSPDATA, #$7F
        mov DSPADDR, #$2C       ; echo volume off
        mov DSPDATA, #$00
        mov DSPADDR, #$3C
        mov DSPDATA, #$00
        mov DSPADDR, #$4D       ; no echo, noise or pitch modulation
        mov DSPDATA, #$00
        mov DSPADDR, #$3D
        mov DSPDATA, #$00
        mov DSPADDR, #$2D
        mov DSPDATA, #$00
        mov DSPADDR, #$5C       ; key off nothing
        mov DSPDATA, #$00
        mov a, PORT0            ; the last IPL kick value is the first sequence
        mov LAST, a

wait:
        mov a, PORT0
        cmp a, LAST
        beq wait
        mov LAST, a
        mov a, PORT1
        mov CMD, a
        and a, #$80             ; voice register base: $00 or $10
        lsr a
        lsr a
        lsr a
        mov VBASE, a
        lsr a                   ; key mask: 1 or 2
        lsr a
        lsr a
        lsr a
        inc a
        mov VMASK, a
        mov a, CMD
        and a, #$7F
        cmp a, #$7F
        beq keyoff
        mov y, a                ; sample number
        mov DSPADDR, #$5C       ; release a previous key off
        mov DSPDATA, #$00
        mov a, VBASE            ; VOL L / VOL R
        mov DSPADDR, a
        mov DSPDATA, #$60
        inc a
        mov DSPADDR, a
        mov DSPDATA, #$60
        inc a                   ; pitch
        mov DSPADDR, a
        mov a, PORT2
        mov DSPDATA, a
        mov a, VBASE
        or a, #$03
        mov DSPADDR, a
        mov a, PORT3
        mov DSPDATA, a
        mov a, VBASE            ; source sample
        or a, #$04
        mov DSPADDR, a
        mov DSPDATA, y
        mov a, VBASE            ; ADSR off, direct gain
        or a, #$05
        mov DSPADDR, a
        mov DSPDATA, #$00
        mov a, VBASE
        or a, #$07
        mov DSPADDR, a
        mov DSPDATA, #$7F
        mov DSPADDR, #$4C       ; key on
        mov a, VMASK
        mov DSPDATA, a
        bra done

keyoff:
        mov DSPADDR, #$5C
        mov a, VMASK
        mov DSPDATA, a

done:
        mov a, LAST
        mov PORT0, a
        bra wait

.ENDS
