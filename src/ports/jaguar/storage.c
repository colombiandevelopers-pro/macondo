/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original 93C46/Microwire cartridge EEPROM driver (64 x 16 bits). GPL-2.0.
 * GPIO wiring: DI/clock at F14800, CS strobe F15000, DO=JOY1 bit zero.
 * EEPROM must actually be present on the cartridge/development board.
 */
#include "../common/save.h"
#include "../common/console_backend.h"
#include "../common/audio.h"
#define R16(a) (*(volatile uint16_t*)(a))
static void delay(void) { __asm__ volatile("nop\nnop\nnop\nnop\nnop\nnop" ::: "memory"); }
static void select_reset(void) { (void)R16(0xf15000); delay(); }
static void send_bits(uint16_t value, unsigned count) {
    while (count) { count--; R16(0xf14800)=(value>>count)&1; delay(); }
}
static uint16_t read_word(unsigned address) {
    select_reset(); send_bits(0x180|(address&63),9);
    uint16_t value=0;
    for (unsigned bit=0;bit<16;bit++) {
        (void)R16(0xf14800); delay(); value=(uint16_t)((value<<1)|(R16(0xf14000)&1));
    }
    select_reset(); return value;
}
static bool write_word(unsigned address, uint16_t value) {
    if (read_word(address)==value) return true;
    select_reset(); send_bits(0x130,9); /* EWEN */
    select_reset(); send_bits(0x140|(address&63),9); send_bits(value,16);
    select_reset();
    /* Ready reporting varies between fitted chips. Two real VBlanks exceed
     * the 11 ms conservative programming interval on PAL and NTSC. */
    uint16_t start=console_clock();
    while ((uint16_t)(console_clock()-start)<2) { console_audio_update(); __asm__ volatile("nop"); }
    select_reset(); send_bits(0x100,9); select_reset(); /* EWDS */
    return read_word(address)==value;
}
size_t console_storage_capacity(void) { return 128; }
bool console_storage_load(uint8_t* data, size_t size) {
    if (size!=128) return false;
    for (unsigned i=0;i<64;i++) { uint16_t v=read_word(i); data[i*2]=v>>8; data[i*2+1]=v; }
    return true;
}
bool console_storage_store(const uint8_t* data, size_t size) {
    if (size!=128 || !write_word(0,0)) return false;
    for (unsigned i=2;i<64;i++) if (!write_word(i,((uint16_t)data[i*2]<<8)|data[i*2+1])) return false;
    if (!write_word(1,((uint16_t)data[2]<<8)|data[3])) return false;
    return write_word(0,((uint16_t)data[0]<<8)|data[1]);
}
