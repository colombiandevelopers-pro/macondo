/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Desktop render-mode stress test: draws N sprites per frame with the real
   raylib HAL in each mode (immediate, atlas, instanced) and reports frame time.
   Build: see README in examples/benchmark. Usage: bench_render_modes [sprites] */
#include <stdio.h>
#include <stdlib.h>
#include "raylib.h"
#include "../src/hal/hal_gfx.h"

#define FRAMES 180

int main(int argc, char** argv) {
    int count = argc > 1 ? atoi(argv[1]) : 10000;
    static const char* names[3] = {"immediate", "atlas", "instanced"};
    static const char* paths[4] = {
        "assets/sprites/platform_coin.bmp", "assets/sprites/platform_coin_spin2.bmp",
        "assets/sprites/platform_enemy.bmp", "assets/sprites/platform_enemy_walk.bmp"
    };
    SetTraceLogLevel(LOG_WARNING);
    hal_init(320, 240, "render mode stress");
    SetTargetFPS(0); /* measure throughput, not the 60 Hz cap */
    for (int i = 0; i < 4; i++)
        if (!hal_load_sprite((uint16_t)(i + 1), paths[i])) { printf("missing %s\n", paths[i]); return 1; }

    printf("%d sprites/frame, %d frames per mode, 4 textures interleaved\n", count, FRAMES);
    for (uint8_t mode = HAL_RENDER_IMMEDIATE; mode <= HAL_RENDER_INSTANCED; mode++) {
        hal_set_render_mode(mode);
        if (hal_render_mode() != mode) { printf("%-10s unavailable\n", names[mode]); continue; }
        double start = 0.0;
        for (int frame = 0; frame < FRAMES + 10; frame++) {
            if (frame == 10) start = GetTime(); /* warm-up: atlas build, driver caches */
            hal_begin_frame();
            for (int i = 0; i < count; i++) {
                int16_t x = (int16_t)((i * 37 + frame * 3) % 320);
                int16_t y = (int16_t)((i * 53 + frame) % 240);
                hal_draw_sprite((uint16_t)(i % 4 + 1), x, y, (uint8_t)(i & 1));
            }
            hal_end_frame();
        }
        double ms = (GetTime() - start) * 1000.0 / FRAMES;
        printf("%-10s %7.2f ms/frame  %7.1f fps\n", names[mode], ms, 1000.0 / ms);
    }
    hal_shutdown();
    return 0;
}
