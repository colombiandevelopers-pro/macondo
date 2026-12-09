/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Link with raylib; the tested audio functions are mocked, so no device is needed. */
#include <assert.h>
#define PlaySound test_PlaySound
#define PauseSound test_PauseSound
#define StopSound test_StopSound
#define PlayMusicStream test_PlayMusicStream
#define PauseMusicStream test_PauseMusicStream
#define StopMusicStream test_StopMusicStream
#define IsMusicStreamPlaying test_IsMusicStreamPlaying
#define UnloadSound test_UnloadSound
#define UnloadMusicStream test_UnloadMusicStream
#include "../src/hal/hal_raylib.c"
static int sound_played, sound_paused, sound_stopped;
static int music_played, music_paused, music_stopped, music_is_playing;
void PlaySound(Sound s) { (void)s; sound_played++; }
void PauseSound(Sound s) { (void)s; sound_paused++; }
void StopSound(Sound s) { (void)s; sound_stopped++; }
void PlayMusicStream(Music m) { (void)m; music_played++; music_is_playing = 1; }
void PauseMusicStream(Music m) { (void)m; music_paused++; music_is_playing = 0; }
void StopMusicStream(Music m) { (void)m; music_stopped++; music_is_playing = 0; }
bool IsMusicStreamPlaying(Music m) { (void)m; return music_is_playing != 0; }
void UnloadSound(Sound s) { (void)s; }
void UnloadMusicStream(Music m) { (void)m; }
int main(void) {
    assert(hal_play_sound_handle(1) == -1);
    audio_ready = true;
    sound_table[1].loaded = true;
    music_table[1].loaded = true;
    int16_t a = hal_play_sound_handle(1), b = hal_play_sound_handle(1);
    int16_t m = hal_play_music_handle(1);
    assert(a > 0 && b > 0 && m > 0 && a != b && b != m);
    hal_stop_sound_handle(a); hal_pause_music_handle(b); hal_stop_sound_handle(-1);
    assert(!sound_stopped && !music_paused);
    hal_pause_sound_handle(b); hal_pause_music_handle(m);
    assert(sound_paused == 1 && music_paused == 1);
    hal_stop_sound_handle(b); hal_stop_music_handle(m);
    assert(sound_stopped == 1 && music_stopped == 1);
    hal_stop_sound_handle(b); hal_stop_music_handle(m);
    assert(sound_stopped == 1 && music_stopped == 1);
    assert(sound_played == 2 && music_played == 1);
    b = hal_play_sound_handle(1); m = hal_play_music_handle(1);
    hal_unload_resource(1, 2); hal_unload_resource(1, 6);
    assert(hal_play_sound_handle(1) == -1 && hal_play_music_handle(1) == -1);
    int stopped_s = sound_stopped, stopped_m = music_stopped;
    hal_stop_sound_handle(b); hal_stop_music_handle(m);
    assert(sound_stopped == stopped_s && music_stopped == stopped_m);
    return 0;
}
