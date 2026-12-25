/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "hal_gfx.h"
#include <psxapi.h>
#include <psxgpu.h>
#include <psxpad.h>
#include <psxspu.h>
#include <psxetc.h>
#include <psxcd.h>
#include <stdlib.h>
#include <string.h>
#include "game_ps1_audio.h"
#include "game_ps1_graphics.h"
#include "ps1_input.h"

#define PS1_WIDTH 320
#define PS1_HEIGHT 240
#define PS1_OT_LENGTH 16
/* Per-buffer GPU packet space. A SPRT + DR_TPAGE pair costs 24 bytes, so
   1024 sprites plus a full tile layer and text fit with room to spare. */
#define PS1_PACKET_BUFFER 65536
#define PS1_MAX_SPRITES 1024

typedef struct {
    DISPENV display;
    DRAWENV draw;
    uint32_t ordering_table[PS1_OT_LENGTH];
    uint8_t packets[PS1_PACKET_BUFFER];
} Ps1FrameBuffer;

static Ps1FrameBuffer frame_buffers[2];
static uint8_t active_buffer;
static uint8_t* next_packet;
static uint8_t pad_buffer[2][34];
static Ps1InputState input_state = {0xFFFF, 0xFFFF};
static uint8_t text_color = 1;
static const Ps1Font* active_font;
static int32_t fade_alpha, fade_start, fade_target;
static uint16_t fade_duration, fade_elapsed;
static uint8_t fade_red, fade_green, fade_blue;
static bool audio_ready;
static bool audio_loaded[MACONDO_PS1_AUDIO_COUNT ? MACONDO_PS1_AUDIO_COUNT : 1];
static uint16_t active_music = 0xFFFF;
static uint8_t next_sound_channel = 1;
static uint32_t sound_frames_left[24];
static uint16_t sound_owner[24]; /* audio table index + 1 */
static int16_t audio_handles[24];
static uint16_t next_audio_handle;
static uint32_t audio_address[MACONDO_PS1_AUDIO_COUNT ? MACONDO_PS1_AUDIO_COUNT : 1];

/* Six 256x256 texture pages, subdivided into 8x8 VRAM cells. The last
   page in each row is only 128 pixels wide to leave room for the BIOS font. */
typedef struct { uint16_t x, y, u, v; bool allocated; } Ps1TextureSlot;
static Ps1TextureSlot texture_slots[PS1_TEXTURE_COUNT ? PS1_TEXTURE_COUNT : 1];
static uint16_t texture_refs[PS1_TEXTURE_COUNT ? PS1_TEXTURE_COUNT : 1];
static uint32_t vram_cells[6][32];
static uint8_t image_refs[PS1_SPRITE_COUNT ? PS1_SPRITE_COUNT : 1];
static bool sprite_owned[PS1_SPRITE_COUNT ? PS1_SPRITE_COUNT : 1];
static bool font_owned[PS1_FONT_COUNT ? PS1_FONT_COUNT : 1];
static bool map_owned[PS1_MAP_COUNT ? PS1_MAP_COUNT : 1];
static uint8_t map_ids[PS1_MAP_COUNT ? PS1_MAP_COUNT : 1];
static uint16_t registered_map_count;
static uint32_t* map_cells[PS1_MAP_COUNT ? PS1_MAP_COUNT : 1];
static uint32_t* map_backup[PS1_MAP_COUNT ? PS1_MAP_COUNT : 1];
static CdlFILE disc_files[3];
static bool disc_found[3], disc_ready;
static const char* const disc_names[3] = {"\\TEXTURES.DAT", "\\MAPS.DAT", "\\AUDIO.DAT"};

/* Entries are sector-aligned by the build tools; the temporary buffer is
   released as soon as the GPU/SPU transfer finishes (maps live until unload). */
static void* read_disc_blob(unsigned archive, uint32_t offset, uint32_t size) {
    if (!disc_ready || archive >= 3 || !size || (offset & 2047u)) return NULL;
    if (!disc_found[archive]) {
        if (!CdSearchFile(&disc_files[archive], disc_names[archive])) return NULL;
        disc_found[archive] = true;
    }
    if (offset > (uint32_t)disc_files[archive].size ||
        size > (uint32_t)disc_files[archive].size - offset || size > 0x7ff00000u) return NULL;
    uint32_t rounded = (size + 2047u) & ~2047u;
    uint32_t* data = (uint32_t*)malloc(rounded);
    if (!data) return NULL;
    CdlLOC position;
    CdIntToPos(CdPosToInt(&disc_files[archive].pos) + (int)(offset / 2048u), &position);
    if (CdControl(CdlSetloc, &position, NULL) <= 0 ||
        !CdRead((int)(rounded / 2048u), data, CdlModeSpeed) || CdReadSync(0, NULL) < 0) {
        free(data);
        return NULL;
    }
    return data;
}

static uint16_t pad_buttons(void) {
    volatile PADTYPE* pad = (volatile PADTYPE*)pad_buffer[0];
    return pad->stat == 0 && pad->type != PAD_ID_NONE ? pad->btn : 0xFFFF;
}

static void* allocate_primitive(uint8_t z, size_t size) {
    Ps1FrameBuffer* buffer = &frame_buffers[active_buffer];
    uint8_t* primitive = next_packet;
    if ((size_t)(next_packet - buffer->packets) + size > PS1_PACKET_BUFFER) return NULL;
    addPrim(&buffer->ordering_table[z], primitive);
    next_packet += size;
    return primitive;
}

static void draw_rect(uint8_t z, int x, int y, int width, int height,
                      uint8_t red, uint8_t green, uint8_t blue) {
    TILE* tile = (TILE*)allocate_primitive(z, sizeof(TILE));
    if (!tile) return;
    setTile(tile);
    setXY0(tile, x, y);
    setWH(tile, width, height);
    setRGB0(tile, red, green, blue);
}

void hal_init(int16_t width, int16_t height, const char* title) {
    (void)title;
    ResetGraph(0);
    for (uint8_t i = 0; i < 2; i++) {
        int y = i * height;
        SetDefDispEnv(&frame_buffers[i].display, 0, y, width, height);
        SetDefDrawEnv(&frame_buffers[i].draw, 0, y, width, height);
        setRGB0(&frame_buffers[i].draw, 5, 9, 28);
        frame_buffers[i].draw.isbg = 1;
        frame_buffers[i].draw.dtd = 1;
    }
    active_buffer = 0;
    next_packet = frame_buffers[0].packets;
    ClearOTagR(frame_buffers[0].ordering_table, PS1_OT_LENGTH);
    PutDrawEnv(&frame_buffers[0].draw);
    SetDispMask(1);
    FntLoad(960, 0);
    DrawSync(0);
    memset(texture_slots, 0, sizeof(texture_slots));
    memset(texture_refs, 0, sizeof(texture_refs));
    memset(vram_cells, 0, sizeof(vram_cells));
    memset(image_refs, 0, sizeof(image_refs));
    memset(sprite_owned, 0, sizeof(sprite_owned));
    memset(font_owned, 0, sizeof(font_owned));
    memset(map_owned, 0, sizeof(map_owned));
    memset(map_cells, 0, sizeof(map_cells));
    memset(disc_found, 0, sizeof(disc_found));
    disc_ready = CdInit() != 0;
    registered_map_count = 0;
    active_font = NULL;
    text_color = 1;
    fade_alpha = fade_start = fade_target = 0;
    fade_duration = fade_elapsed = 0;
    fade_red = fade_green = fade_blue = 0;
    memset(pad_buffer, 0xFF, sizeof(pad_buffer));
    InitPAD(pad_buffer[0], sizeof(pad_buffer[0]), pad_buffer[1], sizeof(pad_buffer[1]));
    InitCARD(1);
    StartCARD();
    _bu_init();
    StartPAD();
    ChangeClearPAD(0);
    input_state.current = input_state.previous = 0xFFFF;
    SpuInit();
    SpuSetCommonMasterVolume(0x3fff, 0x3fff);
    SpuSetTransferMode(SPU_TRANSFER_BY_DMA);
    memset(audio_loaded, 0, sizeof(audio_loaded));
    memset(audio_address, 0, sizeof(audio_address));
    memset(sound_owner, 0, sizeof(sound_owner));
    active_music = 0xFFFF;
    next_sound_channel = 1;
    memset(audio_handles, 0, sizeof(audio_handles));
    memset(sound_frames_left, 0, sizeof(sound_frames_left));
    audio_ready = true;
}

void hal_shutdown(void) {
    if (audio_ready) SpuSetKey(0, 0x00ffffff);
    for (unsigned i = 0; i < PS1_MAP_COUNT; i++) {
        free(map_cells[i]);
        map_cells[i] = NULL;
        free(map_backup[i]);
        map_backup[i] = NULL;
        map_owned[i] = false;
    }
    audio_ready = false;
}
bool hal_should_close(void) { return false; }

static uint32_t cell_mask(unsigned x, unsigned width) {
    return width == 32 ? 0xffffffffu : ((1u << width) - 1u) << x;
}

static bool reserve_texture(unsigned index) {
    const Ps1Texture* texture = &ps1_textures[index];
    unsigned cw = (texture->upload_width + 7u) / 8u;
    unsigned ch = (texture->height + 7u) / 8u;
    static const uint8_t narrow_first[6] = {2, 5, 0, 1, 3, 4};
    for (unsigned order = 0; order < 6; order++) {
        unsigned page = cw <= 16 ? narrow_first[order] : order;
        unsigned columns = page % 3 == 2 ? 16 : 32;
        if (cw > columns || ch > 32) continue;
        for (unsigned y = 0; y + ch <= 32; y++) {
            for (unsigned x = 0; x + cw <= columns; x++) {
                uint32_t mask = cell_mask(x, cw);
                bool free = true;
                for (unsigned row = y; row < y + ch; row++)
                    if (vram_cells[page][row] & mask) { free = false; break; }
                if (!free) continue;
                for (unsigned row = y; row < y + ch; row++) vram_cells[page][row] |= mask;
                Ps1TextureSlot* slot = &texture_slots[index];
                slot->x = (uint16_t)(320 + (page % 3) * 256);
                slot->y = (uint16_t)((page / 3) * 256);
                slot->u = (uint16_t)(x * 8);
                slot->v = (uint16_t)(y * 8);
                slot->allocated = true;
                return true;
            }
        }
    }
    return false;
}

static void free_texture(unsigned index) {
    Ps1TextureSlot* slot = &texture_slots[index];
    if (!slot->allocated) return;
    const Ps1Texture* texture = &ps1_textures[index];
    unsigned page = (slot->y / 256) * 3 + (slot->x - 320) / 256;
    unsigned x = slot->u / 8, y = slot->v / 8;
    unsigned cw = (texture->upload_width + 7u) / 8u, ch = (texture->height + 7u) / 8u;
    uint32_t mask = cell_mask(x, cw);
    for (unsigned row = y; row < y + ch; row++) vram_cells[page][row] &= ~mask;
    slot->allocated = false;
}

static bool retain_texture(unsigned index) {
    if (index >= PS1_TEXTURE_COUNT || texture_refs[index] == 0xffffu) return false;
    if (texture_refs[index]) { texture_refs[index]++; return true; }
    if (!reserve_texture(index)) return false;
    const Ps1Texture* texture = &ps1_textures[index];
    Ps1TextureSlot* slot = &texture_slots[index];
    uint32_t size = (uint32_t)texture->upload_width * texture->height * 2u;
    void* pixels = read_disc_blob(0, texture->offset, size);
    if (!pixels) {
        free_texture(index);
        return false;
    }
    RECT rect = {slot->x + slot->u, slot->y + slot->v, texture->upload_width, texture->height};
    LoadImage(&rect, (const uint32_t*)pixels);
    DrawSync(0);
    free(pixels);
    texture_refs[index] = 1;
    return true;
}

static void release_texture(unsigned index) {
    if (index >= PS1_TEXTURE_COUNT || !texture_refs[index]) return;
    if (--texture_refs[index]) return;
    DrawSync(0);
    free_texture(index);
}

static bool retain_image(unsigned index) {
    if (index >= PS1_SPRITE_COUNT || image_refs[index] == 255) return false;
    if (image_refs[index]) { image_refs[index]++; return true; }
    const Ps1Sprite* image = &ps1_sprites[index];
    unsigned part;
    for (part = 0; part < image->count; part++) {
        unsigned n = ps1_sprite_textures[image->first + part];
        if (!retain_texture(n)) {
            while (part) release_texture(ps1_sprite_textures[image->first + --part]);
            return false;
        }
    }
    image_refs[index] = 1;
    return true;
}

static void release_image(unsigned index) {
    if (index >= PS1_SPRITE_COUNT || !image_refs[index] || --image_refs[index]) return;
    const Ps1Sprite* image = &ps1_sprites[index];
    for (unsigned part = 0; part < image->count; part++)
        release_texture(ps1_sprite_textures[image->first + part]);
}

static int16_t sprite_id_index[256];
static bool sprite_id_indexed;

static void ensure_sprite_index(void) {
    if (sprite_id_indexed) return;
    for (int i = 0; i < 256; i++) sprite_id_index[i] = -1;
    for (int i = 0; i < PS1_SPRITE_COUNT; i++) {
        if (!ps1_sprites[i].tile && ps1_sprites[i].id < 256 && sprite_id_index[ps1_sprites[i].id] < 0)
            sprite_id_index[ps1_sprites[i].id] = (int16_t)i;
    }
    sprite_id_indexed = true;
}

static const Ps1Sprite* find_sprite(uint16_t id) {
    ensure_sprite_index();
    if (id < 256) {
        int idx = sprite_id_index[id];
        return (idx >= 0 && sprite_owned[idx]) ? &ps1_sprites[idx] : NULL;
    }
    for (int i = 0; i < PS1_SPRITE_COUNT; i++)
        if (!ps1_sprites[i].tile && ps1_sprites[i].id == id && sprite_owned[i]) return &ps1_sprites[i];
    return NULL;
}

bool hal_load_sprite(uint16_t id, const char* path) {
    (void)path;
    for (unsigned i = 0; i < PS1_SPRITE_COUNT; i++) {
        if (ps1_sprites[i].tile || ps1_sprites[i].id != id) continue;
        if (sprite_owned[i]) return true;
        if (!retain_image(i)) return false;
        sprite_owned[i] = true;
        return true;
    }
    return false;
}
void hal_unload_all_sprites(void) {
    for (unsigned i = 0; i < PS1_SPRITE_COUNT; i++) {
        if (sprite_owned[i]) { sprite_owned[i] = false; release_image(i); }
    }
}
bool hal_register_resource(const char* path, unsigned char* data, size_t size) {
    (void)path; (void)data; (void)size; return false;
}
void hal_register_asset(uint16_t id, uint8_t type, const char* path) {
    (void)path;
    if (type == 4 && registered_map_count < PS1_MAP_COUNT)
        map_ids[registered_map_count++] = (uint8_t)id;
}

static void draw_image(const Ps1Sprite* image, int x, int y, int width, int height,
                       uint8_t flip, uint8_t z) {
    if (!image || !image->width || !image->height) return;
    bool native = !flip && width == image->width && height == image->height;
    for (int i = 0; i < image->count; i++) {
        unsigned texture_index = ps1_sprite_textures[image->first + i];
        const Ps1Texture* tex = &ps1_textures[texture_index];
        const Ps1TextureSlot* slot = &texture_slots[texture_index];
        if (!slot->allocated) continue;
        if (native) {
            /* Unscaled, unmirrored: SPRT is 16 bytes instead of a 40-byte POLY_FT4
               and skips polygon setup, the fastest textured primitive on the GPU. */
            int x0 = x + tex->src_x, y0 = y + tex->src_y;
            if (x0 + tex->width <= 0 || y0 + tex->height <= 0 || x0 >= PS1_WIDTH || y0 >= PS1_HEIGHT)
                continue;
            SPRT* sprite = (SPRT*)allocate_primitive(z, sizeof(SPRT));
            if (!sprite) return;
            setSprt(sprite);
            setRGB0(sprite, 128, 128, 128);
            setXY0(sprite, x0, y0);
            setWH(sprite, tex->width, tex->height);
            setUV0(sprite, slot->u, slot->v);
            sprite->clut = 0;
            /* Linked after the SPRT, so the OT executes this page change first. */
            DR_TPAGE* page = (DR_TPAGE*)allocate_primitive(z, sizeof(DR_TPAGE));
            if (!page) return;
            setDrawTPage(page, 0, 1, getTPage(2, 0, slot->x, slot->y));
            continue;
        }
        int sx = (flip & 1) ? image->width - tex->src_x - tex->width : tex->src_x;
        int sy = (flip & 2) ? image->height - tex->src_y - tex->height : tex->src_y;
        int x0 = x + sx * width / image->width;
        int y0 = y + sy * height / image->height;
        int x1 = x + (sx + tex->width) * width / image->width;
        int y1 = y + (sy + tex->height) * height / image->height;
        if (x1 <= 0 || y1 <= 0 || x0 >= PS1_WIDTH || y0 >= PS1_HEIGHT) continue;
        int u0 = slot->u, v0 = slot->v;
        int u1 = slot->u + tex->width - 1, v1 = slot->v + tex->height - 1;
        if (!(flip & 4)) {
            if (flip & 1) { int tmp = u0; u0 = u1; u1 = tmp; }
            if (flip & 2) { int tmp = v0; v0 = v1; v1 = tmp; }
        }
        POLY_FT4* poly = (POLY_FT4*)allocate_primitive(z, sizeof(POLY_FT4));
        if (!poly) return;
        setPolyFT4(poly);
        setRGB0(poly, 128, 128, 128);
        setXY4(poly, x0, y0, x1, y0, x0, y1, x1, y1);
        if (flip & 4) {
            /* Tiled diagonal flip transposes the square tile before H/V flips. */
            setUV4(poly, (flip & 2) ? u1 : u0, (flip & 1) ? v1 : v0,
                   (flip & 2) ? u1 : u0, (flip & 1) ? v0 : v1,
                   (flip & 2) ? u0 : u1, (flip & 1) ? v1 : v0,
                   (flip & 2) ? u0 : u1, (flip & 1) ? v0 : v1);
        } else {
            setUV4(poly, u0, v0, u1, v0, u0, v1, u1, v1);
        }
        poly->clut = 0;
        poly->tpage = getTPage(2, 0, slot->x, slot->y);
    }
}

void hal_draw_background(uint16_t sprite_id) {
    draw_image(find_sprite(sprite_id), 0, 0, PS1_WIDTH, PS1_HEIGHT, 0, 15);
}
/* The PS1 adapter currently composites the classic single background. */
void hal_draw_background_layer(uint16_t sprite_id, uint8_t layer) {
    if (!layer) hal_draw_background(sprite_id);
}
void hal_clear_background(void) {} /* Redrawn from the VM selection each frame. */
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) {
    fade_red = r; fade_green = g; fade_blue = b;
}
static void fade_to(int target, uint16_t frames) {
    fade_start = fade_alpha; fade_target = target;
    fade_duration = frames; fade_elapsed = 0;
    if (!frames) fade_alpha = target;
}
void hal_fade_in(uint16_t frames) { fade_alpha = 255; fade_to(0, frames); }
void hal_fade_out(uint16_t frames) { fade_to(255, frames); }

void hal_begin_frame(void) {
    ClearOTagR(frame_buffers[active_buffer].ordering_table, PS1_OT_LENGTH);
    next_packet = frame_buffers[active_buffer].packets;
    for (int channel = 1; channel < 24; channel++) {
        if (sound_frames_left[channel] && --sound_frames_left[channel] == 0) {
            SpuSetKey(0, 1u << channel);
            SPU_CH_VOL_L(channel) = 0;
            SPU_CH_VOL_R(channel) = 0;
            sound_owner[channel] = 0;
            audio_handles[channel] = 0;
        }
    }
    if (fade_elapsed < fade_duration) {
        fade_elapsed++;
        fade_alpha = fade_start + (fade_target - fade_start) * fade_elapsed / fade_duration;
    }
}

void hal_draw_sprite(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip) {
    const Ps1Sprite* image = find_sprite(sprite_id);
    if (image) draw_image(image, x - image->width / 2, y - image->height / 2,
                          image->width, image->height, flip, 8);
}

void hal_set_render_mode(uint8_t mode) { (void)mode; }
uint8_t hal_render_mode(void) { return HAL_RENDER_IMMEDIATE; }
uint16_t hal_max_sprites(void) { return PS1_MAX_SPRITES; }

void hal_draw_text(const char* text, int16_t x, int16_t y, uint8_t color_id) {
    if (!text) return;
    if (!active_font) {
        Ps1FrameBuffer* buffer = &frame_buffers[active_buffer];
        if ((size_t)(next_packet - buffer->packets) + strlen(text) * 64 + 64 > PS1_PACKET_BUFFER) return;
        next_packet = (uint8_t*)FntSort(&buffer->ordering_table[2], next_packet, x, y, text);
        return;
    }
    const Ps1Sprite* atlas = &ps1_sprites[active_font->sprite];
    const Ps1TextureSlot* texture = &texture_slots[ps1_sprite_textures[atlas->first]];
    if (!texture->allocated) return;
    uint8_t red = 128, green = 128, blue = 128;
    switch (color_id ? color_id : text_color) {
        case 2: red = 51; green = 96; blue = 121; break;
        case 3: red = 115; green = 20; blue = 19; break;
        case 4: red = 127; green = 102; blue = 0; break;
        case 5: red = 0; green = 114; blue = 15; break;
        default: break;
    }
    int origin_x = x;
    while (*text) {
        unsigned ch = (unsigned char)*text++;
        if (ch == '\n') { x = origin_x; y += 16; continue; }
        if (ch < 32 || ch > 126) ch = '?';
        unsigned index = ch - 32;
        int width = active_font->widths[index];
        if (ch != ' ' && x + width > 0 && x < PS1_WIDTH && y + 16 > 0 && y < PS1_HEIGHT) {
            int u = texture->u + (index % 16) * 16;
            int v = texture->v + (index / 16) * 16;
            POLY_FT4* poly = (POLY_FT4*)allocate_primitive(2, sizeof(POLY_FT4));
            if (!poly) return;
            setPolyFT4(poly);
            setRGB0(poly, red, green, blue);
            setXY4(poly, x, y, x + width, y, x, y + 16, x + width, y + 16);
            setUV4(poly, u, v, u + width - 1, v, u, v + 15, u + width - 1, v + 15);
            poly->clut = 0;
            poly->tpage = getTPage(2, 0, texture->x, texture->y);
        }
        x += width + 1;
    }
}

void hal_set_font(uint16_t id) {
    active_font = NULL;
    for (int i = 0; i < PS1_FONT_COUNT; i++)
        if (ps1_fonts[i].id == id && font_owned[i]) { active_font = &ps1_fonts[i]; break; }
}
void hal_set_text_color(uint8_t id) { text_color = id; }
void hal_script_map_bind(const uint16_t* cells, const uint8_t* solid, uint8_t width, uint8_t height) {
    (void)cells; (void)solid; (void)width; (void)height;
}
void hal_script_map_clear(void) {}

/* AOT scripted maps: copy the 8-bit cell grid into the HAL's RAM map layer.
   Tile values are converted image indices; 0 is blank/transparent. */
void hal_ps1_set_script_map(uint8_t map_id, const uint8_t* cells, const uint8_t* solid,
                            uint8_t width, uint8_t height) {
#if PS1_MAP_COUNT > 0
    if (map_id >= PS1_MAP_COUNT || !map_owned[map_id] || !map_cells[map_id]) return;
    const Ps1Map* map = &ps1_maps[map_id];
    uint32_t layer_size = (uint32_t)map->width * map->height;
    if (!map_backup[map_id]) {
        map_backup[map_id] = (uint32_t*)malloc(layer_size * sizeof(uint32_t));
        if (map_backup[map_id])
            memcpy(map_backup[map_id], map_cells[map_id], layer_size * sizeof(uint32_t));
    }
    for (unsigned y = 0; y < map->height; y++) {
        for (unsigned x = 0; x < map->width; x++) {
            uint32_t index = (uint32_t)y * map->width + x;
            if (x < width && y < height) {
                uint32_t raw_tile = cells[y * width + x];
                uint32_t tile = raw_tile < PS1_SCRIPT_TILE_COUNT ? ps1_script_tiles[raw_tile] : 0;
                uint8_t flag = solid[y * width + x];
                if (flag == 0xFF) flag = (map_cells[map_id][index] & 0x10000u) ? 1 : 0;
                map_cells[map_id][index] = tile | (flag ? 0x10000u : 0);
            } else {
                map_cells[map_id][index] = 0;
            }
        }
    }
    for (unsigned layer = 1; layer < map->layers; layer++)
        memset(&map_cells[map_id][layer * layer_size], 0, layer_size * sizeof(uint32_t));
#else
    (void)map_id; (void)cells; (void)solid; (void)width; (void)height;
#endif
}

void hal_ps1_restore_script_map(uint8_t map_id) {
#if PS1_MAP_COUNT > 0
    if (map_id >= PS1_MAP_COUNT || !map_owned[map_id] || !map_cells[map_id] ||
        !map_backup[map_id]) return;
    const Ps1Map* map = &ps1_maps[map_id];
    uint32_t layer_size = (uint32_t)map->width * map->height;
    memcpy(map_cells[map_id], map_backup[map_id], layer_size * sizeof(uint32_t));
#else
    (void)map_id;
#endif
}

bool hal_platform_solid(uint8_t map_id, int16_t x, int16_t y) {
#if PS1_MAP_COUNT > 0
    if (map_id >= PS1_MAP_COUNT || !map_owned[map_id]) return false;
    const Ps1Map* map = &ps1_maps[map_id];
    if (x < 0 || x >= map->width * 16 || y >= map->height * 16) return true;
    if (y < 0) return false;
    unsigned cell = (unsigned)(y / 16) * map->width + (unsigned)(x / 16);
    unsigned layer_size = (unsigned)map->width * map->height;
    for (unsigned layer = 0; layer < map->layers; layer++)
        if (map_cells[map_id][layer * layer_size + cell] & 0x10000u) return true;
    return false;
#else
    (void)map_id; (void)x; (void)y;
    return false;
#endif
}

void hal_draw_tilemap(int16_t scroll_x, uint8_t map_id) {
#if PS1_MAP_COUNT > 0
    if (map_id >= PS1_MAP_COUNT || !map_owned[map_id]) return;
    /* Fill transparent sky tiles behind the map with the shared engine sky color. */
    draw_rect(PS1_OT_LENGTH - 1, 0, 0, PS1_WIDTH, PS1_HEIGHT, 88, 176, 248);
    const Ps1Map* map = &ps1_maps[map_id];
    int first = scroll_x > 0 ? scroll_x / 16 : 0;
    int last = (scroll_x + PS1_WIDTH + 15) / 16;
    if (last > map->width) last = map->width;
    unsigned layer_size = (unsigned)map->width * map->height;
    for (unsigned layer = 0; layer < map->layers; layer++) {
        if (!map->visible[layer]) continue;
        for (int y = 0; y < map->height && y * 16 < PS1_HEIGHT; y++) {
            for (int x = first; x < last; x++) {
                uint32_t cell = map_cells[map_id][layer * layer_size + y * map->width + x];
                unsigned index = cell & 0xffffu;
                uint8_t flip = (uint8_t)(((cell >> 31) & 1u) | ((cell >> 29) & 2u) |
                                         ((cell >> 27) & 4u));
                if (index && index <= PS1_SPRITE_COUNT)
                    draw_image(&ps1_sprites[index - 1], x * 16 - scroll_x, y * 16,
                               16, 16, flip, (uint8_t)(14 - layer));
            }
        }
    }
#else
    (void)scroll_x; (void)map_id;
#endif
}

static struct {
    bool active;
    uint8_t type;
    uint16_t id;
    int16_t speed_x, speed_y;
    int32_t x, y;
} scroll_layer;

static int32_t wrap_coordinate(int32_t value, int32_t size) {
    if (size <= 0) return 0;
    value %= size;
    return value < 0 ? value + size : value;
}

void hal_scroll_start(uint8_t type, uint16_t id, int16_t speed_x, int16_t speed_y) {
    scroll_layer.active = type == 1 || type == 4;
    scroll_layer.type = type;
    scroll_layer.id = id;
    scroll_layer.speed_x = speed_x;
    scroll_layer.speed_y = speed_y;
    scroll_layer.x = scroll_layer.y = 0;
}

void hal_scroll_stop(void) { scroll_layer.active = false; }

/* The GPU has no wrapping background plane, so the layer is rebuilt from the
   VRAM-resident image/tiles each frame, emitting only what covers the screen. */
void hal_scroll_draw(void) {
    if (!scroll_layer.active) return;
    if (scroll_layer.type == 1) {
        const Ps1Sprite* image = find_sprite(scroll_layer.id);
        if (!image || !image->width || !image->height) return;
        scroll_layer.x = wrap_coordinate(scroll_layer.x + scroll_layer.speed_x, image->width);
        scroll_layer.y = wrap_coordinate(scroll_layer.y + scroll_layer.speed_y, image->height);
        for (int y = -scroll_layer.y; y < PS1_HEIGHT; y += image->height)
            for (int x = -scroll_layer.x; x < PS1_WIDTH; x += image->width)
                draw_image(image, x, y, image->width, image->height, 0, 15);
        return;
    }
#if PS1_MAP_COUNT > 0
    uint8_t map_id = (uint8_t)scroll_layer.id;
    if (map_id >= PS1_MAP_COUNT || !map_owned[map_id]) return;
    const Ps1Map* map = &ps1_maps[map_id];
    int map_width = map->width * 16, map_height = map->height * 16;
    scroll_layer.x = wrap_coordinate(scroll_layer.x + scroll_layer.speed_x, map_width);
    scroll_layer.y = wrap_coordinate(scroll_layer.y + scroll_layer.speed_y, map_height);
    int first_column = scroll_layer.x / 16, first_row = scroll_layer.y / 16;
    unsigned layer_size = (unsigned)map->width * map->height;
    for (unsigned layer = 0; layer < map->layers; layer++) {
        if (!map->visible[layer]) continue;
        for (int row = 0; row <= PS1_HEIGHT / 16 + 1; row++) {
            int map_row = (first_row + row) % map->height;
            int sy = (first_row + row) * 16 - scroll_layer.y;
            for (int column = 0; column <= PS1_WIDTH / 16 + 1; column++) {
                int map_column = (first_column + column) % map->width;
                uint32_t cell = map_cells[map_id][layer * layer_size + map_row * map->width + map_column];
                unsigned index = cell & 0xffffu;
                uint8_t flip = (uint8_t)(((cell >> 31) & 1u) | ((cell >> 29) & 2u) | ((cell >> 27) & 4u));
                if (index && index <= PS1_SPRITE_COUNT)
                    draw_image(&ps1_sprites[index - 1], (first_column + column) * 16 - scroll_layer.x,
                               sy, 16, 16, flip, (uint8_t)(14 - layer));
            }
        }
    }
#endif
}

static void draw_fade(void) {
    static uint8_t phase;
    static const uint8_t levels[] = {0, 128, 192, 224, 240, 248, 252, 255};
    int count = 0;
    phase++;
    while (count < 7 && fade_alpha > levels[count + 1]) count++;
    if (count < 7 && fade_alpha > levels[count]) {
        int span = levels[count + 1] - levels[count];
        if ((phase % span) < fade_alpha - levels[count]) count++;
    }
    if (!count) return;
    if (count == 7) {
        draw_rect(0, 0, 0, PS1_WIDTH, PS1_HEIGHT, fade_red, fade_green, fade_blue);
        return;
    }
    for (int i = 0; i < count; i++) {
        TILE* tile = (TILE*)allocate_primitive(0, sizeof(TILE));
        if (!tile) return;
        setTile(tile);
        setSemiTrans(tile, 1);
        setXY0(tile, 0, 0);
        setWH(tile, PS1_WIDTH, PS1_HEIGHT);
        setRGB0(tile, fade_red, fade_green, fade_blue);
    }
    DR_TPAGE* mode = (DR_TPAGE*)allocate_primitive(0, sizeof(DR_TPAGE));
    if (mode) setDrawTPage(mode, 0, 1, getTPage(0, 0, 0, 0));
}

void hal_end_frame(void) {
    draw_fade();
    DrawSync(0);
    VSync(0);
    Ps1FrameBuffer* draw = &frame_buffers[active_buffer];
    Ps1FrameBuffer* display = &frame_buffers[active_buffer ^ 1];
    PutDispEnv(&display->display);
    DrawOTagEnv(&draw->ordering_table[PS1_OT_LENGTH - 1], &draw->draw);
    active_buffer ^= 1;
    next_packet = display->packets;
    ClearOTagR(display->ordering_table, PS1_OT_LENGTH);
}

uint16_t hal_benchmark_clock(void) { return (uint16_t)VSync(-1); }
uint16_t hal_benchmark_clock_hz(void) { return GetVideoMode() == MODE_PAL ? 50 : 60; }

void hal_ps1_poll_input(void) {
    ps1_input_sample(&input_state, pad_buttons());
}

static uint16_t key_mask(HalKey key) {
    switch (key) {
        case HAL_KEY_LEFT: return PAD_LEFT;
        case HAL_KEY_RIGHT: return PAD_RIGHT;
        case HAL_KEY_UP: return PAD_UP;
        case HAL_KEY_DOWN: return PAD_DOWN;
        case HAL_KEY_FIRE: return PAD_CROSS;
        case HAL_KEY_ESC: return PAD_CIRCLE;
        case HAL_KEY_ENTER: return PAD_START;
        case HAL_KEY_SELECT: return PAD_SELECT;
        case HAL_KEY_X: return PAD_SQUARE;
        case HAL_KEY_Y: return PAD_TRIANGLE;
        case HAL_KEY_L: return PAD_L1;
        case HAL_KEY_R: return PAD_R1;
        default: return 0;
    }
}

bool hal_key_down(HalKey key) {
    return ps1_input_down(&input_state, key_mask(key));
}

bool hal_key_pressed(HalKey key) {
    return ps1_input_pressed(&input_state, key_mask(key));
}

static int audio_index(uint16_t id, uint8_t type) {
    for (int i = 0; i < MACONDO_PS1_AUDIO_COUNT; i++)
        if (macondo_ps1_audio[i].id == id && macondo_ps1_audio[i].type == type) return i;
    return -1;
}

static bool load_audio(uint16_t id, uint8_t type) {
    int index = audio_index(id, type);
    if (!audio_ready || index < 0) return false;
    if (!audio_loaded[index]) {
        const MacondoPs1Audio* asset = &macondo_ps1_audio[index];
        uint32_t address = 0x1010u;
        bool overlap;
        do {
            overlap = false;
            for (int i = 0; i < MACONDO_PS1_AUDIO_COUNT; i++) {
                if (!audio_loaded[i]) continue;
                uint32_t end = audio_address[i] + macondo_ps1_audio[i].size;
                if (address < end && audio_address[i] < address + asset->size) {
                    address = end;
                    overlap = true;
                }
            }
        } while (overlap && address + asset->size <= 0x80000u);
        if (address + asset->size > 0x80000u) return false;
        void* samples = read_disc_blob(2, asset->offset, asset->size);
        if (!samples) return false;
        SpuSetTransferStartAddr(address);
        SpuWrite((const uint32_t*)samples, asset->size);
        /* The SPU FIFO can initially report idle before the DMA starts. */
        while (DMA_CHCR(DMA_SPU) & 0x01000000u) {}
        /* STAT bit 10 does not report FIFO draining during DMA writes. Allow
           the final 32 halfwords to reach SPU RAM before the next transfer. */
        for (volatile int delay = 0; delay < 4096; delay++) {}
        SpuIsTransferCompleted(SPU_TRANSFER_WAIT);
        free(samples);
        audio_address[index] = address;
        audio_loaded[index] = true;
    }
    return true;
}

static void play_audio(int index, uint8_t channel) {
    const MacondoPs1Audio* asset = &macondo_ps1_audio[index];
    SpuSetKey(0, 1u << channel);
    SPU_CH_FREQ(channel) = asset->pitch;
    SPU_CH_ADDR(channel) = getSPUAddr(audio_address[index]);
    SPU_CH_LOOP_ADDR(channel) = getSPUAddr(audio_address[index] + asset->loop_offset);
    SPU_CH_VOL_L(channel) = 0x3fff;
    SPU_CH_VOL_R(channel) = 0x3fff;
    SPU_CH_ADSR1(channel) = 0x00ff;
    SPU_CH_ADSR2(channel) = 0x0000;
    SpuSetKey(1, 1u << channel);
}

static int16_t allocate_audio_handle(void) {
    bool used;
    do {
        next_audio_handle = next_audio_handle == 32767 ? 1 : (uint16_t)(next_audio_handle + 1);
        used = false;
        for (int channel = 0; channel < 24; channel++)
            if (audio_handles[channel] == next_audio_handle) used = true;
    } while (used);
    return (int16_t)next_audio_handle;
}
bool hal_load_sound(uint16_t id, const char* path) { (void)path; return load_audio(id, 2); }
int16_t hal_play_sound_handle(uint16_t id) {
    int index = audio_index(id, 2);
    uint8_t channel = next_sound_channel;
    if (!audio_ready || index < 0 || !audio_loaded[index]) return -1;
    play_audio(index, channel);
    sound_frames_left[channel] = macondo_ps1_audio[index].frames;
    sound_owner[channel] = (uint16_t)(index + 1);
    audio_handles[channel] = allocate_audio_handle();
    if (++next_sound_channel == 24) next_sound_channel = 1;
    return audio_handles[channel];
}
void hal_play_sound(uint16_t id) { (void)hal_play_sound_handle(id); }
void hal_stop_sound_handle(int16_t handle) {
    if (!audio_ready || handle <= 0) return;
    for (int channel = 1; channel < 24; channel++) if (audio_handles[channel] == handle) {
        SpuSetKey(0, 1u << channel);
        SPU_CH_VOL_L(channel) = SPU_CH_VOL_R(channel) = 0;
        sound_owner[channel] = 0;
        sound_frames_left[channel] = 0;
        audio_handles[channel] = 0;
        return;
    }
}
/* The SPU playback position cannot be paused and restored by this port. */
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_pause_music_handle(int16_t handle) { (void)handle; }
void hal_stop_sound_effects(void) {
    if (audio_ready) {
        SpuSetKey(0, 0x00fffffe);
        for (int channel = 1; channel < 24; channel++) {
            SPU_CH_VOL_L(channel) = 0;
            SPU_CH_VOL_R(channel) = 0;
        }
    }
    memset(sound_frames_left, 0, sizeof(sound_frames_left));
    memset(sound_owner, 0, sizeof(sound_owner));
    for (int channel = 1; channel < 24; channel++) audio_handles[channel] = 0;
}
void hal_unload_all_sounds(void) {
    hal_stop_sound_effects();
    for (int i = 0; i < MACONDO_PS1_AUDIO_COUNT; i++)
        if (macondo_ps1_audio[i].type == 2) audio_loaded[i] = false;
}
bool hal_load_music(uint16_t id, const char* path) { (void)path; return load_audio(id, 6); }
int16_t hal_play_music_handle(uint16_t id) {
    int index = audio_index(id, 6);
    if (!audio_ready || index < 0 || !audio_loaded[index]) return -1;
    if (active_music != id) play_audio(index, 0);
    active_music = id;
    audio_handles[0] = allocate_audio_handle();
    return audio_handles[0];
}
void hal_play_music(uint16_t id) { if (active_music != id) (void)hal_play_music_handle(id); }
void hal_stop_music_handle(int16_t handle) {
    if (handle > 0 && audio_handles[0] == handle) hal_stop_music();
}
void hal_stop_music(void) {
    if (audio_ready) {
        SpuSetKey(0, 1);
        SPU_CH_VOL_L(0) = 0;
        SPU_CH_VOL_R(0) = 0;
    }
    active_music = 0xFFFF;
    audio_handles[0] = 0;
}
void hal_unload_all_music(void) {
    hal_stop_music();
    for (int i = 0; i < MACONDO_PS1_AUDIO_COUNT; i++)
        if (macondo_ps1_audio[i].type == 6) audio_loaded[i] = false;
}

static int map_index_for_id(uint16_t id) {
    for (unsigned i = 0; i < registered_map_count; i++) if (map_ids[i] == id) return (int)i;
    return -1;
}

static bool change_map_images(unsigned map_index, bool load) {
    uint8_t seen[(PS1_SPRITE_COUNT + 7) / 8 ? (PS1_SPRITE_COUNT + 7) / 8 : 1];
    memset(seen, 0, sizeof(seen));
    const Ps1Map* map = &ps1_maps[map_index];
    uint32_t count = (uint32_t)map->width * map->height * map->layers;
    for (uint32_t i = 0; i < count; i++) {
        unsigned image = map_cells[map_index][i] & 0xffffu;
        if (!image || image > PS1_SPRITE_COUNT) continue;
        image--;
        if (seen[image >> 3] & (1u << (image & 7))) continue;
        if (load && !retain_image(image)) {
            for (unsigned n = 0; n < PS1_SPRITE_COUNT; n++)
                if (seen[n >> 3] & (1u << (n & 7))) release_image(n);
            return false;
        }
        if (!load) release_image(image);
        seen[image >> 3] |= (uint8_t)(1u << (image & 7));
    }
    /* Scripted maps can switch cells to any tile in the map's tilesets,
       including tiles absent from the initial Tiled layer (used ? blocks).
       Keep every tileset tile sprite resident while this map is loaded. */
    for (uint32_t image = 0; image < PS1_SPRITE_COUNT; image++) {
        if (ps1_sprites[image].tile != 1) continue;
        if (seen[image >> 3] & (1u << (image & 7))) continue;
        if (load && !retain_image(image)) {
            for (unsigned n = 0; n < PS1_SPRITE_COUNT; n++)
                if (seen[n >> 3] & (1u << (n & 7))) release_image(n);
            return false;
        }
        if (!load) release_image(image);
        seen[image >> 3] |= (uint8_t)(1u << (image & 7));
    }
    return true;
}

bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    if (type == 1) return hal_load_sprite(id, path);
    if (type == 2 || type == 6) return load_audio(id, type);
    if (type == 3) return true; /* Tiles are owned by the Tiled maps that use them. */
    if (type == 4) {
        int index = map_index_for_id(id);
        if (index < 0) return false;
        if (map_owned[index]) return true;
        const Ps1Map* map = &ps1_maps[index];
        uint32_t size = (uint32_t)map->width * map->height * map->layers * sizeof(uint32_t);
        map_cells[index] = (uint32_t*)read_disc_blob(1, map->offset, size);
        if (!map_cells[index]) return false;
        if (!change_map_images((unsigned)index, true)) {
            free(map_cells[index]);
            map_cells[index] = NULL;
            return false;
        }
        map_owned[index] = true;
        return true;
    }
    if (type == 5) {
        for (unsigned i = 0; i < PS1_FONT_COUNT; i++) {
            if (ps1_fonts[i].id != id) continue;
            if (font_owned[i]) return true;
            if (!retain_image(ps1_fonts[i].sprite)) return false;
            font_owned[i] = true;
            return true;
        }
    }
    return false;
}

void hal_unload_resource(uint16_t id, uint8_t type) {
    if (type == 1) {
        for (unsigned i = 0; i < PS1_SPRITE_COUNT; i++)
            if (!ps1_sprites[i].tile && ps1_sprites[i].id == id && sprite_owned[i]) {
                sprite_owned[i] = false; release_image(i); return;
            }
    } else if (type == 2 || type == 6) {
        int index = audio_index(id, type);
        if (index < 0 || !audio_loaded[index]) return;
        if (type == 6 && active_music == id) hal_stop_music();
        if (type == 2) {
            for (unsigned channel = 1; channel < 24; channel++) {
                if (sound_owner[channel] != (uint16_t)(index + 1)) continue;
                SpuSetKey(0, 1u << channel);
                SPU_CH_VOL_L(channel) = SPU_CH_VOL_R(channel) = 0;
                sound_owner[channel] = 0;
                sound_frames_left[channel] = 0;
                audio_handles[channel] = 0;
            }
        }
        audio_loaded[index] = false;
        audio_address[index] = 0;
    } else if (type == 4) {
        int index = map_index_for_id(id);
        if (index >= 0 && map_owned[index]) {
            map_owned[index] = false;
            change_map_images((unsigned)index, false);
            free(map_cells[index]);
            map_cells[index] = NULL;
            free(map_backup[index]);
            map_backup[index] = NULL;
        }
    } else if (type == 5) {
        for (unsigned i = 0; i < PS1_FONT_COUNT; i++) {
            if (ps1_fonts[i].id != id || !font_owned[i]) continue;
            if (active_font == &ps1_fonts[i]) active_font = NULL;
            font_owned[i] = false;
            release_image(ps1_fonts[i].sprite);
            return;
        }
    }
}
