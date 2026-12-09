/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* AES/MVS memory-card BIOS service; no raw backup-RAM overwrite. GPL-2.0. */
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"
#define R8(a) (*(volatile uint8_t*)(a))
#define R16(a) (*(volatile uint16_t*)(a))
#define R32(a) (*(volatile uint32_t*)(a))
extern void neogeo_card_call(void);
/* BIOS restores this region before USER; our CRT deliberately excludes it
 * from BSS clearing. Direct writes below are restricted to the BIOS-owned
 * block for our per-game NGH, never bookkeeping or another game's bank. */
static volatile uint8_t backup_shadow[512] __attribute__((used,section(".bss.neogeo_backup"),aligned(4)));
static volatile uint8_t* bram(void) {
    if (R8(0x10fd82)!=1) return NULL;
    unsigned slot=R8(0xd00108);
    if (slot>=8 || R16(0xd00124+slot*4)!=MACONDO_SAVE_NGH) return NULL;
    unsigned block=R16(0xd00126+slot*4);
    return block<8?(volatile uint8_t*)(0xd00320u+block*0x1000u):NULL;
}
size_t console_storage_capacity(void) { return bram() || (R8(0x380000)&0x30)==0?512:0; }
static uint8_t transfer(uint8_t command, const uint8_t* data, size_t size) {
    R8(0x10fdc4)=command;
    R32(0x10fdc8)=(uint32_t)data;
    R16(0x10fdcc)=(uint16_t)size;
    R16(0x10fdce)=MACONDO_SAVE_NGH;
    R16(0x10fdd0)=0;
    neogeo_card_call();
    return R8(0x10fdc6);
}
bool console_storage_load(uint8_t* data, size_t size) {
    if (size!=512 || !console_storage_capacity()) return false;
    volatile uint8_t* bank=bram();
    if (bank) { for (unsigned i=0;i<512;i++) data[i]=bank[i]; return true; }
    uint8_t result=transfer(2,data,size);
    if (result==0x82) { memset(data,255,size); return true; }
    return result==0;
}
bool console_storage_store(const uint8_t* data, size_t size) {
    if (size!=512 || !console_storage_capacity()) return false;
    volatile uint8_t* bank=bram();
    if (bank) {
        uint16_t status;
        __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(status) :: "memory","cc");
        R8(0x3a001d)=1;
        for (unsigned i=0;i<512;i++) { bank[i]=data[i]; backup_shadow[i]=data[i]; }
        R8(0x3a000d)=1;
        bool ok=true;
        for (unsigned i=0;i<512;i++) if (bank[i]!=data[i]) ok=false;
        __asm__ volatile("move.w %0,%%sr" :: "d"(status) : "memory","cc");
        return ok;
    }
    return transfer(3,data,size)==0;
}
