/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Copyright 2021 Colombian Developers. GPL-2.0. */
#ifndef MACONDO_CONSOLE_BACKEND_H
#define MACONDO_CONSOLE_BACKEND_H
#include "../../hal/hal_gfx.h"

/* Native backend coordinates use a 320x240 canvas (Jaguar clips to 200 rows).
 * poll runs BEFORE the VM update, once per frame.
 * Input bits are (1u << HalKey), active high. */
void console_video_init(void);
void console_video_shutdown(void);
void console_video_begin(void);
void console_video_text(const char* text, int16_t x, int16_t y, uint8_t color);
void console_video_present(void);
uint8_t console_input_poll(void);
/* Extended 16-bit button mask covering HAL_KEY_LEFT..HAL_KEY_R (bits 0..11).
 * Backends without X/Y/L/R inherit a weak fallback returning console_input_poll(). */
uint16_t console_input_poll_ex(void);
/* Optional multiplayer poll for players 0..3 (HAL_KEY_MAX_PLAYERS). */
uint16_t console_input_poll_player(uint8_t player);
/* Real hardware clock (not frame count); zero frequency = unavailable. */
uint16_t console_clock(void);
uint16_t console_clock_hz(void);
void console_hal_poll(void);
int macondo_console_run(void);
#endif
