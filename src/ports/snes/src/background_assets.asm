; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

.include "hdr.asm"
.accu 16
.index 16
.16bit
.RAMSECTION "ram{WLA_FILENAME}.data" APPENDTO "globram.data"
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.ENDS
.SECTION ".rodata" SUPERFREE
macondo_snes_backgrounds:
.db $0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0,$0
.ENDS



.RAMSECTION ".bss" BANK $7e SLOT 2
.ENDS
