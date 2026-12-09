/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Saturn BIOS backup-RAM files; never auto-format or touch other saves. GPL-2.0. */
#include <yaul.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"
static bup_t workspace;
static bup_devices_t devices;
static bool initialized;
static bool init(void) {
    if (!initialized) { bup_init(&workspace,&devices); initialized=true; }
    bup_stat_t status;
    return devices.internal.device==BUP_DEVICE_INTERNAL &&
        bup_partition_select(BUP_DEVICE_INTERNAL,0)==BUP_OK &&
        bup_status(BUP_DEVICE_INTERNAL,0,&status)==BUP_OK;
}
size_t console_storage_capacity(void) {
    uint8_t mask=cpu_intc_mask_get(); cpu_intc_mask_set(15);
    bool ok=init(); cpu_intc_mask_set(mask);
    return ok?2048:0;
}
bool console_storage_load(uint8_t* data, size_t size) {
    if (size!=2048) return false;
    uint8_t mask=cpu_intc_mask_get(); cpu_intc_mask_set(15);
    bool ok=false;
    if (init()) {
        bup_directory_t entry;
        int count=bup_dir(BUP_DEVICE_INTERNAL,MACONDO_SAVE_NAME,1,&entry);
        if (count==0) { memset(data,255,size); ok=true; }
        else if (count==1 && entry.data_size==size && !strcmp(entry.filename,MACONDO_SAVE_NAME))
            ok=bup_read(BUP_DEVICE_INTERNAL,MACONDO_SAVE_NAME,data)==BUP_OK;
    }
    cpu_intc_mask_set(mask); return ok;
}
bool console_storage_store(const uint8_t* data, size_t size) {
    if (size!=2048) return false;
    uint8_t mask=cpu_intc_mask_get(); cpu_intc_mask_set(15);
    bool ok=false;
    if (init()) {
        bup_directory_t entry;
        memset(&entry,0,sizeof(entry));
        strcpy(entry.filename,MACONDO_SAVE_NAME); strcpy(entry.comment,"Macondo");
        entry.language=BUP_LANG_ENGLISH; entry.data_size=size;
        ok=bup_write(BUP_DEVICE_INTERNAL,&entry,data,BUP_WRITE_MODE_OVERWRITE)==BUP_OK &&
            bup_verify(BUP_DEVICE_INTERNAL,MACONDO_SAVE_NAME,data)==BUP_OK;
    }
    cpu_intc_mask_set(mask); return ok;
}
