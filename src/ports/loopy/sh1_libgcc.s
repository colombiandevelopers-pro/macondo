! Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
! SH-1 compatible replacements for the SH-2 libgcc helpers used by the
! Casio Loopy native runtime (SH7021 has no BRAF/BT.S/DT/MUL.L/DMULS.L/DMULU.L).
! The shift/division helpers below clobber only r0 (the return register) and T;
! r1-r7 are preserved so GCC's register-constrained libcall expectations remain
! safe. The DMUL helpers are called from generated wrappers that save r0-r7,
! PR and SR, and receive the two 32-bit operands in r4/r5.

	.text

! GCC emits calls to these helpers for signed right shifts by a constant.
! SH-1 only shifts by one, so expand them as repeated SHAR on r0; r4 and all
! other registers are preserved (only r0 and T may be clobbered).
	.macro DEFINE_ASHIFTRT n
	.global ___ashiftrt_r4_\n
___ashiftrt_r4_\n:
	mov	r4,r0
	.rept \n
	shar	r0
	.endr
	rts
	nop
	.endm
	DEFINE_ASHIFTRT 0
	DEFINE_ASHIFTRT 1
	DEFINE_ASHIFTRT 2
	DEFINE_ASHIFTRT 3
	DEFINE_ASHIFTRT 4
	DEFINE_ASHIFTRT 5
	DEFINE_ASHIFTRT 6
	DEFINE_ASHIFTRT 7
	DEFINE_ASHIFTRT 8
	DEFINE_ASHIFTRT 9
	DEFINE_ASHIFTRT 10
	DEFINE_ASHIFTRT 11
	DEFINE_ASHIFTRT 12
	DEFINE_ASHIFTRT 13
	DEFINE_ASHIFTRT 14
	DEFINE_ASHIFTRT 15
	DEFINE_ASHIFTRT 16
	DEFINE_ASHIFTRT 17
	DEFINE_ASHIFTRT 18
	DEFINE_ASHIFTRT 19
	DEFINE_ASHIFTRT 20
	DEFINE_ASHIFTRT 21
	DEFINE_ASHIFTRT 22
	DEFINE_ASHIFTRT 23
	DEFINE_ASHIFTRT 24
	DEFINE_ASHIFTRT 25
	DEFINE_ASHIFTRT 26
	DEFINE_ASHIFTRT 27
	DEFINE_ASHIFTRT 28
	DEFINE_ASHIFTRT 29
	DEFINE_ASHIFTRT 30
	DEFINE_ASHIFTRT 31

! D = MACH:MACL = (unsigned)r4 * (unsigned)r5 (full 64-bit product)
	.global	__maco_dmulu
__maco_dmulu:
	mov	r4,r6
	mov	r5,r7
	extu.w	r6,r0
	extu.w	r7,r1
	mov	r6,r2
	shlr16	r2
	mov	r7,r3
	shlr16	r3
	mulu.w	r0,r1
	sts	macl,r4
	mulu.w	r2,r3
	sts	macl,r5
	mulu.w	r2,r1
	sts	macl,r2
	mulu.w	r0,r3
	sts	macl,r3
	mov	r2,r0
	clrt
	addc	r3,r0
	movt	r1
	mov	r0,r2
	shll16	r2
	mov	r4,r3
	clrt
	addc	r2,r3
	movt	r4
	shlr16	r0
	shll16	r1
	add	r0,r1
	add	r5,r1
	add	r4,r1
	lds	r3,macl
	lds	r1,mach
	rts
	nop

! D = MACH:MACL = (signed)r4 * (signed)r5 (full 64-bit product)
	.global	__maco_dmuls
__maco_dmuls:
	mov	r4,r6
	mov	r5,r7
	extu.w	r6,r0
	extu.w	r7,r1
	mov	r6,r2
	shlr16	r2
	mov	r7,r3
	shlr16	r3
	mulu.w	r0,r1
	sts	macl,r4
	mulu.w	r2,r3
	sts	macl,r5
	mulu.w	r2,r1
	sts	macl,r2
	mulu.w	r0,r3
	sts	macl,r3
	mov	r2,r0
	clrt
	addc	r3,r0
	movt	r1
	mov	r0,r2
	shll16	r2
	mov	r4,r3
	clrt
	addc	r2,r3
	movt	r4
	shlr16	r0
	shll16	r1
	add	r0,r1
	add	r5,r1
	add	r4,r1
	mov	r6,r0
	shar	r0
	and	r7,r0
	mov	r7,r2
	shar	r2
	and	r6,r2
	sub	r0,r1
	sub	r2,r1
	lds	r3,macl
	lds	r1,mach
	rts
	nop

! unsigned r0 = (unsigned)r4 << (r0 & 31)   (SH GCC shift helper ABI)
	.global	___ashlsi3_r0
	.global	___ashlsi3
___ashlsi3:
	mov	r5,r0
___ashlsi3_r0:
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov	r0,r1
	mov	#31,r2
	and	r2,r1
	mov	r4,r0
	mov	#16,r2
	tst	r2,r1
	bt	1f
	shll16	r0
1:
	mov	#8,r2
	tst	r2,r1
	bt	2f
	shll8	r0
2:
	mov	#4,r2
	tst	r2,r1
	bt	3f
	shll2	r0
	shll2	r0
3:
	mov	#2,r2
	tst	r2,r1
	bt	4f
	shll2	r0
4:
	mov	#1,r2
	tst	r2,r1
	bt	5f
	shll	r0
5:
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	rts
	nop

! unsigned r0 = (unsigned)r4 >> (r0 & 31)
	.global	___lshrsi3_r0
	.global	___lshrsi3
___lshrsi3:
	mov	r5,r0
___lshrsi3_r0:
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov	r0,r1
	mov	#31,r2
	and	r2,r1
	mov	r4,r0
	mov	#16,r2
	tst	r2,r1
	bt	11f
	shlr16	r0
11:
	mov	#8,r2
	tst	r2,r1
	bt	12f
	shlr8	r0
12:
	mov	#4,r2
	tst	r2,r1
	bt	13f
	shlr2	r0
	shlr2	r0
13:
	mov	#2,r2
	tst	r2,r1
	bt	14f
	shlr2	r0
14:
	mov	#1,r2
	tst	r2,r1
	bt	15f
	shlr	r0
15:
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	rts
	nop

! signed r0 = (signed)r4 >> (r5 & 31); _r0 variant takes count in r0
	.global	___ashrsi3
	.global	___ashrsi3_r0
___ashrsi3:
	mov	r5,r0
___ashrsi3_r0:
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov	r0,r1
	mov	#31,r2
	and	r2,r1
	mov	r4,r0
21:
	tst	r1,r1
	bt	22f
	shar	r0
	add	#-1,r1
	bra	21b
	nop
22:
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	rts
	nop

! unsigned r0 = r4 / r5 (r5 == 0 is undefined, matching libgcc)
	.global	___udivsi3
___udivsi3:
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	r3,@-r15
	mov.l	r6,@-r15
	mov	r4,r0
	mov	#0,r1
	mov	r5,r2
	mov	#32,r3
31:
	shll	r0
	rotcl	r1
	bt	33f
	cmp/hs	r2,r1
	bf	34f
33:
	sub	r2,r1
	or	#1,r0
34:
	add	#-1,r3
	tst	r3,r3
	bf	31b
	mov.l	@r15+,r6
	mov.l	@r15+,r3
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	rts
	nop

! signed r0 = (signed)r4 / (signed)r5
	.global	___sdivsi3
___sdivsi3:
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	r3,@-r15
	mov.l	r4,@-r15
	mov.l	r6,@-r15
	mov	#0,r3
	tst	r4,r4
	bt	41f
	neg	r4,r0
	mov	#1,r3
	bra	42f
	nop
41:
	mov	r4,r0
42:
	tst	r5,r5
	bt	43f
	neg	r5,r2
	mov	#1,r4
	xor	r4,r3
	bra	44f
	nop
43:
	mov	r5,r2
44:
	mov	#0,r1
	mov	#32,r6
45:
	shll	r0
	rotcl	r1
	bt	47f
	cmp/hs	r2,r1
	bf	48f
47:
	sub	r2,r1
	or	#1,r0
48:
	add	#-1,r6
	tst	r6,r6
	bf	45b
	tst	r3,r3
	bt	49f
	neg	r0,r0
49:
	mov.l	@r15+,r6
	mov.l	@r15+,r4
	mov.l	@r15+,r3
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	rts
	nop
