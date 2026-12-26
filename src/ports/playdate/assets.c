/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Playdate external asset reader: loads ASSETS/<name> from inside the .pdx
 * bundle via the Playdate SDK file API (kFileRead). GPL-2.0. */
#include <string.h>
#include "pd_platform.h"

void *macondo_asset_alloc(unsigned size) {
    if (!size || !maco_pd || !maco_pd->system || !maco_pd->system->realloc)
        return NULL;
    return maco_pd->system->realloc(NULL, (size_t)size);
}

static void pd_asset_path(char out[128], const char *path) {
    const char *prefix = "ASSETS/";
    size_t i = 0;
    size_t j = 0;
    while (prefix[i] && i < 127) {
        out[i] = prefix[i];
        i++;
    }
    while (path && path[j] && i < 127) {
        out[i++] = path[j++];
    }
    out[i] = '\0';
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    char full[128];
    SDFile *file;
    unsigned done = 0u;
    unsigned char *dst = (unsigned char *)buffer;
    if (!path || !dst || !maco_pd || !maco_pd->file || !maco_pd->file->open ||
        !maco_pd->file->read || !maco_pd->file->close)
        return 0;
    if (size == 0u) return 1;
    pd_asset_path(full, path);
    file = maco_pd->file->open(full, kFileRead);
    if (!file) file = maco_pd->file->open(path, kFileRead);
    if (!file) return 0;
    while (done < size) {
        int got = maco_pd->file->read(file, dst + done, size - done);
        if (got <= 0) {
            maco_pd->file->close(file);
            return 0;
        }
        done += (unsigned)got;
    }
    maco_pd->file->close(file);
    return 1;
}
