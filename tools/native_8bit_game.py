# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Experimental AOT lowering for tiny 8x8-sprite games (no opcode interpreter)."""
import struct
from pathlib import Path

from make_console_assets import load_image
from pack_rom_resources import resolve
from native_8bit import HEADER_SIZE, VARIABLE_COUNT_OFFSET, VARIABLE_OFFSET, HUD_COUNT_OFFSET

POOL_SIZE = 8
OP_NAMES = ('NOP LOADI MOV ADD SUB ADDI SUBI GET_PROP SET_PROP KEY_DOWN KEY_PRESSED '
            'CMP_LT CMP_GT CMP_EQ JMP JMP_FALSE SPAWN DESTROY COLLISION ADD_SCORE '
            'PLAY_SOUND SET_FONT SET_TEXT_COLOR DRAW_TEXT DRAW_SCORE SET_POSITION '
            'INCREMENT_SCORE DRAW_SCORE_TEXT LOAD_VAR STORE_VAR DRAW_VAR MOVE_LEFT '
            'MOVE_RIGHT MOVE_BY_V0 RET').split()


def convert_tiles(data, source, port):
    assets = struct.unpack_from('<H', data, 10)[0]
    if assets > 96:
        raise ValueError('native 8-bit: invalid asset count')
    tiles, ids, audio = [0] * 16, {}, {}
    for i in range(assets):
        offset = 94 + i * 130
        ident, kind = data[offset:offset + 2]
        raw_path = data[offset + 2:offset + 130].split(b'\0')[0]
        path = resolve(source, raw_path.decode('utf-8'))
        if kind in (2, 6):
            if ident == 0 or kind in audio or path.suffix.lower() != '.m8t':
                raise ValueError('native 8-bit: at most one nonzero .m8t sound and music asset are supported')
            notes = []
            for line in path.read_text(encoding='ascii').splitlines():
                line = line.split('#', 1)[0].strip()
                if not line:
                    continue
                fields = line.split()
                if len(fields) != 2:
                    raise ValueError(f'native 8-bit: expected frequency and frame duration in {path}')
                freq, duration = map(int, fields)
                if (freq != 0 and not 64 <= freq <= 2000) or not 1 <= duration <= 255:
                    raise ValueError(f'native 8-bit: invalid frequency or duration in {path}')
                period = (2048 - round(131072 / freq) if port == 'gb' else round(1789773 / (16 * freq)) - 1) if freq else 0
                notes.append((period, duration))
            if not notes or len(notes) > 255:
                raise ValueError(f'native 8-bit: audio must contain 1..255 notes: {path}')
            audio[kind] = (ident, notes)
            continue
        if kind != 1 or ident == 0 or ident in ids or len(ids) >= 31:
            raise ValueError('native 8-bit: only unique nonzero sprite assets, up to 31, are supported')
        rows = load_image(path)
        if len(rows) != 8 or any(len(row) != 8 for row in rows):
            raise ValueError(f'native 8-bit: sprite must be exactly 8x8 pixels: {path}')
        ids[ident] = len(ids) + 1
        low, high = [], []
        for row in rows:
            lo = hi = 0
            for pixel in row:
                r, g, b = pixel[:3]
                transparent = (len(pixel) == 4 and pixel[3] < 128) or (r, g, b) == (255, 0, 255)
                light = (r * 299 + g * 587 + b * 114) // 1000
                color = 0 if transparent else (1 if light >= 192 else 2 if light >= 96 else 3)
                lo = (lo << 1) | (color & 1)
                hi = (hi << 1) | (color >> 1)
            low.append(lo)
            high.append(hi)
        if port == 'gb':
            tiles.extend(x for pair in zip(low, high) for x in pair)
        else:
            tiles.extend(low + high)
    return ids, tiles, audio


def generate(data, port, source):
    if len(data) < HEADER_SIZE:
        raise ValueError('native 8-bit: truncated intermediate header')
    magic, count, target, _, entry, _, texts = struct.unpack_from('<IHBBHHH', data)
    if magic != 0x4d434d32 or len(data) != HEADER_SIZE + count * 4 or target != {'gb': 12, 'nes': 13}[port]:
        raise ValueError('native 8-bit: invalid intermediate format or target')
    if texts or struct.unpack_from('<H', data, HUD_COUNT_OFFSET)[0]:
        raise ValueError('native 8-bit: text and HUD are not supported')
    ids, tiles, audio = convert_tiles(data, source, port)
    blueprints = [struct.unpack_from('<HHB', data, 14 + i * 5) for i in range(16)]
    starts = {entry: 'world'}
    if entry >= count:
        raise ValueError('native 8-bit: WORLD block required')
    for i, (create, update, defined) in enumerate(blueprints):
        if not defined:
            continue
        for ip, prefix in ((create, 'create'), (update, 'update')):
            if ip == 0xffff:
                continue
            if ip >= count or ip in starts:
                raise ValueError('native 8-bit: invalid or shared event address')
            starts[ip] = f'{prefix}_{i}'
    positions = sorted(starts)
    if not positions or positions[0] != 0:
        raise ValueError('native 8-bit: functions and unused code are not supported')
    words = struct.unpack_from('<' + 'I' * count, data, HEADER_SIZE)
    var_count = struct.unpack_from('<H', data, VARIABLE_COUNT_OFFSET)[0]
    if var_count > 64:
        raise ValueError('native 8-bit: invalid variable count')
    variables = []
    for i in range(var_count):
        off = VARIABLE_OFFSET + i * 164
        ident, scope, kind = struct.unpack_from('<HBB', data, off)
        if ident != i or scope != 1 or kind != 1:
            raise ValueError('native 8-bit: only global int variables are supported')
        v = struct.unpack_from('<i', data, off + 36)[0]
        variables.append((v + 32768) % 65536 - 32768)
    events, regs = [], set()
    scroll_count = 0
    spawn_count = 0
    for n, begin in enumerate(positions):
        end = positions[n + 1] if n + 1 < len(positions) else count
        event = starts[begin]
        commands, targets = [], set()
        for ip in range(begin, end):
            word = words[ip]
            op, a, b, c = word >> 24, (word >> 16) & 255, (word >> 8) & 255, word & 255
            imm = word & 65535
            signed = imm if imm < 32768 else imm - 65536
            name = OP_NAMES[op] if op < len(OP_NAMES) else {35: 'PLAY_MUSIC', 66: 'START_SCROLL'}.get(op, f'opcode {op}')
            if name in ('LOADI',): used = (a,)
            elif name in ('MOV', 'ADDI', 'SUBI'): used = (a, b)
            elif name in ('ADD', 'SUB', 'CMP_LT', 'CMP_GT', 'CMP_EQ'): used = (a, b, c)
            elif name in ('GET_PROP', 'KEY_DOWN', 'KEY_PRESSED', 'LOAD_VAR', 'COLLISION', 'JMP_FALSE'): used = (a,)
            elif name in ('SET_PROP', 'STORE_VAR'): used = (b,)
            elif name == 'SPAWN': used = (b, c)
            elif name == 'START_SCROLL': used = (c, c + 1)
            elif name in ('NOP', 'JMP', 'RET', 'DESTROY', 'MOVE_LEFT', 'MOVE_RIGHT', 'MOVE_BY_V0', 'PLAY_SOUND', 'PLAY_MUSIC'): used = ()
            else: raise ValueError(f'native 8-bit: {name} at instruction {ip} is not supported')
            if any(r >= 16 for r in used): raise ValueError(f'native 8-bit: invalid register at {ip}')
            regs.update(used)
            if name in ('GET_PROP', 'SET_PROP', 'DESTROY', 'COLLISION', 'MOVE_LEFT', 'MOVE_RIGHT', 'MOVE_BY_V0') and event == 'world':
                raise ValueError(f'native 8-bit: {name} requires an entity at {ip}')
            if (name == 'GET_PROP' and b >= 6) or (name == 'SET_PROP' and a >= 6):
                raise ValueError(f'native 8-bit: invalid property at {ip}')
            if (name == 'LOAD_VAR' and b >= var_count) or (name == 'STORE_VAR' and a >= var_count):
                raise ValueError(f'native 8-bit: invalid variable at {ip}')
            if name in ('KEY_DOWN', 'KEY_PRESSED', 'MOVE_LEFT', 'MOVE_RIGHT') and b >= 8:
                raise ValueError(f'native 8-bit: invalid key at {ip}')
            if name in ('SPAWN', 'COLLISION') and (a >= 16 if name == 'SPAWN' else b >= 16):
                raise ValueError(f'native 8-bit: invalid entity at {ip}')
            if name == 'SPAWN':
                spawn_count += 1
                if event != 'world' or not blueprints[a][2] or spawn_count > POOL_SIZE:
                    raise ValueError('native 8-bit: at most eight WORLD spawns of declared entities are supported')
                if (ip < begin + 2 or words[ip-2] >> 16 != (1 << 8 | b) or words[ip-1] >> 16 != (1 << 8 | c) or
                        (words[ip-2] & 65535) > 320 or (words[ip-1] & 65535) > 240):
                    raise ValueError('native 8-bit: WORLD spawn requires constant x=0..320 and y=0..240')
            if name == 'COLLISION' and not blueprints[b][2]:
                raise ValueError('native 8-bit: collision references an undeclared entity')
            if name in ('PLAY_SOUND', 'PLAY_MUSIC'):
                kind = 2 if name == 'PLAY_SOUND' else 6
                if kind not in audio or audio[kind][0] != a:
                    raise ValueError(f'native 8-bit: {name} requires a declared .m8t asset at {ip}')
            if name == 'START_SCROLL':
                scroll_count += 1
                if event != 'world' or a != 1 or b not in ids or scroll_count > 1:
                    raise ValueError('native 8-bit: one sprite scroll in WORLD is supported')
                # The frontend emits two immediate loads immediately before this instruction.
                if ip < begin + 2 or words[ip-2] >> 16 != (1 << 8 | c) or words[ip-1] != (1 << 24 | (c+1) << 16):
                    raise ValueError('native 8-bit: scroll requires constant horizontal speed and zero vertical speed')
            if name in ('JMP', 'JMP_FALSE'):
                if imm <= ip or imm >= end:
                    raise ValueError(f'native 8-bit: loops and cross-event jumps are not supported at {ip}')
                targets.add(imm)
            commands.append((ip, name, a, b, c, imm, signed))
        if not commands or commands[-1][1] != 'RET':
            raise ValueError(f'native 8-bit: event {event} must end in RET')
        events.append((event, commands, targets))

    lines = ['/* Native Macondo code: entity dispatch, not a bytecode interpreter. */',
             '#include <stdint.h>', '#include <string.h>',
             '#include <gb/gb.h>' if port == 'gb' else '#include "neslib.h"',
             '#define MACO_ENTITIES 8',
             'typedef struct { int16_t p[6]; uint8_t active, type; } Entity;',
             'Entity entities[MACO_ENTITIES];',
             'static uint8_t buttons, previous_buttons, pressed_buttons;',
             'static uint8_t scroll_tile, scroll_speed;', 'uint8_t scroll_x;',
             'volatile uint8_t mco_tick;',
             'static const unsigned char tiles[] = {']
    lines += ['    ' + ', '.join(f'0x{x:02x}' for x in tiles[i:i+16]) + ',' for i in range(0, len(tiles), 16)]
    lines += ['};']
    if audio:
        lines += ['#define MACO_USE_AUDIO 1'] + audio_code(port, audio)
    lines += [f'int16_t v{i} = {v};' for i, v in enumerate(variables)]
    lines += [f'static int16_t r{i};' for i in sorted(regs)]
    for event, _, _ in events:
        lines.append(f'static void event_{event}(Entity *self);')
    lines += ['static uint8_t tile_id(int16_t id) {', '    switch (id) {']
    lines += [f'    case {ident}: return {tile};' for ident, tile in ids.items()]
    lines += ['    default: return 0;', '    }', '}']
    lines += ['static void spawn(uint8_t type, int16_t x, int16_t y) {',
              '    uint8_t i; Entity *e;',
              '    for (i = 0; i < MACO_ENTITIES; ++i) {',
              '        e = &entities[i];',
              '        if (e->active) continue;',
              '        memset(e, 0, sizeof(*e)); e->active = 1; e->type = type; e->p[0] = x; e->p[1] = y;',
              '        switch (type) {']
    for i, (create, _, defined) in enumerate(blueprints):
        if defined and create != 0xffff: lines.append(f'        case {i}: event_create_{i}(e); break;')
    lines += ['        default: break;', '        }', '        return;', '    }', '}']
    lines += ['static uint8_t collision(Entity *self, uint8_t type) {',
              '    uint8_t i; int16_t dx, dy; Entity *e;',
              '    for (i = 0; i < MACO_ENTITIES; ++i) {',
              '        e = &entities[i]; if (!e->active || e == self || e->type != type) continue;',
              '        dx = self->p[0] - e->p[0]; dy = self->p[1] - e->p[1];',
              '        if (dx > -14 && dx < 14 && dy > -14 && dy < 14) return 1;',
              '    }', '    return 0;', '}']
    keys = (['J_LEFT', 'J_RIGHT', 'J_UP', 'J_DOWN', 'J_A', 'J_B', 'J_START', 'J_SELECT'] if port == 'gb'
            else ['PAD_LEFT', 'PAD_RIGHT', 'PAD_UP', 'PAD_DOWN', 'PAD_A', 'PAD_B', 'PAD_START', 'PAD_SELECT'])
    for event, commands, targets in events:
        lines.append(f'static void event_{event}(Entity *self) {{')
        if event == 'world':
            lines.append('    (void)self;')
        for command_index, (ip, name, a, b, c, imm, signed) in enumerate(commands):
            if ip in targets: lines.append(f'L{ip}:')
            small = c if c < 128 else c - 256
            # A preceding unconditional immediate load lets us avoid redundant
            # coordinate clamps while preserving the shared register value.
            previous = commands[command_index - 1] if command_index else None
            max_coord = 320 if a == 0 else 240
            safe_constant = (name == 'SET_PROP' and a in (0, 1) and ip not in targets and previous and
                             previous[1] == 'LOADI' and previous[2] == b and 0 <= previous[6] <= max_coord)
            code = {
                'NOP': ';', 'LOADI': f'r{a} = {signed};', 'MOV': f'r{a} = r{b};',
                'ADD': f'r{a} = (int16_t)((uint16_t)r{b} + (uint16_t)r{c});',
                'SUB': f'r{a} = (int16_t)((uint16_t)r{b} - (uint16_t)r{c});',
                'ADDI': f'r{a} = (int16_t)((uint16_t)r{b} + (uint16_t)({small}));',
                'SUBI': f'r{a} = (int16_t)((uint16_t)r{b} - (uint16_t)({small}));',
                'GET_PROP': f'r{a} = self->p[{b}];',
                'SET_PROP': f'self->p[{a}] = r{b};' + (f' if (self->p[{a}] < 0) self->p[{a}] = 0; if (self->p[{a}] > {max_coord}) self->p[{a}] = {max_coord};' if a in (0, 1) and not safe_constant else ''),
                'KEY_DOWN': f'r{a} = !!(buttons & {keys[b]});' if b < 8 else '',
                'KEY_PRESSED': f'r{a} = !!(pressed_buttons & {keys[b]});' if b < 8 else '',
                'CMP_LT': f'r{a} = r{b} < r{c};', 'CMP_GT': f'r{a} = r{b} > r{c};',
                'CMP_EQ': f'r{a} = r{b} == r{c};', 'JMP': f'goto L{imm};',
                'JMP_FALSE': f'if (!r{a}) goto L{imm};',
                'SPAWN': f'spawn({a}, r{b}, r{c});', 'DESTROY': 'self->active = 0; return;',
                'PLAY_SOUND': 'maco_sfx_start();', 'PLAY_MUSIC': 'maco_music_start();',
                'COLLISION': f'r{a} = collision(self, {b});',
                'LOAD_VAR': f'r{a} = v{b};', 'STORE_VAR': f'v{a} = r{b};',
                'MOVE_LEFT': f'if (buttons & {keys[b]}) self->p[0] -= {small};' if b < 8 else '',
                'MOVE_RIGHT': f'if (buttons & {keys[b]}) self->p[0] += {small};' if b < 8 else '',
                'MOVE_BY_V0': 'self->p[0] += self->p[4];', 'RET': 'return;',
                'START_SCROLL': f'scroll_tile = {ids.get(b, 0)}; scroll_speed = (uint8_t)r{c};',
            }[name]
            lines.append('    ' + code)
        lines.append('}')
    lines += ['static void update_entities(void) {', '    uint8_t i; Entity *e;',
              '    for (i = 0; i < MACO_ENTITIES; ++i) {', '        e = &entities[i]; if (!e->active) continue;',
              '        if (e->p[0] < 0) e->p[0] = 0; else if (e->p[0] > 320) e->p[0] = 320;',
              '        if (e->p[1] < 0) e->p[1] = 0; else if (e->p[1] > 240) e->p[1] = 240;',
              '        switch (e->type) {']
    for i, (_, update, defined) in enumerate(blueprints):
        if defined and update != 0xffff: lines.append(f'        case {i}: event_update_{i}(e); break;')
    lines += ['        default: break;', '        }', '    }', '}']
    lines += platform_code(port, len(tiles) // 16, bool(audio))
    return '\n'.join(lines) + '\n'


def audio_code(port, audio):
    lines = []
    if port == 'gb':
        lines += ['static void maco_audio_init(void) { NR52_REG = 0x80; NR50_REG = 0x77; NR51_REG = 0x33; NR10_REG = 0; }']
    else:
        lines += ['#define MACO_APU(addr) (*(volatile unsigned char *)(addr))',
                  'static void maco_audio_init(void) { MACO_APU(0x4015) = 3; MACO_APU(0x4001) = 8; MACO_APU(0x4005) = 8; }']
    for kind, prefix in ((6, 'music'), (2, 'sfx')):
        if kind not in audio:
            continue
        _, notes = audio[kind]
        lines += [f'static const uint16_t {prefix}_periods[] = {{' + ', '.join(str(n[0]) for n in notes) + '};',
                  f'static const uint8_t {prefix}_durations[] = {{' + ', '.join(str(n[1]) for n in notes) + '};',
                  f'static uint8_t {prefix}_pos, {prefix}_remain, {prefix}_active;',
                  f'static void maco_{prefix}_start(void) {{ {prefix}_pos = 0; {prefix}_remain = 0; {prefix}_active = 1; }}',
                  f'static void maco_{prefix}_tick(void) {{',
                  '    uint16_t period;',
                  f'    if (!{prefix}_active) return;',
                  f'    if ({prefix}_remain && --{prefix}_remain) return;',
                  f'    if ({prefix}_pos >= {len(notes)}) {{']
        if kind == 6:
            lines.append(f'        {prefix}_pos = 0;')
        else:
            lines += [f'        {prefix}_active = 0;',
                      '        NR22_REG = 0;' if port == 'gb' else '        MACO_APU(0x4004) = 0x30;',
                      '        return;']
        lines += ['    }', f'    period = {prefix}_periods[{prefix}_pos];',
                  f'    {prefix}_remain = {prefix}_durations[{prefix}_pos++];']
        if port == 'gb':
            env = 'NR12_REG' if kind == 6 else 'NR22_REG'
            duty = 'NR11_REG' if kind == 6 else 'NR21_REG'
            lo = 'NR13_REG' if kind == 6 else 'NR23_REG'
            hi = 'NR14_REG' if kind == 6 else 'NR24_REG'
            lines += [f'    if (!period) {{ {env} = 0; return; }}',
                      f'    {duty} = 0x80; {env} = 0xa2; {lo} = (uint8_t)period; {hi} = 0x80 | (uint8_t)(period >> 8);']
        else:
            base = 0x4000 if kind == 6 else 0x4004
            lines += [f'    if (!period) {{ MACO_APU(0x{base:04x}) = 0x30; return; }}',
                      f'    MACO_APU(0x{base:04x}) = 0x7a; MACO_APU(0x{base+2:04x}) = (uint8_t)period; MACO_APU(0x{base+3:04x}) = (uint8_t)(period >> 8);']
        lines.append('}')
    ticks = ' '.join(f'maco_{name}_tick();' for kind, name in ((6, 'music'), (2, 'sfx')) if kind in audio)
    lines.append('static void maco_audio_tick(void) { ' + ticks + ' }')
    return lines


def platform_code(port, tile_count, audio):
    common_render = ['    uint8_t i, n = 0, tile; Entity *e;',
                     '    for (i = 0; i < MACO_ENTITIES; ++i) {',
                     '        e = &entities[i]; if (!e->active) continue;',
                     '        tile = tile_id(e->p[2]); if (!tile) continue;',
                     '        if (e->p[0] < 4 || e->p[0] >= SCREEN_WIDTH + 4 || e->p[1] < 4 || e->p[1] >= SCREEN_HEIGHT + 4) continue;']
    if port == 'gb':
        return ['#define SCREEN_WIDTH 160', '#define SCREEN_HEIGHT 144',
                'static void platform_init(void) {',
                '    uint8_t x, y, row[32];',
                '    DISPLAY_OFF;',
                f'    set_bkg_data(0, {tile_count}, tiles); set_sprite_data(0, {tile_count}, tiles);',
                '    scroll_tile = (uint8_t)(tile_count ? 1 : 0);',
             '    for (x = 0; x < 32; ++x) row[x] = scroll_tile;',
                '    for (y = 0; y < 32; ++y) set_bkg_tiles(0, y, 32, 1, row);',
                '    scroll_x = 0; scroll_speed = 0; BGP_REG = 0xe4; OBP0_REG = 0xe4;',
                '    SHOW_BKG; SHOW_SPRITES; DISPLAY_ON;',
                '}', 'static void render_entities(void) {'] + common_render + [
                '        set_sprite_tile(n, tile); set_sprite_prop(n, (e->p[3] & 1) ? S_FLIPX : 0);',
                '        move_sprite(n++, (uint8_t)(e->p[0] + 4), (uint8_t)(e->p[1] + 12));',
                '    }', '    for (; n < MACO_ENTITIES; ++n) move_sprite(n, 0, 0);', '}',
                'void main(void) {', '    event_world(0); platform_init();' + (' maco_audio_init();' if audio else ''),
                '    for (;;) {', '        vsync();',
                '        previous_buttons = buttons; buttons = joypad(); pressed_buttons = buttons & ~previous_buttons;',
                '        update_entities(); scroll_x = (uint8_t)((uint16_t)(scroll_x + scroll_speed) & 255u); move_bkg(scroll_x, 0); render_entities();' + (' maco_audio_tick();' if audio else '') + ' ++mco_tick;',
                '    }', '}']
    return ['#define SCREEN_WIDTH 256', '#define SCREEN_HEIGHT 240',
            'static uint8_t previous_oam;',
            'static const unsigned char palette[16] = {0x0f,0x10,0x20,0x30, 0x0f,0x10,0x20,0x30, 0x0f,0x10,0x20,0x30, 0x0f,0x10,0x20,0x30};',
            'static void platform_init(void) {', '    ppu_off();',
            f'    vram_adr(0); vram_write(tiles, {tile_count * 16});',
            '    scroll_tile = (uint8_t)(tile_count ? 1 : 0); scroll_speed = 0; scroll_x = 0;',
            '    vram_adr(0x2000); vram_fill(scroll_tile, 960); vram_fill(0, 64);',
            '    vram_adr(0x2800); vram_fill(scroll_tile, 960); vram_fill(0, 64);'
            '    pal_bg(palette); pal_spr(palette); oam_clear(); scroll(0, 0); ppu_on_all();', '}',
            'static void render_entities(void) {'] + common_render + [
            '        ((uint8_t *)0x0200)[n] = (uint8_t)(e->p[1] - 5);',
            '        ((uint8_t *)0x0200)[n + 1] = tile;',
            '        ((uint8_t *)0x0200)[n + 2] = (e->p[3] & 1) ? OAM_FLIP_H : 0;',
            '        ((uint8_t *)0x0200)[n + 3] = (uint8_t)(e->p[0] - 4); n += 4;',
            '    }',
            '    if (n < previous_oam) {',
            '        uint8_t end = n;',
            '        while (end < previous_oam) { ((uint8_t *)0x0200)[end] = 0xf0; end += 4; }',
            '    }',
            '    previous_oam = n;', '}',
            'void main(void) {', '    event_world(0); platform_init();' + (' maco_audio_init();' if audio else ''),
            '    for (;;) {', '        ppu_wait_nmi();',
            '        previous_buttons = buttons; buttons = pad_poll(0); pressed_buttons = buttons & ~previous_buttons;',
            '        update_entities(); scroll_x = (uint8_t)((uint16_t)(scroll_x + scroll_speed) & 255u); scroll(scroll_x, 0); render_entities();' + (' maco_audio_tick();' if audio else '') + ' ++mco_tick;',
            '    }', '}']
