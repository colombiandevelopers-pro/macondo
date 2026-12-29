/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Dreamcast backend: PowerVR hardware-accelerated 640x480 output with bilinear
 * filtered scaling of the 320x240 RGB565 canvas, plus AICA stream audio and
 * Maple controller input. */
#include <kos.h>
#include <kos/thread.h>
#include <dc/pvr.h>
#include <dc/sq.h>
#include <dc/sound/stream.h>
#include <string.h>
#include <math.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"

/* Keep boot diagnostics off the game framebuffer. */
KOS_INIT_FLAGS(INIT_DEFAULT | INIT_QUIET);

#define DC_CANVAS_W 320
#define DC_CANVAS_H 240
#define DC_TXR_W 512
#define DC_TXR_H 256
#define DC_OUT_W 640.0f
#define DC_OUT_H 480.0f
/* 32 KiB per-channel buffer = 16384 mono samples/ch (~512 ms ring, 256 ms per
 * half) so CD reads and MPEG-1 decode bursts cannot wrap the AICA ring. */
#define PCM_BYTES 32768

static snd_stream_hnd_t stream;
static int16_t pcm_buffer[PCM_BYTES / 2] __attribute__((aligned(32)));
static uint16_t dc_canvas[DC_CANVAS_W * DC_CANVAS_H] __attribute__((aligned(32)));
static pvr_ptr_t dc_txr;
static pvr_poly_hdr_t dc_poly_hdr;
static bool dc_pvr_ready;
typedef struct {
    pvr_ptr_t txr;
    pvr_poly_hdr_t hdr;
    int16_t cx, cy, sx, sy, angle;
    uint16_t w, h;
    uint8_t flip, alpha;
} DcHwSpr;
#define DC_HW_SPR_CAP 16
static DcHwSpr dc_hw_spr[DC_HW_SPR_CAP];
static uint16_t dc_spr_tmp[64 * 64] __attribute__((aligned(32)));
static uint8_t dc_hw_spr_count;
static pvr_ptr_t dc_spr_vram[DC_HW_SPR_CAP];

void console_hw_begin_sprites(void) { dc_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!dc_pvr_ready || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 64 || image->height > 64) return 0;
    if (dc_hw_spr_count >= DC_HW_SPR_CAP) return 0;
    uint8_t idx = dc_hw_spr_count;
    if (!dc_spr_vram[idx]) return 0;
    const uint16_t *src = (const uint16_t *)image->pixels;
    for (uint16_t y = 0; y < image->height; y++) {
        uint16_t *drow = dc_spr_tmp + y * 64u;
        const uint16_t *srow = src + y * image->width;
        for (uint16_t x = 0; x < image->width; x++) {
            uint16_t c = srow[x];
            if (!c) { drow[x] = 0u; continue; }
            /* RGB565 -> ARGB1555 (opaque alpha bit 15 set). */
            drow[x] = (uint16_t)(0x8000u |
                                 ((c & 0xF800u) >> 1) |
                                 ((c & 0x07C0u) >> 1) |
                                 (c & 0x001Fu));
        }
    }
    for (uint16_t y = 0; y < image->height; y++) {
        sq_cpy((uint8_t *)dc_spr_vram[idx] + (size_t)y * 128u,
               (const uint8_t *)(dc_spr_tmp + y * 64u), 128u);
    }
    pvr_poly_cxt_t scxt;
    pvr_poly_cxt_txr(&scxt, PVR_LIST_TR_POLY,
                     PVR_TXRFMT_ARGB1555 | PVR_TXRFMT_NONTWIDDLED,
                     64, 64, dc_spr_vram[idx], PVR_FILTER_NONE);
    scxt.gen.culling = PVR_CULLING_NONE;
    pvr_poly_compile(&dc_hw_spr[idx].hdr, &scxt);
    dc_hw_spr[idx].txr = dc_spr_vram[idx];
    dc_hw_spr[idx].cx = cx;
    dc_hw_spr[idx].cy = cy;
    dc_hw_spr[idx].sx = sx ? sx : 100;
    dc_hw_spr[idx].sy = sy ? sy : 100;
    dc_hw_spr[idx].angle = angle;
    dc_hw_spr[idx].w = image->width;
    dc_hw_spr[idx].h = image->height;
    dc_hw_spr[idx].flip = flip;
    dc_hw_spr[idx].alpha = alpha;
    dc_hw_spr_count++;
    return 1;
}
void console_hw_end_sprites(void) {}
static volatile bool dc_stream_ready;
static kthread_t* dc_audio_thread;

static void* dc_audio_thread_fn(void* param) {
    (void)param;
    while (dc_stream_ready) {
        snd_stream_poll(stream);
        thd_sleep(10);
    }
    return NULL;
}

static void* audio_fill(snd_stream_hnd_t handle, int bytes, int* received) {
    (void)handle;
    if (bytes > PCM_BYTES) bytes = PCM_BYTES;
    if (bytes < 0) bytes = 0;
    unsigned frames = (unsigned)bytes / 4;
    console_audio_mix(pcm_buffer, frames, 32000);
    *received = (int)(frames * 4);
    return pcm_buffer;
}

bool console_audio_platform_init(void) {
    if (snd_stream_init_ex(2, PCM_BYTES) < 0) return false;
    stream = snd_stream_alloc(audio_fill, PCM_BYTES);
    if (stream == SND_STREAM_INVALID) {
        snd_stream_shutdown();
        return false;
    }
    snd_stream_start(stream, 32000, 1);
    dc_stream_ready = true;
    /* Dedicated KOS audio thread keeps AICA fed even while pl_mpeg decodes
     * heavy video frames or performs CD-ROM reads on the main thread. */
    dc_audio_thread = thd_create(0, dc_audio_thread_fn, NULL);
    if (dc_audio_thread) thd_set_prio(dc_audio_thread, PRIO_DEFAULT - 2);
    return true;
}

void console_audio_platform_shutdown(void) {
    dc_stream_ready = false;
    if (dc_audio_thread) {
        thd_join(dc_audio_thread, NULL);
        dc_audio_thread = NULL;
    }
    snd_stream_stop(stream);
    snd_stream_destroy(stream);
    snd_stream_shutdown();
}

void console_audio_platform_pump(void) {
    if (dc_stream_ready && !dc_audio_thread) snd_stream_poll(stream);
}

void console_video_init(void) {
    pvr_poly_cxt_t cxt;
    if (dbgio_dev_select("scif") < 0) dbgio_dev_select("null");
    dbgio_enable();
    memset(dc_canvas, 0, sizeof(dc_canvas));
    /* Initialize PVR in native 640x480 with double buffering handled by hardware. */
    vid_set_mode(DM_640x480, PM_RGB565);
    pvr_init_defaults();
    pvr_set_bg_color(0.0f, 0.0f, 0.0f);
    dc_txr = pvr_mem_malloc(DC_TXR_W * DC_TXR_H * 2);
    if (dc_txr) {
        pvr_poly_cxt_txr(&cxt, PVR_LIST_OP_POLY,
                         PVR_TXRFMT_RGB565 | PVR_TXRFMT_NONTWIDDLED,
                         DC_TXR_W, DC_TXR_H, dc_txr, PVR_FILTER_BILINEAR);
        cxt.gen.culling = PVR_CULLING_NONE;
        pvr_poly_compile(&dc_poly_hdr, &cxt);
        for (unsigned i = 0; i < DC_HW_SPR_CAP; i++)
            dc_spr_vram[i] = pvr_mem_malloc(64 * 64 * 2);
        dc_pvr_ready = true;
    }
}

void console_video_shutdown(void) {
    if (dc_pvr_ready) {
        for (unsigned i = 0; i < DC_HW_SPR_CAP; i++) {
            if (dc_spr_vram[i]) { pvr_mem_free(dc_spr_vram[i]); dc_spr_vram[i] = NULL; }
        }
        if (dc_txr) pvr_mem_free(dc_txr);
        dc_txr = NULL;
        pvr_shutdown();
        dc_pvr_ready = false;
    }
}

void console_video_begin(void) {
    memset(dc_canvas, 0, sizeof(dc_canvas));
    dc_hw_spr_count = 0;
}

void console_video_present(void) {
    if (!dc_pvr_ready || !dc_txr) return;
    if (dc_stream_ready && !dc_audio_thread) snd_stream_poll(stream);
    /* Upload the 320x240 RGB565 canvas row-by-row via Dreamcast Store Queues
       into the 512x256 non-twiddled PowerVR texture (640 bytes/row = 20 SQs). */
    for (int y = 0; y < DC_CANVAS_H; y++) {
        uint8_t* dst = (uint8_t*)dc_txr + (size_t)y * (DC_TXR_W * 2);
        const uint8_t* src = (const uint8_t*)(dc_canvas + (size_t)y * DC_CANVAS_W);
        sq_cpy(dst, src, DC_CANVAS_W * 2);
    }
    const float u1 = (float)DC_CANVAS_W / (float)DC_TXR_W;
    const float v1 = (float)DC_CANVAS_H / (float)DC_TXR_H;
    pvr_vertex_t v;
    pvr_wait_ready();
    if (dc_stream_ready && !dc_audio_thread) snd_stream_poll(stream);
    pvr_scene_begin();
    pvr_list_begin(PVR_LIST_OP_POLY);
    pvr_prim(&dc_poly_hdr, sizeof(dc_poly_hdr));

    v.flags = PVR_CMD_VERTEX;
    v.x = 0.0f; v.y = 0.0f; v.z = 1.0f; v.u = 0.0f; v.v = 0.0f;
    v.argb = 0xFFFFFFFFu; v.oargb = 0u;
    pvr_prim(&v, sizeof(v));

    v.x = DC_OUT_W; v.y = 0.0f; v.u = u1; v.v = 0.0f;
    pvr_prim(&v, sizeof(v));

    v.x = 0.0f; v.y = DC_OUT_H; v.u = 0.0f; v.v = v1;
    pvr_prim(&v, sizeof(v));

    v.flags = PVR_CMD_VERTEX_EOL;
    v.x = DC_OUT_W; v.y = DC_OUT_H; v.u = u1; v.v = v1;
    pvr_prim(&v, sizeof(v));

    pvr_list_finish();
    /* Hardware PowerVR2 TA translucent sprite quads (scale, flip, alpha, 360-deg rot). */
    if (dc_hw_spr_count) {
        pvr_list_begin(PVR_LIST_TR_POLY);
        for (uint8_t i = 0; i < dc_hw_spr_count; i++) {
            const DcHwSpr *sp = &dc_hw_spr[i];
            float hw = ((float)sp->w * (float)(sp->sx < 0 ? -sp->sx : sp->sx)) * 0.01f;
            float hh = ((float)sp->h * (float)(sp->sy < 0 ? -sp->sy : sp->sy)) * 0.01f;
            float px = (float)sp->cx * 2.0f;
            float py = (float)sp->cy * 2.0f;
            float rad = (float)sp->angle * 0.0174532925f;
            float cs = cosf(rad), sn = sinf(rad);
            float u0 = (sp->flip & 1u) ? ((float)sp->w / 64.0f) : 0.0f;
            float u1 = (sp->flip & 1u) ? 0.0f : ((float)sp->w / 64.0f);
            float v0 = (sp->flip & 2u) ? ((float)sp->h / 64.0f) : 0.0f;
            float v1 = (sp->flip & 2u) ? 0.0f : ((float)sp->h / 64.0f);
            uint32_t col = ((uint32_t)sp->alpha << 24) | 0x00FFFFFFu;
            pvr_prim((void *)&sp->hdr, sizeof(sp->hdr));
            float z = 2.0f + (float)i * 0.01f;
            v.flags = PVR_CMD_VERTEX; v.z = z; v.argb = col; v.oargb = 0u;
            v.x = px + (-hw * cs - (-hh) * sn); v.y = py + (-hw * sn + (-hh) * cs); v.u = u0; v.v = v0;
            pvr_prim(&v, sizeof(v));
            v.x = px + ( hw * cs - (-hh) * sn); v.y = py + ( hw * sn + (-hh) * cs); v.u = u1; v.v = v0;
            pvr_prim(&v, sizeof(v));
            v.x = px + (-hw * cs -   hh  * sn); v.y = py + (-hw * sn +   hh  * cs); v.u = u0; v.v = v1;
            pvr_prim(&v, sizeof(v));
            v.flags = PVR_CMD_VERTEX_EOL;
            v.x = px + ( hw * cs -   hh  * sn); v.y = py + ( hw * sn +   hh  * cs); v.u = u1; v.v = v1;
            pvr_prim(&v, sizeof(v));
        }
        pvr_list_finish();
    }
    pvr_scene_finish();
}

uint16_t console_input_poll_player(uint8_t player) {
    uint16_t keys = 0;
    maple_device_t* device = maple_enum_type((int)player, MAPLE_FUNC_CONTROLLER);
    cont_state_t* state = device ? (cont_state_t*)maple_dev_status(device) : NULL;
    if (!state) return 0;
    if (state->buttons & CONT_DPAD_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (state->buttons & CONT_DPAD_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (state->buttons & CONT_DPAD_UP) keys |= 1u << HAL_KEY_UP;
    if (state->buttons & CONT_DPAD_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (state->buttons & CONT_A) keys |= 1u << HAL_KEY_FIRE;
    if (state->buttons & CONT_B) keys |= 1u << HAL_KEY_ESC;
    if (state->buttons & CONT_START) keys |= 1u << HAL_KEY_ENTER;
    if (state->buttons & CONT_X) keys |= 1u << HAL_KEY_X;
    if (state->buttons & CONT_Y) keys |= 1u << HAL_KEY_Y;
    if (state->ltrig > 32) keys |= 1u << HAL_KEY_L;
    if (state->rtrig > 32) keys |= 1u << HAL_KEY_R;
    if (state->joyx < -40) keys |= 1u << HAL_KEY_LEFT;
    else if (state->joyx > 40) keys |= 1u << HAL_KEY_RIGHT;
    if (state->joyy < -40) keys |= 1u << HAL_KEY_UP;
    else if (state->joyy > 40) keys |= 1u << HAL_KEY_DOWN;
    return keys;
}

uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return (uint16_t)timer_ms_gettime64(); }
uint16_t console_clock_hz(void) { return 1000; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {dc_canvas, DC_CANVAS_W, DC_CANVAS_H, DC_CANVAS_W, CONSOLE_RGB565};
    return canvas;
}
