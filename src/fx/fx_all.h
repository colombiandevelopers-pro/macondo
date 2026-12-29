/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_all.h - Convenience umbrella header including all Macondo FX engines.
 *
 * Games that only need a single engine should include just that engine header
 * (pay-only-for-what-you-use).
 */

#ifndef MACONDO_FX_ALL_H
#define MACONDO_FX_ALL_H

#include "fx_config.h"
#include "fx_math.h"
#include "fx_scene.h"
#include "fx_hal.h"
#include "engines/fx_scanline_scaler.h"
#include "engines/fx_iso.h"
#include "engines/fx_affine.h"
#include "engines/fx_raycast.h"
#include "engines/fx_poly.h"
#include "engines/fx_voxel.h"

#endif /* MACONDO_FX_ALL_H */
