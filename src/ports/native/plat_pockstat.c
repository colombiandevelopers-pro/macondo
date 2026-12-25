/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Sony PocketStation: ARM7TDMI @ 4 MHz, 2 KiB SRAM (1.5 KiB for the game),
 * 32x32 1-bit LCD, five buttons, one 8-bit DAC fed by software.
 *
 * LCD_VRAM is thirty-two 32-bit words, one per scanline, bit 0 = leftmost
 * pixel, 1 = black. The frame buffer in RAM uses the very same layout, so an
 * 8x8 tile row is one byte ORed into the word with a shift and the pixel
 * exact horizontal scroll is the shift amount. The view is recomposed every
 * frame (background, masked sprites, text) and copied with 32 word stores.
 *
 * FLASH AND BIOS CANNOT BE READ IN 8-BIT UNITS: LDRB from the file mapped at
 * 0x02000000 returns a garbage byte on real hardware. Every asset table is
 * therefore read through rd8/rd16/rd32 (aligned LDR/LDRH). The generated game
 * code keeps its small byte tables in RAM (MACO_TBL_CONST) for the same reason
 * and the build uses -fno-jump-tables so switch statements never read byte
 * offset tables from flash.
 *
 * Audio: Timer 1 raises an IRQ every half period and the callback in
 * pockstat_crt0.s writes +/-amplitude to DAC_DATA. Timer 0 is the 60 Hz frame
 * tick. Both are serviced from the kernel IRQ callback (SWI 01h).
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"

#define SCREEN_W 32
#define SCREEN_H 32
#define LEVEL_COLS 80
#define LEVEL_ROWS MACO_COL_ROWS
#define FRAME_HZ 60
#define CPU_SPEED 7                 /* CLK_MODE 7 = 3.997696 MHz */
#define TIMER_HZ 1998848u           /* CPU / 2, divider 2 */
#define DAC_AMPLITUDE 0x30

#define REG(a) (*(volatile uint32_t *)(a))
#define LCD_MODE      REG(0x0D000000u)
#define LCD_VRAM      ((volatile uint32_t *)0x0D000100u)
#define INT_INPUT     REG(0x0A000004u)
#define INT_MASK_SET  REG(0x0A000008u)
#define INT_MASK_CLR  REG(0x0A00000Cu)
#define INT_ACK       REG(0x0A000010u)
#define T0_RELOAD     REG(0x0A800000u)
#define T0_COUNT      REG(0x0A800004u)
#define T0_MODE       REG(0x0A800008u)
#define T1_RELOAD     REG(0x0A800010u)
#define T1_COUNT      REG(0x0A800014u)
#define T1_MODE       REG(0x0A800018u)
#define IOP_STOP      REG(0x0D800004u)
#define IOP_START     REG(0x0D800008u)
#define DAC_CTRL      REG(0x0D800010u)
#define DAC_DATA      REG(0x0D800014u)

uint8_t maco_keys, maco_pressed;

/* Shared with the IRQ callback (pockstat_crt0.s). */
volatile uint32_t pks_ticks;
volatile int32_t pks_dac[2];        /* current level, amplitude */

/* ---- word-wise reads of flash tables ---------------------------------- */

static inline uint32_t rd32(const void *p) { return *(const volatile uint32_t *)p; }
static inline uint16_t rd16(const void *p) { return *(const volatile uint16_t *)p; }
static inline uint8_t rd8(const void *p) {
    uint32_t a = (uint32_t)p;
    return (uint8_t)(rd32((const void *)(a & ~3u)) >> ((a & 3u) << 3));
}

static uint32_t fb[SCREEN_H];
#define maps maco_level_maps

static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint32_t fade_mask[4];

#define MAX_TEXTS 8
typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y; } SpriteDraw;
static Text texts[MAX_TEXTS];
static uint8_t text_count;
static SpriteDraw sprites[8];
static uint8_t sprite_count;
static uint32_t last_tick;
#ifdef MACO_PKS_PROFILE
/* Late = frames that were not finished when the 60 Hz tick fired. */
volatile uint32_t pks_prof_late, pks_prof_frames;
#endif

/* ---- BIOS services ------------------------------------------------------ */

static inline void bios_set_callback(uint32_t index, uint32_t proc) {
    register uint32_t r0 __asm__("r0") = index;
    register uint32_t r1 __asm__("r1") = proc;
    __asm__ volatile("swi 0x01" : "+r"(r0) : "r"(r1) : "r2", "r3", "r12", "lr", "memory", "cc");
}
static inline void bios_set_cpu_speed(uint32_t speed) {
    register uint32_t r0 __asm__("r0") = speed;
    __asm__ volatile("swi 0x04" : "+r"(r0) : : "r1", "r2", "r3", "r12", "lr", "memory", "cc");
}
static inline uint32_t bios_get_dir_index(void) {
    register uint32_t r0 __asm__("r0");
    __asm__ volatile("swi 0x16" : "=r"(r0) : : "r1", "r2", "r3", "r12", "lr", "memory", "cc");
    return r0;
}
static inline void bios_prepare_execute(uint32_t flag, uint32_t dir, uint32_t param) {
    register uint32_t r0 __asm__("r0") = flag;
    register uint32_t r1 __asm__("r1") = dir;
    register uint32_t r2 __asm__("r2") = param;
    __asm__ volatile("swi 0x08" : "+r"(r0) : "r"(r1), "r"(r2) : "r3", "r12", "lr", "memory", "cc");
}
static inline uint32_t bios_do_execute(void) {
    register uint32_t r0 __asm__("r0") = 0;
    __asm__ volatile("swi 0x09" : "+r"(r0) : : "r1", "r2", "r3", "r12", "lr", "memory", "cc");
    return r0;
}
static inline void bios_com_on_off(uint32_t on) {
    register uint32_t r0 __asm__("r0") = on;
    __asm__ volatile("swi 0x11" : "+r"(r0) : : "r1", "r2", "r3", "r12", "lr", "memory", "cc");
}

extern void pks_irq_callback(void);

/* Return to the BIOS menu (hold the fire button for five seconds). */
static void exit_to_gui(void) {
    INT_MASK_CLR = 0x180;
    T0_MODE = 0;
    T1_MODE = 0;
    DAC_DATA = 0;
    DAC_CTRL = 0;
    IOP_STOP = 0x20;
    bios_prepare_execute(1, 0, bios_get_dir_index() + 0x30);
    bios_do_execute();              /* only returns while docked: retry once */
    bios_com_on_off(0);
    bios_do_execute();
    for (;;) {}
}

/* ---- display ------------------------------------------------------------ */

static void lcd_flush(void) {
    uint8_t i;
    if (fade_level == 8) {
        for (i = 0; i < SCREEN_H; ++i) LCD_VRAM[i] = fb[i];
    } else {
        for (i = 0; i < SCREEN_H; ++i) LCD_VRAM[i] = fb[i] & fade_mask[i & 3];
    }
    LCD_MODE = 0x68u | (INT_INPUT & 0x800u ? 0x80u : 0u);     /* all rows, 32 Hz, on */
}

/* 4x4 Bayer matrix: a pixel survives when its threshold is below the level. */
static void build_fade_mask(void) {
    /* One halfword per row, one threshold nibble per column (flash is read in
       16-bit units, so no byte table). */
    static const uint16_t bayer[4] = {0xA280, 0x6E4C, 0x91B3, 0x5D7F};
    uint8_t row, x;
    for (row = 0; row < 4; ++row) {
        uint32_t bits = 0;
        uint16_t line = bayer[row];
        for (x = 0; x < 32; ++x)
            if (((line >> ((x & 3) << 2)) & 15) < (uint8_t)(fade_level << 1)) bits |= 1u << x;
        fade_mask[row] = bits;
    }
}

/* ---- scene -------------------------------------------------------------- */

static void draw_level(uint8_t level, int16_t scroll_x) {
    uint8_t tr, k, y, sh = (uint8_t)(scroll_x & 7);
    int16_t wc = scroll_x >> 3, col;
    const uint8_t *cells = maps[level < MACO_MAP_COUNT ? level : 0];
    uint32_t acc[8], ext[8], t0, t1;
    for (tr = 0; tr < SCREEN_H / 8; ++tr) {
        for (y = 0; y < 8; ++y) acc[y] = ext[y] = 0;
        for (k = 0; k < 5; ++k) {
            uint8_t tile = 0;
            col = (int16_t)(wc + k);
            if (col >= 0 && col < LEVEL_COLS) {
                uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + tr);
                uint8_t meta = rd8(cells + ((uint16_t)(wr >> 1) * 40u) + (uint8_t)(col >> 1));
                tile = rd8(maco_meta_tile + ((uint16_t)meta << 2) + (((uint16_t)(wr & 1) << 1) | (uint8_t)(col & 1)));
            }
            if (!tile) continue;                       /* tile 0 is blank paper */
            t0 = rd32(maco_bg_tiles + ((uint16_t)tile << 3));
            t1 = rd32(maco_bg_tiles + ((uint16_t)tile << 3) + 4);
            for (y = 0; y < 4; ++y) {
                uint32_t b0 = (t0 >> (y << 3)) & 0xFFu, b1 = (t1 >> (y << 3)) & 0xFFu;
                if (k < 4) { acc[y] |= b0 << (k << 3); acc[y + 4] |= b1 << (k << 3); }
                else { ext[y] = b0; ext[y + 4] = b1; }
            }
        }
        for (y = 0; y < 8; ++y)
            fb[(tr << 3) + y] = sh ? (acc[y] >> sh) | (ext[y] << (32 - sh)) : acc[y];
    }
}

static void draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, q, r;
    int16_t sx, sy, qsx, qsy, yy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = rd8(maco_sprite_slot + graph)) == 0xFF) return;
    sx = x - 8;
    sy = y - 8;
    if (sx <= -16 || sx >= SCREEN_W || sy <= -16 || sy >= SCREEN_H) return;
    /* The generator stores a horizontally mirrored copy (tiles 4..7) so a flip
       costs nothing at run time. */
    for (q = 0; q < 4; ++q) {
        const uint16_t *tile;
        qsx = sx + ((q & 2) ? 8 : 0);
        qsy = sy + ((q & 1) ? 8 : 0);
        if (qsx <= -8 || qsx >= SCREEN_W || qsy <= -8 || qsy >= SCREEN_H) continue;
        tile = (const uint16_t *)(maco_sprite_tiles +
               ((uint16_t)(rd8(maco_sprite_base + slot) + (flip ? 4 : 0) + q) << 4));
        for (r = 0; r < 8; ++r) {
            uint32_t h, d, m;
            yy = qsy + r;
            if (yy < 0 || yy >= SCREEN_H) continue;
            h = rd16(tile + r);
            d = h & 0xFFu;
            m = h >> 8;
            if (qsx >= 0) fb[yy] = (fb[yy] & ~(m << qsx)) | (d << qsx);
            else fb[yy] = (fb[yy] & ~(m >> -qsx)) | (d >> -qsx);
        }
    }
}

/* 3x5 font in a 4x6 cell. Rows are 3 bits, leftmost pixel in the MSB. */
#define G(a, b, c, d, e) ((uint16_t)(((a) << 12) | ((b) << 9) | ((c) << 6) | ((d) << 3) | (e)))
static const uint16_t font3x5[64] = {
    G(0,0,0,0,0), G(2,2,2,0,2), G(5,5,0,0,0), G(5,7,5,7,5), G(3,6,2,3,6), G(5,1,2,4,5), G(2,5,2,5,3), G(2,2,0,0,0),
    G(1,2,2,2,1), G(4,2,2,2,4), G(0,5,2,5,0), G(0,2,7,2,0), G(0,0,0,2,4), G(0,0,7,0,0), G(0,0,0,0,2), G(1,1,2,4,4),
    G(7,5,5,5,7), G(2,6,2,2,7), G(7,1,7,4,7), G(7,1,7,1,7), G(5,5,7,1,1), G(7,4,7,1,7), G(7,4,7,5,7), G(7,1,2,2,2),
    G(7,5,7,5,7), G(7,5,7,1,7), G(0,2,0,2,0), G(0,2,0,2,4), G(1,2,4,2,1), G(0,7,0,7,0), G(4,2,1,2,4), G(7,1,3,0,2),
    G(7,5,5,4,7), G(2,5,7,5,5), G(6,5,6,5,6), G(3,4,4,4,3), G(6,5,5,5,6), G(7,4,6,4,7), G(7,4,6,4,4), G(3,4,5,5,3),
    G(5,5,7,5,5), G(7,2,2,2,7), G(1,1,1,5,2), G(5,5,6,5,5), G(4,4,4,4,7), G(5,7,7,5,5), G(6,5,5,5,5), G(2,5,5,5,2),
    G(6,5,6,4,4), G(2,5,5,7,3), G(6,5,6,5,5), G(3,4,2,1,6), G(7,2,2,2,2), G(5,5,5,5,7), G(5,5,5,5,2), G(5,5,7,7,5),
    G(5,5,2,5,5), G(5,5,2,2,2), G(7,1,2,4,7), G(3,2,2,2,3), G(4,4,2,1,1), G(6,2,2,2,6), G(2,5,0,0,0), G(0,0,0,0,7)
};

void maco_draw_text(MACO_TEXT text, int16_t x, int16_t y) {
    if (!text || text_count == MAX_TEXTS) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == MAX_TEXTS) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

static void draw_glyph(int16_t x, int16_t y, uint8_t c) {
    uint16_t g;
    uint8_t r;
    if (c >= 'a' && c <= 'z') c -= 32;
    if (c < 32 || c > 95) c = '?';
    g = rd16(font3x5 + (c - 32));
    if (x <= -4 || x >= SCREEN_W) return;
    for (r = 0; r < 6; ++r) {
        uint32_t bits = 0, cell = 0xFu;
        int16_t yy = y + r;
        if (yy < 0 || yy >= SCREEN_H) continue;
        if (r < 5) {
            uint8_t row = (uint8_t)((g >> (12 - 3 * r)) & 7);
            bits = ((row & 4) >> 2) | (row & 2) | ((row & 1) << 2);   /* MSB left -> bit 0 left */
        }
        if (x >= 0) fb[yy] = (fb[yy] & ~(cell << x)) | (bits << x);
        else fb[yy] = (fb[yy] & ~(cell >> -x)) | (bits >> -x);
    }
}

static void draw_texts(void) {
    uint8_t i;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        char digits[8];
        const char *s = t->text;
        int16_t x = t->x;
        if (t->is_int) {
            uint16_t v;
            uint8_t n = 0, k = 0;
            char rev[6];
            if (t->value < 0) { digits[n++] = '-'; v = (uint16_t)(-(t->value + 1)) + 1u; }
            else v = (uint16_t)t->value;
            do { rev[k++] = (char)('0' + v % 10u); v /= 10u; } while (v);
            while (k) digits[n++] = rev[--k];
            digits[n] = 0;
            for (k = 0; digits[k]; ++k, x += 4) draw_glyph(x, t->y, (uint8_t)digits[k]);
        } else {
            uint8_t c;
            while (s && (c = rd8(s++)) != 0) { draw_glyph(x, t->y, c); x += 4; }
        }
    }
}

/* ---- fade --------------------------------------------------------------- */

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) { fade_level = 0; build_fade_mask(); }
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) { fade_level = fade_target; build_fade_mask(); }
    fade_count = 1;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* ---- audio: one DAC square channel, effects take priority over music ---- */

static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint16_t music_period, sfx_period, tone_period;

static void tone_apply(void) {
    uint16_t period = sfx_on ? sfx_period : (music_on ? music_period : 0);
    if (period == tone_period) return;
    tone_period = period;
    T1_MODE = 0;
    if (!period) {
        pks_dac[1] = 0;
        pks_dac[0] = 0;
        DAC_DATA = 0;
        return;
    }
    pks_dac[1] = DAC_AMPLITUDE;
    if (!pks_dac[0]) pks_dac[0] = -DAC_AMPLITUDE;
    T1_RELOAD = (uint32_t)period - 1u;
    T1_COUNT = (uint32_t)period - 1u;
    T1_MODE = 4;                                   /* divider 2, enabled */
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = rd8(maco_music_frames);
    music_period = rd16(maco_music_period);
    tone_apply();
}
void maco_stop_music(void) { music_on = 0; tone_apply(); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone_apply(); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = rd8(maco_sfx_frames);
    sfx_period = rd16(maco_sfx_period);
    tone_apply();
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = rd8(maco_music_frames + music_pos);
        music_period = rd16(maco_music_period + music_pos);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) sfx_on = 0;
        else { sfx_left = rd8(maco_sfx_frames + sfx_pos); sfx_period = rd16(maco_sfx_period + sfx_pos); }
    }
    tone_apply();
}

/* ---- platform hooks ----------------------------------------------------- */

void plat_init(void) {
    uint8_t i;
    maco_unpack_rom();
    for (i = 0; i < SCREEN_H; ++i) fb[i] = 0;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = sprite_count = 0;
    build_fade_mask();
    bios_set_cpu_speed(CPU_SPEED);
    INT_MASK_CLR = 0x180;
    T0_MODE = 0;
    T1_MODE = 0;
    pks_dac[0] = pks_dac[1] = 0;
    bios_set_callback(1, (uint32_t)pks_irq_callback);
    /* Timer 0: 60 Hz frame tick. */
    T0_RELOAD = TIMER_HZ / FRAME_HZ - 1u;
    T0_COUNT = TIMER_HZ / FRAME_HZ - 1u;
    INT_ACK = 0x180;
    pks_ticks = 0;
    last_tick = 0;
    INT_MASK_SET = 0x180;
    T0_MODE = 4;
    IOP_START = 0x20;                              /* speaker on */
    DAC_CTRL = 1;
    DAC_DATA = 0;
    LCD_MODE = 0x68u;
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return rd8(maco_meta_solid + rd8(maps[level < MACO_MAP_COUNT ? level : 0] + ((uint16_t)((uint8_t)y >> 4) * 40u) + (uint8_t)(x >> 4)));
}

void plat_begin_frame(void) { text_count = 0; sprite_count = 0; }

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_count >= 8) return;
    sprites[sprite_count].graph = graph;
    sprites[sprite_count].x = x;
    sprites[sprite_count].y = y;
    sprites[sprite_count].flip = flip;
    sprite_count++;
}

static uint8_t fire_hold;

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t i, next = 0;
    uint32_t v;
    if (!tiled) scroll_x = 0;
    if (tiled) draw_level(maco_platform_level, scroll_x);
    else for (i = 0; i < SCREEN_H; ++i) fb[i] = 0;
    for (i = 0; i < sprite_count; ++i)
        draw_sprite(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip);
#ifdef MACO_PKS_PROFILE
    /* Overlay: frames that missed the 60 Hz tick (left) and frames drawn (right). */
    maco_draw_int((int16_t)pks_prof_late, 0, 26);
    maco_draw_int((int16_t)pks_prof_frames, 16, 26);
#endif
    draw_texts();
    /* Sync to the 60 Hz tick, then copy the frame to the LCD. */
#ifdef MACO_PKS_PROFILE
    pks_prof_frames++;
    if (pks_ticks != last_tick) pks_prof_late++;
#endif
    while (pks_ticks == last_tick) {}
    last_tick = pks_ticks;
    lcd_flush();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        build_fade_mask();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    /* Buttons (high = pressed): fire bit 0, right 1, left 2, down 3, up 4. */
    v = INT_INPUT;
    if (v & 4) next |= 1;
    if (v & 2) next |= 2;
    if (v & 16) next |= 4;
    if (v & 8) next |= 8;
    if (v & 1) next |= 16 | 32 | 64;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
    if (v & 1) { if (++fire_hold == 255) exit_to_gui(); } else fire_hold = 0;
}

void plat_clear_scene(void) {}

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
/* ---- save variables ------------------------------------------------------
 * The builder keeps the last 128-byte sector of the executable file free.
 * Layout (32 words): word 0 = PKS_SAVE_MAGIC, words 1..31 = one variable each,
 * 0x8000|id in the high half and the value in the low half; 0 = empty slot.
 * SWI 03h (FlashWriteVirtual) translates the file-relative sector through
 * F_BANK_VAL, programs the flash from BIOS ROM with IRQs off and verifies it.
 * The source buffer must be in RAM: flash cannot be read while it is written. */
#define PKS_SAVE_MAGIC 0x4D41434Fu      /* "MACO" */
#define PKS_SAVE_WORDS 32u
static uint32_t save_sector[PKS_SAVE_WORDS];

static inline uint32_t bios_flash_write_virtual(uint32_t sector, const void *src) {
    register uint32_t r0 __asm__("r0") = sector;
    register uint32_t r1 __asm__("r1") = (uint32_t)src;
    __asm__ volatile("swi 0x03" : "+r"(r0) : "r"(r1) : "r2", "r3", "r12", "lr", "memory", "cc");
    return r0;
}
/* Title-sector byte 3 is the file size in 8 KiB blocks (64 sectors each). */
static uint32_t save_sector_index(void) { return rd8((const void *)0x02000003u) * 64u - 1u; }
static const void *save_sector_flash(void) {
    return (const void *)(0x02000000u + save_sector_index() * 128u);
}
static void save_sector_read(void) {
    const uint8_t *flash = (const uint8_t *)save_sector_flash();
    uint32_t i;
    for (i = 0; i < PKS_SAVE_WORDS; ++i) save_sector[i] = rd32(flash + i * 4u);
    if (save_sector[0] != PKS_SAVE_MAGIC) {
        save_sector[0] = PKS_SAVE_MAGIC;
        for (i = 1; i < PKS_SAVE_WORDS; ++i) save_sector[i] = 0;
    }
}
static uint32_t save_slot(uint8_t id) {
    uint32_t i, tag = 0x8000u | id;
    for (i = 1; i < PKS_SAVE_WORDS; ++i)
        if ((save_sector[i] >> 16) == tag) return i;
    return 0;
}
void maco_save_var(uint8_t id, int16_t *value) {
    uint32_t slot, word;
    if (!value) return;
    save_sector_read();
    word = ((0x8000u | id) << 16) | (uint16_t)*value;
    slot = save_slot(id);
    if (slot && save_sector[slot] == word) return;   /* unchanged: no flash wear */
    if (!slot)
        for (slot = 1; slot < PKS_SAVE_WORDS && save_sector[slot]; ++slot) {}
    if (slot >= PKS_SAVE_WORDS) return;              /* 31 variables per game */
    save_sector[slot] = word;
    (void)bios_flash_write_virtual(save_sector_index(), save_sector);
}
void maco_restore_var(uint8_t id, int16_t *value) {
    uint32_t slot;
    if (!value) return;
    save_sector_read();
    slot = save_slot(id);
    if (slot) *value = (int16_t)(save_sector[slot] & 0xFFFFu);
}

/* Compiler-emitted helpers (no libc): RAM-only, byte oriented. */
void *memset(void *dst, int value, unsigned int count) {
    uint8_t *d = (uint8_t *)dst;
    while (count--) *d++ = (uint8_t)value;
    return dst;
}
void *memcpy(void *dst, const void *src, unsigned int count) {
    uint8_t *d = (uint8_t *)dst;
    const uint8_t *s = (const uint8_t *)src;
    while (count--) *d++ = *s++;
    return dst;
}

int main(void) {
    maco_run();
    return 0;
}
