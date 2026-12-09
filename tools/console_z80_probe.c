/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Execute the actual assembled sound ROM on floooh/chips' Z80 CPU.
 * GPIO/YM register latches are a probe, not a YM2610 audio synthesizer. GPL-2.0.
 */
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHIPS_IMPL
#include "z80.h"
static z80_t cpu;
static uint64_t pins;
static uint8_t memory[65536], command_latch, answer, end_flags;
static uint8_t address_a,address_b,regs_b[256],active;
static unsigned keyons[6];
static bool nmi_enabled;
static unsigned long long cycles;
static void tick(bool nmi) {
    if (nmi) pins|=Z80_NMI; else pins&=~Z80_NMI;
    pins=z80_tick(&cpu,pins); cycles++;
    if (pins&Z80_MREQ) {
        uint16_t address=Z80_GET_ADDR(pins);
        if (pins&Z80_RD) { Z80_SET_DATA(pins,memory[address]); }
        else if (pins&Z80_WR) {
            assert(address>=0xf800);
            memory[address]=Z80_GET_DATA(pins);
        }
    } else if (pins&Z80_IORQ) {
        uint8_t port=(uint8_t)Z80_GET_ADDR(pins);
        if (pins&Z80_RD) {
            uint8_t value=port==0?command_latch:(port==6?end_flags:0);
            if (port==4 && cycles%16<3) value=0x80; /* busy periods */
            Z80_SET_DATA(pins,value);
        } else if (pins&Z80_WR) {
            uint8_t value=Z80_GET_DATA(pins);
            if (port==12) answer=value;
            if (port==8) nmi_enabled=true;
            if (port==24) nmi_enabled=false;
            if (port==4) address_a=value;
            if (port==5 && address_a==0x1c) end_flags&=~value;
            if (port==6) address_b=value;
            if (port==7) {
                regs_b[address_b]=value;
                if (address_b==0) {
                    if (value&0x80) active&=~(value&63);
                    else {
                        active|=value&63;
                        for (unsigned i=0;i<6;i++) if (value&(1u<<i)) keyons[i]++;
                    }
                }
            }
        }
    }
}
static void run(unsigned count) { while (count--) tick(false); }
static void send(uint8_t value) {
    assert(nmi_enabled);
    uint8_t old=answer; command_latch=value;
    for (unsigned i=0;i<20;i++) tick(true);
    for (unsigned i=0;i<50000;i++) {
        tick(false);
        if (value>3 && answer!=old) break;
    }
    if (value>3) assert(answer!=old && answer!=0x7f);
}
static void play(unsigned channel,unsigned index,unsigned offset) {
    send(0x20); send(0x40+channel); send(0x50+index);
    for (int shift=12;shift>=0;shift-=4) send(0x40+((offset>>shift)&15));
    run(20000);
}
int main(int argc,char** argv) {
    if (argc<3) { fprintf(stderr,"Usage: %s driver.bin sample-count\n",argv[0]); return 2; }
    unsigned count=(unsigned)atoi(argv[2]); assert(count>0 && count<=64);
    FILE* file=fopen(argv[1],"rb"); assert(file);
    fseek(file,0,SEEK_END); long length=ftell(file); rewind(file);
    assert(length>0x69 && length<=0x8000 && (unsigned long)length>=count*4);
    assert(fread(memory,1,(size_t)length,file)==(size_t)length); fclose(file);
    unsigned table=(unsigned)length-count*4;
    uint16_t start=memory[table]|(uint16_t)memory[table+1]<<8;
    uint16_t end=memory[table+2]|(uint16_t)memory[table+3]<<8;
    pins=z80_init(&cpu); run(30000);
    assert(answer==3 && nmi_enabled);
    play(0,0,0);
    assert(active&1);
    assert(regs_b[0x10]==(uint8_t)start && regs_b[0x18]==(uint8_t)(start>>8));
    assert(regs_b[0x20]==(uint8_t)end && regs_b[0x28]==(uint8_t)(end>>8));
    assert(regs_b[8]==0xdf);
    send(0x21); send(0x40); run(10000); assert(!(active&1));
    play(5,0,0); assert(active&32);
    unsigned before=keyons[5]; end_flags|=32; run(20000);
    assert(keyons[5]>before && !(end_flags&32));
    if (end>start) {
        play(2,0,1); assert(active&4);
        assert(regs_b[0x12]==(uint8_t)(start+1) && regs_b[0x1a]==(uint8_t)((start+1)>>8));
    }
    send(0x20); send(0x40); send(0xf0); /* invalid asset: parser recovers */
    play(1,0,0); assert(active&2);
    send(1); assert(answer==1 && cpu.pc>=0xffe0 && active==0);
    send(3); assert(answer==3 && nmi_enabled && cpu.pc<0x8000);
    play(0,0,0); assert(active&1);
    printf("z80_driver_probe=PASS cycles=%llu samples=%u\n",cycles,count);
    return 0;
}
