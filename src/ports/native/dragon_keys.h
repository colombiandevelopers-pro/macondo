/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Dragon 32/64 keyboard matrix positions used by plat_dragon.c:
 * column = bit strobed low on PIA0 port B ($FF02), row = bit read on port A ($FF00). */
#ifndef DRAGON_KEYS_H
#define DRAGON_KEYS_H
#define DRAGON_COL_UP 3
#define DRAGON_ROW_UP 0x08
#define DRAGON_COL_DOWN 4
#define DRAGON_ROW_DOWN 0x08
#define DRAGON_COL_LEFT 5
#define DRAGON_ROW_LEFT 0x08
#define DRAGON_COL_RIGHT 6
#define DRAGON_ROW_RIGHT 0x08
#define DRAGON_COL_SPACE 7
#define DRAGON_ROW_SPACE 0x08
#define DRAGON_COL_ENTER 0
#define DRAGON_ROW_ENTER 0x40
#define DRAGON_COL_BREAK 2
#define DRAGON_ROW_BREAK 0x40
#endif
