/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_math.h - Pure C99 fixed-point math kernel with opt-in ASM overrides.
 *
 * Strictly avoids `float`, `double`, and implementation-sized `int`.
 * Uses Q8.8 (fx16_t) for coordinates, trig, and LUT entries, and Q16.16 (fx32_t)
 * for texture stepping and world accumulators where higher precision is needed.
 */

#ifndef MACONDO_FX_MATH_H
#define MACONDO_FX_MATH_H

#include "fx_config.h"

/* Fixed-point representations */
typedef int16_t  fx16_t; /* Q8.8:  [-128.0 .. +127.996] */
typedef int32_t  fx32_t; /* Q16.16: [-32768.0 .. +32767.9999] */
typedef uint8_t  fx_angle_t; /* 0..255 maps to 0..2*PI */

#define FX16_SHIFT 8
#define FX16_ONE   ((fx16_t)(1 << FX16_SHIFT))
#define FX16_HALF  ((fx16_t)(1 << (FX16_SHIFT - 1)))

#define FX32_SHIFT 16
#define FX32_ONE   ((fx32_t)(1L << FX32_SHIFT))

#define FX16_FROM_INT(v) ((fx16_t)((uint16_t)(int16_t)(v) << FX16_SHIFT))
#define FX16_TO_INT(v)   ((int16_t)((v) >> FX16_SHIFT))
#define FX32_FROM_INT(v) ((fx32_t)((uint32_t)(int32_t)(v) << FX32_SHIFT))
#define FX32_TO_INT(v)   ((int16_t)((v) >> FX32_SHIFT))

/* ROM lookup tables defined in fx_math.c (pay-only-for-what-you-use at link) */
extern FX_ROM_CONST fx16_t   fx_sin_lut[FX_TRIG_SIZE];
extern FX_ROM_CONST uint16_t fx_inv_z_lut[FX_INV_Z_SIZE]; /* Q8.8 reciprocal of z (z>=1) */

/* -------------------------------------------------------------------------- */
/* ASM-overridable primitives                                                 */
/* -------------------------------------------------------------------------- */
#ifdef FX_HAS_ASM_MUL88
extern fx16_t FX_FASTCALL fx_mul88_asm(fx16_t a, fx16_t b);
#  define fx_mul88(a, b) fx_mul88_asm((a), (b))
#else
FX_INLINE fx16_t fx_mul88(fx16_t a, fx16_t b) {
    return (fx16_t)(((int32_t)a * (int32_t)b) >> FX16_SHIFT);
}
#endif

#ifdef FX_HAS_ASM_MUL1616
extern fx32_t FX_FASTCALL fx_mul1616_asm(fx32_t a, fx32_t b);
#  define fx_mul1616(a, b) fx_mul1616_asm((a), (b))
#elif FX_HAS_INT64
FX_INLINE fx32_t fx_mul1616(fx32_t a, fx32_t b) {
    /* Exact 64-bit intermediate on native 64-bit CPUs */
    return (fx32_t)(((int64_t)a * (int64_t)b) >> FX32_SHIFT);
}
#else
FX_INLINE fx32_t fx_mul1616(fx32_t a, fx32_t b) {
    /* Shift split avoids 64-bit libcalls on 8/16/32-bit compilers */
    int32_t ah = a >> 8;
    int32_t bh = b >> 8;
    return ah * bh;
}
#endif

#ifdef FX_HAS_ASM_PROJECT_Z
extern int16_t FX_FASTCALL fx_project_z_asm(int16_t val, uint8_t z_idx);
#  define fx_project_z(val, z_idx) fx_project_z_asm((val), (z_idx))
#else
FX_INLINE int16_t fx_project_z(int16_t val, uint8_t z_idx) {
    uint16_t inv = fx_inv_z_lut[z_idx];
    return (int16_t)(((int32_t)val * (int32_t)inv) >> FX16_SHIFT);
}
#endif

/* -------------------------------------------------------------------------- */
/* Portable C99 helpers                                                       */
/* -------------------------------------------------------------------------- */
FX_INLINE fx16_t fx_sin(fx_angle_t a) {
    return fx_sin_lut[a & FX_TRIG_MASK];
}

FX_INLINE fx16_t fx_cos(fx_angle_t a) {
    return fx_sin_lut[(uint8_t)(a + (FX_TRIG_SIZE >> 2)) & FX_TRIG_MASK];
}

FX_INLINE int16_t fx_abs16(int16_t v) {
    return (v < 0) ? (int16_t)(-v) : v;
}

FX_INLINE int16_t fx_min16(int16_t a, int16_t b) {
    return (a < b) ? a : b;
}

FX_INLINE int16_t fx_max16(int16_t a, int16_t b) {
    return (a > b) ? a : b;
}

FX_INLINE int16_t fx_clamp16(int16_t v, int16_t lo, int16_t hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

FX_INLINE uint8_t fx_clamp_z(int16_t dz) {
    if (dz < 1) return 1u;
    if (dz >= FX_INV_Z_SIZE) return (uint8_t)(FX_INV_Z_SIZE - 1u);
    return (uint8_t)dz;
}

FX_INLINE fx16_t fx_lerp16(fx16_t a, fx16_t b, uint8_t t) {
    return (fx16_t)(a + (fx16_t)(((int32_t)(b - a) * (int32_t)t) >> 8));
}

FX_INLINE int32_t fx_dot2d(int16_t ax, int16_t ay, int16_t bx, int16_t by) {
    return (int32_t)ax * (int32_t)bx + (int32_t)ay * (int32_t)by;
}

#endif /* MACONDO_FX_MATH_H */
