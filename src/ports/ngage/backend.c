/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nokia N-Gage (Symbian 6.1/EKA1, ARMv4T) backend. GPL-2.0.
 *
 * Video: the game renders into a native 176x208 RGB565 software canvas that
 * matches the scripts' MACONDO_SCREEN_W/H layout. Each present converts the
 * opaque RGB565 pixels 1:1 into the EKA1 12-bit color4k framebuffer format
 * (16-bit 0x0RGB RGB444 words) obtained directly through the HAL.
 * The NEM-4 panel starts with a 16-word palette header, so pixels live at the
 * HAL address + 32 bytes (matching UserSvr::VideoInfo offset_to_first_pixel).
 *
 * Input: a focused EKA1 window-server session (created through the EKA1
 * object executor and the raw WS command-buffer IPC) receives key_down /
 * key_up events. The standard arrow scans, the S60/N-Gage keypad digits and
 * device keys are mapped to the shared D-pad/ENTER/FIRE controls.
 *
 * Pacing: tick_count (64 Hz) waits between presents so the game runs at the
 * N-Gage's real frame rate instead of spinning the emulated CPU.
 */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "ngage_platform.h"

#define NGAGE_SCREEN_W 176u
#define NGAGE_SCREEN_H 208u
#define NGAGE_CANVAS_W 176u
#define NGAGE_CANVAS_H 208u

static uint16_t canvas[NGAGE_CANVAS_W * NGAGE_CANVAS_H] __attribute__((aligned(8)));
static volatile uint16_t *screen_pixels;
static uint16_t frame_clock;
static bool video_ok;
static uint32_t last_tick;
static uint16_t held_keys;

/* Raw EKA1 descriptor helpers. Layouts match EKA1L1's desc_base/des8: a
 * TPtrC8 is info followed by the data pointer (8 bytes); a TPtr8 adds the
 * max_length word before the data pointer (12 bytes); a TBufC16 keeps its
 * UTF-16 data inline after info. */
typedef struct {
    uint32_t info;
    uint8_t *ptr;
} ng_tptrc8;

typedef struct {
    uint32_t info;
    uint32_t max_length;
    uint8_t *ptr;
} ng_tptr8;

typedef struct {
    uint32_t info;
    uint16_t data[16];
} ng_tbufc16;

typedef struct {
    uint32_t info;
    uint8_t data[4];
} ng_tbufc8_4;

static uint32_t ws_session_handle;
static uint32_t ws_object_id;
static bool ws_ready;

static void put16(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static void put32(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

/* Send one window-server command batch through ws_mess_sync_msg_buf (4). */
static int32_t ng_ws_command(const uint8_t *cmd, uint32_t cmd_len,
                             uint8_t *reply, uint32_t reply_max)
{
    ng_tptrc8 cdesc;
    ng_tptr8 rdesc;
    uint32_t args[4];
    uint32_t status[2];

    if (!ws_session_handle) return -1;
    cdesc.info = (1u << 28) | (cmd_len & 0x00FFFFFFu); /* TPtrC8 / ptr_const */
    cdesc.ptr = (uint8_t *)cmd;
    rdesc.info = (2u << 28);                            /* TPtr8 / ptr */
    rdesc.max_length = reply_max;
    rdesc.ptr = reply;
    args[0] = (uint32_t)(uintptr_t)&cdesc;
    args[1] = (uint32_t)(uintptr_t)&rdesc;
    args[2] = 0;
    args[3] = 0;
    status[0] = 0;
    status[1] = 0;
    ng_session_send(ws_session_handle, 4, args, status);
    return (int32_t)status[0];
}

static void ng_ws_open(void)
{
    ng_tptr8 handle_desc;
    ng_tbufc16 server_name;
    ng_tbufc8_4 version_desc;
    uint32_t handle_slot = 0;
    uint32_t exec_info[4];
    uint32_t args[4];
    uint32_t status[2];
    uint8_t cmd[24];
    uint8_t reply[64];

    ws_session_handle = 0;
    ws_object_id = 0;
    ws_ready = false;

    /* Create a client session to the EKA1 window server ("Windowserver"). */
    handle_desc.info = (2u << 28) | 4u;
    handle_desc.max_length = 4u;
    handle_desc.ptr = (uint8_t *)&handle_slot;
    server_name.info = 12u;
    server_name.data[0] = 'W'; server_name.data[1] = 'i';
    server_name.data[2] = 'n'; server_name.data[3] = 'd';
    server_name.data[4] = 'o'; server_name.data[5] = 'w';
    server_name.data[6] = 's'; server_name.data[7] = 'e';
    server_name.data[8] = 'r'; server_name.data[9] = 'v';
    server_name.data[10] = 'e'; server_name.data[11] = 'r';
    server_name.data[12] = 0;
    exec_info[0] = (uint32_t)(uintptr_t)&handle_desc;
    exec_info[1] = (uint32_t)(uintptr_t)&server_name;
    exec_info[2] = 0;
    exec_info[3] = 0;
    status[0] = 0;
    status[1] = 0;
    ng_eka1_executor(0x16u, exec_info, status);
    if (!handle_slot) return;
    ws_session_handle = handle_slot;

    /* Standard connect message (-1); old IPC carries the client version in
     * slot 1 as a 4-byte descriptor. Zero selects the legacy opcode table. */
    version_desc.info = 4u;
    version_desc.data[0] = 0;
    version_desc.data[1] = 0;
    version_desc.data[2] = 0;
    version_desc.data[3] = 0;
    args[0] = 0;
    args[1] = (uint32_t)(uintptr_t)&version_desc;
    args[2] = 0;
    args[3] = 0;
    status[0] = 0;
    status[1] = 0;
    ng_session_send(ws_session_handle, -1, args, status);

    /* ws_mess_init (2) returns this session's window-server object id. */
    args[0] = 0;
    args[1] = 0;
    args[2] = 0;
    args[3] = 0;
    status[0] = 0;
    status[1] = 0;
    ng_session_send(ws_session_handle, 2, args, status);
    if ((int32_t)status[0] <= 0) return;
    ws_object_id = status[0];

    /* Create a focused window group (opcode 21) so the window server routes
     * host key_down/key_up events into this session's event queue. */
    memset(cmd, 0, sizeof(cmd));
    put16(cmd + 0, 0x8000u | 21u);
    put16(cmd + 2, 16u);
    put32(cmd + 4, ws_object_id);
    put32(cmd + 8, 0x00000100u);   /* client handle associated with group */
    put32(cmd + 12, 1u);           /* focus = true */
    put32(cmd + 16, 0u);           /* parent = root */
    put32(cmd + 20, 0u);           /* primary screen device */
    memset(reply, 0, sizeof(reply));
    if (ng_ws_command(cmd, sizeof(cmd), reply, sizeof(reply)) <= 0) return;
    ws_ready = true;
}

static uint16_t ng_key_bit(uint32_t key)
{
    switch (key) {
    case 0x0eu: /* left arrow */
    case 0xa8u: /* device_4 */
    case '4':
        return (uint16_t)(1u << HAL_KEY_LEFT);
    case 0x0fu: /* right arrow */
    case 0xaau: /* device_6 */
    case '6':
        return (uint16_t)(1u << HAL_KEY_RIGHT);
    case 0x10u: /* up arrow */
    case 0xa6u: /* device_2 */
    case '2':
        return (uint16_t)(1u << HAL_KEY_UP);
    case 0x11u: /* down arrow */
    case 0xacu: /* device_8 */
    case '8':
        return (uint16_t)(1u << HAL_KEY_DOWN);
    case 0x03u: /* std_key_enter */
    case 0xa7u: /* ok / device_3 (EKA2L1 control API "ok"/Return) */
    case 0xa9u: /* device_5 / keypad centre */
    case '5':
        return (uint16_t)(1u << HAL_KEY_ENTER);
    case 0xa4u: /* device_0 / left softkey */
    case '1':
    case 'a':
    case 'A':
        return (uint16_t)(1u << HAL_KEY_FIRE);
    case 0xa5u: /* device_1 / right softkey (EKA2L1 "back" binding) */
    case 0xafu: /* device_b */
    case '0':
    case 'b':
    case 'B':
    case 0x04u: /* std_key_escape */
    case 0x1bu:
        return (uint16_t)(1u << HAL_KEY_ESC);
    case '3':
        return (uint16_t)(1u << HAL_KEY_X);
    case '7':
        return (uint16_t)(1u << HAL_KEY_Y);
    case '9':
        return (uint16_t)(1u << HAL_KEY_L);
    case '*':
        return (uint16_t)(1u << HAL_KEY_R);
    case '#':
        return (uint16_t)(1u << HAL_KEY_SELECT);
    default:
        return 0;
    }
}

static void ng_ws_poll_events(void)
{
    uint8_t cmd[8];
    uint8_t reply[64];
    unsigned drained;

    if (!ws_ready) return;
    put16(cmd + 0, 0x8000u | 7u); /* ws_cl_op_get_event */
    put16(cmd + 2, 0u);
    put32(cmd + 4, ws_object_id);
    for (drained = 0; drained < 32u; ++drained) {
        int32_t rc;
        uint32_t type, code, scan;
        uint16_t bit;

        memset(reply, 0, sizeof(reply));
        rc = ng_ws_command(cmd, sizeof(cmd), reply, sizeof(reply));
        if (rc < 0) break;
        type = get32(reply + 0);
        if (type == 0u) break; /* null event: queue empty */
        if (type != 2u && type != 3u) continue; /* only key_up/key_down */
        code = get32(reply + 16);
        scan = get32(reply + 20);
        bit = ng_key_bit(scan);
        if (!bit) bit = ng_key_bit(code);
        if (!bit) continue;
        if (type == 2u) held_keys = (uint16_t)(held_keys & (uint16_t)~bit);
        else held_keys = (uint16_t)(held_keys | bit);
    }
}

static void ngage_draw_frame(void)
{
    unsigned i;
    const uint32_t *src32;
    volatile uint32_t *dst32;

    if (!screen_pixels) return;
    src32 = (const uint32_t *)(const void *)canvas;
    dst32 = (volatile uint32_t *)(volatile void *)screen_pixels;
    /* Convert 2 RGB565 pixels/word directly to EKA1 RGB444 (0x0RGB). */
    for (i = 0; i < (NGAGE_CANVAS_W * NGAGE_CANVAS_H) / 2u; ++i) {
        uint32_t p = src32[i];
        dst32[i] = ((p & 0xF000F000u) >> 4) |
                   ((p & 0x07800780u) >> 3) |
                   ((p & 0x001E001Eu) >> 1);
    }
}

void console_video_init(void)
{
    uint32_t panel_base = 0;
    unsigned i;

    memset(canvas, 0, sizeof(canvas));
    frame_clock = 0;
    held_keys = 0;
    screen_pixels = NULL;
    video_ok = false;
    ws_ready = false;

    /* EKA1 HAL old ordinal 78 = DisplayMemoryAddress (panel base including
     * the 16-word palette header on Nokia EKA1 devices like NEM-4). */
    ng_hal_get(78u, &panel_base);
    ng_ws_open();
    if (panel_base) {
        /* Skip the 16-word palette; direct framebuffer pixels start here. */
        screen_pixels = (volatile uint16_t *)(uintptr_t)(panel_base + 32u);
        for (i = 0; i < NGAGE_SCREEN_W * NGAGE_SCREEN_H; ++i)
            screen_pixels[i] = 0;
        video_ok = true;
        last_tick = ng_tick_count();
    }
}

void console_video_shutdown(void)
{
    video_ok = false;
    screen_pixels = NULL;
}

void console_video_begin(void)
{
    memset(canvas, 0, sizeof(canvas));
}

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = canvas;
    c.width = NGAGE_CANVAS_W;
    c.height = NGAGE_CANVAS_H;
    c.stride = NGAGE_CANVAS_W;
    c.format = CONSOLE_RGB565;
    return c;
}

void console_video_map(const ConsoleImage *image, int16_t scroll)
{
    unsigned row, x;
    int s, max_scroll;

    if (!image || !image->pixels || image->width < NGAGE_CANVAS_W) return;
    max_scroll = (int)image->width - (int)NGAGE_CANVAS_W;
    s = scroll;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    for (row = 0; row < NGAGE_CANVAS_H; ++row) {
        unsigned sy = (unsigned)MACO_CAM_Y + row;
        uint16_t *dst = canvas + row * NGAGE_CANVAS_W;
        if (sy >= image->height) {
            for (x = 0; x < NGAGE_CANVAS_W; ++x) dst[x] = 0;
            continue;
        }
        {
            const uint16_t *src = image->pixels + (uint32_t)sy * image->width + (unsigned)s;
            /* N-Gage native map images are emitted directly as RGB565. */
            for (x = 0; x < NGAGE_CANVAS_W; ++x)
                dst[x] = src[x];
        }
    }
}

void console_video_present(void)
{
    if (video_ok) ngage_draw_frame();
    frame_clock++;

    /* Pace to the 64 Hz EKA1 tick timer. tick_count's poll_clock sleeps the
     * guest thread at the tick boundary after a short spin, so this yields
     * to the emulator/UI instead of burning the whole CPU. */
    if (video_ok) {
        uint32_t now = ng_tick_count();
        while (now == last_tick) now = ng_tick_count();
        last_tick = now;
    }
}

uint16_t console_input_poll_ex(void)
{
    ng_ws_poll_events();
    return held_keys;
}

uint8_t console_input_poll(void)
{
    return (uint8_t)console_input_poll_ex();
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
