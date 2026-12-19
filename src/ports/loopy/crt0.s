! Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
! Casio Loopy (SH7021 big-endian) cartridge header, vector table and reset entry.
! The 256 KiB/2 MiB cart image is byte-swapped per 16-bit word by the builder
! for MAME's raw casloopy slot (which expects little-endian words on disk).

	.section .header,"a"
	.long 0x0E000080		! vector table address (patched checksum at +8)
	.long 0				! last checksummed ROM address - 2
	.long 0				! 16-bit word checksum
	.long 0xFFFFFFFF
	.long 0x02000000		! cartridge SRAM first
	.long 0x02001FFF		! cartridge SRAM last (8 KiB)
	.long 0xFFFFFFFE
	.space 100, 0xFF

	.section .vectors,"a"
	.rept 84
	.long loopy_halt
	.endr

	.section .smallfunc,"ax"
	.global loopy_halt
loopy_halt:
	bra loopy_halt
	nop

	.section .text.reset,"ax"
	.global start
start:
	mov.l .Lstack, r15
	mov.l .Lhelper, r0
	jsr @r0
	nop
.Lhang:
	bra .Lhang
	nop
	.align 4
.Lstack:
	.long __stack_top
.Lhelper:
	.long _loopy_c_start
