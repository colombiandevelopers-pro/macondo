/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Fast host encoder: raw YUV420p frames -> PlayStation 1 MDEC BS v2 bitstream.
 *
 * Usage: ps1_mdec_enc <width> <height> <quant_scale> <in.yuv> <out.bs_pack>
 *
 * Output format (written per frame):
 *   uint32_t bs_byte_len   (multiple of 4)
 *   uint8_t  bs_data[bs_byte_len]  (PS1 BS v2: 8-byte header + bitstream + 0xFE00 pad)
 *
 * Matches PSn00bSDK's default DecDCTReset(0) / DecDCTPutEnv(NULL, 0) tables
 * (iq[0] = 2, standard MPEG-1 intra quantizer matrix for indices 1..63).
 */

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static const uint8_t ZIGZAG_ORDER[64] = {
     0,  1,  5,  6, 14, 15, 27, 28,
     2,  4,  7, 13, 16, 26, 29, 42,
     3,  8, 12, 17, 25, 30, 41, 43,
     9, 11, 18, 24, 31, 40, 44, 53,
    10, 19, 23, 32, 39, 45, 52, 54,
    20, 22, 33, 38, 46, 51, 55, 60,
    21, 34, 37, 47, 50, 56, 59, 61,
    35, 36, 48, 49, 57, 58, 62, 63
};

static uint8_t inv_zigzag[64];

static const uint8_t QUANT_TABLE[64] = {
     2, 16, 19, 22, 26, 27, 29, 34,
    16, 16, 22, 24, 27, 29, 34, 37,
    19, 22, 26, 27, 29, 34, 34, 38,
    22, 22, 26, 27, 29, 34, 37, 40,
    22, 26, 27, 29, 32, 35, 40, 48,
    26, 27, 29, 32, 35, 40, 48, 58,
    26, 27, 29, 34, 38, 46, 56, 69,
    27, 29, 35, 38, 46, 56, 69, 83
};

static float dct_mat[8][8];

typedef struct {
    uint8_t run;
    uint8_t level;
    uint8_t bits;
    uint16_t code;
} VlcEntry;

/* Standard MPEG-1 Table B.14 (dct_coeff_next; without sign bit). */
static const VlcEntry AC_VLC[] = {
    { 0,  1,  2, 0x0003}, /* 11 (EOB is 10) */
    { 1,  1,  3, 0x0003}, /* 011 */
    { 0,  2,  4, 0x0004}, /* 0100 */
    { 2,  1,  4, 0x0005}, /* 0101 */
    { 0,  3,  5, 0x0005}, /* 00101 */
    { 4,  1,  5, 0x0006}, /* 00110 */
    { 3,  1,  5, 0x0007}, /* 00111 */
    { 7,  1,  6, 0x0004}, /* 000100 */
    { 6,  1,  6, 0x0005}, /* 000101 */
    { 1,  2,  6, 0x0006}, /* 000110 */
    { 5,  1,  6, 0x0007}, /* 000111 */
    { 2,  2,  7, 0x0004}, /* 0000100 */
    { 9,  1,  7, 0x0005}, /* 0000101 */
    { 0,  4,  7, 0x0006}, /* 0000110 */
    { 8,  1,  7, 0x0007}, /* 0000111 */
    {13,  1,  8, 0x0020}, /* 00100000 */
    { 0,  6,  8, 0x0021}, /* 00100001 */
    {12,  1,  8, 0x0022}, /* 00100010 */
    {11,  1,  8, 0x0023}, /* 00100011 */
    { 3,  2,  8, 0x0024}, /* 00100100 */
    { 1,  3,  8, 0x0025}, /* 00100101 */
    { 0,  5,  8, 0x0026}, /* 00100110 */
    {10,  1,  8, 0x0027}, /* 00100111 */
    {16,  1, 10, 0x0008}, /* 0000001000 */
    { 5,  2, 10, 0x0009}, /* 0000001001 */
    { 0,  7, 10, 0x000a}, /* 0000001010 */
    { 2,  3, 10, 0x000b}, /* 0000001011 */
    { 1,  4, 10, 0x000c}, /* 0000001100 */
    {15,  1, 10, 0x000d}, /* 0000001101 */
    {14,  1, 10, 0x000e}, /* 0000001110 */
    { 4,  2, 10, 0x000f}, /* 0000001111 */
    { 0, 11, 12, 0x0010}, /* 000000010000 */
    { 8,  2, 12, 0x0011},
    { 4,  3, 12, 0x0012},
    { 0, 10, 12, 0x0013},
    { 2,  4, 12, 0x0014},
    { 7,  2, 12, 0x0015},
    {21,  1, 12, 0x0016},
    {20,  1, 12, 0x0017},
    { 0,  9, 12, 0x0018},
    {19,  1, 12, 0x0019},
    {18,  1, 12, 0x001a},
    { 1,  5, 12, 0x001b},
    { 3,  3, 12, 0x001c},
    { 0,  8, 12, 0x001d},
    { 6,  2, 12, 0x001e},
    {17,  1, 12, 0x001f},
};

#define AC_VLC_COUNT (sizeof(AC_VLC) / sizeof(AC_VLC[0]))

typedef struct {
    uint16_t* words;
    size_t count;
    size_t cap;
    uint32_t acc;
    int bits;
} BitWriter;

static void bw_reset(BitWriter* bw) {
    bw->count = 0;
    bw->acc = 0;
    bw->bits = 0;
}

static void bw_push_word(BitWriter* bw, uint16_t w) {
    if (bw->count >= bw->cap) {
        size_t ncap = bw->cap ? bw->cap * 2 : 8192;
        uint16_t* nw = (uint16_t*)realloc(bw->words, ncap * sizeof(uint16_t));
        if (!nw) {
            fprintf(stderr, "out of memory\n");
            exit(1);
        }
        bw->words = nw;
        bw->cap = ncap;
    }
    bw->words[bw->count++] = w;
}

static void bw_put(BitWriter* bw, uint32_t code, int nbits) {
    bw->acc = (bw->acc << nbits) | (code & ((1u << nbits) - 1u));
    bw->bits += nbits;
    while (bw->bits >= 16) {
        bw->bits -= 16;
        bw_push_word(bw, (uint16_t)((bw->acc >> bw->bits) & 0xFFFFu));
    }
}

static void bw_flush(BitWriter* bw) {
    if (bw->bits > 0) {
        bw_push_word(bw, (uint16_t)((bw->acc << (16 - bw->bits)) & 0xFFFFu));
        bw->bits = 0;
        bw->acc = 0;
    }
    /* PSn00bSDK DecDCTvlc stops cleanly on 0x1FF in the 10-bit DC slot (0x7FC0). */
    bw_push_word(bw, 0x7FC0u);
    if (bw->count & 1u) bw_push_word(bw, 0x7FC0u);
}

static void init_tables(void) {
    int i, j;
    for (i = 0; i < 64; i++) {
        inv_zigzag[ZIGZAG_ORDER[i]] = (uint8_t)i;
    }
    for (i = 0; i < 8; i++) {
        float s = (float)(cos(((i ? i : 4) / 16.0) * M_PI) * 0.5);
        for (j = 0; j < 8; j++) {
            float v = (i == 0) ? (float)(cos((4.0 / 16.0) * M_PI) * 0.5)
                               : (float)(cos(((2 * j + 1) * i * M_PI) / 16.0) * 0.5);
            (void)s;
            dct_mat[i][j] = v;
        }
    }
}

static int clamp_int10(int v) {
    if (v < -512) return -512;
    if (v > 511) return 511;
    return v;
}

static void emit_ac(BitWriter* bw, int run, int level) {
    int sign = level < 0 ? 1 : 0;
    int mag = sign ? -level : level;
    size_t i;
    if (mag == 0) return;
    if (mag > 511) mag = 511;
    for (i = 0; i < AC_VLC_COUNT; i++) {
        if (AC_VLC[i].run == (uint8_t)run && AC_VLC[i].level == (uint8_t)mag) {
            bw_put(bw, AC_VLC[i].code, AC_VLC[i].bits);
            bw_put(bw, (uint32_t)sign, 1);
            return;
        }
    }
    /* PS1 BS v2 escape: 000001 (6 bits) + run (6 bits) + signed level (10 bits). */
    bw_put(bw, 0x01u, 6);
    bw_put(bw, (uint32_t)(run & 0x3Fu), 6);
    bw_put(bw, (uint32_t)(level & 0x3FFu), 10);
}

static void encode_block(BitWriter* bw, const uint8_t* plane, int stride,
                         int bx, int by, int qscale, unsigned* mdec_halfwords) {
    float src[8][8];
    float tmp[8][8];
    float coeff[64];
    int r, c, k;
    int dc;
    int run = 0;
    unsigned nrl = 1; /* DC halfword */

    for (r = 0; r < 8; r++) {
        const uint8_t* row = plane + (by + r) * stride + bx;
        for (c = 0; c < 8; c++) {
            src[r][c] = (float)row[c] - 128.0f;
        }
    }
    for (r = 0; r < 8; r++) {
        for (c = 0; c < 8; c++) {
            float sum = 0.0f;
            for (k = 0; k < 8; k++) sum += dct_mat[r][k] * src[k][c];
            tmp[r][c] = sum;
        }
    }
    for (r = 0; r < 8; r++) {
        for (c = 0; c < 8; c++) {
            float sum = 0.0f;
            for (k = 0; k < 8; k++) sum += tmp[r][k] * dct_mat[c][k];
            coeff[r * 8 + c] = sum / (float)QUANT_TABLE[r * 8 + c];
        }
    }

    dc = clamp_int10((int)lroundf(coeff[0]));
    if (dc == 511) dc = 510; /* 0x1FF is the BS end-of-stream sentinel in PSn00bSDK. */
    bw_put(bw, (uint32_t)(dc & 0x3FFu), 10);

    for (k = 1; k < 64; k++) {
        float val = coeff[inv_zigzag[k]] * (8.0f / (float)qscale);
        int q = clamp_int10((int)lroundf(val));
        if (q != 0) {
            emit_ac(bw, run, q);
            run = 0;
            nrl++;
        } else {
            run++;
        }
    }
    /* EOB: 10 (2 bits). */
    bw_put(bw, 0x2u, 2);
    nrl++; /* EOB halfword (0xFE00) */
    *mdec_halfwords += nrl;
}

static void write_u32le(FILE* fp, uint32_t v) {
    uint8_t b[4] = {(uint8_t)v, (uint8_t)(v >> 8), (uint8_t)(v >> 16), (uint8_t)(v >> 24)};
    fwrite(b, 1, 4, fp);
}

static void write_u16le(FILE* fp, uint16_t v) {
    uint8_t b[2] = {(uint8_t)v, (uint8_t)(v >> 8)};
    fwrite(b, 1, 2, fp);
}

int main(int argc, char** argv) {
    int width, height, qscale;
    FILE* fin;
    FILE* fout;
    size_t y_size, c_size, frame_bytes;
    uint8_t* frame;
    BitWriter bw;
    unsigned frames = 0;

    if (argc != 6) {
        fprintf(stderr, "Usage: %s <width> <height> <quant_scale> <in.yuv> <out.bs_pack>\n", argv[0]);
        return 1;
    }
    width = atoi(argv[1]);
    height = atoi(argv[2]);
    qscale = atoi(argv[3]);
    if (width <= 0 || height <= 0 || (width & 15) || (height & 15) || qscale < 1 || qscale > 63) {
        fprintf(stderr, "Invalid dimensions or quant_scale\n");
        return 1;
    }
    fin = fopen(argv[4], "rb");
    if (!fin) { perror(argv[4]); return 1; }
    fout = fopen(argv[5], "wb");
    if (!fout) { perror(argv[5]); fclose(fin); return 1; }

    init_tables();
    y_size = (size_t)width * (size_t)height;
    c_size = (size_t)(width / 2) * (size_t)(height / 2);
    frame_bytes = y_size + c_size * 2;
    frame = (uint8_t*)malloc(frame_bytes);
    if (!frame) { fprintf(stderr, "out of memory\n"); return 1; }
    memset(&bw, 0, sizeof(bw));

    while (fread(frame, 1, frame_bytes, fin) == frame_bytes) {
        const uint8_t* y_plane = frame;
        const uint8_t* cb_plane = frame + y_size;
        const uint8_t* cr_plane = frame + y_size + c_size;
        unsigned mdec_halfwords = 0;
        int mx, my;
        uint32_t bs_bytes;
        uint32_t mdec_words;
        uint32_t mdec0;
        size_t i;

        bw_reset(&bw);
        /* PS1 MDEC expects macroblocks in column-major order: Cr, Cb, Y0..Y3. */
        for (mx = 0; mx < width; mx += 16) {
            for (my = 0; my < height; my += 16) {
                encode_block(&bw, cr_plane, width / 2, mx / 2, my / 2, qscale, &mdec_halfwords);
                encode_block(&bw, cb_plane, width / 2, mx / 2, my / 2, qscale, &mdec_halfwords);
                encode_block(&bw, y_plane,  width,     mx,     my,     qscale, &mdec_halfwords);
                encode_block(&bw, y_plane,  width,     mx + 8, my,     qscale, &mdec_halfwords);
                encode_block(&bw, y_plane,  width,     mx,     my + 8, qscale, &mdec_halfwords);
                encode_block(&bw, y_plane,  width,     mx + 8, my + 8, qscale, &mdec_halfwords);
            }
        }
        bw_flush(&bw);
        /* Reserve 8 bytes for BS_Header (mdec0_header, quant_scale, version=2). */
        bs_bytes = 8u + (uint32_t)(bw.count * 2u);
        /* Exact MDEC word count (halfwords rounded up to 32-bit words). */
        mdec_words = (mdec_halfwords + 1u) >> 1;
        mdec0 = 0x38000000u | (mdec_words & 0xFFFFu);

        write_u32le(fout, bs_bytes);
        write_u32le(fout, mdec0);
        write_u16le(fout, (uint16_t)qscale);
        write_u16le(fout, 2u);
        for (i = 0; i < bw.count; i++) {
            write_u16le(fout, bw.words[i]);
        }
        frames++;
    }

    free(bw.words);
    free(frame);
    fclose(fin);
    fclose(fout);
    fprintf(stderr, "Encoded %u PS1 MDEC BS v2 frames (%dx%d q=%d)\n", frames, width, height, qscale);
    return frames ? 0 : 1;
}
