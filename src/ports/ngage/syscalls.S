/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Symbian EKA1 SVC wrappers for the native N-Gage ARMv4T runtime. GPL-2.0.
 *
 * EKA1 returns from an SVC by loading the PC from LR, so each wrapper saves LR,
 * points LR at the instruction after SVC (mov lr, pc makes LR = A+8, the next
 * instruction after the four-byte SVC) and restores it normally on return. */
.syntax unified
.arm
.text

.macro NG_SVC name, imm
    .global \name
    .type \name, %function
\name:
    push {r4, lr}
    mov lr, pc
    svc #\imm
    pop {r4, pc}
    .size \name, . - \name
.endm

/* UserSvr::HalGet / user_svr_hal_get: (function, param) -> result */
NG_SVC ng_hal_get, 0x800083

/* tick_count: () -> ticks at 64 Hz */
NG_SVC ng_tick_count, 0x70

/* EKA1 object executor: (attribute, create_info, request_status) */
NG_SVC ng_eka1_executor, 0xC00076

/* EKA1 synchronous session IPC: (session, function, args[4], status) */
NG_SVC ng_session_send, 0xC000BF

/* EKA2L1 HLE dispatch bridge (audio DSP stream); SVC 0xC10000. */
NG_SVC ng_hle_dispatch, 0xC10000

/* DebugPrint diagnostic: (TDesC8*, mode) */
NG_SVC ng_debug_print, 0x56
