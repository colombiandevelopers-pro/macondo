/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native TI-99/4A backend (TMS9900 + TMS9918A VDP + SN94624 sound). GPL-2.0.
 *
 * The viewport is 256x192. Instead of a pixel framebuffer, the backend drives
 * the TMS9918A Graphics II (bitmap) mode directly:
 *   - pre-rendered maps are pre-quantized at build time into 8x8 pattern/color
 *     blocks (nibble-packed slot table, 8-pixel horizontal scroll steps);
 *   - sprites are single-colour 16x16 VDP hardware sprites built from the
 *     asset silhouette masks, with normal and H-flipped pattern codes;
 *   - HUD/title text is rendered as VDP tiles from the generated 8x8 font,
 *     allocated in free pattern slots per screen third.
 * The VDP name table is only rebuilt when the map/scroll/text changes, and
 * sprite attributes are streamed contiguously each frame. Keyboard input uses
 * the console ROM kscan entry through GPL workspace >83E0; audio lives in
 * audio.c. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include "maco_config.h"
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "game_ti99_vdp.h"
#include "game_console_font.h"

#define TI99_VIEW_W 32u
#define TI99_VIEW_H 24u
#define TI99_CELLS (TI99_VIEW_W * TI99_VIEW_H)
#define TI99_GLYPH_BASE 16u
#define TI99_GLYPH_MAX 240u
#define TI99_TOUCH_MAX 240u

#define VDP_DATA_RD (*(volatile uint8_t *)(uint16_t)0x8800u)
#define VDP_STATUS_RD (*(volatile uint8_t *)(uint16_t)0x8802u)
#define VDP_DATA_WR (*(volatile uint8_t *)(uint16_t)0x8C00u)
#define VDP_ADDR_WR (*(volatile uint8_t *)(uint16_t)0x8C02u)
#define KEY_UNIT    (*(volatile uint8_t *)(uint16_t)0x8374u)
#define KEY_VALUE   (*(volatile uint8_t *)(uint16_t)0x8375u)

extern void ti99_kscan(void);

static uint8_t text_cells[TI99_CELLS];
static uint8_t shown_text[TI99_CELLS];
static uint16_t prev_touched[TI99_TOUCH_MAX];
static uint16_t cur_touched[TI99_TOUCH_MAX];
static uint16_t prev_touch_count, cur_touch_count;
static uint8_t text_overflow;

static uint8_t glyph_slot[3][128];
static uint8_t glyph_bg[3];
static uint16_t glyph_next[3];

static uint8_t map_active, map_level, map_block_start;
static uint8_t shown_map_active, shown_map_level, shown_map_block;

static uint16_t sprite_img[32];
static int16_t sprite_cx[32], sprite_cy[32];
static uint8_t sprite_flip[32], sprite_draw_count;

static uint16_t frame_clock;
static bool video_ok;

static void vdp_write_reg(uint8_t reg, uint8_t value)
{
    VDP_ADDR_WR = value;
    VDP_ADDR_WR = (uint8_t)(0x80u | reg);
}

static void vdp_set_write_addr(uint16_t address)
{
    VDP_ADDR_WR = (uint8_t)(address & 0xFFu);
    VDP_ADDR_WR = (uint8_t)(0x40u | ((address >> 8) & 0x3Fu));
}

static void vdp_write_rom(uint16_t address, const uint8_t *data, uint16_t count)
{
    uint16_t i;
    vdp_set_write_addr(address);
    for (i = 0; i < count; ++i)
        VDP_DATA_WR = data[i];
}

static void wait_vblank(void)
{
    uint8_t status;
    /* On the TI-99/4A the VDP status register is read at >8802 (A14=1);
       reading it clears the frame/interrupt flag.  >8800 reads VRAM data. */
    (void)VDP_STATUS_RD;
    do {
        status = VDP_STATUS_RD;
    } while ((status & 0x80u) == 0u);
}

static uint8_t reverse8(uint8_t value)
{
    uint8_t out = 0;
    uint8_t bit;
    for (bit = 0; bit < 8u; ++bit) {
        out = (uint8_t)((out << 1) | ((value >> bit) & 1u));
    }
    return out;
}

static uint16_t reverse16(uint16_t value)
{
    return (uint16_t)(((uint16_t)reverse8((uint8_t)(value >> 8))) |
                      ((uint16_t)reverse8((uint8_t)value) << 8));
}

static void zero_bytes(uint8_t *dst, uint16_t count)
{
    while (count--)
        *dst++ = 0u;
}

static void fill_bytes(uint8_t *dst, uint8_t value, uint16_t count)
{
    while (count--)
        *dst++ = value;
}

static void write_sprite_pattern_code(uint8_t code, const uint8_t *row)
{
    uint8_t i;
    vdp_set_write_addr((uint16_t)(0x1800u + ((uint16_t)code << 3)));
    for (i = 0; i < 8u; ++i)
        VDP_DATA_WR = row[i];
}

static void load_sprite_patterns(void)
{
    uint8_t s, i;
    for (s = 0; s < TI99_SPRITE_COUNT; ++s) {
        uint8_t base = (uint8_t)(s * 8u);
        const uint16_t *mask = &ti99_sprite_masks[(uint16_t)s * 16u];
        for (i = 0; i < 2u; ++i) {
            uint8_t left[8], right[8], fleft[8], fright[8];
            uint8_t r;
            for (r = 0; r < 8u; ++r) {
                uint16_t value = mask[r + i * 8u];
                uint16_t flipped = reverse16(value);
                left[r] = (uint8_t)(value >> 8);
                right[r] = (uint8_t)(value & 0xFFu);
                fleft[r] = (uint8_t)(flipped >> 8);
                fright[r] = (uint8_t)(flipped & 0xFFu);
            }
            write_sprite_pattern_code((uint8_t)(base + i), left);
            write_sprite_pattern_code((uint8_t)(base + 2u + i), right);
            write_sprite_pattern_code((uint8_t)(base + 4u + i), fleft);
            write_sprite_pattern_code((uint8_t)(base + 6u + i), fright);
        }
    }
}

static void hide_all_sprites(void)
{
    uint8_t i;
    vdp_set_write_addr(0x3B00u);
    for (i = 0; i < 32u * 4u; ++i)
        VDP_DATA_WR = (uint8_t)((i & 3u) == 0u ? 0xD0u : 0x00u);
}

static void init_vdp_tables(void)
{
    vdp_write_rom(0x0000u, ti99_block_patterns_0, (uint16_t)(TI99_BLOCK_COUNT_0 * 8u));
    vdp_write_rom(0x0800u, ti99_block_patterns_1, (uint16_t)(TI99_BLOCK_COUNT_1 * 8u));
    vdp_write_rom(0x1000u, ti99_block_patterns_2, (uint16_t)(TI99_BLOCK_COUNT_2 * 8u));
    vdp_write_rom(0x2000u, ti99_block_colors_0, (uint16_t)(TI99_BLOCK_COUNT_0 * 8u));
    vdp_write_rom(0x2800u, ti99_block_colors_1, (uint16_t)(TI99_BLOCK_COUNT_1 * 8u));
    vdp_write_rom(0x3000u, ti99_block_colors_2, (uint16_t)(TI99_BLOCK_COUNT_2 * 8u));
    load_sprite_patterns();
    hide_all_sprites();
    vdp_write_rom(0x3800u, (const uint8_t *)text_cells, TI99_CELLS);
}

void console_video_init(void)
{
    uint8_t i;
    zero_bytes(text_cells, (uint16_t)sizeof(text_cells));
    zero_bytes(shown_text, (uint16_t)sizeof(shown_text));
    zero_bytes((uint8_t *)prev_touched, (uint16_t)sizeof(prev_touched));
    zero_bytes((uint8_t *)cur_touched, (uint16_t)sizeof(cur_touched));
    prev_touch_count = cur_touch_count = 0;
    text_overflow = 0;
    for (i = 0; i < 3u; ++i) {
        fill_bytes(glyph_slot[i], 0xFFu, (uint16_t)sizeof(glyph_slot[i]));
        glyph_bg[i] = 0xFFu;
        glyph_next[i] = 0;
    }
    map_active = shown_map_active = 0;
    map_level = shown_map_level = 0;
    map_block_start = shown_map_block = 0;
    sprite_draw_count = 0;
    frame_clock = 0;

    /* Graphics II, 16 KiB VRAM, display + VDP interrupt flag enabled,
       16x16 sprites, name table 0x3800, color table 0x2000, pattern 0x0000,
       sprite attribute table 0x3B00, sprite patterns 0x1800. */
    vdp_write_reg(0, 0x02u);
    vdp_write_reg(1, 0xE2u);
    vdp_write_reg(2, 0x0Eu);
    vdp_write_reg(3, 0xFFu);
    vdp_write_reg(4, 0x03u);
    vdp_write_reg(5, 0x76u);
    vdp_write_reg(6, 0x03u);
    vdp_write_reg(7, 0xF1u);
    init_vdp_tables();
    video_ok = true;
}

void console_video_shutdown(void)
{
    video_ok = false;
}

void console_video_begin(void)
{
    uint16_t i;
    /* Clear the cells written in the previous frame, then collect this frame. */
    for (i = 0; i < prev_touch_count; ++i)
        text_cells[prev_touched[i]] = 0;
    cur_touch_count = 0;
    text_overflow = 0;
    map_active = 0;
    sprite_draw_count = 0;
}

void console_video_map_level(uint8_t level, int16_t scroll)
{
    map_level = level < TI99_MAP_COUNT ? level : 0u;
    if (scroll < 0)
        scroll = 0;
    if (scroll > 384)
        scroll = 384;
    map_block_start = (uint8_t)(scroll >> 3);
    if (map_block_start > 48u)
        map_block_start = 48u;
    map_active = 1u;
}


void console_video_sprite(uint16_t image_index, int16_t cx, int16_t cy, uint8_t flip)
{
    if (sprite_draw_count >= 32u || image_index >= TI99_IMAGE_COUNT)
        return;
    if (ti99_sprite_lookup[image_index] == 0xFFu)
        return;
    sprite_img[sprite_draw_count] = image_index;
    sprite_cx[sprite_draw_count] = cx;
    sprite_cy[sprite_draw_count] = cy;
    sprite_flip[sprite_draw_count] = flip & 1u;
    sprite_draw_count++;
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color)
{
    int16_t cx, cy;
    uint8_t c;
    (void)color;
    if (!text)
        return;
    cx = x < 0 ? 0 : (int16_t)(x >> 3);
    cy = y < 0 ? 0 : (int16_t)(y >> 3);
    if (cy >= (int16_t)TI99_VIEW_H)
        return;
    while (*text && cx < (int16_t)TI99_VIEW_W) {
        c = (uint8_t)*text++;
        if (c < 32u || c > 126u)
            c = (uint8_t)' ';
        if (c != (uint8_t)' ' || text_cells[(uint16_t)cy * TI99_VIEW_W + (uint16_t)cx] != 0u) {
            uint16_t index = (uint16_t)cy * TI99_VIEW_W + (uint16_t)cx;
            text_cells[index] = c;
            if (cur_touch_count < TI99_TOUCH_MAX)
                cur_touched[cur_touch_count++] = index;
            else
                text_overflow = 1u;
        }
        cx++;
    }
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip)
{
    (void)image; (void)sx; (void)sy; (void)width; (void)height;
    (void)x; (void)y; (void)flip;
}

void console_video_overlay(uint8_t r, uint8_t g, uint8_t b, uint8_t alpha)
{
    (void)r; (void)g; (void)b; (void)alpha;
}

static uint8_t glyph_tile(uint8_t third, uint8_t ch, uint8_t bg)
{
    uint8_t slot;
    uint8_t row;
    if (glyph_bg[third] != bg) {
        uint8_t i;
        for (i = 0; i < 128u; ++i)
            glyph_slot[third][i] = 0xFFu;
        glyph_bg[third] = bg;
        glyph_next[third] = 0;
    }
    ch &= 0x7Fu;
    slot = glyph_slot[third][ch];
    if (slot != 0xFFu)
        return slot;
    if (glyph_next[third] >= TI99_GLYPH_MAX)
        return 0u;
    slot = (uint8_t)(TI99_GLYPH_BASE + glyph_next[third]++);
    glyph_slot[third][ch] = slot;
    vdp_set_write_addr((uint16_t)(((uint16_t)third << 11) + ((uint16_t)slot << 3)));
    for (row = 0; row < 8u; ++row)
        VDP_DATA_WR = console_font[ch][row];
    vdp_set_write_addr((uint16_t)(0x2000u + ((uint16_t)third << 11) + ((uint16_t)slot << 3)));
    for (row = 0; row < 8u; ++row)
        VDP_DATA_WR = (uint8_t)(0xF0u | (bg & 0x0Fu));
    return slot;
}

static void rebuild_name_table(void)
{
    uint8_t cy, cx;
    uint8_t bg = map_active ? (uint8_t)TI99_SKY_COLOR : 1u;
    vdp_set_write_addr(0x3800u);
    for (cy = 0; cy < TI99_VIEW_H; ++cy) {
        uint8_t third = (uint8_t)(cy >> 3);
        for (cx = 0; cx < TI99_VIEW_W; ++cx) {
            uint8_t slot = 0u;
            uint8_t ch = text_cells[(uint16_t)cy * TI99_VIEW_W + cx];
            if (map_active) {
                uint16_t bx = (uint16_t)map_block_start + cx;
                uint16_t byte_index;
                uint8_t packed;
                if (bx >= 80u)
                    bx = 79u;
                byte_index = (uint16_t)(((uint16_t)map_level * TI99_VIEW_H + cy) * 40u +
                                        (bx >> 1));
                packed = ti99_map_slots[byte_index];
                slot = (uint8_t)((bx & 1u) ? (packed >> 4) : (packed & 0x0Fu));
            }
            if (ch != 0u && ch != (uint8_t)' ') {
                uint8_t glyph_ch = (uint8_t)(ch & 0x7Fu);
                if (glyph_bg[third] != bg || glyph_slot[third][glyph_ch] == 0xFFu) {
                    slot = glyph_tile(third, ch, bg);
                    /* glyph_tile writes pattern/color entries and moves the
                       VDP auto-increment address away from the name table. */
                    vdp_set_write_addr((uint16_t)(0x3800u +
                        (uint16_t)cy * TI99_VIEW_W + (uint16_t)cx));
                } else {
                    slot = glyph_tile(third, ch, bg);
                }
            }
            VDP_DATA_WR = slot;
        }
    }
}

static bool text_changed(void)
{
    uint16_t i;
    if (text_overflow)
        return true;
    for (i = 0; i < prev_touch_count; ++i) {
        uint16_t index = prev_touched[i];
        if (text_cells[index] != shown_text[index])
            return true;
    }
    for (i = 0; i < cur_touch_count; ++i) {
        uint16_t index = cur_touched[i];
        if (text_cells[index] != shown_text[index])
            return true;
    }
    return false;
}

static void clear_sprite_table_for_count(uint8_t count)
{
    /* Write a Y=208 terminator immediately after the active entries. */
    vdp_set_write_addr((uint16_t)(0x3B00u + (uint16_t)count * 4u));
    VDP_DATA_WR = 0xD0u;
    VDP_DATA_WR = 0x00u;
    VDP_DATA_WR = 0x00u;
    VDP_DATA_WR = 0x00u;
}

static void write_sprites(void)
{
    uint8_t i;
    uint8_t written = 0;
    vdp_set_write_addr(0x3B00u);
    for (i = sprite_draw_count; i > 0u; --i) {
        uint16_t index = sprite_img[i - 1u];
        uint8_t sprite = ti99_sprite_lookup[index];
        int16_t cx = sprite_cx[i - 1u];
        int16_t cy = sprite_cy[i - 1u];
        int16_t left = (int16_t)(cx - 8);
        int16_t top = (int16_t)(cy - 8);
        uint8_t ay, ax, code, color, early = 0;
        if (left < -32 || left > 255 || top <= -16 || top >= 192)
            continue;
        /* Sprite attribute Y is one less than the first displayed row. */
        ay = (uint8_t)(top - 1);
        if (ay == 0xD0u)
            continue;
        if (left < 0) {
            ax = (uint8_t)(left + 32);
            early = 0x80u;
        } else {
            ax = (uint8_t)left;
        }
        code = (uint8_t)((sprite & 0x7Fu) * 8u);
        if (sprite_flip[i - 1u])
            code = (uint8_t)(code + 4u);
        color = (uint8_t)(early | (ti99_sprite_colors[sprite] & 0x0Fu));
        VDP_DATA_WR = ay;
        VDP_DATA_WR = ax;
        VDP_DATA_WR = code;
        VDP_DATA_WR = color;
        written++;
    }
    clear_sprite_table_for_count(written);
}

void console_video_present(void)
{
    uint8_t name_dirty;
    uint8_t i;
    if (!video_ok) {
        frame_clock++;
        return;
    }
    name_dirty = (uint8_t)(map_active != shown_map_active);
    if (!name_dirty && map_active &&
        (map_level != shown_map_level || map_block_start != shown_map_block))
        name_dirty = 1u;
    if (!name_dirty && text_changed())
        name_dirty = 1u;
    if (name_dirty) {
        rebuild_name_table();
        for (i = 0; i < prev_touch_count; ++i)
            shown_text[prev_touched[i]] = text_cells[prev_touched[i]];
        for (i = 0; i < cur_touch_count; ++i)
            shown_text[cur_touched[i]] = text_cells[cur_touched[i]];
        shown_map_active = map_active;
        shown_map_level = map_level;
        shown_map_block = map_block_start;
    }
    /* Move the current text touch list into the previous list for next frame. */
    prev_touch_count = cur_touch_count;
    for (i = 0; i < cur_touch_count; ++i)
        prev_touched[i] = cur_touched[i];
    cur_touch_count = 0;
    write_sprites();
    wait_vblank();
    frame_clock++;
}

uint8_t console_input_poll(void)
{
    uint8_t key;
    uint8_t keys = 0;
    KEY_UNIT = 5u;
    ti99_kscan();
    key = KEY_VALUE;
    if (key == 0xFFu || key == 0u)
        return 0;
    if (key == 0x08u || key == 0x53u || key == 0x73u) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (key == 0x09u || key == 0x44u || key == 0x64u) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (key == 0x0Bu || key == 0x45u || key == 0x65u) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (key == 0x0Au || key == 0x58u || key == 0x78u) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (key == 0x20u || key == 0x46u || key == 0x66u) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (key == 0x0Du) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    return keys;
}

void console_hal_poll(void)
{
    (void)console_input_poll();
}

uint16_t console_clock(void)
{
    return frame_clock;
}

uint16_t console_clock_hz(void)
{
    return 60u;
}
