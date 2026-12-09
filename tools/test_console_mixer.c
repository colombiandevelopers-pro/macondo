/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host regression for PCM handles, lifetimes, resampling and looping. GPL-2.0. */
#include <assert.h>
#include "src/ports/common/audio.h"
bool console_audio_platform_init(void) { return true; }
void console_audio_platform_shutdown(void) {}
void console_audio_platform_pump(void) {}
int main(void) {
    int16_t pcm[32];
    console_audio_initialize();
    assert(hal_play_sound_handle(1)==-1);
    assert(hal_load_sound(1,"ignored"));
    int16_t first=hal_play_sound_handle(1);
    assert(first>0);
    console_audio_mix(pcm,1,8000);
    assert(pcm[0]==1000 && pcm[1]==1000);
    hal_pause_sound_handle(first);
    console_audio_mix(pcm,1,8000);
    assert(pcm[0]==0);
    hal_pause_sound_handle(first);
    console_audio_mix(pcm,1,8000);
    assert(pcm[0]==-1000);
    int16_t second=hal_play_sound_handle(1);
    assert(second>0 && second!=first);
    hal_stop_sound_handle(first); /* stale handle must not stop replacement */
    console_audio_mix(pcm,1,16000);
    assert(pcm[0]==1000);
    console_audio_mix(pcm,1,16000);
    assert(pcm[0]==1000); /* rate conversion repeats the source frame */
    hal_stop_sound_effects();
    console_audio_mix(pcm,1,8000);
    assert(pcm[0]==0);
    assert(hal_load_music(2,"ignored"));
    int16_t music=hal_play_music_handle(2);
    assert(music>0);
    console_audio_mix(pcm,6,8000);
    assert(pcm[0]==1000 && pcm[2]==-1000 && pcm[8]==1000 && pcm[10]==-1000);
    hal_pause_music_handle(music);
    console_audio_mix(pcm,1,8000); assert(pcm[0]==0);
    hal_pause_music_handle(music);
    console_audio_mix(pcm,1,8000); assert(pcm[0]==2000);
    console_audio_unload(2,6);
    console_audio_mix(pcm,1,8000); assert(pcm[0]==0);
    assert(hal_play_music_handle(2)==-1);
    console_audio_shutdown();
    assert(!hal_load_music(2,"ignored"));
    return 0;
}
