.include "hdr.asm"
.accu 16
.index 16
.16bit
.BASE $80
.BASE $00
.RAMSECTION "ram{WLA_FILENAME}.data" APPENDTO "globram.data"
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.ENDS
.SECTION ".rodata" SUPERFREE
macondo_snes_backgrounds:
.db $0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0
.ENDS



.BASE $00
.RAMSECTION ".bss" BANK $7e SLOT 2
.ENDS
