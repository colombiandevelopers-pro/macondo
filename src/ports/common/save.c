/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original, endian-neutral save codec. GPL-2.0.
 * CRC protects against truncated/interrupted writes. Each native driver owns
 * only its game's file or a verified/erased cartridge EEPROM, never a format.
 */
#include "save.h"
#include <string.h>
#include "game_console_save.h"
static uint8_t bytes[CONSOLE_SAVE_MAX];
static uint8_t staged[CONSOLE_SAVE_MAX];
static uint16_t get16(const uint8_t* p) { return p[0] | (uint16_t)p[1]<<8; }
static uint32_t get32(const uint8_t* p) { return get16(p) | (uint32_t)get16(p+2)<<16; }
static void put16(uint8_t* p, uint16_t v) { p[0]=v; p[1]=v>>8; }
static void put32(uint8_t* p, uint32_t v) { put16(p,v); put16(p+2,v>>16); }
static uint32_t name_hash(const char* name) {
    uint32_t hash=2166136261u;
    for (unsigned i=0;i<32 && name[i];i++) hash=(hash^(uint8_t)name[i])*16777619u;
    return hash;
}
static uint16_t checksum(const uint8_t* p, size_t count) {
    uint16_t crc=0xffff;
    for (size_t i=0;i<count;i++) {
        uint8_t value=(i==10 || i==11)?0:p[i];
        crc^=(uint16_t)value<<8;
        for (unsigned bit=0;bit<8;bit++) crc=(crc&0x8000)?(uint16_t)((crc<<1)^0x1021):(uint16_t)(crc<<1);
    }
    return crc;
}
static size_t value_length(const VariableEntry* v) {
    if (v->type==VAR_STRING) {
        for (size_t i=0;i<MAX_TEXT_LENGTH;i++) if (!v->value.string[i]) return i+1;
        return 0;
    }
    if (v->type==VAR_INT || v->type==VAR_LONG || v->type==VAR_FLOAT) return 4;
    return v->type==VAR_DOUBLE && sizeof(double)==8?8:0;
}
static void encode(uint8_t* out, const VariableEntry* v, size_t n) {
    if (v->type==VAR_STRING) { memcpy(out,v->value.string,n); return; }
    if (n==4) {
        uint32_t bits; memcpy(&bits,&v->value,4); put32(out,bits);
    } else {
        uint64_t bits; memcpy(&bits,&v->value,8); put32(out,(uint32_t)bits); put32(out+4,(uint32_t)(bits>>32));
    }
}
static bool read_packet(size_t capacity, size_t* length, bool* erased) {
    if (capacity<12 || capacity>CONSOLE_SAVE_MAX || !console_storage_load(bytes,capacity)) return false;
    *erased=true;
    bool zero=true, ones=true;
    for (size_t i=0;i<capacity;i++) { zero&=bytes[i]==0; ones&=bytes[i]==255; }
    *erased=zero || ones;
    if (*erased) { *length=12; return true; }
    if (memcmp(bytes,"MCS3",4) || get32(bytes+4)!=MACONDO_SAVE_ID) return false;
    *length=get16(bytes+8);
    if (*length<12 || *length>capacity || get16(bytes+10)!=checksum(bytes,*length)) return false;
    for (size_t pos=12;pos<*length;) {
        if (pos+6>*length || !bytes[pos+5] || pos+6+bytes[pos+5]>*length) return false;
        pos+=6+bytes[pos+5];
    }
    return true;
}
bool console_save_variable(const VariableEntry* v) {
    if (!v || !v->name[0]) return false;
    size_t capacity=console_storage_capacity(), length=0;
    bool erased;
    size_t n=value_length(v);
    if (!n || !read_packet(capacity,&length,&erased)) return false;
    uint32_t key=name_hash(v->name);
    if (!erased) for (size_t pos=12;pos<length;pos+=6+bytes[pos+5]) {
        if (get32(bytes+pos)==key && bytes[pos+4]==v->type && bytes[pos+5]==n) {
            encode(staged,v,n);
            if (!memcmp(staged,bytes+pos+6,n)) return true;
        }
    }
    memset(staged,255,capacity);
    memcpy(staged,"MCS3",4); put32(staged+4,MACONDO_SAVE_ID);
    size_t end=12;
    if (!erased) for (size_t pos=12;pos<length;pos+=6+bytes[pos+5]) {
        size_t record=6+bytes[pos+5];
        if (get32(bytes+pos)==key) continue;
        if (end+record>capacity) return false;
        memcpy(staged+end,bytes+pos,record); end+=record;
    }
    if (end+6+n>capacity) return false;
    put32(staged+end,key); staged[end+4]=v->type; staged[end+5]=(uint8_t)n;
    encode(staged+end+6,v,n); end+=6+n;
    put16(staged+8,(uint16_t)end); put16(staged+10,0); put16(staged+10,checksum(staged,end));
    /* Preserve EEPROM endurance when save_var repeats the same value. */
    if (!erased && end==length && !memcmp(staged,bytes,capacity)) return true;
    return console_storage_store(staged,capacity);
}
bool console_restore_variable(VariableEntry* v) {
    if (!v || !v->name[0]) return false;
    size_t capacity=console_storage_capacity(), length=0;
    bool erased;
    if (!read_packet(capacity,&length,&erased) || erased) return false;
    uint32_t key=name_hash(v->name);
    for (size_t pos=12;pos<length;pos+=6+bytes[pos+5]) {
        size_t n=bytes[pos+5];
        if (get32(bytes+pos)!=key || bytes[pos+4]!=v->type) continue;
        const uint8_t* p=bytes+pos+6;
        if (v->type==VAR_STRING) {
            if (n>MAX_TEXT_LENGTH || p[n-1]!=0) return false;
            memset(v->value.string,0,MAX_TEXT_LENGTH); memcpy(v->value.string,p,n); return true;
        }
        if (n!=value_length(v)) return false;
        if (n==4) { uint32_t bits=get32(p); memcpy(&v->value,&bits,4); }
        else { uint64_t bits=get32(p)|((uint64_t)get32(p+4)<<32); memcpy(&v->value,&bits,8); }
        return true;
    }
    return false;
}
