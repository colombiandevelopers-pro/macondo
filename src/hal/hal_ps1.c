/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "hal_gfx.h"
#include <psxapi.h>
#include <psxgpu.h>
#include <psxpad.h>
#include <psxspu.h>
#include <psxetc.h>
#include <psxcd.h>
#include <psxgte.h>
#include <psxpress.h>
#include <stdlib.h>
#include <string.h>
#include "game_ps1_audio.h"
#include "game_ps1_graphics.h"
#include "game_ps1_video.h"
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
static uint32_t* sprite_tail;
static uint8_t pad_buffer[2][34];
static Ps1InputState input_state[2] = {{0xFFFF, 0xFFFF}, {0xFFFF, 0xFFFF}};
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
static CdlFILE disc_files[4];
static bool disc_found[4], disc_ready;
static const char* const disc_names[4] = {"\\TEXTURES.DAT", "\\MAPS.DAT", "\\AUDIO.DAT", "\\VIDEO.DAT"};

/* Entries are sector-aligned by the build tools; the temporary buffer is
   released as soon as the GPU/SPU transfer finishes (maps live until unload). */
static void* read_disc_blob(unsigned archive, uint32_t offset, uint32_t size) {
    if (!disc_ready || archive >= 4 || !size || (offset & 2047u)) return NULL;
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

static uint16_t pad_buttons(int player) {
    if (player < 0 || player >= 2) return 0xFFFF;
    volatile PADTYPE* pad = (volatile PADTYPE*)pad_buffer[player];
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

/* Append a sprite primitive to OT bucket 8 in FIFO (painter's) order so that
   later draw_sprite/draw_sprite_ex calls render on top of earlier ones. */
static void* allocate_sprite_fifo(size_t size) {
    Ps1FrameBuffer* buffer = &frame_buffers[active_buffer];
    uint8_t* primitive = next_packet;
    if ((size_t)(next_packet - buffer->packets) + size > PS1_PACKET_BUFFER) return NULL;
    if (!sprite_tail) sprite_tail = &buffer->ordering_table[8];
    setaddr(primitive, getaddr(sprite_tail));
    setaddr(sprite_tail, primitive);
    sprite_tail = (uint32_t*)primitive;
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
    sprite_tail = &frame_buffers[0].ordering_table[8];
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
    input_state[0].current = input_state[0].previous = 0xFFFF;
    input_state[1].current = input_state[1].previous = 0xFFFF;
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

#define PS1_VIDEO_SPU_VOICE 23
#if MACONDO_PS1_VIDEO_COUNT > 0
#define PS1_SPU_RAM_LIMIT 0x7C000u
#define PS1_VIDEO_PMDC_MAGIC 0x43444D50u
#define PS1_VIDEO_MDEC_WORDS 16384u
#else
#define PS1_SPU_RAM_LIMIT 0x80000u
#endif

static struct {
    bool active;
    bool paused;
    bool loop;
    bool hw_ready;
    bool audio_started;
    bool has_frame;
    uint16_t id;
    int index;
    uint32_t frame_idx;
    uint32_t table_sectors;
    uint32_t frame_sector_offset;
    uint32_t max_frame_sectors;
    uint32_t cd_buf_sector;
    uint32_t cd_buf_count;
    uint32_t decoded_gen;
    uint32_t buf_gen[2];
    uint32_t last_vsync;
    uint16_t tick;
    uint16_t* sector_table;
    uint8_t* cd_buf;
    uint8_t* read_buf;
    uint32_t* mdec_data;
    uint32_t* slice_buf;
    uint32_t last_mdec_bytes;
} ps1_vid;

#if MACONDO_PS1_VIDEO_COUNT > 0
static int ps1_video_find(uint16_t id) {
    for (int i = 0; i < MACONDO_PS1_VIDEO_COUNT; i++)
        if (macondo_ps1_videos[i].id == id) return i;
    return -1;
}

#define PS1_VIDEO_CD_PREFETCH_SECTORS 32u

static bool ps1_video_read_raw(uint32_t start_sector, uint32_t count, void* dst) {
    if (!disc_ready || !count || !dst) return false;
    if (!disc_found[3]) {
        if (!CdSearchFile(&disc_files[3], disc_names[3])) return false;
        disc_found[3] = true;
    }
    CdlLOC position;
    CdIntToPos(CdPosToInt(&disc_files[3].pos) + (int)start_sector, &position);
    if (CdControl(CdlSetloc, &position, NULL) <= 0) return false;
    if (!CdRead((int)count, (uint32_t*)dst, CdlModeSpeed)) return false;
    return CdReadSync(0, NULL) >= 0;
}

static bool ps1_video_read_sectors(uint32_t start_sector, uint32_t count, void* dst) {
    uint8_t* out = (uint8_t*)dst;
    uint32_t file_sectors = 0;
    if (!disc_ready || !count || !dst) return false;
    if (!ps1_vid.cd_buf) return ps1_video_read_raw(start_sector, count, dst);
    if (!disc_found[3]) {
        if (!CdSearchFile(&disc_files[3], disc_names[3])) return false;
        disc_found[3] = true;
    }
    file_sectors = ((uint32_t)disc_files[3].size + 2047u) / 2048u;
    while (count > 0u) {
        if (ps1_vid.cd_buf_count > 0u &&
            start_sector >= ps1_vid.cd_buf_sector &&
            start_sector < ps1_vid.cd_buf_sector + ps1_vid.cd_buf_count) {
            uint32_t off = start_sector - ps1_vid.cd_buf_sector;
            uint32_t avail = ps1_vid.cd_buf_count - off;
            uint32_t take = count < avail ? count : avail;
            memcpy(out, ps1_vid.cd_buf + off * 2048u, take * 2048u);
            out += take * 2048u;
            start_sector += take;
            count -= take;
            continue;
        }
        uint32_t fetch = PS1_VIDEO_CD_PREFETCH_SECTORS;
        if (file_sectors && start_sector < file_sectors && start_sector + fetch > file_sectors)
            fetch = file_sectors - start_sector;
        if (fetch < count) fetch = count;
        if (fetch > PS1_VIDEO_CD_PREFETCH_SECTORS) {
            if (!ps1_video_read_raw(start_sector, count, out)) return false;
            return true;
        }
        if (!ps1_video_read_raw(start_sector, fetch, ps1_vid.cd_buf)) {
            ps1_vid.cd_buf_count = 0u;
            return false;
        }
        ps1_vid.cd_buf_sector = start_sector;
        ps1_vid.cd_buf_count = fetch;
    }
    return true;
}

static void ps1_video_stop_voice(void) {
    if (audio_ready) {
        SpuSetKey(0, 1u << PS1_VIDEO_SPU_VOICE);
        SPU_CH_VOL_L(PS1_VIDEO_SPU_VOICE) = 0;
        SPU_CH_VOL_R(PS1_VIDEO_SPU_VOICE) = 0;
    }
    ps1_vid.audio_started = false;
}

static void ps1_video_start_voice(const MacondoPs1Video* vid) {
    if (!audio_ready || !vid->audio_bytes_per_frame) return;
    /* Do not issue KEY_OFF and KEY_ON back-to-back: the SPU samples both
       once per 44.1 kHz tick (~22.7 us), so an immediate KEY_OFF suppresses
       KEY_ON. Callers stop/wait before re-keying an already running voice. */
    SPU_CTRL |= 0xC000u;
    SPU_CH_FREQ(PS1_VIDEO_SPU_VOICE) = vid->audio_pitch;
    SPU_CH_ADDR(PS1_VIDEO_SPU_VOICE) = getSPUAddr(PS1_SPU_RAM_LIMIT);
    SPU_CH_LOOP_ADDR(PS1_VIDEO_SPU_VOICE) = getSPUAddr(PS1_SPU_RAM_LIMIT);
    SPU_CH_VOL_L(PS1_VIDEO_SPU_VOICE) = 0x3fff;
    SPU_CH_VOL_R(PS1_VIDEO_SPU_VOICE) = 0x3fff;
    SPU_CH_ADSR1(PS1_VIDEO_SPU_VOICE) = 0x00ff;
    SPU_CH_ADSR2(PS1_VIDEO_SPU_VOICE) = 0x0000;
    SpuSetKey(1, 1u << PS1_VIDEO_SPU_VOICE);
    ps1_vid.audio_started = true;
}

static void ps1_video_stop_voice(void);
void hal_ps1_stop_video(uint8_t id);

static bool ps1_video_decode_next_frame(void) {
    const MacondoPs1Video* vid = &macondo_ps1_videos[ps1_vid.index];
    uint32_t sectors;
    uint32_t magic, bs_size, audio_size;
    VLC_Context vlc;
    int rc;

    if (ps1_vid.frame_idx >= vid->frame_count) {
        if (!ps1_vid.loop) {
            hal_ps1_stop_video(0);
            return false;
        }
        ps1_vid.frame_idx = 0;
        ps1_vid.frame_sector_offset = ps1_vid.table_sectors;
    }
    sectors = ps1_vid.sector_table[ps1_vid.frame_idx];
    if (!sectors || sectors > ps1_vid.max_frame_sectors) return false;
    if (!ps1_video_read_sectors(vid->start_sector + ps1_vid.frame_sector_offset, sectors, ps1_vid.read_buf))
        return false;

    memcpy(&magic, ps1_vid.read_buf + 0, 4);
    memcpy(&bs_size, ps1_vid.read_buf + 4, 4);
    memcpy(&audio_size, ps1_vid.read_buf + 8, 4);
    if (magic != PS1_VIDEO_PMDC_MAGIC || 16u + bs_size + audio_size > sectors * 2048u || bs_size < 8u)
        return false;

    rc = DecDCTvlcStart(&vlc, ps1_vid.mdec_data, PS1_VIDEO_MDEC_WORDS,
                        (const uint32_t*)(ps1_vid.read_buf + 16));
    if (rc != 0) return false;

    if (audio_ready && audio_size && audio_size == vid->audio_bytes_per_frame && vid->audio_ring_slots) {
        uint32_t slot = ps1_vid.frame_idx % vid->audio_ring_slots;
        uint32_t spu_addr = PS1_SPU_RAM_LIMIT + slot * audio_size;
        if (spu_addr + audio_size <= 0x80000u) {
            SpuSetTransferStartAddr(spu_addr);
            SpuWrite((const uint32_t*)(ps1_vid.read_buf + 16u + bs_size), audio_size);
            while (DMA_CHCR(DMA_SPU) & 0x01000000u) {}
            for (volatile int delay = 0; delay < 2048; delay++) {}
            SpuIsTransferCompleted(SPU_TRANSFER_WAIT);
            if (!ps1_vid.audio_started && ps1_vid.frame_idx >= 3u)
                ps1_video_start_voice(vid);
        }
    }

    /* Pad output up to a 32-word (128-byte) DMA chunk with 0xFE00 EOB markers
       so the MDEC never stalls waiting for trailing words on the final slice. */
    {
        uint32_t words = ps1_vid.mdec_data[0] & 0xFFFFu;
        uint32_t padded = (words + 31u) & ~31u;
        if (padded >= PS1_VIDEO_MDEC_WORDS) padded = PS1_VIDEO_MDEC_WORDS - 1u;
        for (uint32_t i = words + 1u; i <= padded; i++)
            ps1_vid.mdec_data[i] = 0xFE00FE00u;
        ps1_vid.mdec_data[0] = (ps1_vid.mdec_data[0] & 0xFFFF0000u) | padded;
    }
    ps1_vid.frame_sector_offset += sectors;
    ps1_vid.frame_idx++;
    ps1_vid.decoded_gen++;
    ps1_vid.has_frame = true;
    return true;
}

static void ps1_video_upload_frame(void) {
    const MacondoPs1Video* vid = &macondo_ps1_videos[ps1_vid.index];
    int x_off = (PS1_WIDTH - (int)vid->width) / 2;
    int y_off = (PS1_HEIGHT - (int)vid->height) / 2;
    int fb_y = (int)frame_buffers[active_buffer].draw.clip.y;
    int other_y = (int)frame_buffers[active_buffer ^ 1].draw.clip.y;
    int x;
    RECT slice;

    if (x_off < 0) x_off = 0;
    if (y_off < 0) y_off = 0;

    /* Draw black border tiles behind HUD text (z = OT_LENGTH - 1) so margins stay clean. */
    if (y_off > 0) {
        draw_rect(PS1_OT_LENGTH - 1, 0, 0, PS1_WIDTH, y_off, 0, 0, 0);
        draw_rect(PS1_OT_LENGTH - 1, 0, y_off + vid->height, PS1_WIDTH, PS1_HEIGHT - (y_off + vid->height), 0, 0, 0);
    }
    if (x_off > 0) {
        draw_rect(PS1_OT_LENGTH - 1, 0, y_off, x_off, vid->height, 0, 0, 0);
        draw_rect(PS1_OT_LENGTH - 1, x_off + vid->width, y_off, PS1_WIDTH - (x_off + vid->width), vid->height, 0, 0, 0);
    }
    if (!ps1_vid.has_frame || ps1_vid.buf_gen[active_buffer] == ps1_vid.decoded_gen)
        return;

    /* Reuse the already-decoded VRAM frame via fast GPU VRAM-to-VRAM copy on
       non-decode vblanks instead of re-running MDEC + 20 LoadImage DMAs. */
    if (ps1_vid.buf_gen[active_buffer ^ 1] == ps1_vid.decoded_gen) {
        RECT src = {(int16_t)x_off, (int16_t)(other_y + y_off),
                    (int16_t)vid->width, (int16_t)vid->height};
        DrawSync(0);
        MoveImage(&src, (int16_t)x_off, (int16_t)(fb_y + y_off));
        DrawSync(0);
        ps1_vid.buf_gen[active_buffer] = ps1_vid.decoded_gen;
        return;
    }

    DrawSync(0);
    if (DecDCTinSync(0) != 0 || DecDCToutSync(0) != 0) DecDCTReset(0);
    DecDCTin(ps1_vid.mdec_data, DECDCT_MODE_16BPP);

    slice.y = (int16_t)(fb_y + y_off);
    slice.w = 16;
    slice.h = (int16_t)vid->height;
    for (x = 0; x < (int)vid->width; x += 16) {
        slice.x = (int16_t)(x_off + x);
        DecDCTout(ps1_vid.slice_buf, (size_t)(16 * (int)vid->height / 2));
        if (DecDCToutSync(0) != 0) { DecDCTReset(0); break; }
        LoadImage(&slice, ps1_vid.slice_buf);
        DrawSync(0);
    }
    ps1_vid.buf_gen[active_buffer] = ps1_vid.decoded_gen;
}

static void ps1_video_tick_and_draw(void) {
    const MacondoPs1Video* vid;
    uint16_t hz;
    uint32_t now_vsync, elapsed;
    int decoded = 0;
    if (!ps1_vid.active) return;
    vid = &macondo_ps1_videos[ps1_vid.index];
    now_vsync = (uint32_t)VSync(-1);
    if (!ps1_vid.paused) {
        hz = hal_benchmark_clock_hz();
        if (!ps1_vid.has_frame) {
            ps1_video_decode_next_frame();
            ps1_vid.tick = 0;
            ps1_vid.last_vsync = now_vsync;
        } else {
            elapsed = now_vsync - ps1_vid.last_vsync;
            ps1_vid.last_vsync = now_vsync;
            if (elapsed == 0u) elapsed = 1u;
            if (elapsed > 8u) elapsed = 8u;
            ps1_vid.tick = (uint16_t)(ps1_vid.tick + vid->fps * elapsed);
            while (ps1_vid.tick >= hz && decoded < 2) {
                ps1_vid.tick -= hz;
                if (!ps1_video_decode_next_frame() || !ps1_vid.active) return;
                decoded++;
            }
            if (ps1_vid.tick >= hz) ps1_vid.tick = (uint16_t)(hz - 1u);
        }
    } else {
        ps1_vid.last_vsync = now_vsync;
    }
    ps1_video_upload_frame();
}
#endif

void hal_ps1_stop_video(uint8_t id) {
#if MACONDO_PS1_VIDEO_COUNT > 0
    if (!ps1_vid.active) return;
    if (id && ps1_vid.id != id) return;
    ps1_video_stop_voice();
    DrawSync(0);
    DecDCTinSync(0);
    DecDCToutSync(0);
    free(ps1_vid.sector_table);
    free(ps1_vid.cd_buf);
    free(ps1_vid.read_buf);
    free(ps1_vid.mdec_data);
    free(ps1_vid.slice_buf);
    ps1_vid.sector_table = NULL;
    ps1_vid.cd_buf = NULL;
    ps1_vid.read_buf = NULL;
    ps1_vid.mdec_data = NULL;
    ps1_vid.slice_buf = NULL;
    ps1_vid.cd_buf_sector = 0;
    ps1_vid.cd_buf_count = 0;
    ps1_vid.active = false;
    ps1_vid.paused = false;
    ps1_vid.has_frame = false;
    ps1_vid.decoded_gen = 0;
    ps1_vid.buf_gen[0] = 0;
    ps1_vid.buf_gen[1] = 0;
    frame_buffers[0].draw.isbg = 1;
    frame_buffers[1].draw.isbg = 1;
#else
    (void)id;
#endif
}

void hal_ps1_pause_video(uint8_t id) {
#if MACONDO_PS1_VIDEO_COUNT > 0
    if (!ps1_vid.active) return;
    if (id && ps1_vid.id != id) return;
    ps1_vid.paused = !ps1_vid.paused;
    ps1_vid.buf_gen[0] = 0;
    ps1_vid.buf_gen[1] = 0;
    if (ps1_vid.paused) {
        if (audio_ready) SpuSetKey(0, 1u << PS1_VIDEO_SPU_VOICE);
    } else if (ps1_vid.audio_started) {
        if (audio_ready) SpuSetKey(1, 1u << PS1_VIDEO_SPU_VOICE);
    }
#else
    (void)id;
#endif
}

void hal_ps1_play_video(uint8_t id, uint8_t loop) {
#if MACONDO_PS1_VIDEO_COUNT > 0
    int idx = ps1_video_find(id);
    const MacondoPs1Video* vid;
    uint32_t table_sectors;
    uint32_t max_sec = 0;
    uint32_t i;
    if (idx < 0 || !disc_ready) return;
    if (ps1_vid.active && ps1_vid.id == id) {
        ps1_vid.loop = loop != 0;
        if (ps1_vid.paused) hal_ps1_pause_video(id);
        return;
    }
    if (ps1_vid.active) hal_ps1_stop_video(0);
    vid = &macondo_ps1_videos[idx];
    if (!vid->width || !vid->height || !vid->frame_count || vid->height > PS1_HEIGHT) return;

    if (!ps1_vid.hw_ready) {
        InitGeom();
        DecDCTReset(0);
        DecDCTvlcCopyTableV3((VLC_TableV3*)0x1f800000);
        ps1_vid.hw_ready = true;
    }

    table_sectors = (vid->frame_count * 2u + 2047u) / 2048u;
    ps1_vid.sector_table = (uint16_t*)malloc(table_sectors * 2048u);
    if (!ps1_vid.sector_table) return;
    if (!ps1_video_read_sectors(vid->start_sector, table_sectors, ps1_vid.sector_table)) {
        free(ps1_vid.sector_table);
        ps1_vid.sector_table = NULL;
        return;
    }
    for (i = 0; i < vid->frame_count; i++)
        if (ps1_vid.sector_table[i] > max_sec) max_sec = ps1_vid.sector_table[i];
    if (!max_sec || max_sec > 32u) {
        free(ps1_vid.sector_table);
        ps1_vid.sector_table = NULL;
        return;
    }

    ps1_vid.cd_buf = (uint8_t*)malloc(PS1_VIDEO_CD_PREFETCH_SECTORS * 2048u);
    ps1_vid.read_buf = (uint8_t*)malloc(max_sec * 2048u);
    ps1_vid.mdec_data = (uint32_t*)malloc(PS1_VIDEO_MDEC_WORDS * sizeof(uint32_t));
    ps1_vid.slice_buf = (uint32_t*)malloc((size_t)(16 * (int)vid->height / 2) * sizeof(uint32_t));
    if (!ps1_vid.cd_buf || !ps1_vid.read_buf || !ps1_vid.mdec_data || !ps1_vid.slice_buf) {
        ps1_vid.active = true;
        hal_ps1_stop_video(0);
        return;
    }

    ps1_vid.active = true;
    ps1_vid.paused = false;
    ps1_vid.loop = loop != 0;
    ps1_vid.audio_started = false;
    ps1_vid.has_frame = false;
    ps1_vid.id = id;
    ps1_vid.index = idx;
    ps1_vid.frame_idx = 0;
    ps1_vid.table_sectors = table_sectors;
    ps1_vid.frame_sector_offset = table_sectors;
    ps1_vid.max_frame_sectors = max_sec;
    ps1_vid.cd_buf_sector = 0;
    ps1_vid.cd_buf_count = 0;
    ps1_vid.decoded_gen = 0;
    ps1_vid.buf_gen[0] = 0;
    ps1_vid.buf_gen[1] = 0;
    ps1_vid.last_vsync = (uint32_t)VSync(-1);
    ps1_vid.tick = 0;
    frame_buffers[0].draw.isbg = 0;
    frame_buffers[1].draw.isbg = 0;
    /* Clear the entire SPU audio ring so an overrun never plays stale garbage/end flags. */
    if (audio_ready && vid->audio_bytes_per_frame && vid->audio_ring_slots) {
        uint32_t ring_bytes = vid->audio_bytes_per_frame * vid->audio_ring_slots;
        if (PS1_SPU_RAM_LIMIT + ring_bytes <= 0x80000u && ring_bytes <= PS1_VIDEO_CD_PREFETCH_SECTORS * 2048u) {
            memset(ps1_vid.cd_buf, 0, ring_bytes);
            SpuSetTransferStartAddr(PS1_SPU_RAM_LIMIT);
            SpuWrite((const uint32_t*)ps1_vid.cd_buf, ring_bytes);
            while (DMA_CHCR(DMA_SPU) & 0x01000000u) {}
            for (volatile int delay = 0; delay < 2048; delay++) {}
            SpuIsTransferCompleted(SPU_TRANSFER_WAIT);
        }
    }
    /* Pre-buffer opening frames so SPU slots 0..7 hold valid ADPCM before key-on. */
    for (i = 0; i < 8u && ps1_vid.active; i++)
        if (!ps1_video_decode_next_frame()) break;
#else
    (void)id;
#endif
}

void hal_shutdown(void) {
    hal_ps1_stop_video(0);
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
            if (z == 8) {
                DR_TPAGE* page = (DR_TPAGE*)allocate_sprite_fifo(sizeof(DR_TPAGE));
                if (!page) return;
                setDrawTPage(page, 0, 1, getTPage(2, 0, slot->x, slot->y));
                SPRT* sprite = (SPRT*)allocate_sprite_fifo(sizeof(SPRT));
                if (!sprite) return;
                setSprt(sprite);
                setRGB0(sprite, 128, 128, 128);
                setXY0(sprite, x0, y0);
                setWH(sprite, tex->width, tex->height);
                setUV0(sprite, slot->u, slot->v);
                sprite->clut = 0;
            } else {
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
            }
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
        POLY_FT4* poly = (POLY_FT4*)(z == 8 ? allocate_sprite_fifo(sizeof(POLY_FT4)) : allocate_primitive(z, sizeof(POLY_FT4)));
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

static int16_t ps1_hw_mode;
static int16_t ps1_layer_sx[4], ps1_layer_sy[4];
static int16_t ps1_aff_sx[4] = {100, 100, 100, 100};
static int16_t ps1_aff_sy[4] = {100, 100, 100, 100};
static int16_t ps1_aff_angle[4];
static int16_t ps1_aff_px[4], ps1_aff_py[4];
static uint16_t ps1_bg_layer_ids[4];

static const int16_t ps1_sin_q12[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
    2048, 2109, 2170, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3824,
    3849, 3873, 3896, 3917, 3937, 3956, 3974, 3991, 4006, 4021,
    4034, 4046, 4056, 4065, 4074, 4080, 4086, 4090, 4094, 4095,
    4096
};

static void ps1_sincos_q12(int16_t angle, int32_t* s_out, int32_t* c_out) {
    int32_t a = angle % 360;
    if (a < 0) a += 360;
    if (a < 90) { *s_out = ps1_sin_q12[a]; *c_out = ps1_sin_q12[90 - a]; }
    else if (a < 180) { *s_out = ps1_sin_q12[180 - a]; *c_out = -ps1_sin_q12[a - 90]; }
    else if (a < 270) { *s_out = -ps1_sin_q12[a - 180]; *c_out = -ps1_sin_q12[270 - a]; }
    else { *s_out = -ps1_sin_q12[360 - a]; *c_out = ps1_sin_q12[a - 270]; }
}

static const Ps1Texture* ps1_find_tex_chunk(const Ps1Sprite* img, int32_t wx, int32_t wy,
                                            const Ps1TextureSlot** slot_out) {
    if (!img || wx < 0 || wy < 0 || wx >= img->width || wy >= img->height) return NULL;
    for (int i = 0; i < img->count; i++) {
        unsigned ti = ps1_sprite_textures[img->first + i];
        const Ps1Texture* tex = &ps1_textures[ti];
        const Ps1TextureSlot* slot = &texture_slots[ti];
        if (!slot->allocated) continue;
        if (wx >= tex->src_x && wx < tex->src_x + tex->width &&
            wy >= tex->src_y && wy < tex->src_y + tex->height) {
            *slot_out = slot;
            return tex;
        }
    }
    return NULL;
}

static uint8_t ps1_clamp_u8(int32_t v, int32_t lo, int32_t hi) {
    if (v < lo) return (uint8_t)lo;
    if (v > hi) return (uint8_t)hi;
    return (uint8_t)v;
}

/* Hardware GPU Mode 7 renderer: draws a horizontally wrapped parallax sky strip
 * and subdivided perspective-mapped POLY_FT4 floor strips in OT slot 15. */
static void render_ps1_mode7_background(uint16_t ground_id) {
    const Ps1Sprite* floor_img = find_sprite(ground_id);
    if (!floor_img || !floor_img->width || !floor_img->height) return;

    int horizon = ps1_layer_sy[1] > 0 ? (int)ps1_layer_sy[1] : 84;
    if (horizon < 16) horizon = 16;
    if (horizon > PS1_HEIGHT - 16) horizon = PS1_HEIGHT - 16;

    /* Sky strip above the horizon */
    const Ps1Sprite* sky = ps1_bg_layer_ids[1] ? find_sprite(ps1_bg_layer_ids[1]) : NULL;
    if (sky && sky->width > 0 && sky->height > 0) {
        int off = (int)ps1_layer_sx[1] % sky->width;
        if (off < 0) off += sky->width;
        for (int x = -off; x < PS1_WIDTH; x += sky->width) {
            draw_image(sky, x, 0, sky->width, horizon, 0, 15);
        }
    } else {
        POLY_G4* sky_g = (POLY_G4*)allocate_primitive(15, sizeof(POLY_G4));
        if (sky_g) {
            setPolyG4(sky_g);
            setXY4(sky_g, 0, 0, PS1_WIDTH, 0, 0, horizon, PS1_WIDTH, horizon);
            setRGB0(sky_g, 64, 136, 232);
            setRGB1(sky_g, 64, 136, 232);
            setRGB2(sky_g, 156, 212, 255);
            setRGB3(sky_g, 156, 212, 255);
        }
    }

    /* Perspective Mode 7 ground plane using subdivided GPU POLY_FT4 quads */
    int32_t s12, c12;
    ps1_sincos_q12(ps1_aff_angle[0], &s12, &c12);
    int32_t fx = c12, fy = s12;
    int32_t rx = -fy, ry = fx;
    int32_t scale_pct = ps1_aff_sx[0] > 0 ? (int32_t)ps1_aff_sx[0] : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    int32_t proj = (4200 * 100) / scale_pct;
    int32_t cam_x = (int32_t)ps1_aff_px[0];
    int32_t cam_y = (int32_t)ps1_aff_py[0];
    int32_t half_w = PS1_WIDTH / 2;

    const int cols = 8;
    const int quad_w = PS1_WIDTH / cols;

    int32_t orig_w = (floor_img->orig_w > floor_img->width) ? (int32_t)floor_img->orig_w : (int32_t)floor_img->width;
    int32_t orig_h = (floor_img->orig_h > floor_img->height) ? (int32_t)floor_img->orig_h : (int32_t)floor_img->height;
    int32_t tex_w = (int32_t)floor_img->width;
    int32_t tex_h = (int32_t)floor_img->height;
    bool scale_uv = (orig_w != tex_w || orig_h != tex_h);

    for (int sy0 = horizon; sy0 < PS1_HEIGHT; ) {
        int band = sy0 - horizon;
        int strip_h = band < 24 ? 4 : (band < 56 ? 8 : 12);
        int sy1 = sy0 + strip_h;
        if (sy1 > PS1_HEIGHT) sy1 = PS1_HEIGHT;
        int32_t dz0 = sy0 - horizon + 1;
        int32_t dz1 = sy1 - horizon + 1;
        int32_t dist0 = (proj << 4) / dz0;
        int32_t dist1 = (proj << 4) / dz1;
        int32_t step0x = (rx * dist0) / half_w;
        int32_t step0y = (ry * dist0) / half_w;
        int32_t step1x = (rx * dist1) / half_w;
        int32_t step1y = (ry * dist1) / half_w;
        int32_t base0x = (cam_x << 16) + fx * dist0;
        int32_t base0y = (cam_y << 16) + fy * dist0;
        int32_t base1x = (cam_x << 16) + fx * dist1;
        int32_t base1y = (cam_y << 16) + fy * dist1;

        for (int col = 0; col < cols; col++) {
            int sx0 = col * quad_w;
            int sx1 = sx0 + quad_w;
            int32_t dx0 = sx0 - half_w;
            int32_t dx1 = sx1 - half_w;

            int32_t w00x = (base0x + step0x * dx0) >> 16;
            int32_t w00y = (base0y + step0y * dx0) >> 16;
            int32_t w10x = (base0x + step0x * dx1) >> 16;
            int32_t w10y = (base0y + step0y * dx1) >> 16;
            int32_t w01x = (base1x + step1x * dx0) >> 16;
            int32_t w01y = (base1y + step1y * dx0) >> 16;
            int32_t w11x = (base1x + step1x * dx1) >> 16;
            int32_t w11y = (base1y + step1y * dx1) >> 16;
            if (scale_uv) {
                w00x = (w00x * tex_w) / orig_w; w00y = (w00y * tex_h) / orig_h;
                w10x = (w10x * tex_w) / orig_w; w10y = (w10y * tex_h) / orig_h;
                w01x = (w01x * tex_w) / orig_w; w01y = (w01y * tex_h) / orig_h;
                w11x = (w11x * tex_w) / orig_w; w11y = (w11y * tex_h) / orig_h;
            }

            int32_t wcx = (w00x + w10x + w01x + w11x) >> 2;
            int32_t wcy = (w00y + w10y + w01y + w11y) >> 2;
            const Ps1TextureSlot* slot = NULL;
            const Ps1Texture* tex = ps1_find_tex_chunk(floor_img, wcx, wcy, &slot);

            if (tex && slot) {
                POLY_FT4* poly = (POLY_FT4*)allocate_primitive(15, sizeof(POLY_FT4));
                if (!poly) return;
                setPolyFT4(poly);
                setRGB0(poly, 128, 128, 128);
                setXY4(poly, sx0, sy0, sx1, sy0, sx0, sy1, sx1, sy1);
                int32_t u_max = (int32_t)slot->u + (int32_t)tex->width - 1;
                int32_t v_max = (int32_t)slot->v + (int32_t)tex->height - 1;
                uint8_t u00 = ps1_clamp_u8((int32_t)slot->u + (w00x - tex->src_x), slot->u, u_max);
                uint8_t v00 = ps1_clamp_u8((int32_t)slot->v + (w00y - tex->src_y), slot->v, v_max);
                uint8_t u10 = ps1_clamp_u8((int32_t)slot->u + (w10x - tex->src_x), slot->u, u_max);
                uint8_t v10 = ps1_clamp_u8((int32_t)slot->v + (w10y - tex->src_y), slot->v, v_max);
                uint8_t u01 = ps1_clamp_u8((int32_t)slot->u + (w01x - tex->src_x), slot->u, u_max);
                uint8_t v01 = ps1_clamp_u8((int32_t)slot->v + (w01y - tex->src_y), slot->v, v_max);
                uint8_t u11 = ps1_clamp_u8((int32_t)slot->u + (w11x - tex->src_x), slot->u, u_max);
                uint8_t v11 = ps1_clamp_u8((int32_t)slot->v + (w11y - tex->src_y), slot->v, v_max);
                setUV4(poly, u00, v00, u10, v10, u01, v01, u11, v11);
                poly->clut = 0;
                poly->tpage = getTPage(2, 0, slot->x, slot->y);
            } else {
                POLY_F4* poly = (POLY_F4*)allocate_primitive(15, sizeof(POLY_F4));
                if (!poly) return;
                setPolyF4(poly);
                setXY4(poly, sx0, sy0, sx1, sy0, sx0, sy1, sx1, sy1);
                int ck = (((wcx >> 4) + (wcy >> 4)) & 1);
                if (ck) setRGB0(poly, 38, 168, 60);
                else setRGB0(poly, 26, 142, 48);
            }
        }
        sy0 = sy1;
    }
}

void hal_draw_background(uint16_t sprite_id) {
    ps1_bg_layer_ids[0] = sprite_id;
    if (ps1_hw_mode == 7) {
        render_ps1_mode7_background(sprite_id);
        return;
    }
    draw_image(find_sprite(sprite_id), 0, 0, PS1_WIDTH, PS1_HEIGHT, 0, 15);
}
void hal_draw_background_layer(uint16_t sprite_id, uint8_t layer) {
    if (layer < 4) ps1_bg_layer_ids[layer] = sprite_id;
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
    sprite_tail = &frame_buffers[active_buffer].ordering_table[8];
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
#if MACONDO_PS1_VIDEO_COUNT > 0
    /* Decode and upload MDEC slices into the back buffer after VSync flip so
       DrawOTagEnv always composites the HUD cleanly on top without tearing. */
    ps1_video_tick_and_draw();
#endif
    DrawOTagEnv(&draw->ordering_table[PS1_OT_LENGTH - 1], &draw->draw);
    active_buffer ^= 1;
    next_packet = display->packets;
    ClearOTagR(display->ordering_table, PS1_OT_LENGTH);
    sprite_tail = &display->ordering_table[8];
}

uint16_t hal_benchmark_clock(void) { return (uint16_t)VSync(-1); }
uint16_t hal_benchmark_clock_hz(void) { return GetVideoMode() == MODE_PAL ? 50 : 60; }

void hal_ps1_poll_input(void) {
    ps1_input_sample(&input_state[0], pad_buttons(0));
    ps1_input_sample(&input_state[1], pad_buttons(1));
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
    int player = (int)key / HAL_KEY_PLAYER_STRIDE;
    HalKey btn = (HalKey)((int)key % HAL_KEY_PLAYER_STRIDE);
    if (player < 0 || player >= 2) return false;
    return ps1_input_down(&input_state[player], key_mask(btn));
}

bool hal_key_pressed(HalKey key) {
    int player = (int)key / HAL_KEY_PLAYER_STRIDE;
    HalKey btn = (HalKey)((int)key % HAL_KEY_PLAYER_STRIDE);
    if (player < 0 || player >= 2) return false;
    return ps1_input_pressed(&input_state[player], key_mask(btn));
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
        } while (overlap && address + asset->size <= PS1_SPU_RAM_LIMIT);
        if (address + asset->size > PS1_SPU_RAM_LIMIT) return false;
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
#if MACONDO_PS1_VIDEO_COUNT > 0
    if (++next_sound_channel >= PS1_VIDEO_SPU_VOICE) next_sound_channel = 1;
#else
    if (++next_sound_channel == 24) next_sound_channel = 1;
#endif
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
        uint32_t mask = ps1_vid.active ? (0x00fffffeu & ~(1u << PS1_VIDEO_SPU_VOICE)) : 0x00fffffeu;
        SpuSetKey(0, mask);
        for (int channel = 1; channel < (ps1_vid.active ? PS1_VIDEO_SPU_VOICE : 24); channel++) {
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
#if MACONDO_PS1_VIDEO_COUNT > 0
    if (type == 9) return ps1_video_find(id) >= 0;
#endif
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

/* ---- Optional hardware-capability controls (PS1 GPU + SPU) ------------- */
static uint8_t ps1_blend_mode, ps1_blend_alpha = 255;

void hal_set_video_mode(int16_t mode) { ps1_hw_mode = mode; }
void hal_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer < 4) { ps1_layer_sx[layer] = sx; ps1_layer_sy[layer] = sy; }
}
void hal_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                          int16_t angle, int16_t px, int16_t py) {
    if (layer < 4) {
        ps1_aff_sx[layer] = sx ? sx : 100;
        ps1_aff_sy[layer] = sy ? sy : 100;
        ps1_aff_angle[layer] = angle;
        ps1_aff_px[layer] = px;
        ps1_aff_py[layer] = py;
    }
}
void hal_set_hdma_effect(uint8_t effect_type, int16_t p1, int16_t p2) {
    (void)effect_type; (void)p1; (void)p2;
}
void hal_set_mosaic(uint8_t level) { (void)level; }
void hal_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    (void)x1; (void)y1; (void)x2; (void)y2;
}

void hal_set_blend(uint8_t mode, uint8_t alpha) {
    ps1_blend_mode = mode;
    ps1_blend_alpha = alpha;
}

void hal_set_reverb(uint8_t depth) {
    if (!audio_ready) return;
    if (!depth) {
        SPU_CTRL &= ~0x0080; /* disable reverb master enable */
        return;
    }
    int16_t vol = (int16_t)((uint32_t)depth * 0x7FFFu / 255u);
    SPU_REVERB_VOL_L = vol;
    SPU_REVERB_VOL_R = vol;
    SPU_REVERB_ON1 = 0xFFFFu; /* enable reverb on SPU voices 0..15 */
    SPU_REVERB_ON2 = 0x00FFu; /* enable reverb on SPU voices 16..23 */
    SPU_CTRL |= 0x0080;
}

void hal_set_audio_pan(int16_t handle, int16_t pan) {
    if (!audio_ready) return;
    int16_t p = pan < -100 ? -100 : pan > 100 ? 100 : pan;
    int16_t vl = (int16_t)((100 - p) * 0x3FFFu / 200);
    int16_t vr = (int16_t)((100 + p) * 0x3FFFu / 200);
    for (unsigned ch = 0; ch < 24; ch++) {
        if (handle == 0 || audio_handles[ch] == handle) {
            SPU_CH_VOL_L(ch) = vl;
            SPU_CH_VOL_R(ch) = vr;
        }
    }
}

void hal_draw_sprite_ex(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip,
                        int16_t scale_x, int16_t scale_y, int16_t angle, uint8_t alpha) {
    const Ps1Sprite* image = find_sprite(sprite_id);
    if (!image || !image->width || !image->height || alpha == 0) return;
    if (scale_x == 100 && scale_y == 100 && angle == 0 && ps1_blend_mode == 0 && alpha >= 245) {
        hal_draw_sprite(sprite_id, x, y, flip);
        return;
    }
    int32_t s12, c12;
    ps1_sincos_q12(angle, &s12, &c12);
    int32_t sx_pct = scale_x ? scale_x : 100;
    int32_t sy_pct = scale_y ? scale_y : 100;
    int32_t semi = (ps1_blend_mode != 0 || alpha < 245);
    uint16_t abr = ps1_blend_mode == 2 ? 1 : (ps1_blend_mode == 3 ? 2 : 0);
    /* Neutral brightness is 128 on PS1 GPU; scale slightly with alpha. */
    uint8_t eff_alpha = (alpha < ps1_blend_alpha) ? alpha : ps1_blend_alpha;
    uint8_t shade = semi ? (uint8_t)(64 + ((uint32_t)eff_alpha * 64u) / 255u) : 128;

    int32_t half_w = (int32_t)image->width * 128;  /* center in Q8 */
    int32_t half_h = (int32_t)image->height * 128;

    for (int i = 0; i < image->count; i++) {
        unsigned texture_index = ps1_sprite_textures[image->first + i];
        const Ps1Texture* tex = &ps1_textures[texture_index];
        const Ps1TextureSlot* slot = &texture_slots[texture_index];
        if (!slot->allocated) continue;

        int32_t lx0 = (((int32_t)tex->src_x << 8) - half_w) * sx_pct / 100;
        int32_t ly0 = (((int32_t)tex->src_y << 8) - half_h) * sy_pct / 100;
        int32_t lx1 = (((int32_t)(tex->src_x + tex->width) << 8) - half_w) * sx_pct / 100;
        int32_t ly1 = (((int32_t)(tex->src_y + tex->height) << 8) - half_h) * sy_pct / 100;
        if (flip & 1) { int32_t t = lx0; lx0 = -lx1; lx1 = -t; }
        if (flip & 2) { int32_t t = ly0; ly0 = -ly1; ly1 = -t; }

        int16_t px0 = (int16_t)(x + ((lx0 * c12 - ly0 * s12) >> 20));
        int16_t py0 = (int16_t)(y + ((lx0 * s12 + ly0 * c12) >> 20));
        int16_t px1 = (int16_t)(x + ((lx1 * c12 - ly0 * s12) >> 20));
        int16_t py1 = (int16_t)(y + ((lx1 * s12 + ly0 * c12) >> 20));
        int16_t px2 = (int16_t)(x + ((lx0 * c12 - ly1 * s12) >> 20));
        int16_t py2 = (int16_t)(y + ((lx0 * s12 + ly1 * c12) >> 20));
        int16_t px3 = (int16_t)(x + ((lx1 * c12 - ly1 * s12) >> 20));
        int16_t py3 = (int16_t)(y + ((lx1 * s12 + ly1 * c12) >> 20));

        int u0 = slot->u, v0 = slot->v;
        int u1 = slot->u + tex->width - 1, v1 = slot->v + tex->height - 1;
        if (flip & 1) { int t = u0; u0 = u1; u1 = t; }
        if (flip & 2) { int t = v0; v0 = v1; v1 = t; }

        POLY_FT4* poly = (POLY_FT4*)allocate_sprite_fifo(sizeof(POLY_FT4));
        if (!poly) return;
        setPolyFT4(poly);
        setRGB0(poly, shade, shade, shade);
        setXY4(poly, px0, py0, px1, py1, px2, py2, px3, py3);
        setUV4(poly, u0, v0, u1, v0, u0, v1, u1, v1);
        poly->clut = 0;
        poly->tpage = getTPage(2, abr, slot->x, slot->y);
        if (semi) setSemiTrans(poly, 1);
    }
}
