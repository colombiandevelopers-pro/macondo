/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host-only test backend for the shared console HAL and real VM. GPL-2.0. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "src/ports/common/console_backend.h"
#include "src/ports/common/console_assets.h"
#include "src/vm/pcode_memory.h"

static uint8_t input;
static unsigned texts, presents;
static char last_text[41];
static MacondoVM game;
void console_video_init(void) {}
void console_video_shutdown(void) {}
void console_video_begin(void) {}
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)x; (void)y; (void)color;
    assert(strlen(s) <= 40);
    strcpy(last_text, s);
    texts++;
}
void console_video_present(void) { presents++; }
void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t w, uint16_t h, int16_t x, int16_t y, uint8_t flip) {
    (void)image; (void)sx; (void)sy; (void)w; (void)h; (void)x; (void)y; (void)flip;
}
void console_video_overlay(uint8_t r, uint8_t g, uint8_t b, uint8_t a) { (void)r; (void)g; (void)b; (void)a; }
uint8_t console_input_poll(void) { return input; }
uint16_t console_clock(void) { return 0; }
uint16_t console_clock_hz(void) { return 0; }

static void frame(uint8_t buttons) {
    input = buttons;
    console_hal_poll();
    vm_step_frame(&game);
    vm_render_frame(&game);
}

int main(int argc, char** argv) {
    assert(argc == 2);
    FILE* file = fopen(argv[1], "rb");
    assert(file);
    assert(fseek(file, 0, SEEK_END) == 0);
    long size = ftell(file);
    assert(size > 0);
    rewind(file);
    uint8_t* data = malloc((size_t)size);
    assert(data && fread(data, 1, (size_t)size, file) == (size_t)size);
    fclose(file);
    assert(PCODE_DISK_HEADER_SIZE == 31586);
    assert(!vm_load_pcode_memory(&game, data, 10));
    assert(vm_load_pcode_memory(&game, data, (uint32_t)size));
    free(data);
    assert(game.header.port == PCODE_PORT_N64);
    assert(MAX_ENTITIES == 128);
    hal_init(320, 240, "test");
    assert(!hal_load_resource(1, ASSET_SPRITE, "not-implemented.bmp"));
    assert(hal_play_sound_handle(1) == -1);
    assert(!hal_key_down((HalKey)-1));
    assert(!hal_key_pressed((HalKey)99));
    frame(0);
    assert(game.header.variables[0].value.integer == 0);
    frame(1u << HAL_KEY_FIRE);
    assert(game.header.variables[0].value.integer == 1);
    frame(1u << HAL_KEY_FIRE);
    assert(game.header.variables[0].value.integer == 1); /* pressed != held */
    frame(0);
    frame(1u << HAL_KEY_FIRE);
    assert(game.header.variables[0].value.integer == 2);
    frame(1u << HAL_KEY_RIGHT);
    frame(1u << HAL_KEY_RIGHT);
    assert(game.header.variables[0].value.integer == 4);
    frame(1u << HAL_KEY_LEFT);
    assert(game.header.variables[0].value.integer == 3);
    frame(1u << HAL_KEY_ENTER);
    assert(game.header.variables[0].value.integer == 0);
    assert(game.header.variables[1].value.integer == -1); /* unsupported clock */
    assert(game.header.variables[2].value.integer == 1); /* controller entity */
    assert(presents == 9 && texts > 0);
    hal_draw_text("abcdefghijklmnopqrstuvwxyz", 312, 224, 0);
    assert(!strcmp(last_text, "a"));
    unsigned before = texts;
    hal_draw_text("outside", 313, 224, 0);
    hal_draw_text("outside", 0, 225, 0);
    assert(texts == before);
    hal_draw_text("hi\n!", 0, 0, 0);
    assert(!strcmp(last_text, "hi?!"));
    hal_shutdown();
    return 0;
}
