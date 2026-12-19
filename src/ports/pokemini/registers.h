/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Original Pokemon Mini hardware register definitions from published hardware
 * facts (S1C88 I/O area at 0x2000-0x20FF, PRC LCD controller, Timer 3 sound). */
#ifndef MACO_POKEMINI_REGISTERS_H
#define MACO_POKEMINI_REGISTERS_H

#define PM_REG8(address) (*(volatile uint8_t *)(uint16_t)(address))

/* System / interrupt flags. */
#define PM_IRQ_ACT1      PM_REG8(0x2027)
#define PM_IRQ1_PRC_DONE 0x80u

/* Keypad matrix: active-low bits A/B/C/Up/Down/Left/Right/Power. */
#define PM_KEY_PAD       PM_REG8(0x2052)
#define PM_KEY_A         0x01u
#define PM_KEY_B         0x02u
#define PM_KEY_C         0x04u
#define PM_KEY_UP        0x08u
#define PM_KEY_DOWN      0x10u
#define PM_KEY_LEFT      0x20u
#define PM_KEY_RIGHT     0x40u
#define PM_KEY_POWER     0x80u

/* Picture Rendering Controller (LCD controller). */
#define PM_PRC_MODE      PM_REG8(0x2080)
#define PM_PRC_RATE      PM_REG8(0x2081)
#define PM_PRC_COPY_ON   0x08u
#define PM_PRC_RATE_36FPS 0x08u

/* Audio through Timer 3 / PTM_C. */
#define PM_TMR1_OSC      PM_REG8(0x2019)
#define PM_TMR3_SCALE    PM_REG8(0x201C)
#define PM_TMR3_OSC      PM_REG8(0x201D)
#define PM_TMR3_CTRL_L   PM_REG8(0x2048)
#define PM_TMR3_CTRL_H   PM_REG8(0x2049)
#define PM_TMR3_PRE_L    PM_REG8(0x204A)
#define PM_TMR3_PRE_H    PM_REG8(0x204B)
#define PM_TMR3_PVT_L    PM_REG8(0x204C)
#define PM_TMR3_PVT_H    PM_REG8(0x204D)
#define PM_AUD_CTRL      PM_REG8(0x2070)
#define PM_AUD_VOL       PM_REG8(0x2071)

/* Screen constants. */
#define PM_SCREEN_W      96u
#define PM_SCREEN_H      64u
#define PM_FB_ADDR       0x1000u
#define PM_FB_BYTES      768u

#endif
