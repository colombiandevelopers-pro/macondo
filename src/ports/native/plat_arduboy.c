/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Arduboy: ATmega32u4 @ 16 MHz, 2.5 KB RAM, 128x64 SSD1306 OLED (1 bpp), one
 * piezo on Timer3 and six buttons.
 *
 * The 1 KiB frame buffer uses the OLED's own page layout (eight pages of 128
 * bytes, bit 0 = top pixel), so an 8x8 tile is eight bytes copied straight
 * into place and a pixel-exact horizontal scroll is just a different start
 * column. Every frame the view is recomposed (background, masked sprites,
 * text) and streamed to the panel over SPI. All assets live in flash
 * (``__flash``); the tile sheet is already 1-bit ordered-dither data.
 */
#include <stdint.h>
#include <avr/io.h>
#include <util/delay.h>
#include "maco_rt.h"
#include "maco_assets.h"

#define SCREEN_W 128
#define SCREEN_H 64
#define PAGES 8
#define LEVEL_COLS 80
#define LEVEL_ROWS MACO_COL_ROWS

#define PIN_OLED_CS  PD6
#define PIN_OLED_DC  PD4
#define PIN_OLED_RST PD7

uint8_t maco_keys, maco_pressed;

static uint8_t fb[PAGES * SCREEN_W];
#define maps maco_level_maps
static const __flash uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};

static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t fade_mask[4];

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y; } SpriteDraw;
static Text texts[8];
static uint8_t text_count;
#ifdef MACO_AB_PROFILE
static uint16_t prof_late, prof_frames;
#endif
static SpriteDraw sprites[8];
static uint8_t sprite_count;

/* ---- display ---------------------------------------------------------- */

static void spi_send(uint8_t value) {
    SPDR = value;
    while (!(SPSR & _BV(SPIF))) {}
}

static void oled_command(uint8_t value) {
    PORTD |= _BV(PIN_OLED_CS);
    PORTD &= ~_BV(PIN_OLED_DC);
    PORTD &= ~_BV(PIN_OLED_CS);
    spi_send(value);
    PORTD |= _BV(PIN_OLED_CS);
}

static void oled_init(void) {
    static const __flash uint8_t init[] = {
        0xD5, 0xF0,         /* clock divide / oscillator */
        0x8D, 0x14,         /* charge pump on */
        0xA1,               /* segment remap */
        0xC8,               /* COM scan direction */
        0xDA, 0x12,         /* COM pins */
        0x81, 0xCF,         /* contrast */
        0xD9, 0xF1,         /* pre-charge */
        0xAF,               /* display on */
        0x20, 0x00,         /* horizontal addressing */
        0xA4, 0xA6          /* RAM follows, normal polarity */
    };
    uint8_t i;
    DDRB |= _BV(PB0) | _BV(PB1) | _BV(PB2);
    DDRD |= _BV(PIN_OLED_CS) | _BV(PIN_OLED_DC) | _BV(PIN_OLED_RST);
    PORTD |= _BV(PIN_OLED_CS) | _BV(PIN_OLED_RST);
    SPCR = _BV(SPE) | _BV(MSTR);
    SPSR = _BV(SPI2X);
    PORTD &= ~_BV(PIN_OLED_RST);
    _delay_ms(5);
    PORTD |= _BV(PIN_OLED_RST);
    _delay_ms(5);
    for (i = 0; i < sizeof(init); ++i) oled_command(init[i]);
}

static void oled_flush(void) {
    uint16_t i;
    oled_command(0x21); oled_command(0); oled_command(SCREEN_W - 1);   /* columns */
    oled_command(0x22); oled_command(0); oled_command(PAGES - 1);      /* pages */
    PORTD |= _BV(PIN_OLED_DC);
    PORTD &= ~_BV(PIN_OLED_CS);
    if (fade_level == 8) {
        for (i = 0; i < sizeof(fb); ++i) spi_send(fb[i]);
    } else {
        for (i = 0; i < sizeof(fb); ++i) spi_send(fb[i] & fade_mask[i & 3]);
    }
    PORTD |= _BV(PIN_OLED_CS);
}

/* 4x4 Bayer matrix: a pixel survives when its threshold is below the level. */
static void build_fade_mask(void) {
    static const __flash uint8_t bayer[4][4] = {
        { 0,  8,  2, 10}, {12,  4, 14,  6}, { 3, 11,  1,  9}, {15,  7, 13,  5}
    };
    uint8_t cp, y, bits;
    for (cp = 0; cp < 4; ++cp) {
        bits = 0;
        for (y = 0; y < 8; ++y)
            if (bayer[y & 3][cp] < (uint8_t)(fade_level << 1)) bits |= (uint8_t)(1u << y);
        fade_mask[cp] = bits;
    }
}

/* ---- scene ------------------------------------------------------------ */

static void draw_level(uint8_t level, int16_t scroll_x) {
    uint8_t ox, page, cx;
    int16_t wx = scroll_x;
    const __flash uint8_t *column = 0;
    uint8_t *out;
    uint8_t col_buf[LEVEL_ROWS];
    const __flash uint8_t *cells = maps[level < MACO_MAP_COUNT ? level : 0];
    for (ox = 0; ox < SCREEN_W; ++ox, ++wx) {
        cx = (uint8_t)(wx & 7);
        if (ox == 0 || cx == 0) {
            int16_t wc = wx >> 3;
            if (wc >= 0 && wc < LEVEL_COLS) {
                uint8_t wx_m = (uint8_t)(wc >> 1), odd = (uint8_t)(wc & 1), r;
                for (r = 0; r < LEVEL_ROWS; ++r) {
                    uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + r);
                    uint8_t meta = cells[row40[wr >> 1] + wx_m];
                    col_buf[r] = maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | odd];
                }
                column = (const __flash uint8_t *)col_buf;
            } else {
                column = 0;
            }
        }
        out = fb + ox;
        if (!column) {
            for (page = 0; page < PAGES; ++page, out += SCREEN_W) *out = 0;
        } else {
            for (page = 0; page < PAGES; ++page, out += SCREEN_W)
                *out = maco_bg_tiles[((uint16_t)column[page] << 3) + cx];
        }
    }
}

static void draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, q, c, sc, yo, d, m;
    int16_t sx, sy, qsx, qsy, ox, page;
    const __flash uint8_t *tile;
    uint16_t dd, mm;
    uint8_t *p;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    sx = x - 8;
    sy = y - 8;
    if (sx <= -16 || sx >= SCREEN_W || sy <= -16 || sy >= SCREEN_H) return;
    for (q = 0; q < 4; ++q) {
        uint8_t qx = (q & 2) ? 8 : 0;
        uint8_t qy = (q & 1) ? 8 : 0;
        if (flip) qx = (uint8_t)(8 - qx);
        qsx = sx + qx;
        qsy = sy + qy;
        if (qsx <= -8 || qsx >= SCREEN_W || qsy <= -8 || qsy >= SCREEN_H) continue;
        tile = maco_sprite_tiles + ((uint16_t)(maco_sprite_base[slot] + q) << 4);
        page = qsy >> 3;
        yo = (uint8_t)(qsy & 7);
        for (c = 0; c < 8; ++c) {
            ox = qsx + c;
            if (ox < 0 || ox >= SCREEN_W) continue;
            sc = flip ? (uint8_t)(7 - c) : c;
            d = tile[sc << 1];
            m = tile[(sc << 1) + 1];
            dd = (uint16_t)d << yo;
            mm = (uint16_t)m << yo;
            if (page >= 0) {
                p = fb + (uint16_t)page * SCREEN_W + ox;
                *p = (uint8_t)((*p & ~(uint8_t)mm) | (uint8_t)dd);
            }
            if (yo && page + 1 < PAGES && page + 1 >= 0) {
                p = fb + (uint16_t)(page + 1) * SCREEN_W + ox;
                *p = (uint8_t)((*p & ~(uint8_t)(mm >> 8)) | (uint8_t)(dd >> 8));
            }
        }
    }
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 8) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 8) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

static void draw_glyph(uint8_t col, uint8_t page, uint8_t c) {
    const __flash uint8_t *glyph;
    uint8_t *p = fb + (uint16_t)page * SCREEN_W + (col << 3);
    uint8_t k;
    if (c >= 'a' && c <= 'z') c -= 32;
    if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
    glyph = maco_bg_tiles + ((uint16_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST) << 3);
    for (k = 0; k < 8; ++k) p[k] = glyph[k];
}

static void draw_texts(void) {
    uint8_t i;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t page = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (page >= PAGES) continue;
        if (t->is_int) {
            uint16_t v;
            uint8_t n = 0;
            if (t->value < 0) { digits[n++] = '-'; v = (uint16_t)(-(t->value + 1)) + 1u; }
            else v = (uint16_t)t->value;
            {
                char rev[5];
                uint8_t k = 0;
                do { rev[k++] = (char)('0' + v % 10u); v /= 10u; } while (v);
                while (k) digits[n++] = rev[--k];
            }
            digits[n] = 0;
            s = digits;
            pad = 4;
        }
        while (s && *s && col < SCREEN_W / 8) {
            draw_glyph(col++, page, (uint8_t)*s++);
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_W / 8) draw_glyph(col++, page, ' ');
    }
}

/* ---- fade ------------------------------------------------------------- */

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) { fade_level = 0; build_fade_mask(); }
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) { fade_level = fade_target; build_fade_mask(); }
    fade_count = 1;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* ---- audio: one piezo channel, effects take priority over music ------- */

static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint16_t music_period, sfx_period;

/* Timer3 in CTC mode toggles OC3A (PC6): f = 16 MHz / (2 * 8 * period). */
static void tone_apply(void) {
    uint16_t period = sfx_on ? sfx_period : (music_on ? music_period : 0);
    if (!period) {
        TCCR3A = 0;
        TCCR3B = 0;
        PORTC &= ~_BV(PC6);
        return;
    }
    DDRC |= _BV(PC6);
    OCR3A = period - 1;
    if (TCNT3 >= period) TCNT3 = 0;
    TCCR3A = _BV(COM3A0);
    TCCR3B = _BV(WGM32) | _BV(CS31);
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    music_period = maco_music_period[0];
    tone_apply();
}
void maco_stop_music(void) { music_on = 0; tone_apply(); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone_apply(); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    sfx_period = maco_sfx_period[0];
    tone_apply();
}
static void audio_tick(void) {
    uint8_t changed = 0;
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        music_period = maco_music_period[music_pos];
        changed = 1;
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) sfx_on = 0;
        else { sfx_left = maco_sfx_frames[sfx_pos]; sfx_period = maco_sfx_period[sfx_pos]; }
        changed = 1;
    }
    if (changed) tone_apply();
}

/* ---- platform hooks --------------------------------------------------- */

void plat_init(void) {
    uint16_t i;
    maco_unpack_rom();
    for (i = 0; i < sizeof(fb); ++i) fb[i] = 0;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = sprite_count = 0;
    /* Buttons: pull-ups on the six inputs. */
    PORTF |= _BV(PF7) | _BV(PF6) | _BV(PF5) | _BV(PF4);
    PORTE |= _BV(PE6);
    PORTB |= _BV(PB4);
    /* Timer1: 60 Hz frame tick (16 MHz / 64 / 4167). */
    TCCR1A = 0;
    TCCR1B = _BV(WGM12) | _BV(CS11) | _BV(CS10);
    OCR1A = 4166;
    TIFR1 = _BV(OCF1A);
    oled_init();
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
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

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t i, v, next = 0;
    if (!tiled) scroll_x = 0;
    if (tiled) draw_level(maco_platform_level, scroll_x);
    else for (i = 0; i < 8; ++i) { uint8_t *row = fb + (uint16_t)i * SCREEN_W; uint8_t k; for (k = 0; k < SCREEN_W; ++k) row[k] = 0; }
    for (i = 0; i < sprite_count; ++i)
        draw_sprite(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip);
#ifdef MACO_AB_PROFILE
    /* Overlay: frames that missed the 60 Hz tick (left) and frames drawn (right). */
    maco_draw_int((int16_t)prof_late, 0, 56);
    maco_draw_int((int16_t)prof_frames, 56, 56);
#endif
    draw_texts();
    /* Sync to the 60 Hz tick, then stream the frame. */
#ifdef MACO_AB_PROFILE
    prof_frames++;
    if (TIFR1 & _BV(OCF1A)) prof_late++;
#endif
    while (!(TIFR1 & _BV(OCF1A))) {}
    TIFR1 = _BV(OCF1A);
    oled_flush();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        build_fade_mask();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    /* Active-low buttons: UP PF7, RIGHT PF6, LEFT PF5, DOWN PF4, A PE6, B PB4. */
    v = (uint8_t)~PINF;
    if (v & _BV(PF5)) next |= 1;
    if (v & _BV(PF6)) next |= 2;
    if (v & _BV(PF7)) next |= 4;
    if (v & _BV(PF4)) next |= 8;
    if (!(PINE & _BV(PE6))) next |= 16 | 32 | 64;
    if (!(PINB & _BV(PB4))) next |= 16 | 64;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) {}

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
/* ATmega32u4 internal EEPROM save slots (starts at 0x0100 to avoid Arduboy system bytes). */
#define ARD_EE_BASE 0x0100u
static uint8_t ard_ee_read(uint16_t addr) {
    while (EECR & _BV(EEPE)) {}
    EEAR = addr;
    EECR |= _BV(EERE);
    return EEDR;
}
static void ard_ee_write(uint16_t addr, uint8_t val) {
    uint8_t sreg;
    while (EECR & _BV(EEPE)) {}
    if (ard_ee_read(addr) == val) return;
    sreg = SREG;
    __asm__ __volatile__("cli" ::: "memory");
    EEAR = addr;
    EEDR = val;
    EECR |= _BV(EEMPE);
    EECR |= _BV(EEPE);
    SREG = sreg;
}
void maco_save_var(uint8_t id, int16_t *value) {
    uint16_t base;
    if (!value || id >= 32u) return;
    if (ard_ee_read(ARD_EE_BASE) != 'M' || ard_ee_read(ARD_EE_BASE + 1u) != 'C' ||
        ard_ee_read(ARD_EE_BASE + 2u) != 0x32u || ard_ee_read(ARD_EE_BASE + 3u) != 0xA5u) {
        uint8_t i;
        ard_ee_write(ARD_EE_BASE, 'M');
        ard_ee_write(ARD_EE_BASE + 1u, 'C');
        ard_ee_write(ARD_EE_BASE + 2u, 0x32u);
        ard_ee_write(ARD_EE_BASE + 3u, 0xA5u);
        for (i = 0; i < 32u; i++) ard_ee_write(ARD_EE_BASE + 4u + i * 3u + 2u, 0);
    }
    base = ARD_EE_BASE + 4u + (uint16_t)id * 3u;
    ard_ee_write(base, (uint8_t)((uint16_t)*value & 0xFFu));
    ard_ee_write(base + 1u, (uint8_t)((uint16_t)*value >> 8));
    ard_ee_write(base + 2u, 0xA5u);
}
void maco_restore_var(uint8_t id, int16_t *value) {
    uint16_t base;
    if (!value || id >= 32u) return;
    if (ard_ee_read(ARD_EE_BASE) != 'M' || ard_ee_read(ARD_EE_BASE + 1u) != 'C' ||
        ard_ee_read(ARD_EE_BASE + 2u) != 0x32u || ard_ee_read(ARD_EE_BASE + 3u) != 0xA5u) return;
    base = ARD_EE_BASE + 4u + (uint16_t)id * 3u;
    if (ard_ee_read(base + 2u) == 0xA5u) {
        *value = (int16_t)((uint16_t)ard_ee_read(base) | ((uint16_t)ard_ee_read(base + 1u) << 8));
    }
}

int main(void) {
    maco_run();
    return 0;
}
