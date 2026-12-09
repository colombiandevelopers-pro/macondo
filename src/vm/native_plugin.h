/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Macondo native plugin ABI v1. Plugins execute trusted native code. GPL-2.0. */
#ifndef MACONDO_NATIVE_PLUGIN_H
#define MACONDO_NATIVE_PLUGIN_H
#include <stdint.h>

#ifdef _WIN32
#define MACONDO_PLUGIN_EXPORT __declspec(dllexport)
#else
#define MACONDO_PLUGIN_EXPORT __attribute__((visibility("default")))
#endif

#define MACONDO_PLUGIN_ABI_VERSION 1u

typedef struct MacondoPluginV1 {
    uint32_t abi_version;
    uint32_t struct_size;
    /* Optional. If present, NULL reports an initialization failure. */
    void* (*create)(void);
    void (*destroy)(void* state);
    /* Signed 16-bit values match the VM. Called synchronously on the VM thread. */
    int16_t (*call)(void* state, uint8_t operation, int16_t arg1, int16_t arg2);
} MacondoPluginV1;

/* Signature of each exported symbol bound by a Maco native_function alias.
 * State belongs to the corresponding library's create/destroy callbacks. */
typedef int16_t (*MacondoNativeFunction)(void* state, int16_t arg1, int16_t arg2);
typedef const MacondoPluginV1* (*MacondoPluginEntry)(void);
/* Export exactly this symbol from the shared library. */
#ifdef __cplusplus
extern "C" {
#endif
MACONDO_PLUGIN_EXPORT const MacondoPluginV1* macondo_plugin_v1(void);
#ifdef __cplusplus
}
#endif
#endif
