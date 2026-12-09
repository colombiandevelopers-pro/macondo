/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "pcode_memory.h"
#ifndef MACONDO_SGDK
#include <string.h>
#endif

static uint16_t le16(const uint8_t* p) {
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}
static uint32_t le32(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static uint64_t le64(const uint8_t* p) {
    return (uint64_t)le32(p) | ((uint64_t)le32(p + 4) << 32);
}

bool vm_load_pcode_memory(MacondoVM* vm, const uint8_t* data, uint32_t size) {
    uint16_t i;
    PCodeHeader* h;
    if (!vm || !data || size < PCODE_DISK_HEADER_SIZE) return false;
    if (le32(data) != PCODE_MAGIC || le16(data + 4) > MAX_CODE_SIZE ||
        le16(data + 10) > MAX_ASSETS || le16(data + 12) > MAX_TEXT_ENTRIES ||
        le16(data + PCODE_DISK_VARIABLE_COUNT_OFFSET) > MAX_VARIABLES ||
        le16(data + PCODE_DISK_HUD_COUNT_OFFSET) > MAX_HUD_ENTRIES ||
        (uint32_t)PCODE_DISK_HEADER_SIZE + (uint32_t)le16(data + 4) * 4u > size)
        return false;

    vm_init(vm);
    h = &vm->header;
    h->magic = le32(data); h->code_len = le16(data + 4); h->port = data[6]; h->reserved = data[7];
    h->entry_ip = le16(data + 8); h->asset_count = le16(data + 10); h->text_count = le16(data + 12);
    for (i = 0; i < MAX_TYPES; i++) {
        const uint8_t* p = data + PCODE_DISK_BLUEPRINT_OFFSET + i * 5u;
        h->blueprints[i].on_create_ip = le16(p);
        h->blueprints[i].on_update_ip = le16(p + 2);
        h->blueprints[i].defined = p[4];
    }
    for (i = 0; i < h->asset_count; i++) {
        const uint8_t* p = data + PCODE_DISK_ASSET_OFFSET + i * 130u;
        h->assets[i].id = p[0]; h->assets[i].type = p[1];
        memcpy(h->assets[i].path, p + 2, MAX_RESOURCE_PATH);
        h->assets[i].path[MAX_RESOURCE_PATH - 1] = '\0';
    }
    for (i = 0; i < h->text_count; i++) {
        const uint8_t* p = data + PCODE_DISK_TEXT_OFFSET + i * 130u;
        h->texts[i].id = le16(p);
        memcpy(h->texts[i].text, p + 2, MAX_TEXT_LENGTH);
        h->texts[i].text[MAX_TEXT_LENGTH - 1] = '\0';
    }
    h->variable_count = le16(data + PCODE_DISK_VARIABLE_COUNT_OFFSET);
    for (i = 0; i < h->variable_count; i++) {
        const uint8_t* p = data + PCODE_DISK_VARIABLE_OFFSET + i * 164u;
        VariableEntry* v = &h->variables[i];
        uint32_t bits;
        v->id = le16(p); v->scope = p[2]; v->type = p[3];
        memcpy(v->name, p + 4, sizeof(v->name)); v->name[sizeof(v->name) - 1] = '\0';
        if (v->type == VAR_INT) v->value.integer = (int32_t)le32(p + 36);
        else if (v->type == VAR_LONG) v->value.long_integer = (int32_t)le32(p + 36);
        else if (v->type == VAR_FLOAT) {
            bits = le32(p + 36);
            memcpy(&v->value.floating, &bits, sizeof(bits));
        } else if (v->type == VAR_DOUBLE) {
            uint64_t bits64 = le64(p + 36);
            if (sizeof(v->value.double_value) != sizeof(bits64)) return false;
            memcpy(&v->value.double_value, &bits64, sizeof(bits64));
        } else if (v->type == VAR_STRING) {
            memcpy(v->value.string, p + 36, MAX_TEXT_LENGTH);
            v->value.string[MAX_TEXT_LENGTH - 1] = '\0';
        } else return false;
    }
    h->hud_count = le16(data + PCODE_DISK_HUD_COUNT_OFFSET);
    for (i = 0; i < h->hud_count; i++) {
        const uint8_t* p = data + PCODE_DISK_HUD_OFFSET + i * 6u;
        h->hud[i].kind = p[0]; h->hud[i].id = p[1];
        h->hud[i].x = (int16_t)le16(p + 2); h->hud[i].y = (int16_t)le16(p + 4);
    }
    for (i = 0; i < h->code_len; i++) vm->code[i] = le32(data + PCODE_DISK_HEADER_SIZE + (uint32_t)i * 4u);
    return true;
}
