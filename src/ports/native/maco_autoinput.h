/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Scripted input for headless emulator validation (Oric, Commander X16).
 *
 * Emulators such as Oricutron and x16emu have no command-line input
 * injection, so validation builds compile a fixed key script into the
 * platform layer. Release builds never define MACO_AUTO_INPUT.
 *
 *   -DMACO_AUTO_INPUT -DMACO_AUTO_FIRE_AT=150      FIRE+ENTER for 8 frames
 *   -DMACO_AUTO_RIGHT_FROM=300 -DMACO_AUTO_RIGHT_TO=600   hold RIGHT
 *   -DMACO_AUTO_JUMP_EVERY=48                      UP+FIRE pulses while walking
 *
 * Frames are counted in calls to maco_auto_keys() (one per game frame).
 * Key bits (compiler.c parse_key): 1 left, 2 right, 4 up, 8 down, 16 fire,
 * 32 escape, 64 enter.
 */
#ifndef MACO_AUTOINPUT_H
#define MACO_AUTOINPUT_H

#ifdef MACO_AUTO_INPUT
static uint16_t maco_auto_frame;

static uint8_t maco_auto_keys(void) {
    uint16_t f = ++maco_auto_frame;
    uint8_t keys = 0;
#ifdef MACO_AUTO_FIRE_AT
    if (f >= (uint16_t)(MACO_AUTO_FIRE_AT) && f < (uint16_t)(MACO_AUTO_FIRE_AT) + 8u) keys |= 16 | 64;
#endif
#ifdef MACO_AUTO_FIRE2_AT
    if (f >= (uint16_t)(MACO_AUTO_FIRE2_AT) && f < (uint16_t)(MACO_AUTO_FIRE2_AT) + 8u) keys |= 16 | 64;
#endif
#if defined(MACO_AUTO_RIGHT_FROM) && defined(MACO_AUTO_RIGHT_TO)
    if (f >= (uint16_t)(MACO_AUTO_RIGHT_FROM) && f < (uint16_t)(MACO_AUTO_RIGHT_TO)) {
        keys |= 2;
#ifdef MACO_AUTO_JUMP_EVERY
        if ((uint16_t)(f - (uint16_t)(MACO_AUTO_RIGHT_FROM)) % (uint16_t)(MACO_AUTO_JUMP_EVERY) < 6u) keys |= 4 | 16;
#endif
    }
#endif
    return keys;
}
#else
#define maco_auto_keys() 0
#endif

#endif
