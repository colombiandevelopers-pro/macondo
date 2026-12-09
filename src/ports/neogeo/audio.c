/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original native YM2610 driver front-end. GPL-2.0.
 * PCM WAV is converted to ADPCM-A/V-ROM; the separate Z80 ROM owns registers.
 * Pause/resume restarts at a 512-sample block boundary (about 28 ms).
 */
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"
#define SOUND (*(volatile uint8_t*)0x320000)
#define CHANNELS 6
typedef struct {
    uint32_t position, fraction;
    uint16_t tick;
    int16_t handle, asset;
    bool active, paused;
} NativeVoice;
static NativeVoice voices[CHANNELS];
static uint8_t loaded[CONSOLE_PCM_COUNT+1];
static uint16_t generation;
static bool ready;
static bool boot(void) {
    SOUND=3;
    for (volatile unsigned delay=0;delay<6000;delay++) __asm__ volatile("nop");
    for (unsigned retry=0;retry<80000;retry++) if (SOUND==3) return true;
    return false;
}
static bool send(uint8_t byte) {
    uint8_t before=SOUND;
    SOUND=byte;
    for (unsigned retry=0;retry<80000;retry++) {
        uint8_t response=SOUND;
        if (response==0x7f) break;
        if (response!=before && !(response&0x7f)) return true;
    }
    SOUND=3; /* out-of-band reset silences channels and discards a partial packet */
    ready=false;
    for (unsigned i=0;i<CHANNELS;i++) voices[i].active=false;
    return false;
}
static bool stop(unsigned channel) { return ready && send(0x21) && send(0x40+channel); }
static bool start(unsigned channel, unsigned asset, uint32_t offset) {
    if (!ready || !send(0x20) || !send(0x40+channel) || !send(0x50+asset)) return false;
    uint16_t blocks=offset/512;
    for (int shift=12;shift>=0;shift-=4) if (!send(0x40+((blocks>>shift)&15))) return false;
    return true;
}
static int find(uint16_t id,uint8_t type) {
    for (unsigned i=0;i!=CONSOLE_PCM_COUNT;i++) if (console_pcm[i].id==id && console_pcm[i].type==type) return (int)i;
    return -1;
}
void console_audio_initialize(void) {
    for (unsigned i=0;i<CHANNELS;i++) voices[i].active=false;
    for (unsigned i=0;i<sizeof(loaded);i++) loaded[i]=0;
    generation=0; ready=boot();
}
void console_audio_shutdown(void) {
    for (unsigned i=0;i<CHANNELS;i++) { (void)stop(i); voices[i].active=false; }
    ready=false;
}
void console_audio_update(void) {
    uint16_t now=console_clock(), hz=console_clock_hz();
    if (!hz) return;
    for (unsigned i=0;i<CHANNELS;i++) {
        NativeVoice* v=&voices[i];
        if (!v->active) continue;
        uint16_t elapsed=now-v->tick; v->tick=now;
        if (v->paused) continue;
        const ConsolePcm* a=&console_pcm[v->asset];
        uint32_t numerator=(uint32_t)elapsed*a->rate+v->fraction;
        v->position+=numerator/hz; v->fraction=numerator%hz;
        if (v->position>=a->count) {
            if (a->type==ASSET_MUSIC) v->position%=a->count;
            else v->active=false;
        }
    }
}
bool console_audio_load(uint16_t id,uint8_t type) {
    int asset=find(id,type);
    if (asset<0) return false;
    if (!ready) ready=boot();
    if (!ready) return false;
    loaded[asset]=1; return true;
}
void console_audio_unload(uint16_t id,uint8_t type) {
    int asset=find(id,type);
    if (asset<0) return;
    for (unsigned i=0;i<CHANNELS;i++) if (voices[i].active && voices[i].asset==asset) {
        (void)stop(i); voices[i].active=false;
    }
    loaded[asset]=0;
}
static int16_t play(uint16_t id,uint8_t type) {
    console_audio_update();
    int asset=find(id,type), slot=-1;
    if (!ready || asset<0 || !loaded[asset]) return -1;
    for (unsigned i=0;i<CHANNELS;i++) if (voices[i].active && voices[i].asset==asset) {
        (void)stop(i); voices[i].active=false;
    }
    if (type==ASSET_MUSIC) slot=5;
    else for (unsigned i=0;i<5;i++) if (!voices[i].active) { slot=(int)i; break; }
    if (slot<0 || !start(slot,asset,0)) return -1;
    generation=generation>=32767?1:generation+1;
    NativeVoice* v=&voices[slot]; v->handle=generation; v->asset=asset;
    v->position=v->fraction=0; v->tick=console_clock(); v->paused=false; v->active=true;
    return v->handle;
}
static void control(int16_t handle,uint8_t type,bool pause) {
    console_audio_update();
    if (handle<=0) return;
    for (unsigned i=0;i<CHANNELS;i++) {
        NativeVoice* v=&voices[i];
        if (!v->active || v->handle!=handle || console_pcm[v->asset].type!=type) continue;
        if (pause && v->paused) {
            v->position=v->position/512*512; v->fraction=0;
            if (start(i,v->asset,v->position)) { v->paused=false; v->tick=console_clock(); }
        } else {
            if (!stop(i)) return;
            if (pause) v->paused=true; else v->active=false;
        }
        return;
    }
}
static void stop_type(uint8_t type) {
    for (unsigned i=0;i<CHANNELS;i++) if (voices[i].active && console_pcm[voices[i].asset].type==type) {
        (void)stop(i); voices[i].active=false;
    }
}
bool hal_load_sound(uint16_t id,const char* path) { (void)path; return console_audio_load(id,ASSET_SOUND); }
bool hal_load_music(uint16_t id,const char* path) { (void)path; return console_audio_load(id,ASSET_MUSIC); }
void hal_play_sound(uint16_t id) { (void)play(id,ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play(id,ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play(id,ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play(id,ASSET_MUSIC); }
void hal_stop_sound_handle(int16_t h) { control(h,ASSET_SOUND,false); }
void hal_pause_sound_handle(int16_t h) { control(h,ASSET_SOUND,true); }
void hal_stop_music_handle(int16_t h) { control(h,ASSET_MUSIC,false); }
void hal_pause_music_handle(int16_t h) { control(h,ASSET_MUSIC,true); }
void hal_stop_sound_effects(void) { stop_type(ASSET_SOUND); }
void hal_stop_music(void) { stop_type(ASSET_MUSIC); }
void hal_unload_all_sounds(void) {
    for (unsigned i=0;i!=CONSOLE_PCM_COUNT;i++) if (console_pcm[i].type==ASSET_SOUND) console_audio_unload(console_pcm[i].id,ASSET_SOUND);
}
void hal_unload_all_music(void) {
    for (unsigned i=0;i!=CONSOLE_PCM_COUNT;i++) if (console_pcm[i].type==ASSET_MUSIC) console_audio_unload(console_pcm[i].id,ASSET_MUSIC);
}
