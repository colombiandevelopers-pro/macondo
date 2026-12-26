/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Android AAssetManager external asset reader (reads assets/<path> from APK). GPL-2.0. */
#include <android/asset_manager.h>
#include <android_native_app_glue.h>
#include <stdio.h>
#include <string.h>

static AAssetManager *asset_manager;
static AAsset *cached_asset;
static char cached_path[256];

void android_assets_init(struct android_app *state) {
    if (cached_asset) {
        AAsset_close(cached_asset);
        cached_asset = NULL;
        cached_path[0] = '\0';
    }
    asset_manager = (state && state->activity) ? state->activity->assetManager : NULL;
}

static AAsset *open_asset(const char *path) {
    AAsset *asset;
    if (!asset_manager || !path || !*path) return NULL;
    if (cached_asset && strcmp(cached_path, path) == 0) return cached_asset;
    if (cached_asset) {
        AAsset_close(cached_asset);
        cached_asset = NULL;
        cached_path[0] = '\0';
    }
    asset = AAssetManager_open(asset_manager, path, AASSET_MODE_RANDOM);
    if (!asset) return NULL;
    strncpy(cached_path, path, sizeof(cached_path) - 1);
    cached_path[sizeof(cached_path) - 1] = '\0';
    cached_asset = asset;
    return asset;
}

unsigned macondo_asset_file_size(const char *path) {
    AAsset *asset = open_asset(path);
    off_t len;
    if (!asset) return 0u;
    len = AAsset_getLength(asset);
    return len > 0 ? (unsigned)len : 0u;
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    AAsset *asset;
    unsigned char *dst = (unsigned char *)buffer;
    unsigned done = 0u;
    if (!dst) return 0;
    if (size == 0u) return 1;
    asset = open_asset(path);
    if (!asset) return 0;
    if (AAsset_seek(asset, (off_t)offset, SEEK_SET) < 0) return 0;
    while (done < size) {
        int got = AAsset_read(asset, dst + done, size - done);
        if (got <= 0) return 0;
        done += (unsigned)got;
    }
    return 1;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_asset_read_range(path, 0u, buffer, size);
}
