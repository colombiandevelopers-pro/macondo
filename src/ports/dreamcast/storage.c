/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* VMU files have a native package/CRC and a per-game filename. GPL-2.0. */
#include <kos.h>
#include <dc/vmu_pkg.h>
#include <dc/vmufs.h>
#include <stdlib.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"
static maple_device_t* device(void) { return maple_enum_type(0,MAPLE_FUNC_MEMCARD); }
size_t console_storage_capacity(void) { return device()?2048:0; }
bool console_storage_load(uint8_t* data, size_t size) {
    maple_device_t* dev=device();
    if (!dev || size!=2048) return false;
    void* file=NULL; int length=0;
    if (vmufs_read(dev,MACONDO_SAVE_NAME,&file,&length)<0) {
        /* Distinguish a missing own file from an unreadable/corrupt filesystem. */
        vmu_dir_t* entries=NULL; int count=0;
        if (vmufs_readdir(dev,&entries,&count)<0) return false;
        bool exists=false;
        for (int i=0;i<count;i++) if (!memcmp(entries[i].filename,MACONDO_SAVE_NAME,sizeof(MACONDO_SAVE_NAME)-1)) exists=true;
        free(entries);
        if (exists) return false;
        memset(data,255,size); return true;
    }
    vmu_pkg_t package;
    bool ok=vmu_pkg_parse(file,(size_t)length,&package)==0 && package.data_len==(int)size;
    if (ok) memcpy(data,package.data,size);
    free(file); return ok;
}
bool console_storage_store(const uint8_t* data, size_t size) {
    maple_device_t* dev=device();
    if (!dev || size!=2048) return false;
    vmu_pkg_t package;
    memset(&package,0,sizeof(package));
    strcpy(package.desc_short,"Macondo save");
    strcpy(package.desc_long,"Macondo typed game variables");
    strcpy(package.app_id,"MACONDO");
    package.data=data; package.data_len=(int)size;
    uint8_t* file=NULL; int length=0;
    if (vmu_pkg_build(&package,&file,&length)<0) return false;
    int result=vmufs_write(dev,MACONDO_SAVE_NAME,file,length,VMUFS_OVERWRITE);
    free(file);
    return result==0;
}
