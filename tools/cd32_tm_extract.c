/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Extract the Commodore CD32/CDTV trademark sector from the user's own CD32
 * extended ROM at build time (the trademark is never stored in the repo).
 *
 * The CD32 "cdstrap" module reads the sector referenced by the ISO's CDFS
 * "TM" option and compares its first 2048 bytes with a picture it unpacks
 * from ROM through debox.library (LVO -66). This tool runs that ROM code
 * unmodified on the Musashi 68020 core with a tiny fake exec.library
 * (MakeLibrary/AllocMem/OpenLibrary...), then writes the unpacked buffers.
 *
 * Usage: cd32_tm_extract <kick40060.CD32.ext> <out_cdtv.tm> <out_cd32.tm>
 * Build: gcc -O2 -I.toolchain/musashi tools/cd32_tm_extract.c
 *        .toolchain/musashi/m68kcpu.c .toolchain/musashi/m68kops.c
 *        .toolchain/musashi/m68kdasm.c .toolchain/musashi/softfloat/softfloat.c
 *        -o build/cd32_tm_extract.exe */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include "m68k.h"

#define MEM_SIZE 0x1000000u
static uint8_t *mem;
static uint32_t heap = 0x00100000u;

#define EXT_BASE   0x00E00000u
#define EXEC_BASE  0x00008000u   /* fake ExecBase (jump table below it)  */
#define GFX_BASE   0x0000C000u   /* fake graphics.library base          */
#define SENTINEL   0x00000400u   /* return address that ends a call     */
#define STUB_LO    0x00001000u   /* fake library vectors land in here   */
#define STUB_HI    0x00006000u

/* debox.library offsets inside the CD32 40.60 extended ROM. */
#define DEBOX_INIT   0x00E68008u
#define CDTV_BLOB    0x00E01058u
#define CD32_BLOB    0x00E013D4u

unsigned int m68k_read_memory_8(unsigned int a) { return mem[a & 0xFFFFFF]; }
unsigned int m68k_read_memory_16(unsigned int a) { a &= 0xFFFFFF; return (mem[a] << 8) | mem[a + 1]; }
unsigned int m68k_read_memory_32(unsigned int a) { return (m68k_read_memory_16(a) << 16) | m68k_read_memory_16(a + 2); }
void m68k_write_memory_8(unsigned int a, unsigned int v) { a &= 0xFFFFFF; if (a < EXT_BASE) mem[a] = (uint8_t)v; }
void m68k_write_memory_16(unsigned int a, unsigned int v) { m68k_write_memory_8(a, v >> 8); m68k_write_memory_8(a + 1, v); }
void m68k_write_memory_32(unsigned int a, unsigned int v) { m68k_write_memory_16(a, v >> 16); m68k_write_memory_16(a + 2, v); }
void m68k_write_memory_32_pd(unsigned int a, unsigned int v) { m68k_write_memory_32(a, v); }
unsigned int m68k_read_disassembler_8(unsigned int a) { return m68k_read_memory_8(a); }
unsigned int m68k_read_disassembler_16(unsigned int a) { return m68k_read_memory_16(a); }
unsigned int m68k_read_disassembler_32(unsigned int a) { return m68k_read_memory_32(a); }

static uint32_t rd8(uint32_t a) { return m68k_read_memory_8(a); }
static uint32_t rd16(uint32_t a) { return m68k_read_memory_16(a); }
static uint32_t rd32(uint32_t a) { return m68k_read_memory_32(a); }
static void wr8(uint32_t a, uint32_t v) { mem[a & 0xFFFFFF] = (uint8_t)v; }
static void wr16(uint32_t a, uint32_t v) { wr8(a, v >> 8); wr8(a + 1, v); }
static void wr32(uint32_t a, uint32_t v) { wr16(a, v >> 16); wr16(a + 2, v); }

static uint32_t alloc(uint32_t size, int clear) {
    uint32_t p = (heap + 7u) & ~7u;
    heap = p + size + 8u;
    if (heap >= EXT_BASE) { fprintf(stderr, "fake heap exhausted\n"); exit(2); }
    if (clear) memset(mem + p, 0, size);
    return p;
}

/* exec InitStruct(initTable a1, memory a2, size d0). */
static void init_struct(uint32_t table, uint32_t base, uint32_t size) {
    if (size) memset(mem + base, 0, size);
    uint32_t offset = 0;
    for (;;) {
        uint32_t cmd = rd8(table);
        if (!cmd) break;
        uint32_t type = (cmd >> 6) & 3, width = (cmd >> 4) & 3, count = (cmd & 15) + 1;
        table++;
        if (type == 3) { offset = (rd32(table - 1) & 0xFFFFFF); table += 3; }
        else if (type == 2) { offset = rd8(table); table++; }
        if (width == 3) { fprintf(stderr, "bad InitStruct width\n"); exit(2); }
        uint32_t unit = width == 0 ? 4 : width == 1 ? 2 : 1;
        if (unit > 1 && (table & 1)) table++;
        for (uint32_t i = 0; i < count; i++) {
            uint32_t src = table + (type == 1 ? 0 : i * unit);
            uint32_t v = unit == 4 ? rd32(src) : unit == 2 ? rd16(src) : rd8(src);
            if (unit == 4) wr32(base + offset, v); else if (unit == 2) wr16(base + offset, v); else wr8(base + offset, v);
            offset += unit;
        }
        table += type == 1 ? unit : count * unit;
        if (table & 1) table++;
    }
}

/* exec MakeLibrary(vectors a0, structure a1, init a2, dataSize d0, segList d1). */
static uint32_t make_library(uint32_t vectors, uint32_t structure, uint32_t data_size) {
    uint32_t fns[256], n = 0;
    if (rd16(vectors) == 0xFFFF) {
        for (uint32_t k = vectors + 2; rd16(k) != 0xFFFF && n < 256; k += 2) {
            int16_t off = (int16_t)rd16(k);
            fns[n++] = vectors + (uint32_t)(int32_t)off;
        }
    } else {
        for (uint32_t k = vectors; rd32(k) != 0xFFFFFFFFu && n < 256; k += 4) fns[n++] = rd32(k);
    }
    uint32_t neg = (n * 6 + 3) & ~3u;
    uint32_t block = alloc(neg + data_size, 1);
    uint32_t base = block + neg;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t v = base - 6 * (i + 1);
        wr16(v, 0x4EF9); wr32(v + 2, fns[i]);
    }
    if (structure) init_struct(structure, base, 0);
    wr16(base + 16, (uint16_t)neg);
    wr16(base + 18, (uint16_t)data_size);
    return base;
}

/* Fake library vectors: each LVO of exec/graphics jumps to a distinct stub
 * address; reaching one is handled in C and returns to the caller. */
static void build_stub_library(uint32_t base, uint32_t lvos, uint32_t stub_base) {
    for (uint32_t i = 1; i <= lvos; i++) {
        uint32_t v = base - 6 * i;
        wr16(v, 0x4EF9); wr32(v + 2, stub_base + i * 2);
    }
}

static int handle_stub(uint32_t pc) {
    uint32_t d0 = m68k_get_reg(NULL, M68K_REG_D0), d1 = m68k_get_reg(NULL, M68K_REG_D1);
    uint32_t a0 = m68k_get_reg(NULL, M68K_REG_A0), a1 = m68k_get_reg(NULL, M68K_REG_A1);
    uint32_t a2 = m68k_get_reg(NULL, M68K_REG_A2);
    uint32_t result = 0;
    int lvo, gfx = pc >= 0x5000u;
    lvo = -(int)(((pc - (gfx ? 0x5000u : 0x1000u)) / 2u) * 6u);
    if (!gfx) {
        switch (lvo) {
        case -84: result = make_library(a0, a1, d0); (void)a2; (void)d1; break; /* MakeLibrary */
        case -78: init_struct(a1, a2, d0); break;                                  /* InitStruct  */
        case -198: result = alloc(d0 ? d0 : 4, (d1 & 0x10000u) != 0); break;       /* AllocMem    */
        case -684: result = alloc(d0 ? d0 : 4, (d1 & 0x10000u) != 0); break;       /* AllocVec    */
        case -210: case -690: case -396: case -414: case -120: case -126:
        case -132: case -138: break;          /* FreeMem FreeVec AddLibrary CloseLibrary Disable/Enable/Forbid/Permit */
        case -552: case -408: result = GFX_BASE; break;                            /* OpenLibrary */
        case -624: memmove(mem + a1, mem + a0, d0); break;                          /* CopyMem     */
        case -630: memmove(mem + a1, mem + a0, d0); break;                          /* CopyMemQuick*/
        default:
            fprintf(stderr, "unhandled exec LVO %d\n", lvo);
            return -1;
        }
    } else {
        fprintf(stderr, "unhandled graphics LVO %d\n", lvo);
        return -1;
    }
    m68k_set_reg(M68K_REG_D0, result);
    uint32_t sp = m68k_get_reg(NULL, M68K_REG_A7);
    m68k_set_reg(M68K_REG_PC, rd32(sp));
    m68k_set_reg(M68K_REG_A7, sp + 4);
    return 0;
}

/* Call ROM code at pc with the given registers until it returns to SENTINEL. */
static uint32_t call(uint32_t pc, const uint32_t regs[16]) {
    for (int i = 0; i < 15; i++) m68k_set_reg((m68k_register_t)(M68K_REG_D0 + i), regs[i]);
    uint32_t sp = 0x000FF000u - 4;
    wr32(sp, SENTINEL);
    m68k_set_reg(M68K_REG_A7, sp);
    m68k_set_reg(M68K_REG_PC, pc);
    for (unsigned long steps = 0; steps < 200000000ul; steps++) {
        uint32_t now = m68k_get_reg(NULL, M68K_REG_PC);
        if (now == SENTINEL) return m68k_get_reg(NULL, M68K_REG_D0);
        if (now >= STUB_LO && now < STUB_HI) {
            if (handle_stub(now)) { fprintf(stderr, "stopped at pc %06x\n", now); exit(3); }
            continue;
        }
        if (now < 0x1000u) { fprintf(stderr, "wild pc %06x\n", now); exit(3); }
        m68k_execute(1);
    }
    fprintf(stderr, "ROM call did not return\n");
    exit(3);
}

static int unpack(uint32_t debox, uint32_t blob, const char *path) {
    uint32_t size = rd32(blob + 8);
    if (size == 0 || size > 0x10000u) { fprintf(stderr, "unexpected blob size %u\n", size); return 1; }
    uint32_t dest = alloc(size, 1);
    uint32_t regs[16] = {0};
    regs[8] = 0;            /* a0 */
    regs[9] = blob;         /* a1 = packed data */
    regs[10] = dest;        /* a2 = destination */
    regs[14] = debox;       /* a6 */
    uint32_t r = call(debox - 66, regs);
    if (r != 0 && r != size) fprintf(stderr, "debox returned %d\n", (int32_t)r);
    FILE *f = fopen(path, "wb");
    if (!f) { perror(path); return 1; }
    fwrite(mem + dest, 1, 2048, f);
    fclose(f);
    unsigned nz = 0;
    for (unsigned i = 0; i < 2048; i++) nz += mem[dest + i] != 0;
    printf("%s: %u bytes unpacked, %u non-zero bytes in the TM sector\n", path, size, nz);
    return nz == 0;
}

int main(int argc, char **argv) {
    if (argc != 4) { fprintf(stderr, "usage: %s <cd32 ext rom> <out cdtv.tm> <out cd32.tm>\n", argv[0]); return 1; }
    mem = calloc(1, MEM_SIZE);
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror(argv[1]); return 1; }
    size_t n = fread(mem + EXT_BASE, 1, 0x80000, f);
    fclose(f);
    if (n != 0x80000 || memcmp(mem + 0xE67E6A, "debox.library", 13) != 0) {
        fprintf(stderr, "%s is not the CD32 40.60 extended ROM (debox.library not found)\n", argv[1]);
        return 1;
    }
    build_stub_library(EXEC_BASE, 140, 0x1000u);
    build_stub_library(GFX_BASE, 160, 0x5000u);
    wr32(4, EXEC_BASE);
    m68k_init();
    m68k_set_cpu_type(M68K_CPU_TYPE_68020);
    m68k_pulse_reset();
    m68k_set_reg(M68K_REG_SR, 0x2700);
    uint32_t regs[16] = {0};
    regs[14] = EXEC_BASE;
    uint32_t debox = call(DEBOX_INIT, regs);
    if (!debox) { fprintf(stderr, "debox.library init failed\n"); return 1; }
    int bad = unpack(debox, CDTV_BLOB, argv[2]);
    bad |= unpack(debox, CD32_BLOB, argv[3]);
    return bad;
}
