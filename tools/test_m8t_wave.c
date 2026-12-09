/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host regression for tone parsing, timing, PCM and invalid input. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/hal/m8t_wave.h"

static uint32_t u32(const unsigned char* p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static void reject(const char* text) {
    int size = 123;
    unsigned char* wav = m8t_make_wave((const unsigned char*)text, strlen(text), &size);
    assert(!wav);
}
int main(void) {
    const char* text = "# melody\r\n440 3 # note\r\n0 2\n880 1\n";
    int size = 0;
    unsigned char* wav = m8t_make_wave((const unsigned char*)text, strlen(text), &size);
    assert(wav && size == 44 + (int)(M8T_SAMPLE_RATE / 10u) * 2);
    assert(!memcmp(wav, "RIFF", 4) && !memcmp(wav + 8, "WAVEfmt ", 8));
    assert(u32(wav + 24) == M8T_SAMPLE_RATE && u32(wav + 40) == (uint32_t)(size - 44));
    size_t note_end = (3u * M8T_SAMPLE_RATE / 60u) * 2u + 44u;
    size_t rest_end = (5u * M8T_SAMPLE_RATE / 60u) * 2u + 44u;
    int nonzero = 0;
    for (size_t i = 44; i < note_end; i++) if (wav[i]) nonzero = 1;
    assert(nonzero);
    for (size_t i = note_end; i < rest_end; i++) assert(wav[i] == 0);
    free(wav);
    reject(""); reject("440"); reject("440 0"); reject("63 1");
    reject("2001 1"); reject("440 256"); reject("-440 1");
    reject("440 1 garbage\n"); reject("440 1\n\xff");
    char many[256 * 6 + 1] = "";
    for (unsigned i = 0; i < 256; i++) strcat(many, "440 1\n");
    reject(many);
    puts("m8t tone tests passed");
    return 0;
}
