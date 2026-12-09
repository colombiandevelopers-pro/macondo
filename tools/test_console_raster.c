/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host regression for the exact shared software rasterizer. GPL-2.0. */
#include <assert.h>
#include <string.h>
#include "src/ports/common/raster.h"
static uint16_t memory[18];
ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {memory+1,4,4,4,CONSOLE_RGBA5551};
    return canvas;
}
static void clear(void) { for (unsigned i=0;i<18;i++) memory[i]=0x1234; }
int main(void) {
    const uint16_t pixels[] = {0xf801,0x07c1,0x003f,0};
    ConsoleImage image = {2,2,pixels,0,0,0};
    ConsoleCanvas c = console_video_canvas();
    clear();
    console_raster_image(c,&image,0,0,2,2,0,0,0);
    assert(memory[1]==0xf801 && memory[2]==0x07c1 && memory[5]==0x003f && memory[6]==0x1234);
    assert(memory[0]==0x1234 && memory[17]==0x1234);
    clear();
    console_raster_image(c,&image,0,0,2,2,0,0,1);
    assert(memory[1]==0x07c1 && memory[2]==0xf801);
    clear();
    console_raster_image(c,&image,0,0,2,2,0,0,2);
    assert(memory[1]==0x003f);
    clear();
    console_raster_image(c,&image,0,0,2,2,0,0,4);
    assert(memory[2]==0x003f && memory[5]==0x07c1);
    clear();
    console_raster_image(c,&image,0,0,2,2,-1,-1,0);
    assert(memory[1]==0x1234); /* transparent last source pixel */
    console_raster_image(c,&image,0,0,2,2,-1,0,0);
    assert(memory[1]==0x07c1);
    clear();
    console_raster_image(c,&image,1,1,2,2,0,0,0);
    console_raster_image(c,&image,0,0,2,2,-20000,-20000,0);
    console_raster_image(c,&image,0,0,2,2,20000,20000,0);
    for (unsigned i=0;i<18;i++) assert(memory[i]==0x1234);
    console_raster_overlay(c,255,0,0,255);
    for (unsigned i=1;i<17;i++) assert(memory[i]==0xf801);
    assert(memory[0]==0x1234 && memory[17]==0x1234);
    for (unsigned format=0;format<4;format++) {
        c.format=format;
        clear();
        console_raster_image(c,&image,0,0,1,1,0,0,0);
        uint16_t expected[] = {0xf801,0xf800,0x801f,0xf800};
        assert(memory[1]==expected[format]);
        console_raster_overlay(c,0,0,255,255);
        uint16_t blue[] = {0x003f,0x001f,0xfc00,0x07c0};
        assert(memory[1]==blue[format]);
    }
    return 0;
}
