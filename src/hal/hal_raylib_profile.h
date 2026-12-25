/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Desktop-only hooks of the Raylib HAL for the target-profile simulation.
 * Not part of the portable HAL interface (hal_gfx.h): only main_runtime.c,
 * which always links hal_raylib.c, calls them. */
#ifndef HAL_RAYLIB_PROFILE_H
#define HAL_RAYLIB_PROFILE_H
#include <stdint.h>

/* camera_y: MACO_CAM_Y of the target (vertical crop of tiled maps).
   fps: frame rate of the target (50 or 60). window_scale: integer zoom of the
   small console view so a 160x144 screen is still readable. */
void hal_raylib_profile(int16_t camera_y, int fps, int window_scale);

/* Tiled overlay support used by the VM (VmDesktopHooks): read the metatile id
   of a loaded Tiled level (0 = empty) and draw patched cells over it. */
int16_t hal_raylib_tiled_cell(uint8_t level, int16_t tx, int16_t ty);
void hal_raylib_overlay_tile(int16_t tx, int16_t ty, int16_t tile);
/* Width in pixels of a loaded Tiled level (0 = not loaded). */
int16_t hal_raylib_tiled_width(uint8_t level);

#endif
