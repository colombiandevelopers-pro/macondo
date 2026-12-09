/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "save.h"
#include <psxapi.h>
#include <sys/fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "game_ps1_save.h"

#define CARD_SECTOR 128
#define CARD_BLOCK 8192
#define DATA_OFFSET 256
#define DATA_CAPACITY (CARD_BLOCK - DATA_OFFSET)
#define SAVE_HEADER 16

/* One block per game; only our named file is ever created or written. */
static uint8_t data[DATA_CAPACITY] __attribute__((aligned(4)));
static uint16_t data_length;
static bool loaded, unsafe_to_write, known_existing;

static uint16_t u16(const uint8_t* p) { return (uint16_t)(p[0] | ((uint16_t)p[1] << 8)); }
static void put16(uint8_t* p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static uint32_t checksum(const uint8_t* p, unsigned length) {
    uint32_t hash = 2166136261u;
    for (unsigned i = 0; i < length; i++) hash = (hash ^ p[i]) * 16777619u;
    return hash;
}
static void put32(uint8_t* p, uint32_t v) {
    p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24;
}
static uint32_t u32(const uint8_t* p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static unsigned value_size(const VariableEntry* v) {
    switch (v->type) {
        case VAR_INT: case VAR_LONG: case VAR_FLOAT: return 4;
        case VAR_DOUBLE: return 8;
        case VAR_STRING: {
            unsigned n = 0;
            while (n < MAX_TEXT_LENGTH - 1 && v->value.string[n]) n++;
            return n + 1;
        }
        default: return 0;
    }
}
static unsigned rounded(unsigned n) { return (n + CARD_SECTOR - 1) & ~(CARD_SECTOR - 1); }

void ps1_save_init(void) {
    loaded = unsafe_to_write = false;
    data_length = SAVE_HEADER;
    memset(data, 0, sizeof(data));
}

static void load_save(void) {
    if (loaded) return;
    loaded = true;
    unsafe_to_write = false;
    known_existing = false;
    data_length = SAVE_HEADER;
    memset(data, 0, sizeof(data));
    int fd = open(MACONDO_PS1_SAVE_PATH, FREAD);
    if (fd < 0) return;
    if (lseek(fd, DATA_OFFSET, 0) != DATA_OFFSET || read(fd, data, CARD_SECTOR) != CARD_SECTOR ||
        memcmp(data, "MCSPS101", 8) != 0) {
        unsafe_to_write = true;
        close(fd);
        return;
    }
    unsigned length = u16(data + 8);
    if (length < SAVE_HEADER || length > DATA_CAPACITY) {
        unsafe_to_write = true;
        close(fd);
        return;
    }
    unsigned bytes = rounded(length);
    if (bytes > CARD_SECTOR && read(fd, data + CARD_SECTOR, bytes - CARD_SECTOR) != (int)(bytes - CARD_SECTOR)) {
        unsafe_to_write = true;
        close(fd);
        return;
    }
    close(fd);
    if (u32(data + 12) != checksum(data + SAVE_HEADER, length - SAVE_HEADER)) {
        unsafe_to_write = true;
        return;
    }
    for (unsigned pos = SAVE_HEADER; pos < length;) {
        if (pos + 4 > length || !data[pos + 1] || data[pos + 1] >= 32 ||
            !u16(data + pos + 2) || u16(data + pos + 2) > MAX_TEXT_LENGTH ||
            pos + 4u + data[pos + 1] + u16(data + pos + 2) > length) {
            unsafe_to_write = true;
            return;
        }
        pos += 4u + data[pos + 1] + u16(data + pos + 2);
    }
    data_length = (uint16_t)length;
    known_existing = true;
}

static int find_variable(const VariableEntry* v) {
    size_t name_length = strlen(v->name);
    for (unsigned pos = SAVE_HEADER; pos < data_length;) {
        unsigned n = data[pos + 1], size = u16(data + pos + 2);
        if (data[pos] == v->type && n == name_length && memcmp(data + pos + 4, v->name, n) == 0)
            return (int)pos;
        pos += 4 + n + size;
    }
    return -1;
}

void ps1_restore_variable(VariableEntry* v) {
    load_save();
    if (unsafe_to_write) return;
    int pos = find_variable(v);
    if (pos < 0) return;
    unsigned size = u16(data + pos + 2), expected = value_size(v);
    if (v->type == VAR_STRING) {
        if (size > MAX_TEXT_LENGTH || data[pos + 4 + data[pos + 1] + size - 1] != 0) return;
        memset(&v->value, 0, sizeof(v->value));
    } else if (size != expected) return;
    memcpy(&v->value, data + pos + 4 + data[pos + 1], size);
}

static void make_card_header(uint8_t* header) {
    memset(header, 0, DATA_OFFSET);
    header[0] = 'S'; header[1] = 'C'; header[2] = 0x11; header[3] = 1;
    /* Full-width Shift-JIS: MACONDO. */
    static const uint8_t title[] = {0x82,0x6c,0x82,0x60,0x82,0x62,0x82,0x6e,0x82,0x6d,0x82,0x63,0x82,0x6e};
    memcpy(header + 4, title, sizeof(title));
    header[0x60 + 2] = 0xff; header[0x60 + 3] = 0x7f; /* white palette entry */
    for (int y = 2; y < 14; y++)
        for (int x = 2; x < 14; x++)
            if (x == 2 || x == 13 || y == 2 || y == 13 || x == y || x + y == 15)
                header[128 + y * 8 + x / 2] |= (uint8_t)(1u << ((x & 1) * 4));
}

void ps1_save_variable(const VariableEntry* v) {
    /* Re-read before each write: the card may have been swapped since restore. */
    loaded = false;
    load_save();
    if (unsafe_to_write) return;
    unsigned name_length = (unsigned)strlen(v->name), size = value_size(v);
    if (!name_length || name_length >= 32 || !size) return;
    int pos = find_variable(v);
    if (pos >= 0 && u16(data + pos + 2) == size &&
        memcmp(data + pos + 4 + name_length, &v->value, size) == 0) return;
    unsigned old_length = pos < 0 ? 0 : 4 + data[pos + 1] + u16(data + pos + 2);
    unsigned new_length = 4 + name_length + size;
    if (data_length - old_length + new_length > DATA_CAPACITY) return;
    if (pos < 0) pos = data_length;
    memmove(data + pos + new_length, data + pos + old_length, data_length - pos - old_length);
    data_length = (uint16_t)(data_length - old_length + new_length);
    data[pos] = v->type; data[pos + 1] = (uint8_t)name_length; put16(data + pos + 2, (uint16_t)size);
    memcpy(data + pos + 4, v->name, name_length);
    memcpy(data + pos + 4 + name_length, &v->value, size);
    memcpy(data, "MCSPS101", 8);
    put16(data + 8, data_length);
    put32(data + 12, checksum(data + SAVE_HEADER, data_length - SAVE_HEADER));
    unsigned bytes = rounded(data_length);
    memset(data + data_length, 0, bytes - data_length);

    int fd = open(MACONDO_PS1_SAVE_PATH, FWRITE);
    if (fd >= 0 && !known_existing) {
        /* A transient read failure must never overwrite an unvalidated file. */
        close(fd);
        return;
    }
    if (fd < 0) {
        fd = open(MACONDO_PS1_SAVE_PATH, FCREATE | FWRITE | FNBLOCKS(1));
        if (fd < 0) return;
        close(fd);
        fd = open(MACONDO_PS1_SAVE_PATH, FWRITE);
        if (fd < 0) return;
        uint8_t header[DATA_OFFSET] __attribute__((aligned(4)));
        make_card_header(header);
        if (write(fd, header, sizeof(header)) != sizeof(header)) { close(fd); return; }
    } else if (lseek(fd, DATA_OFFSET, 0) != DATA_OFFSET) {
        close(fd);
        return;
    }
    (void)write(fd, data, bytes);
    close(fd);
}
