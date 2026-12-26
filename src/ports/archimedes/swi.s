; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Acorn Archimedes (RISC OS 3) entry point, SWI veneers and the Norcroft C
; division runtime. Assembled with the Norcroft armasm (little-endian).
; The game is loaded at &8000 with *LOAD and entered with *GO: the entry
; clears the zero-initialised data, puts the stack at the top of the
; application slot (OS_GetEnv) and calls maco_run. GPL-2.0.

        AREA    |!!!ArcEntry|, CODE, READONLY
        ENTRY
        IMPORT  maco_run
        IMPORT  |Image$$ZI$$Base|
        IMPORT  |Image$$ZI$$Limit|
        EXPORT  arc_start
arc_start
        SWI     &20010                  ; XOS_GetEnv -> r1 = RAM limit
        MOV     sp, r1
        LDR     r0, zi_base
        LDR     r2, zi_limit
        MOV     r3, #0
zi_loop
        CMP     r0, r2
        STRLO   r3, [r0], #4
        BLO     zi_loop
        MOV     fp, #0
        BL      maco_run
        SWI     &11                     ; OS_Exit
zi_base  DCD    |Image$$ZI$$Base|
zi_limit DCD    |Image$$ZI$$Limit|

        AREA    |C$$code|, CODE, READONLY

        EXPORT  arc_writec              ; void arc_writec(int c)
arc_writec
        SWI     &20000                  ; XOS_WriteC
        MOV     pc, lr

        EXPORT  arc_byte                ; int arc_byte(int a, int x, int y): r1 | r2 << 8
arc_byte
        SWI     &20006                  ; XOS_Byte
        AND     r0, r1, #&FF
        AND     r2, r2, #&FF
        ORR     r0, r0, r2, LSL #8
        MOV     pc, lr

        EXPORT  arc_vduvars             ; void arc_vduvars(const int *in, int *out)
arc_vduvars
        SWI     &20031                  ; XOS_ReadVduVariables
        MOV     pc, lr

        EXPORT  arc_dynamic_size        ; int arc_dynamic_size(int area): bytes
arc_dynamic_size
        SWI     &2005C                  ; XOS_ReadDynamicArea -> r1 = size
        MOV     r0, r1
        MOV     pc, lr

        EXPORT  arc_dynamic_change      ; void arc_dynamic_change(int area, int delta)
arc_dynamic_change
        SWI     &2002A                  ; XOS_ChangeDynamicArea
        MOV     pc, lr

        EXPORT  arc_monotonic           ; int arc_monotonic(void): centiseconds
arc_monotonic
        SWI     &20042                  ; XOS_ReadMonotonicTime
        MOV     pc, lr

        EXPORT  arc_sound_enable        ; int arc_sound_enable(int state)
arc_sound_enable
        SWI     &60141                  ; XSound_Enable
        MOV     pc, lr

        EXPORT  arc_sound_configure     ; void arc_sound_configure(int channels)
arc_sound_configure
        STMFD   sp!, {r4, lr}
        MOV     r1, #0
        MOV     r2, #0
        MOV     r3, #0
        MOV     r4, #0
        SWI     &60140                  ; XSound_Configure
        LDMFD   sp!, {r4, pc}

        EXPORT  arc_sound_attach        ; void arc_sound_attach(int channel, int voice)
arc_sound_attach
        SWI     &60185                  ; XSound_AttachVoice
        MOV     pc, lr

        EXPORT  arc_sound_control       ; void arc_sound_control(int ch, int amp, int pitch, int dur)
arc_sound_control
        SWI     &60189                  ; XSound_Control
        MOV     pc, lr

        EXPORT  arc_rma_alloc           ; void *arc_rma_alloc(unsigned int size)
arc_rma_alloc
        STMFD   sp!, {r4-r5, lr}
        MOV     r3, r0
        MOV     r0, #6                  ; Claim block from RMA
        SWI     &2001E                  ; XOS_Module
        MOVVS   r0, #0
        MOVVC   r0, r2
        LDMFD   sp!, {r4-r5, pc}

        EXPORT  arc_file_load           ; int arc_file_load(const char *path, void *dst)
arc_file_load
        STMFD   sp!, {r4-r5, lr}
        MOV     r2, r1
        MOV     r1, r0
        MOV     r0, #16                 ; Load named file to r2
        MOV     r3, #0
        SWI     &20008                  ; XOS_File
        MOVVS   r0, #-1
        MOVVC   r0, #0
        LDMFD   sp!, {r4-r5, pc}

; Norcroft division runtime: __rt_udiv/__rt_sdiv take a1 = divisor,
; a2 = dividend and return a1 = quotient, a2 = remainder; the *10 forms
; take the dividend in a1.
        EXPORT  __rt_udiv
__rt_udiv
        MOV     a3, a1
        MOV     a1, #0
        CMP     a3, #0
        MOVEQ   pc, lr
        MOV     a4, #1
udiv_shift
        CMP     a3, #&80000000
        CMPCC   a3, a2
        MOVCC   a3, a3, LSL #1
        MOVCC   a4, a4, LSL #1
        BCC     udiv_shift
udiv_loop
        CMP     a2, a3
        SUBCS   a2, a2, a3
        ADDCS   a1, a1, a4
        MOVS    a4, a4, LSR #1
        MOVNE   a3, a3, LSR #1
        BNE     udiv_loop
        MOV     pc, lr

        EXPORT  __rt_sdiv
__rt_sdiv
        STMFD   sp!, {v1, v2, lr}
        MOV     v1, a1
        MOV     v2, a2
        CMP     a1, #0
        RSBMI   a1, a1, #0
        CMP     a2, #0
        RSBMI   a2, a2, #0
        BL      __rt_udiv
        TEQ     v1, v2
        RSBMI   a1, a1, #0
        CMP     v2, #0
        RSBMI   a2, a2, #0
        LDMFD   sp!, {v1, v2, pc}

        EXPORT  __rt_udiv10
__rt_udiv10
        MOV     a2, a1
        MOV     a1, #10
        B       __rt_udiv

        EXPORT  __rt_sdiv10
__rt_sdiv10
        MOV     a2, a1
        MOV     a1, #10
        B       __rt_sdiv

        END
