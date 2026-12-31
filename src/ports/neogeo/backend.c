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
#include "mode7_neogeo.h"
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
    next_sprite = ng_m7_active ? NG_M7_OBJ_SPR : 1;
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
    if (ng_m7_active) {
        uint8_t fixed_changed = native_fixed_force || memcmp(native_fixed, native_fixed_last, sizeof(native_fixed));
        uint16_t ready = vblanks;
        uint16_t sr;
        while (vblanks == ready) { __asm__ volatile("nop"); }
        __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(sr) : : "memory");
        ng_m7_flip_buffers();
        if (next_sprite < previous_sprites) {
            unsigned i;
            ng_m7_vram_addr((uint16_t)(0x8200u + next_sprite));
            VRAM_INCREMENT = 1;
            for (i = next_sprite; i < previous_sprites; i++) {
                VRAM_DATA = 1u;
                __asm__ volatile("nop" : : : "memory");
            }
        }
        if (fixed_changed) {
            unsigned i;
            VRAM_INCREMENT = 1;
            for (i = 0; i < 1280u; i++) {
                if (native_fixed_force || native_fixed[i] != native_fixed_last[i]) {
                    ng_m7_vram_addr((uint16_t)(0x7000u + i));
                    VRAM_DATA = native_fixed[i];
                    native_fixed_last[i] = native_fixed[i];
                }
            }
            native_fixed_force = 0;
        }
        if (native_palette_dirty) {
            volatile uint16_t *palette = (volatile uint16_t *)0x400000;
            unsigned i;
            for (i = 0; i < (CONSOLE_IMAGE_COUNT + 2u) * 16u && i < 4095u; i++) palette[i] = native_palette[i];
            palette[4095] = native_palette[4095];
            native_palette_dirty = 0;
        }
        __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "memory");
        previous_sprites = next_sprite;
        last_frame = vblanks;
        return;
    }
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
    if (ng_m7_active) {
        unsigned columns = (width + 15) / 16, rows = (height + 15) / 16, stride = (image->height + 15) / 16;
        unsigned col;
        if (flip & 1) x -= (int16_t)(columns * 16 - width);
        if (flip & 2) y -= (int16_t)(rows * 16 - height);
        if (rows > 32) rows = 32;
        for (col = 0; col < columns && next_sprite < NG_M7_MAX_SPR; col++) {
            unsigned source_col = (flip & 1) ? columns - 1 - col : col;
            int px = x + (int)(col * 16);
            unsigned sprite, row;
            if (px <= -16 || px >= 320) continue;
            sprite = next_sprite++;
            ng_m7_vram_addr((uint16_t)(sprite * 64u));
            VRAM_INCREMENT = 1;
            for (row = 0; row < rows; row++) {
                unsigned source_row = (flip & 2) ? rows - 1 - row : row;
                VRAM_DATA = console_image_tile(image, (uint16_t)((sx/16+source_col)*stride + sy/16+source_row));
                __asm__ volatile("nop" : : : "memory");
                VRAM_DATA = (uint16_t)((image->native_palette << 8) | (flip & 3));
                __asm__ volatile("nop" : : : "memory");
            }
            ng_m7_vram_addr((uint16_t)(0x8000u + sprite));
            VRAM_DATA = 0x0fffu;
            ng_m7_vram_addr((uint16_t)(0x8200u + sprite));
            VRAM_DATA = (uint16_t)((((512 - y) & 511) << 7) | rows);
            ng_m7_vram_addr((uint16_t)(0x8400u + sprite));
            VRAM_DATA = (uint16_t)((px & 511) << 7);
        }
        return;
    }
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
#ifdef MACONDO_NEOGEO_M7_DICT_BASE
    for (unsigned bank = 0; bank <= CONSOLE_IMAGE_COUNT + 1u; bank++) for (unsigned index = 0; index < 16; index++) {
#else
    for (unsigned bank = 0; bank <= CONSOLE_IMAGE_COUNT; bank++) for (unsigned index = 0; index < 16; index++) {
#endif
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

#ifdef MACONDO_NEOGEO_M7_DICT_BASE
void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    (void)floor_img;
    if (!ng_m7_scb_ready) {
        unsigned i;
        volatile uint16_t *pal = (volatile uint16_t *)0x400000;
        for (i = 0; i < 16u; i++) {
            uint16_t c = native_color(console_native_palettes[MACONDO_NEOGEO_M7_DICT_PAL][i]);
            pal[MACONDO_NEOGEO_M7_DICT_PAL * 16u + i] = c;
            native_palette[MACONDO_NEOGEO_M7_DICT_PAL * 16u + i] = c;
        }
    }
    ng_m7_render(console_m7_floor, MACONDO_NEOGEO_M7_W, MACONDO_NEOGEO_M7_H,
                 MACONDO_NEOGEO_M7_SHIFT, MACONDO_NEOGEO_M7_DICT_BASE,
                 MACONDO_NEOGEO_M7_DICT_PAL, sky_img,
                 cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy, &next_sprite);
}
#else
void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    (void)floor_img; (void)sky_img; (void)cam_x; (void)cam_y;
    (void)cam_a; (void)zoom; (void)sky_scroll; (void)sky_sy;
}
#endif

/* Perspective-scaled sprites using native Neo Geo LSPC2 SCB2 hardware shrink! */
void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    unsigned columns, rows, stride, col, row;
    int32_t dw, dh, h_sh, v_sh, draw_x, draw_y;
    uint16_t scb2;
    (void)angle_deg;
    if (!image || !image->width || !image->height || alpha < 16u) return;
    if (sx_pct <= 0) sx_pct = 100;
    if (sy_pct <= 0) sy_pct = 100;
    if (sx_pct > 100) sx_pct = 100; /* Neo Geo shrinks only (max 1:1) */
    if (sy_pct > 100) sy_pct = 100;
    columns = (image->width + 15) / 16;
    rows = (image->height + 15) / 16;
    stride = rows;
    if (rows > 32) rows = 32;
    dw = ((int32_t)image->width * sx_pct + 50) / 100;
    dh = ((int32_t)image->height * sy_pct + 50) / 100;
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;
    h_sh = ((int32_t)15 * sx_pct + 50) / 100;
    v_sh = ((int32_t)255 * sy_pct + 50) / 100;
    if (h_sh < 0) h_sh = 0;
    if (h_sh > 15) h_sh = 15;
    if (v_sh < 1) v_sh = 1;
    if (v_sh > 255) v_sh = 255;
    scb2 = (uint16_t)((h_sh << 8) | v_sh);
    draw_x = (int32_t)cx - (dw >> 1);
    draw_y = (int32_t)cy - (dh >> 1);
    if (!ng_m7_active) {
        console_video_image(image, 0, 0, image->width, image->height,
                            (int16_t)draw_x, (int16_t)draw_y, flip);
        return;
    }
    for (col = 0; col < columns && next_sprite < NG_M7_MAX_SPR; col++) {
        unsigned source_col = (flip & 1) ? columns - 1 - col : col;
        int px = (int)draw_x + (int)((col * (unsigned)dw) / columns);
        unsigned sprite;
        if (px <= -16 || px >= 320) continue;
        sprite = next_sprite++;
        ng_m7_vram_addr((uint16_t)(sprite * 64u));
        VRAM_INCREMENT = 1;
        for (row = 0; row < rows; row++) {
            unsigned source_row = (flip & 2) ? rows - 1 - row : row;
            VRAM_DATA = console_image_tile(image, (uint16_t)(source_col * stride + source_row));
            __asm__ volatile("nop" : : : "memory");
            VRAM_DATA = (uint16_t)((image->native_palette << 8) | (flip & 3));
            __asm__ volatile("nop" : : : "memory");
        }
        ng_m7_vram_addr((uint16_t)(0x8000u + sprite));
        VRAM_DATA = scb2;
        ng_m7_vram_addr((uint16_t)(0x8200u + sprite));
        VRAM_DATA = (uint16_t)((((512 - (int)draw_y) & 511) << 7) | rows);
        ng_m7_vram_addr((uint16_t)(0x8400u + sprite));
        VRAM_DATA = (uint16_t)((px & 511) << 7);
    }
}
