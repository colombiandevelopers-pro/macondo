/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Cartridge 4-kilobit EEPROM, including Advanced Homebrew ROM Header. GPL-2.0. */
#include <libdragon.h>
#include <string.h>
#include "../common/save.h"
size_t console_storage_capacity(void) { return eeprom_present()==EEPROM_NONE?0:512; }
static void read_block(unsigned block, uint8_t* data) {
    /* The hardware reply is eight bytes. Some recent SDK EEPROM helpers ask
     * for an extra status byte, which older accurate PIF emulators reject. */
    const uint8_t command[2]={4,(uint8_t)block};
    joybus_exec_cmd(4,2,8,command,data);
}
static bool write_block(unsigned block, const uint8_t* data) {
    if (eeprom_write((uint8_t)block,data)) return false;
    wait_ms(6); /* honour the EEPROM program cycle before a raw block read */
    return true;
}
bool console_storage_load(uint8_t* data, size_t size) {
    if (size!=512 || !console_storage_capacity()) return false;
    for (unsigned block=0;block<64;block++) read_block(block,data+block*8);
    return true;
}
bool console_storage_store(const uint8_t* data, size_t size) {
    if (size!=512 || !console_storage_capacity()) return false;
    uint8_t before[8], verify[8], invalid[8]={0};
    /* Invalidate the magic before changing payload; commit header last. */
    if (!write_block(0,invalid)) return false;
    for (unsigned block=1;block<64;block++) {
        read_block(block,before);
        if (memcmp(before,data+block*8,8) && !write_block(block,data+block*8)) return false;
    }
    if (!write_block(0,data)) return false;
    for (unsigned block=0;block<64;block++) {
        read_block(block,verify);
        if (memcmp(verify,data+block*8,8)) return false;
    }
    return true;
}
