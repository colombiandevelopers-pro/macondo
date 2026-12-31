/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Clipped software rasterizer shared by framebuffer consoles. GPL-2.0. */
#ifndef MACONDO_CONSOLE_RASTER_H
#define MACONDO_CONSOLE_RASTER_H
#include "console_assets.h"
#define CONSOLE_RGBA5551 0
#define CONSOLE_RGB565 1
#define CONSOLE_BGR555 2
#define CONSOLE_RBG556 3
#define CONSOLE_GRB555 4
#define CONSOLE_XRGB8888 5
#define CONSOLE_ABGR8888 6
#define CONSOLE_RGB555 7
typedef struct {
    uint16_t* pixels;
    uint16_t width, height, stride;
    uint8_t format;
} ConsoleCanvas;
ConsoleCanvas console_video_canvas(void);
void console_raster_image(ConsoleCanvas canvas, const ConsoleImage* image, uint16_t sx, uint16_t sy,
                          uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip);
void console_raster_image_ex(ConsoleCanvas canvas, const ConsoleImage* image, int16_t cx, int16_t cy,
                             uint8_t flip, int16_t scale_x, int16_t scale_y, uint8_t alpha);
void console_raster_image_rotscale(ConsoleCanvas canvas, const ConsoleImage* image,
                                   int16_t cx, int16_t cy, uint8_t flip,
                                   int16_t scale_x, int16_t scale_y,
                                   int16_t angle, uint8_t alpha);
void console_raster_mode7(ConsoleCanvas canvas, const ConsoleImage* floor_img,
                          const ConsoleImage* sky_img, int16_t cam_x, int16_t cam_y,
                          int16_t cam_a, int16_t zoom, int16_t sky_scroll,
                          int16_t horizon_y);
void console_raster_mode7_set_options(uint8_t oob_mode, uint8_t fog_strength, uint8_t fog_rows);
void console_raster_mode7_get_options(uint8_t* oob_mode, uint8_t* fog_strength, uint8_t* fog_rows);
void console_raster_overlay(ConsoleCanvas canvas, uint8_t r, uint8_t g, uint8_t b, uint8_t alpha);
void console_raster_clear(ConsoleCanvas canvas, uint8_t r, uint8_t g, uint8_t b);
#endif
