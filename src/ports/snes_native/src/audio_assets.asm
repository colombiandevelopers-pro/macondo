.include "hdr.asm"
.accu 16
.index 16
.16bit
.RAMSECTION "ram{WLA_FILENAME}.data" APPENDTO "globram.data"
.ENDS
.SECTION "{WLA_FILENAME}.data" APPENDTO "glob.data"
.ENDS
.SECTION ".rodata" SUPERFREE
macondo_snes_audio_0:
.db $b0,$55,$55,$55,$5b,$bb,$bb,$b5,$55,$b0,$55,$5b,$bb,$bb,$b5,$55,$55,$5b,$b0,$bb,$bb,$b5,$55,$55,$5b,$bb,$bb,$b0,$b5,$55,$55,$5b,$bb,$bb,$b5,$55,$b0,$55,$5b,$bb,$bb,$b5,$55,$55,$5b,$b0,$bb,$bb,$b5,$55,$55,$5b,$bb,$bb,$b0,$b5,$55,$55,$55,$bb,$bb,$bb,$55,$b0,$55,$55,$bb,$bb,$bb,$55,$55,$55,$b0,$bb,$bb,$bb,$55,$55,$55,$bb,$bb,$b0,$bb,$55,$55,$55,$bb,$bb,$bb,$55,$b0,$55,$55,$bb,$bb,$bb,$55,$55,$55,$b0,$bb,$bb,$bb,$55,$55,$55,$bb,$bb,$b0,$bb,$55,$55,$55,$bb,$bb,$bb,$b5,$b0,$55,$55,$5b,$bb,$bb,$b5,$55,$55,$b0,$5b,$bb,$bb,$b5,$55,$55,$5b,$bb,$b0,$bb,$b5,$55,$55,$5b,$bb,$bb,$b5,$b0,$55,$55,$5b,$bb,$bb,$55,$55,$5b,$b0,$bb,$bb,$55,$55,$bb,$bb,$b5,$55,$b0,$5b,$bb,$bb,$55,$55,$bb,$bb,$b5,$b0,$55,$5b,$bb,$bb,$55,$55,$bb,$bb,$b0,$b5,$55,$55,$bb,$bb,$55,$55,$5b,$b0,$bb,$b5,$55,$55,$bb,$bb,$55,$55,$b0,$5b,$bb,$b5,$55,$55,$bb,$bb,$55,$b0,$55,$5b,$bb,$bb,$55,$55,$bb,$bb,$b0,$b5,$55,$5b,$bb,$bb,$55,$55,$bb,$b0,$bb,$b5,$55,$5b,$bb,$bb,$55,$55,$b0,$bb,$bb,$b5,$55,$55,$bb,$bb,$55,$b0,$55,$5b,$bb,$b5,$55,$55,$bb,$bb,$b0,$55,$55,$5b,$bb,$b5,$55,$55,$bb,$b0,$bb,$55,$55,$5b,$bb,$bb,$55,$55,$b0,$bb,$bb,$b5,$55,$5b,$bb,$bb,$55,$b0,$55,$bb,$bb,$b5,$55,$5b,$bb,$bb,$b0,$55,$55,$bb,$bb,$b5,$55,$55,$bb,$b0,$bb,$55,$0,$0,$0,$0,$0,$0,$1,$0,$0,$0,$0,$0,$0,$0,$0,$0
macondo_snes_audio:
.db $1,$0,$3b,$1,$2,$4,$0,$0
.dw macondo_snes_audio_0 + 0
.dw :macondo_snes_audio_0
.ENDS



.RAMSECTION ".bss" BANK $7e SLOT 2
.ENDS
