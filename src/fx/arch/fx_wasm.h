/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_wasm.h - Hook header for WebAssembly / Emscripten targets.
 *
 * Linear memory + i64 native ops make pure C99 Q8.8/Q16.16 compile straight
 * to optimal WASM instructions (and SIMD128 when enabled via -msimd128).
 */

#ifndef MACONDO_FX_ARCH_WASM_H
#define MACONDO_FX_ARCH_WASM_H

#define FX_ROM_CONST const
#define FX_FASTCALL

#endif /* MACONDO_FX_ARCH_WASM_H */
