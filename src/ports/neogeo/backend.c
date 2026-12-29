/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Neo Geo fixed-layer backend; AES/MVS BIOS services. GPL-2.0. */
#include "../common/console_assets.h"
#include "game_console_assets.h"
#define REG8(address) (*(volatile uint8_t*)(address))
#define REG16(address) (*(volatile uint16_t*)(address))
#define VRAM_ADDRESS REG16(0x3c0000)
#define VRAM_DATA REG16(0x3c0002)
#define VRAM_INCREMENT REG16(0x3c0004)
#ifdef MACONDO_NATIVE_AOT
#include "native_display.h"
#endif
static volatile uint16_t vblanks;
static uint16_t last_frame, next_sprite, previous_sprites;
static uint8_t previous_alpha = 255;
static uint16_t draw_sr;
static uint16_t native_color(uint16_t pixel) {
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    return ((r & 1) << 14) | ((g & 1) << 13) | ((b & 1) << 12) | ((r >> 1) << 8) | ((g >> 1) << 4) | (b >> 1);
}
void rom_callback_VBlank(void) {
    /* BIOS credit/start processing may select its own palette/fixed bank.
       Restore the cartridge's banks after the BIOS handler every VBlank. */
    REG8(0x3a000f) = 1;
    REG8(0x3a001b) = 1;
    vblanks++;
}

void console_video_init(void) {
    REG8(0x3a000f) = 1; /* select palette bank 0 before writing colors */
    REG8(0x3a0001) = 1; /* disable shadow */
    REG16(0x400000) = 0x8000;
    REG16(0x400002) = 0x0fff;
    REG16(0x400004) = 0x0555;
    REG8(0x3a001b) = 1; /* cartridge fixed layer */
    last_frame = vblanks;
    next_sprite = 1;
    previous_sprites = 384;
    previous_alpha = 255;
    console_video_overlay(0, 0, 0, 0);
}
void console_video_shutdown(void) {}
void console_video_begin(void) {
#ifdef MACONDO_NATIVE_AOT
    next_sprite = 1;
    native_display_begin();
    return;
#endif
    /* The BIOS VBlank handler writes the same VRAM address/increment ports.
       If it interrupts a strip upload, subsequent words corrupt SCB/fixed RAM.
       Keep each complete display update atomic, then service pending VBlank. */
    __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(draw_sr) : : "memory");
    VRAM_ADDRESS = 0x8200;
    VRAM_INCREMENT = 1;
    /* A zero height is NOT hidden on Neo Geo: it means a full-height strip.
       Use one tile at Y=0, outside the 16..239 visible scanlines. */
    for (unsigned i = 0; i < previous_sprites; i++) VRAM_DATA = 1;
    next_sprite = 1;
    VRAM_ADDRESS = 0x7000;
    VRAM_INCREMENT = 1;
    for (unsigned i = 0; i < 1280; i++) VRAM_DATA = 255;
}
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!s || x < 0 || x >= 320 || y < 0 || y >= 240) return;
#ifdef MACONDO_NATIVE_AOT
    native_display_text(s, x, y);
    return;
#endif
    /* The first 16 scanlines are overscan. Map the virtual HUD to the 28
       visible fixed-layer rows, so SCORE at y=4 is not cropped away. */
    VRAM_ADDRESS = 0x7000 + ((x / 8) << 5) + 2 + y * 28 / 240;
    VRAM_INCREMENT = 32;
    while (*s && x < 320) { VRAM_DATA = (unsigned char)*s++; x += 8; }
}
void console_video_present(void) {
#ifdef MACONDO_NATIVE_AOT
    uint8_t fixed_changed = native_fixed_force || memcmp(native_fixed, native_fixed_last, sizeof(native_fixed));
    uint16_t ready = vblanks;
    while (vblanks == ready) { __asm__ volatile("nop"); }
    native_display_commit(next_sprite, previous_sprites, fixed_changed);
    previous_sprites = next_sprite;
    last_frame = vblanks;
    return;
#endif
    previous_sprites = next_sprite;
    __asm__ volatile("move.w %0,%%sr" : : "d"(draw_sr) : "memory");
    while (vblanks == last_frame) { __asm__ volatile("nop"); }
    last_frame = vblanks;
}
uint16_t console_input_poll_ex(void) {
#ifdef MACONDO_NATIVE_AOT
    /* The AOT runtime owns VBlank and polls the ports directly. BIOS input
       processing also writes display RAM, which must not race our map strips. */
    uint8_t b = (uint8_t)~REG8(0x300000);
#else
    uint8_t b = REG8(0x10fd96);
#endif
    uint16_t keys = 0;
    if (b & 4) keys |= 1u << HAL_KEY_LEFT;
    if (b & 8) keys |= 1u << HAL_KEY_RIGHT;
    if (b & 1) keys |= 1u << HAL_KEY_UP;
    if (b & 2) keys |= 1u << HAL_KEY_DOWN;
    if (b & 16) keys |= 1u << HAL_KEY_FIRE;
    if (b & 32) keys |= 1u << HAL_KEY_ESC;
    if (b & 64) keys |= 1u << HAL_KEY_X;   /* Neo Geo C button */
    if (b & 128) keys |= 1u << HAL_KEY_Y;  /* Neo Geo D button */
#ifdef MACONDO_NATIVE_AOT
    if (~REG8(0x380000) & 1) keys |= 1u << HAL_KEY_ENTER;
    if (~REG8(0x380000) & 2) keys |= 1u << HAL_KEY_SELECT;
#else
    if (REG8(0x10fdac) & 1) keys |= 1u << HAL_KEY_ENTER;
    if (REG8(0x10fdac) & 2) keys |= 1u << HAL_KEY_SELECT;
#endif
    return keys;
}
uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }
void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    if (!image || !width || !height || x >= 320 || y >= 240 || x+(int)width <= 0 || y+(int)height <= 0 ||
        sx%16 || sy%16 || sx+width > image->width || sy+height > image->height || (flip & 4)) return;
#ifdef MACONDO_NATIVE_AOT
    native_display_image(image, sx, sy, width, height, x, y, flip, &next_sprite);
    return;
#endif
    unsigned columns = (width+15)/16, rows = (height+15)/16, stride = (image->height+15)/16;
    if (flip & 1) x -= columns*16-width;
    if (flip & 2) y -= rows*16-height;
    for (unsigned col = 0; col < columns && next_sprite < 381; col++) {
        unsigned source_col = (flip & 1) ? columns-1-col : col;
        int px = x+col*16;
        if (px <= -16 || px >= 320) continue;
        unsigned sprite = next_sprite++;
        VRAM_ADDRESS = sprite*64;
        VRAM_INCREMENT = 1;
        for (unsigned row = 0; row < rows && row < 32; row++) {
            unsigned source_row = (flip & 2) ? rows-1-row : row;
            VRAM_DATA = console_image_tile(image,
                    (sx/16+source_col)*stride + sy/16+source_row);
            VRAM_DATA = (image->native_palette << 8) | (flip & 3);
        }
        VRAM_ADDRESS = 0x8000+sprite;
        VRAM_DATA = 0x0fff;
        VRAM_ADDRESS = 0x8200+sprite;
        VRAM_DATA = (((512-y)&511) << 7) | (rows > 32 ? 32 : rows);
        VRAM_ADDRESS = 0x8400+sprite;
        VRAM_DATA = (px & 511) << 7;
    }
}
void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    if (!alpha && !previous_alpha) return;
    previous_alpha = alpha;
#ifdef MACONDO_NATIVE_AOT
    uint16_t* palette = native_palette;
    native_palette_dirty = 1;
#else
    volatile uint16_t* palette = (volatile uint16_t*)0x400000;
#endif
    for (unsigned bank = 0; bank <= CONSOLE_IMAGE_COUNT; bank++) for (unsigned index = 0; index < 16; index++) {
        uint16_t color = console_native_palettes[bank][index];
        unsigned r = ((color >> 11)*(255-alpha) + (red >> 3)*alpha)/255;
        unsigned g = (((color >> 6)&31)*(255-alpha) + (green >> 3)*alpha)/255;
        unsigned b = (((color >> 1)&31)*(255-alpha) + (blue >> 3)*alpha)/255;
        palette[bank*16+index] = native_color((r << 11) | (g << 6) | (b << 1) | 1);
    }
    palette[4095] = native_color(((red >> 3)*alpha/255 << 11) | ((green >> 3)*alpha/255 << 6) | ((blue >> 3)*alpha/255 << 1) | 1);
}
uint16_t console_clock(void) { return vblanks; }
uint16_t console_clock_hz(void) { return (REG16(0x3c0006) & 8) ? 50 : 60; }
