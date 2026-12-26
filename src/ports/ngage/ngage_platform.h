/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Shared N-Gage EKA1 platform declarations. GPL-2.0. */
#ifndef MACONDO_NGAGE_PLATFORM_H
#define MACONDO_NGAGE_PLATFORM_H
#include <stdint.h>

/* Actual EKA1 HAL/SVC adapter (syscalls.S). */
uint32_t ng_hal_get(uint32_t function, void *param);
uint32_t ng_tick_count(void);
uint32_t ng_hle_dispatch(uint32_t id, uint32_t a1, uint32_t a2, uint32_t a3);
int32_t ng_eka1_executor(uint32_t attribute, void *create_info, void *status);
int32_t ng_session_send(uint32_t session, int32_t function, uint32_t *args, void *status);
void ng_debug_print(void *tdes, int32_t mode);

#endif
