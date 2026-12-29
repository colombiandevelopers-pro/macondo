/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
#pragma once
#include <stdint.h>

/* Transparent SuperFX 2 (GSU-2) coprocessor interface for the SNES native port.
 *
 * When MACO_SNES_SUPERFX is 0 (default for Mode 7 / LoROM FastROM games like
 * maco_kart), all functions compile to lightweight no-ops with zero ROM/RAM
 * overhead. When enabled (MACO_SNES_SUPERFX=1, CARTRIDGETYPE $15), the SNES
 * runs real GSU-2 RISC code from GSU RAM ($70:0000) at 21.47 MHz.
 */
#ifndef MACO_SNES_SUPERFX
#define MACO_SNES_SUPERFX 0
#endif

void maco_sfx_init(void);
uint8_t maco_sfx_available(void);
void maco_sfx_clear(uint16_t fill_word, uint16_t dest_offset, uint16_t word_count);
void maco_sfx_draw_vline(int16_t x, int16_t y, uint16_t height, uint8_t color);
void maco_sfx_fill_rect(int16_t x, int16_t y, uint16_t w, uint16_t h, uint8_t color);
void maco_sfx_present_vram(uint16_t ram_offset, uint16_t vram_word_addr, uint16_t byte_count);
void maco_sfx_rc_init(void);
void maco_sfx_rc_render(int16_t px_maco, int16_t py_maco, int16_t ang_deg,
                        const int16_t *map_cells, int16_t *zbuf_out);
uint8_t *maco_sfx_rc_tilemap_ptr(void);
