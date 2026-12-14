/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Browser localStorage-backed save storage for WebAssembly. GPL-2.0. */
#include <emscripten.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

EM_JS(int, wasm_storage_read_js, (const char *key, uint8_t *dst, int size), {
    try {
        if (typeof localStorage === "undefined") return 0;
        var k = UTF8ToString(key);
        var hex = localStorage.getItem(k);
        if (!hex || hex.length !== size * 2) return 0;
        for (var i = 0; i < size; i++) {
            var b = parseInt(hex.substr(i * 2, 2), 16);
            if (isNaN(b)) return 0;
            HEAPU8[dst + i] = b;
        }
        return 1;
    } catch (e) {
        return 0;
    }
});

EM_JS(int, wasm_storage_write_js, (const char *key, const uint8_t *src, int size), {
    try {
        if (typeof localStorage === "undefined") return 0;
        var k = UTF8ToString(key);
        var out = "";
        for (var i = 0; i < size; i++) {
            var h = HEAPU8[src + i].toString(16);
            if (h.length < 2) h = "0" + h;
            out += h;
        }
        localStorage.setItem(k, out);
        return 1;
    } catch (e) {
        return 0;
    }
});

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    if (!wasm_storage_read_js("macondo_" MACONDO_SAVE_NAME, data, (int)size)) {
        memset(data, 0xFF, size);
    }
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    return wasm_storage_write_js("macondo_" MACONDO_SAVE_NAME, data, (int)size) != 0;
}
