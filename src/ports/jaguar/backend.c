/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Jaguar native object-list/framebuffer backend. GPL-2.0.
 * GNU ELF/COFF startup; no old a.out compiler, rmac or SDK CRT required.
 */
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#include "game_console_font.h"
#define REG16(address) (*(volatile uint16_t*)(address))
#define REG32(address) (*(volatile uint32_t*)(address))
#define WIDTH 320
#define HEIGHT 240

/* OP bitmap descriptors must be double-phrase aligned. Keeping both the
 * list and buffers on 64-byte boundaries also avoids linker-layout-dependent
 * OP fetches seen with the original 8-byte alignment. */
static uint16_t framebuffers[2][WIDTH * HEIGHT] __attribute__((aligned(64)));
static volatile uint32_t object_list[10] __attribute__((aligned(64)));
static uint32_t bitmap_low, bitmap_link;
static volatile uint16_t pending, visible;
static volatile uint32_t vblanks;
static uint16_t drawing;
extern void jaguar_install_vector(void);
static volatile uint16_t tom_enable=1;
#define AUDIO_FRAMES 512u
#define AUDIO_RATE 7990u
static int16_t audio_ring[AUDIO_FRAMES*2];
static volatile uint16_t audio_read, audio_write;
static volatile bool sound_ready;
static volatile uint32_t audio_underruns;
void console_audio_platform_pump(void) {
    if (!sound_ready) return;
    int16_t block[128];
    unsigned budget=4;
    while (budget-- && AUDIO_FRAMES-(uint16_t)(audio_write-audio_read)>=64) {
        console_audio_mix(block,64,AUDIO_RATE);
        uint16_t start=audio_write;
        for (unsigned i=0;i<64;i++) {
            unsigned slot=(start+i)&(AUDIO_FRAMES-1);
            audio_ring[slot*2]=block[i*2]; audio_ring[slot*2+1]=block[i*2+1];
        }
        audio_write=(uint16_t)(start+64);
    }
}
bool console_audio_platform_init(void) {
    audio_read=audio_write=0; audio_underruns=0; sound_ready=true;
    console_audio_platform_pump();
    REG16(0xf14000)=0x81fe; /* cancel DAC mute */
    REG32(0xf1a148)=REG32(0xf1a14c)=0;
    REG32(0xf1a154)=0x15; /* internal SSI clock, falling edge, word strobes */
    REG32(0xf1a150)=51;   /* approximately 7.99 kHz */
    tom_enable=0x11;
    REG16(0xf000e0)=tom_enable;
    REG16(0xf10020)=0x0404;
    REG16(0xf10000)=63;
    REG16(0xf10002)=51; /* same 3328 RISC clocks as the SSI sample period */
    return true;
}
void console_audio_platform_shutdown(void) {
    sound_ready=false;
    REG16(0xf10020)=0x0400;
    REG16(0xf10000)=REG16(0xf10002)=0;
    tom_enable=1; REG16(0xf000e0)=0x1001;
    REG32(0xf1a148)=REG32(0xf1a14c)=0;
}

void jaguar_vblank_c(void) {
    uint16_t next = pending;
    /* The object processor advances DATA and decrements HEIGHT each field. */
    object_list[4] = ((uint32_t)framebuffers[next] << 8) | bitmap_link;
    object_list[5] = bitmap_low;
    visible = next;
    vblanks++;
}
/* Both TOM video and JERRY PIT1 share the 68000 level-2 vector. The PIT
 * writes already-mixed samples; expensive mixing stays in foreground code. */
void jaguar_interrupt_c(void) {
    uint16_t status=REG16(0xf000e0);
    uint16_t jerry=REG16(0xf10020);
    if (sound_ready && (jerry&4)) {
        int16_t left=0,right=0;
        uint16_t next=audio_read;
        if (next!=audio_write) {
            unsigned slot=next&(AUDIO_FRAMES-1);
            left=audio_ring[slot*2]; right=audio_ring[slot*2+1];
            audio_read=(uint16_t)(next+1);
        } else audio_underruns++;
        REG32(0xf1a148)=(uint16_t)left; REG32(0xf1a14c)=(uint16_t)right;
        REG16(0xf10020)=0x0404;
    }
    if (status&1) jaguar_vblank_c();
    REG16(0xf000e0)=0x1000|((status&1)?0x100:0)|tom_enable;
    REG16(0xf000e2)=0;
}
void console_video_init(void) {
    uint16_t ntsc = REG16(0xf14002) & 0x10;
    uint16_t width = ntsc ? 1409 : 1381, hmid = ntsc ? 823 : 843;
    uint16_t height = ntsc ? 241 : 287, vmid = ntsc ? 266 : 322;
    uint16_t vdb = vmid - height, vde = vmid + height;
    uint32_t stop = (uint32_t)&object_list[8];
    uint32_t link_low = (stop & 0x7ffu) << 21;
    bitmap_link = stop >> 11;
    bitmap_low = link_low | (HEIGHT << 14) | (((vdb + height - HEIGHT) & ~1u) << 3);
    REG16(0xf00028) = 0;
    REG16(0xf00038) = hmid - width / 2 + 4;
    REG16(0xf0003a) = hmid - width / 2 + 4;
    REG16(0xf0003c) = ((width / 2 - 1) | 0x400);
    REG16(0xf00040) = vde; /* vertical blank begins after the full canvas */
    REG16(0xf00042) = vdb;
    REG16(0xf00046) = vdb;
    REG16(0xf00048) = 0xffff;
    REG32(0xf0002a) = 0;
    REG16(0xf00058) = 0;
    object_list[0] = bitmap_link;
    object_list[1] = link_low | 0x8003 | (vde << 3); /* O_BRLT: object Y < VC */
    object_list[2] = bitmap_link;
    object_list[3] = link_low | 0x4003 | (vdb << 3); /* O_BRGT: object Y > VC */
    /* 16bpp, one phrase gap, width 80 phrases (320 pixels). */
    object_list[6] = 80 >> 4;
    object_list[7] = 0xc000 | (80u << 18) | (80u << 28) | ((width/4-WIDTH)/2);
    object_list[8] = 0;
    object_list[9] = 4;
    pending = visible = 0;
    jaguar_vblank_c();
    uint32_t list = (uint32_t)object_list;
    REG32(0xf00020) = (list << 16) | (list >> 16);
    jaguar_install_vector();
    REG16(0xf0004e) = vde | 1;
    REG16(0xf000e0) = 0x101;
    REG16(0xf00028) = 0x6c7;
    __asm__ volatile("move.w #0x2000,%%sr" ::: "memory");
}
void console_video_shutdown(void) { REG16(0xf000e0) = 0x100; }
#define BLIT(offset) REG32(0xf02200u+(offset))
static void blitter_wait(void) {
    while (!(BLIT(0x38)&1)) console_audio_update();
}
static bool blitter_width(unsigned width, uint32_t* flags) {
    unsigned exponent=2, mantissa=width;
    if (!width) return false;
    while (mantissa<4 && exponent) { mantissa<<=1; exponent--; }
    while (mantissa>7 && !(mantissa&1)) { mantissa>>=1; exponent++; }
    if (mantissa<4 || mantissa>7 || exponent>15) return false;
    *flags=((exponent<<2)|(mantissa-4))<<9;
    return true;
}
void console_video_begin_noclear(void) {
    drawing = visible ^ 1u;
}
void console_video_begin(void) {
    drawing = visible ^ 1u;
    blitter_wait();
    BLIT(0x00)=(uint32_t)framebuffers[drawing];
    BLIT(0x04)=0x4220; /* 16-bit, 320-pixel stride, phrase mode */
    BLIT(0x0c)=0;
    BLIT(0x10)=0x10000u|((uint16_t)-WIDTH);
    BLIT(0x68)=BLIT(0x6c)=0;
    BLIT(0x3c)=((uint32_t)HEIGHT<<16)|WIDTH;
    BLIT(0x38)=0x01810200; /* pattern zero, replace, update destination rows */
    blitter_wait();
}
void console_video_image(const ConsoleImage* image,uint16_t sx,uint16_t sy,
                         uint16_t width,uint16_t height,int16_t x,int16_t y,uint8_t flip) {
    uint32_t source_flags;
    if (!image || !image->pixels || !width || !height || sx+width>image->width || sy+height>image->height) return;
    if (flip || !blitter_width(image->width,&source_flags) || ((uintptr_t)image->pixels&7)) {
        console_raster_image(console_video_canvas(),image,sx,sy,width,height,x,y,flip); return;
    }
    int w=width,h=height,dx=x,dy=y;
    if (dx<0) { sx-=dx; w+=dx; dx=0; }
    if (dy<0) { sy-=dy; h+=dy; dy=0; }
    if (dx+w>WIDTH) w=WIDTH-dx;
    if (dy+h>HEIGHT) h=HEIGHT-dy;
    if (w<=0 || h<=0) return;
    blitter_wait();
    BLIT(0x00)=(uint32_t)framebuffers[drawing];
    BLIT(0x04)=0x14220; /* 16-bit, 320 stride, pixel addressing */
    BLIT(0x0c)=((uint32_t)dy<<16)|(uint16_t)dx;
    BLIT(0x10)=0x10000u|(uint16_t)-w;
    BLIT(0x24)=(uint32_t)image->pixels;
    BLIT(0x28)=source_flags|0x10020;
    BLIT(0x2c)=0xffffffff;
    BLIT(0x30)=((uint32_t)sy<<16)|sx;
    BLIT(0x34)=0x10000u|(uint16_t)-w;
    BLIT(0x68)=BLIT(0x6c)=0;
    BLIT(0x3c)=((uint32_t)h<<16)|(uint16_t)w;
    BLIT(0x38)=0x09800601; /* source, replace, transparent zero, row steps */
    blitter_wait();
}
static uint8_t fade_mask[WIDTH*HEIGHT/8] __attribute__((aligned(64)));
void console_video_overlay(uint8_t red,uint8_t green,uint8_t blue,uint8_t alpha) {
    if (!alpha) return;
    /* Hardware bit expansion gives a bounded-cost ordered dissolve instead of
     * a per-pixel 68000 RGB blend. Full opacity is exact; 64 Bayer levels keep
     * the 16-bit image untouched between fading pixels. */
    static const uint8_t bayer[64]={0,32,8,40,2,34,10,42,48,16,56,24,50,18,58,26,
        12,44,4,36,14,46,6,38,60,28,52,20,62,30,54,22,
        3,35,11,43,1,33,9,41,51,19,59,27,49,17,57,25,
        15,47,7,39,13,45,5,37,63,31,55,23,61,29,53,21};
    unsigned coverage=((unsigned)alpha*64+127)/255;
    uint32_t rows[8];
    for (unsigned y=0;y<8;y++) {
        uint8_t mask=0;
        for (unsigned x=0;x<8;x++) if (bayer[y*8+x]<coverage) mask|=0x80u>>x;
        rows[y]=(uint32_t)mask*0x01010101u;
    }
    uint32_t* words=(uint32_t*)fade_mask;
    for (unsigned y=0;y<HEIGHT;y++) for (unsigned x=0;x<WIDTH/32;x++) words[y*(WIDTH/32)+x]=rows[y&7];
    uint16_t color=((uint16_t)(red>>3)<<11)|((uint16_t)(blue>>3)<<6)|(green>>2);
    uint32_t pattern=((uint32_t)color<<16)|color;
    blitter_wait();
    BLIT(0x00)=(uint32_t)framebuffers[drawing]; BLIT(0x04)=0x14220;
    BLIT(0x0c)=0; BLIT(0x10)=0x10000u|(uint16_t)-WIDTH;
    BLIT(0x24)=(uint32_t)fade_mask; BLIT(0x28)=0x14200;
    BLIT(0x2c)=0xffffffff; BLIT(0x30)=0; BLIT(0x34)=0x10000u|(uint16_t)-WIDTH;
    BLIT(0x68)=BLIT(0x6c)=pattern;
    BLIT(0x3c)=((uint32_t)HEIGHT<<16)|WIDTH;
    BLIT(0x38)=0x05810601; /* source bits select opaque pattern pixels */
    blitter_wait();
}
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!s || y <= -8 || y >= HEIGHT) return;
    while (*s && x < WIDTH) {
        const unsigned char* glyph = console_font[(unsigned char)*s++ & 127];
        if (x >= 0 && x + 8 <= WIDTH && y >= 0 && y + 8 <= HEIGHT) {
            uint16_t *dst = framebuffers[drawing] + (uint32_t)y * WIDTH + (uint16_t)x;
            for (int row = 0; row < 8; row++, dst += WIDTH) {
                uint8_t bits = glyph[row];
                if (!bits) continue;
                if (bits & 0x80u) dst[0] = 0xffff;
                if (bits & 0x40u) dst[1] = 0xffff;
                if (bits & 0x20u) dst[2] = 0xffff;
                if (bits & 0x10u) dst[3] = 0xffff;
                if (bits & 0x08u) dst[4] = 0xffff;
                if (bits & 0x04u) dst[5] = 0xffff;
                if (bits & 0x02u) dst[6] = 0xffff;
                if (bits & 0x01u) dst[7] = 0xffff;
            }
        } else {
            for (int row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                if (!bits || y + row < 0 || y + row >= HEIGHT) continue;
                uint16_t *dst = framebuffers[drawing] + (uint32_t)(y + row) * WIDTH;
                for (int col = 0; col < 8; col++)
                    if (x + col >= 0 && x + col < WIDTH && (bits & (0x80u >> col)))
                        dst[x + col] = 0xffff;
            }
        }
        x += 8;
    }
}
void console_video_present(void) {
    pending = drawing;
    while (visible != drawing) { console_audio_update(); __asm__ volatile("nop"); }
}
uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    REG16(0xf14000) = 0x81fe;
    uint32_t b = ~REG32(0xf14000);
    if (b & (1u << 26)) keys |= 1u << HAL_KEY_LEFT;
    if (b & (1u << 27)) keys |= 1u << HAL_KEY_RIGHT;
    if (b & (1u << 24)) keys |= 1u << HAL_KEY_UP;
    if (b & (1u << 25)) keys |= 1u << HAL_KEY_DOWN;
    if (b & 2) keys |= 1u << HAL_KEY_FIRE;
    if (b & 1) keys |= 1u << HAL_KEY_ENTER;
    REG16(0xf14000) = 0x81f7;
    if (~REG32(0xf14000) & 2) keys |= 1u << HAL_KEY_ESC;
    return keys;
}
uint16_t console_clock(void) { return (uint16_t)vblanks; }
uint16_t console_clock_hz(void) { return (REG16(0xf14002) & 0x10) ? 60 : 50; }
ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {framebuffers[drawing], WIDTH, HEIGHT, WIDTH, CONSOLE_RBG556};
    return canvas;
}
