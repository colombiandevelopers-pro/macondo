/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Headless trace of a native Amiga payload (MACONDO.BIN linked at 0x10000)
 * on the Musashi 68020 core. Custom chip registers are plain RAM except
 * INTREQR (always reports VBLANK) and the CIAs; exception vectors point to
 * a trap so a crash reports the exception number and the faulting PC.
 * Usage: amiga_payload_trace <MACONDO.BIN> <steps> [cpu 0|20] */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "m68k.h"

static uint8_t *mem;
#define TRAP_BASE 0x00000800u
static unsigned last_exception = 0;

static uint32_t rd(uint32_t a, int n) {
    a &= 0xFFFFFF;
    if (a == 0xDFF01E || a == 0xDFF01F) return n == 1 ? (a & 1 ? 0x20 : 0) : 0x0020; /* INTREQR */
    if (a == 0xDFF006) { static uint16_t v; v += 0x101; return n == 1 ? v >> 8 : v; } /* VHPOSR */
    uint32_t v = 0;
    for (int i = 0; i < n; i++) v = (v << 8) | mem[(a + i) & 0xFFFFFF];
    return v;
}
static void wr(uint32_t a, uint32_t v, int n) {
    a &= 0xFFFFFF;
    for (int i = n - 1; i >= 0; i--) { mem[(a + i) & 0xFFFFFF] = (uint8_t)v; v >>= 8; }
}
unsigned int m68k_read_memory_8(unsigned int a) { return rd(a, 1); }
unsigned int m68k_read_memory_16(unsigned int a) { return rd(a, 2); }
unsigned int m68k_read_memory_32(unsigned int a) { return rd(a, 4); }
void m68k_write_memory_8(unsigned int a, unsigned int v) { wr(a, v, 1); }
void m68k_write_memory_16(unsigned int a, unsigned int v) { wr(a, v, 2); }
void m68k_write_memory_32(unsigned int a, unsigned int v) { wr(a, v, 4); }
void m68k_write_memory_32_pd(unsigned int a, unsigned int v) { wr(a, v, 4); }
unsigned int m68k_read_disassembler_8(unsigned int a) { return rd(a, 1); }
unsigned int m68k_read_disassembler_16(unsigned int a) { return rd(a, 2); }
unsigned int m68k_read_disassembler_32(unsigned int a) { return rd(a, 4); }

#define HIST 4096
int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: %s payload steps [0|20]\n", argv[0]); return 1; }
    mem = calloc(1, 0x1000000);
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror(argv[1]); return 1; }
    size_t n = fread(mem + 0x10000, 1, 0x7E000 - 0x10000, f);
    fclose(f);
    unsigned long steps = strtoul(argv[2], NULL, 0);
    int cpu = argc > 3 ? atoi(argv[3]) : 20;
    for (unsigned v = 2; v < 256; v++) wr(v * 4, TRAP_BASE + v * 2, 4);
    for (unsigned v = 0; v < 256; v++) wr(TRAP_BASE + v * 2, 0x4E71, 2); /* nop sled, detected by PC */
    wr(0, 0x0007F000, 4); wr(4, 0x00010000, 4);
    m68k_init();
    m68k_set_cpu_type(cpu == 0 ? M68K_CPU_TYPE_68000 : M68K_CPU_TYPE_68020);
    m68k_pulse_reset();
    m68k_set_reg(M68K_REG_SR, 0x2700);
    m68k_set_reg(M68K_REG_PC, 0x10000);
    printf("payload %zu bytes, cpu 680%02d\n", n, cpu);
    uint32_t hist[HIST]; unsigned h = 0;
    uint16_t color = 0xFFFF;
    for (unsigned long s = 0; s < steps; s++) {
        uint32_t pc = m68k_get_reg(NULL, M68K_REG_PC);
        hist[h++ % HIST] = pc;
        if (pc >= TRAP_BASE && pc < TRAP_BASE + 512) {
            unsigned vec = (pc - TRAP_BASE) / 2;
            uint32_t sp = m68k_get_reg(NULL, M68K_REG_A7);
            printf("EXCEPTION vector %u at step %lu; stacked SR %04x PC %08x\n",
                   vec, s, rd(sp, 2), rd(sp + 2, 4));
            printf("last PCs:");
            for (unsigned k = 0; k < 24; k++) printf(" %06x", hist[(h - 25 + k) % HIST]);
            printf("\n");
            return 2;
        }
        uint16_t c = (uint16_t)rd(0xDFF180, 2);
        if (c != color) { printf("step %lu: COLOR00=%03x pc=%06x\n", s, c, pc); color = c; }
        m68k_execute(1);
    }
    uint32_t pc = m68k_get_reg(NULL, M68K_REG_PC);
    printf("no exception after %lu steps, pc=%06x COP1LC=%04x%04x DMACON-set=%04x\n", steps, pc,
           rd(0xDFF080, 2), rd(0xDFF082, 2), rd(0xDFF096, 2));
    /* histogram of the last 4096 PCs: show the distinct ones */
    printf("recent PCs:");
    for (unsigned k = 0; k < 32; k++) printf(" %06x", hist[(h - 33 + k) % HIST]);
    printf("\n");
    return 0;
}
