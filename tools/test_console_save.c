/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host regression for the actual native save codec. GPL-2.0. */
#include <assert.h>
#include <string.h>
#include "src/ports/common/save.h"
static uint8_t flash[2048], before[2048];
static size_t capacity=512;
static unsigned writes;
static bool present=true, writable=true;
size_t console_storage_capacity(void) { return present?capacity:0; }
bool console_storage_load(uint8_t* data,size_t n) { if (!present || n!=capacity) return false; memcpy(data,flash,n); return true; }
bool console_storage_store(const uint8_t* data,size_t n) {
    if (!present || !writable || n!=capacity) return false;
    memcpy(flash,data,n); writes++; return true;
}
static VariableEntry variable(const char* name,uint8_t type) {
    VariableEntry v; memset(&v,0,sizeof(v)); strcpy(v.name,name); v.type=type; return v;
}
int main(void) {
    memset(flash,255,sizeof(flash));
    VariableEntry score=variable("score",VAR_INT), title=variable("title",VAR_STRING);
    score.value.integer=-1234567;
    assert(console_save_variable(&score));
    assert(!memcmp(flash,"MCS3",4));
    score.value.integer=0; assert(console_restore_variable(&score)); assert(score.value.integer==-1234567);
    strcpy(title.value.string,"typed save round trip"); assert(console_save_variable(&title));
    unsigned old=writes;
    assert(console_save_variable(&score)); assert(writes==old); /* not just the last record */
    memset(title.value.string,0,MAX_TEXT_LENGTH); assert(console_restore_variable(&title));
    assert(!strcmp(title.value.string,"typed save round trip"));
    VariableEntry floating=variable("float",VAR_FLOAT), precision=variable("double",VAR_DOUBLE);
    floating.value.floating=1.25f; precision.value.double_value=-3.125;
    assert(console_save_variable(&floating)); assert(console_save_variable(&precision));
    floating.value.floating=0; precision.value.double_value=0;
    assert(console_restore_variable(&floating) && floating.value.floating==1.25f);
    assert(console_restore_variable(&precision) && precision.value.double_value==-3.125);
    memcpy(before,flash,capacity);
    flash[capacity/8]^=0x40;
    score.value.integer=777;
    assert(!console_restore_variable(&score) && score.value.integer==777);
    assert(!console_save_variable(&score)); /* corrupted data is not reinterpreted */
    memcpy(flash,before,capacity);
    flash[4]^=1; assert(!console_save_variable(&score)); /* foreign game */
    memcpy(flash,before,capacity);
    present=false; assert(!console_restore_variable(&score) && !console_save_variable(&score)); present=true;
    writable=false; score.value.integer=888; assert(!console_save_variable(&score)); writable=true;
    assert(!memcmp(flash,before,capacity));
    capacity=128; memset(flash,255,sizeof(flash));
    memset(title.value.string,'x',127); title.value.string[127]=0;
    assert(!console_save_variable(&title)); /* native Jaguar capacity */
    assert(console_save_variable(&score));
    score.value.integer=0; assert(console_restore_variable(&score) && score.value.integer==888);
    VariableEntry wrong=variable("score",VAR_LONG); wrong.value.long_integer=17;
    assert(!console_restore_variable(&wrong) && wrong.value.long_integer==17);
    capacity=8; assert(!console_save_variable(&score));
    capacity=2049; assert(!console_save_variable(&score));
    return 0;
}
