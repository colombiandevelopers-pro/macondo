; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Original Pokemon Mini cartridge startup and reset/interrupt vector table.
; Header layout from published hardware documentation:
;   $2100 "MN", reset+26 interrupt vectors (24-bit banked far jumps),
;   $21A4 "NINTENDO", IDs/title, $21BC "2P" and padding, code from $21D0.

$CASE ON

FARJ    MACRO lbl
        LD      NB,#@CPAG(lbl)
        JRL     lbl
        ENDM

        DEFSECT ".min_header", CODE AT 2100H
        SECT    ".min_header"
        ASCII   "MN"
        FARJ    __START
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        FARJ    pm_irq_ignore
        ASCII   "NINTENDO"

        DEFSECT ".min_ids", CODE AT 21ACH
        SECT    ".min_ids"
        ASCII   "MC64"
        ASCII   "MACONDO AOT "

        DEFSECT ".min_tail", CODE AT 21BCH
        SECT    ".min_tail"
        ASCII   "2P"
        DB      0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0

        DEFSECT ".startup", CODE, SHORT
        SECT    ".startup"
__START:
        LD      SP,#02000H
        LD      BR,#020H
        LD      SC,#0H
        LD      [BR:27H],#0FFH
        LD      [BR:28H],#0FFH
        LD      [BR:29H],#0FFH
        LD      [BR:2AH],#0FFH
        CARL    __copytable
        CARL    _main
        CARL    __exit
        RETE

pm_irq_ignore:
        RETE

        GLOBAL  __START
        EXTERN  (CODE) __copytable
        EXTERN  (CODE) _main
        EXTERN  (CODE) __exit
        END
