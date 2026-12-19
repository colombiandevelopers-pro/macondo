/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* STM32H7B0 (Cortex-M7) vector table and reset entry. GPL-2.0.
 * The firmware boots from internal flash bank 1 at 0x08000000. Data/bss live
 * in DTCM SRAM and are initialized here before maco_run() starts. */
.syntax unified
.cpu cortex-m7
.thumb

.section .isr_vector, "a", %progbits
.global g_pfnVectors
g_pfnVectors:
    .word _estack
    .word Reset_Handler
    .word Default_Handler      /* NMI */
    .word Default_Handler      /* HardFault */
    .word Default_Handler      /* MemManage */
    .word Default_Handler      /* BusFault */
    .word Default_Handler      /* UsageFault */
    .word 0
    .word 0
    .word 0
    .word 0
    .word Default_Handler      /* SVCall */
    .word Default_Handler      /* DebugMon */
    .word 0
    .word Default_Handler      /* PendSV */
    .word Default_Handler      /* SysTick */
    .rept 160
    .word Default_Handler      /* external interrupts */
    .endr

.section .text.Reset_Handler, "ax", %progbits
.global Reset_Handler
.type Reset_Handler, %function
.thumb_func
Reset_Handler:
    /* Copy the initialized .data image from flash (LMA) into DTCM (VMA). */
    ldr r0, =_sidata
    ldr r1, =_sdata
    ldr r2, =_edata
1:
    cmp r1, r2
    bhs 2f
    ldr r3, [r0]
    str r3, [r1]
    adds r0, r0, #4
    adds r1, r1, #4
    b 1b
2:
    /* Clear .bss. */
    ldr r1, =_sbss
    ldr r2, =_ebss
    movs r3, #0
3:
    cmp r1, r2
    bhs 4f
    str r3, [r1]
    adds r1, r1, #4
    b 3b
4:
    bl maco_gw_stm32_entry
5:
    b 5b
.size Reset_Handler, .-Reset_Handler

.section .text.Default_Handler, "ax", %progbits
.global Default_Handler
.type Default_Handler, %function
.thumb_func
Default_Handler:
    b .
.size Default_Handler, .-Default_Handler
