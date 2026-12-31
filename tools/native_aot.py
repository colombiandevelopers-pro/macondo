# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Ahead-of-time translation of Macondo P-code into C for native console ports.

The compiler front end still produces its intermediate P-code on the host;
this module parses it and emits one C function per entity event. The ROM
links the generated C with a small per-console runtime (``maco_rt.h``): no
P-code, opcode dispatcher or interpreter is embedded in the console image.

Everything not explicitly supported is rejected so that a game never
silently changes meaning on a console.
"""
import re
import struct
from dataclasses import dataclass, field

HEADER_SIZE = 14 + 16 * 5 + 96 * 130 + 64 * 130 + 2 + 64 * 164 + 2 + 32 * 6
ASSET_OFFSET = 14 + 16 * 5
TEXT_OFFSET = ASSET_OFFSET + 96 * 130
VARIABLE_COUNT_OFFSET = TEXT_OFFSET + 64 * 130
VARIABLE_OFFSET = VARIABLE_COUNT_OFFSET + 2
HUD_COUNT_OFFSET = VARIABLE_OFFSET + 64 * 164
HUD_OFFSET = HUD_COUNT_OFFSET + 2

PORT_IDS = {'gba': 3, 'genesis': 4, 'snes': 5, 'ps1': 6, 'dreamcast': 7, 'saturn': 8, 'n64': 9, 'jaguar': 10, 'neogeo': 11, 'gb': 12, 'nes': 13,
            'gbc': 14, 'sms': 15, 'gg': 16, 'pce': 17, 'sg1000': 18, 'coleco': 19,
            'msx': 20, 'atari8': 21, 'atari5200': 22, 'lynx': 23, 'c64': 24, 'wswan': 25,
            'zx': 26, 'cpc': 27, 'apple2': 28, 'bbc': 29, 'vic20': 30, 'atari7800': 31,
            'ngpc': 32, 'ngp': 32, 'vectrex': 33, 'intv': 34, 'atari2600': 35, 'msdos': 36,
            'portmaster': 37, 'wasm': 38, 'web': 38, 'emscripten': 38,
            'gamecube': 39, 'wii': 40, 'nds': 41, '3ds': 42, 'switch': 43,
            'ps2': 44, 'psp': 45, 'xbox': 46, 'android': 47,
            'pcfx': 48, 'pc-fx': 48, '3do': 49, 'opera': 49,
            'ti99': 50, 'ti-99': 50, 'ti994a': 50,
            'astrocade': 51, 'bally': 51,
            'loopy': 52, 'casio-loopy': 52,
            'channelf': 53, 'channel-f': 53, 'ves': 53,
            'odyssey2': 54, 'videopac': 54, 'o2': 54,
            'xbox360': 55, '360': 55, 'xenon': 55,
            'pc88': 56, 'pc-88': 56,
            'fmtowns': 57, 'fm-towns': 57, 'towns': 57,
            'cdi': 58, 'cd-i': 58,
            'pokemini': 59, 'pm': 59,
            'coco': 60, 'trs80': 60,
            'x68000': 61, 'x68k': 61,
            'amiga': 62, 'aga': 62,
            'ps3': 63,
            'ngage': 64, 'n-gage': 64,
            'vita': 65, 'psvita': 65,
            'vb': 66, 'virtualboy': 66,
            'playdate': 67, 'pd': 67,
            'gw_stm32': 68, 'gw-stm32': 68, 'gameandwatch': 68,
            'neogeocd': 69, 'ngcd': 69,
            'segacd': 70, 'megacd': 70,
            'atarist': 71, 'st': 71, 'ste': 71,
            'sega32x': 72, '32x': 72,
            'svision': 73, 'sv': 73, 'supervision': 73, 'watara': 73,
            'arduboy': 74, 'ab': 74,
            'pockstat': 75, 'pocketstation': 75, 'pks': 75,
            'vmu': 76, 'svmu': 76, 'dcvmu': 76,
            'megaduck': 77, 'duck': 77, 'cougarboy': 77,
            'plus4': 78, 'c16': 78, 'ted': 78,
            'oric': 79, 'atmos': 79, 'oric1': 79,
            'x16': 80, 'cx16': 80, 'commanderx16': 80,
            'dragon': 81, 'dragon32': 81, 'dragon64': 81, 'd32': 81,
            'thomson': 82, 'mo5': 82, 'to7': 82,
            'uzebox': 83, 'uze': 83,
            'pico': 84, 'segapico': 84,
            'c128': 85, 'commodore128': 85,
            'msx2': 86,
            'samcoupe': 87, 'sam': 87,
            'x1': 88, 'sharpx1': 88,
            'zxnext': 89, 'next': 89,
            'mega65': 90, 'm65': 90,
            'cd32': 91, 'amigacd32': 91, 'archimedes': 92, 'arc': 92, 'riscos': 92,
            'gp32': 93, 'pc98': 94, 'pc-98': 94, 'pc9801': 94,
            'supracan': 95, 'acan': 95, 'superacan': 95, 'vsmile': 96, 'gamecom': 97, 'game.com': 97,
            'pippin': 98, 'atmark': 98}

_NAMES = ('NOP LOADI MOV ADD SUB ADDI SUBI GET_PROP SET_PROP KEY_DOWN KEY_PRESSED '
          'CMP_LT CMP_GT CMP_EQ JMP JMP_FALSE SPAWN DESTROY COLLISION ADD_SCORE '
          'PLAY_SOUND SET_FONT SET_TEXT_COLOR DRAW_TEXT DRAW_SCORE SET_POSITION '
          'INCREMENT_SCORE DRAW_SCORE_TEXT LOAD_VAR STORE_VAR DRAW_VAR MOVE_LEFT '
          'MOVE_RIGHT MOVE_BY_V0 RET PLAY_MUSIC DRAW_BACKGROUND SET_FADE_COLOR FADE_IN '
          'FADE_OUT SAVE_VAR RESTORE_VAR SET_STRING COPY_VAR RANDOM_PROP RESPAWN_COLLISION '
          'DESTROY_ENTITIES DESTROY_ALL CLEAR_SCENE SET_TILEMAP CLEAR_TILEMAP CLEAR_BACKGROUND '
          'STOP_SOUND_EFFECTS STOP_MUSIC LOAD_RESOURCE UNLOAD_RESOURCE RESOURCE_READY '
          'PLAY_SOUND_HANDLE PLAY_MUSIC_HANDLE STOP_SOUND_HANDLE PAUSE_SOUND_HANDLE '
          'STOP_MUSIC_HANDLE PAUSE_MUSIC_HANDLE BENCHMARK_METRICS SET_RENDER_MODE RENDER_INFO '
          'START_SCROLL STOP_SCROLL ARRAY_LOAD ARRAY_STORE MUL DIV MOD BIT_AND BIT_OR BIT_XOR '
          'SHL SHR CMP_NE CMP_LE CMP_GE CALL DRAW_SPRITE RANDOM_SEED SET_MODE '
          'NATIVE_CALL NATIVE_SYMBOL DRAW_BACKGROUND_LAYER '
          'MATH STRING_SUB STRING_LEN STRING_FIND STRING_TONUM STRING_TOSTR '
          'STRING_SPLIT STRING_FORMAT DRAW_STRING '
          'MAP_CREATE MAP_GENERATE MAP_FILL MAP_SET MAP_SET_SOLID MAP_GET MAP_INFO '
          'MAP_EVENT_SET MAP_EVENT_GET MAP_EVENT_AT MAP_SOLID_AT MAP_ENABLE MAP_DISABLE '
          'MAP_CLEAR_EVENTS '
          'SET_VIDEO_MODE SET_LAYER_SCROLL SET_LAYER_AFFINE SET_HDMA_EFFECT '
          'DRAW_SPRITE_EX SET_BLEND SET_MOSAIC SET_WINDOW SET_REVERB SET_AUDIO_PAN '
          'PLAY_VIDEO PAUSE_VIDEO STOP_VIDEO DRAW_SPRITE_WORLD PLATFORM_PHYSICS '
          'MODE7_OPTIONS MODE7_HORIZON MODE7_PROJECT MODE7_UNPROJECT FRAME_DELTA MODE7_SUBPX').split()
OP_NAMES = dict(enumerate(_NAMES))

ASSET_SPRITE, ASSET_SOUND, ASSET_TILE, ASSET_TILED, ASSET_FONT, ASSET_MUSIC, ASSET_VIDEO = 1, 2, 3, 4, 5, 6, 9
VAR_INT, VAR_LONG, VAR_FLOAT, VAR_DOUBLE, VAR_STRING, VAR_INT_ARRAY = 1, 2, 3, 4, 5, 6


@dataclass
class Program:
    port: int
    entry: int
    words: list
    blueprints: list
    assets: list = field(default_factory=list)      # (id, type, path)
    texts: list = field(default_factory=list)       # (id, text)
    variables: list = field(default_factory=list)   # (id, scope, type, name, value)
    hud: list = field(default_factory=list)         # (kind, id, x, y)


def _cstr(raw):
    return raw.split(b'\0')[0].decode('utf-8', 'replace')


def parse_pcode(data):
    if len(data) < HEADER_SIZE:
        raise ValueError('native AOT: truncated intermediate header')
    magic, count, port, _, entry, asset_count, text_count = struct.unpack_from('<IHBBHHH', data)
    if magic != 0x4d434d32 or len(data) != HEADER_SIZE + count * 4:
        raise ValueError('native AOT: invalid intermediate format or instruction count')
    if asset_count > 96 or text_count > 64:
        raise ValueError('native AOT: invalid asset or text count')
    blueprints = [struct.unpack_from('<HHB', data, 14 + i * 5) for i in range(16)]
    assets = []
    for i in range(asset_count):
        off = ASSET_OFFSET + i * 130
        assets.append((data[off], data[off + 1], _cstr(data[off + 2:off + 130])))
    texts = []
    for i in range(text_count):
        off = TEXT_OFFSET + i * 130
        texts.append((struct.unpack_from('<H', data, off)[0], _cstr(data[off + 2:off + 130])))
    var_count = struct.unpack_from('<H', data, VARIABLE_COUNT_OFFSET)[0]
    if var_count > 64:
        raise ValueError('native AOT: invalid variable count')
    variables = []
    for i in range(var_count):
        off = VARIABLE_OFFSET + i * 164
        ident, scope, kind = struct.unpack_from('<HBB', data, off)
        name = _cstr(data[off + 4:off + 36])
        raw = data[off + 36:off + 164]
        if kind in (VAR_INT, VAR_LONG, VAR_INT_ARRAY):
            value = struct.unpack_from('<i', raw)[0]
        elif kind == VAR_FLOAT:
            value = struct.unpack_from('<f', raw)[0]
        elif kind == VAR_DOUBLE:
            value = struct.unpack_from('<d', raw)[0]
        elif kind == VAR_STRING:
            value = _cstr(raw)
        else:
            value = 0
        variables.append((ident, scope, kind, name, value))
    hud_count = struct.unpack_from('<H', data, HUD_COUNT_OFFSET)[0]
    if hud_count > 32:
        raise ValueError('native AOT: invalid HUD count')
    hud = [struct.unpack_from('<BBhh', data, HUD_OFFSET + i * 6) for i in range(hud_count)]
    words = list(struct.unpack_from('<' + 'I' * count, data, HEADER_SIZE))
    return Program(port, entry, words, blueprints, assets, texts, variables, hud)


def _s8(value):
    return value - 256 if value >= 128 else value


def _s16(value):
    return value - 65536 if value >= 32768 else value


# Registers each opcode reads or writes; used to validate indices.
_REG_USE = {
    'LOADI': 'a', 'MOV': 'ab', 'ADD': 'abc', 'SUB': 'abc', 'ADDI': 'ab', 'SUBI': 'ab',
    'MUL': 'abc', 'DIV': 'abc', 'MOD': 'abc', 'BIT_AND': 'abc', 'BIT_OR': 'abc', 'BIT_XOR': 'abc',
    'SHL': 'abc', 'SHR': 'abc', 'CMP_LT': 'abc', 'CMP_GT': 'abc', 'CMP_EQ': 'abc', 'CMP_NE': 'abc',
    'CMP_LE': 'abc', 'CMP_GE': 'abc', 'GET_PROP': 'a', 'SET_PROP': 'b', 'KEY_DOWN': 'a',
    'KEY_PRESSED': 'a', 'JMP_FALSE': 'a', 'SPAWN': 'bc', 'COLLISION': 'a', 'LOAD_VAR': 'a',
    'STORE_VAR': 'b', 'ARRAY_LOAD': 'ac', 'ARRAY_STORE': 'bc', 'DRAW_TEXT': 'bc', 'DRAW_VAR': 'bc', 'SET_FADE_COLOR': 'abc',
    'SET_POSITION': 'bc', 'RANDOM_PROP': 'bc', 'RANDOM_SEED': 'a', 'DRAW_SPRITE': 'abc',
    'DRAW_SPRITE_WORLD': 'abc',
    'MATH': 'ac', 'DRAW_STRING': 'bc',
    'STRING_SUB': 'c', 'STRING_TOSTR': 'c', 'STRING_FORMAT': 'c',
    'SET_RENDER_MODE': 'a', 'START_SCROLL': 'c',
    'SET_VIDEO_MODE': 'a', 'SET_LAYER_SCROLL': 'abc', 'SET_HDMA_EFFECT': 'abc',
    'SET_BLEND': 'ab', 'SET_MOSAIC': 'a', 'SET_REVERB': 'a', 'SET_AUDIO_PAN': 'ab',
    'PLATFORM_PHYSICS': 'a',
    'MODE7_OPTIONS': 'abc',
    'MODE7_PROJECT': 'ab',
    'MODE7_UNPROJECT': 'ab',
    'MODE7_SUBPX': 'ab',
}


# Opcodes whose destination is register A, and the side-effect-free subset
# that may be folded into the following statement.
_WRITERS = {'LOADI', 'MOV', 'ADD', 'SUB', 'ADDI', 'SUBI', 'MUL', 'DIV', 'MOD', 'BIT_AND', 'BIT_OR',
            'BIT_XOR', 'SHL', 'SHR', 'CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE',
            'GET_PROP', 'KEY_DOWN', 'KEY_PRESSED', 'COLLISION', 'LOAD_VAR', 'ARRAY_LOAD', 'RESOURCE_READY',
            'MATH'}
_PURE = _WRITERS

_MAP_OPS = {'MAP_CREATE', 'MAP_GENERATE', 'MAP_FILL', 'MAP_SET', 'MAP_SET_SOLID',
            'MAP_GET', 'MAP_INFO', 'MAP_EVENT_SET', 'MAP_EVENT_GET', 'MAP_EVENT_AT',
            'MAP_SOLID_AT'}
_ALL_MAP_OPS = _MAP_OPS | {'MAP_ENABLE', 'MAP_DISABLE', 'MAP_CLEAR_EVENTS'}
SCRIPT_MAP_PORTS = {'gba', 'genesis', 'ps1', 'dreamcast', 'saturn', 'n64', 'msdos', 'portmaster', 'wasm',
                    'gamecube', 'wii', 'nds', '3ds', 'switch', 'ps2', 'psp', 'xbox', 'android',
                    'loopy', 'ps3', 'xbox360', 'vita', 'pippin'}
MAP_OVERLAY_PORTS = {'gb', 'megaduck', 'gbc', 'nes', 'sms', 'gg', 'ngpc', 'ngp',
                     'msx', 'sg1000', 'coleco', 'c64', 'wswan', 'zx'}
MAP_GENERATE_OPS = {'MAP_CREATE', 'MAP_GENERATE', 'MAP_FILL'}


def program_uses_script_map(program):
    # MAP_SOLID_AT is a read-only Tiled query.  The shared native runtime can
    # answer it with plat_solid() without reserving a writable script map.
    declared_map_ops = _ALL_MAP_OPS - {'MAP_SOLID_AT'}
    return any(OP_NAMES.get(word >> 24) in declared_map_ops for word in program.words)


def program_uses_map_generate(program):
    return any(OP_NAMES.get(word >> 24) in MAP_GENERATE_OPS for word in program.words)


def feature_defines(translator):
    """Return #define lines for the optional runtime features this script uses.

    The configuration is consumed by ``maco_core.c`` and by the per-port build
    scripts. Optional features that are absent are not compiled into the ROM.
    """
    program = getattr(translator, 'p', None)
    ops = {OP_NAMES.get(word >> 24) for word in getattr(program, 'words', ())}

    def used(*names):
        return any(name in ops for name in names)

    math_used = getattr(translator, 'math_used', set())
    caps = getattr(translator, 'caps', set())
    features = {
        'TEXT': used('DRAW_TEXT', 'DRAW_VAR', 'DRAW_STRING', 'DRAW_SCORE',
                     'DRAW_SCORE_TEXT', 'SET_FONT', 'SET_TEXT_COLOR'),
        'SPAWN': 'SPAWN' in ops,
        'DESTROY': used('DESTROY', 'DESTROY_ENTITIES', 'DESTROY_ALL', 'CLEAR_SCENE'),
        'COLLISION': 'COLLISION' in ops,
        'RANDOM': used('RANDOM_PROP', 'RANDOM_SEED'),
        'ARRAYS': used('ARRAY_LOAD', 'ARRAY_STORE'),
        'MATH': 'MATH' in ops,
        'MATH_MIN': 'min' in math_used,
        'MATH_MAX': 'max' in math_used,
        'MATH_CLAMP': 'clamp' in math_used,
        'MATH_FLOOR': 'floor' in math_used,
        'MATH_CEIL': 'ceil' in math_used,
        'MATH_ABS': 'abs' in math_used,
        'MATH_LERP': 'lerp' in math_used,
        'STRINGS': 'strings' in caps,
        'SCRIPT_MAP': bool(getattr(translator, 'uses_script_map', False)),
        'MAP_OVERLAY': bool(getattr(translator, 'uses_map_overlay', False)),
        'MAP_SOLID': 'MAP_SOLID_AT' in ops,
        'MAP_SOLID_EDIT': 'MAP_SET_SOLID' in ops,
        'MAP_EVENTS': used('MAP_EVENT_SET', 'MAP_EVENT_GET', 'MAP_EVENT_AT', 'MAP_CLEAR_EVENTS'),
        'AUDIO': used('PLAY_SOUND', 'PLAY_MUSIC', 'STOP_SOUND_EFFECTS', 'STOP_MUSIC',
                      'STOP_SOUND_HANDLE', 'PAUSE_SOUND_HANDLE', 'STOP_MUSIC_HANDLE',
                      'PAUSE_MUSIC_HANDLE'),
        'FADE': used('SET_FADE_COLOR', 'FADE_IN', 'FADE_OUT'),
        'SAVE': used('SAVE_VAR', 'RESTORE_VAR'),
        'BACKGROUND': used('DRAW_BACKGROUND', 'DRAW_BACKGROUND_LAYER', 'CLEAR_BACKGROUND'),
        'SCROLL': used('START_SCROLL', 'STOP_SCROLL'),
        'RESOURCES': used('LOAD_RESOURCE', 'UNLOAD_RESOURCE', 'RESOURCE_READY'),
        'BENCHMARK': 'BENCHMARK_METRICS' in ops,
        'RENDER_MODE': used('SET_RENDER_MODE', 'RENDER_INFO'),
        'TILEMAP': used('SET_TILEMAP', 'CLEAR_TILEMAP'),
        'VIDEO': used('PLAY_VIDEO', 'PAUSE_VIDEO', 'STOP_VIDEO'),
        'WORLD_SPRITES': 'DRAW_SPRITE_WORLD' in ops,
        # The legacy platform level change respawns type-2 "coins"; like the
        # VM, never create an entity of a type the script does not declare.
        'LEGACY_COINS': program is None or (len(program.blueprints) > 2 and bool(program.blueprints[2][2])),
    }
    return ''.join(f'#define MACO_ENABLE_{name} {1 if enabled else 0}\n'
                   for name, enabled in features.items())


# Entity caps for the high-resource 32/64-bit native framebuffer ports.  The
# exporters size each game down to the slots it actually needs (up to these
# caps) so a small script does not reserve the full 100/200-slot pool.
HIGH_RES_ENTITY_CAPS = {
    'msdos': 100, 'wasm': 100, 'gamecube': 100, 'wii': 100,
    'nds': 100, '3ds': 100, 'psp': 100, 'xbox': 100,
    'portmaster': 200, 'switch': 200, 'ps2': 200, 'android': 200,
    'xbox360': 200, 'dreamcast': 200, 'n64': 200, 'loopy': 200, 'ps3': 200, 'vita': 200, 'pippin': 200,
}


def required_entity_slots(program, max_entities):
    """Entity slots needed by ``program`` at runtime, capped by the target."""
    translator = Translator(program, set(), max_entities)
    translator.split_events()
    return translator.required_entities(max_entities)


def required_array_cells(program):
    """Return the highest allocated cell plus one, or one for array-free C builds."""
    required = 0
    for _, _, kind, name, value in program.variables:
        if kind != VAR_INT_ARRAY:
            continue
        metadata = int(value)
        length = (metadata >> 16) & 0xffff
        base = metadata & 0xffff
        if length <= 0 or base + length > 4096:
            raise ValueError(f'native AOT: invalid array bounds for {name}')
        required = max(required, base + length)
    return max(1, required)


class Translator:
    """Translate a parsed program into C source for a runtime with ``maco_rt.h``.

    ``caps`` lists optional runtime features the target implements, e.g.
    ``{'text', 'tilemap', 'background', 'fade', 'save', 'audio', 'random'}``.
    """

    def __init__(self, program, caps, max_entities):
        self.p = program
        self.caps = set(caps)
        self.max_entities = max_entities
        self.array_cells = required_array_cells(program)
        self.regs = set()
        self.var_index = {}
        self.events = []
        self.used = set()
        self.math_used = set()
        self.writable = set()
        self.uses_script_map = False
        self.uses_map_overlay = False
        self.invalidating_functions = set()

    def require(self, cap, name, ip):
        if cap not in self.caps:
            raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')
        self.used.add(cap)

    def full_features(self):
        """High-resource framebuffer and 32/64-bit console targets share the desktop builtin set."""
        return ((self.p.port >= PORT_IDS['msdos']
                 and self.p.port not in (PORT_IDS['megaduck'], PORT_IDS['plus4'],
                                         PORT_IDS['oric'], PORT_IDS['x16'],
                                         PORT_IDS['dragon'], PORT_IDS['thomson'],
                                         PORT_IDS['uzebox'])) or
                self.p.port in (PORT_IDS['dreamcast'], PORT_IDS['saturn'],
                                PORT_IDS['n64'], PORT_IDS['neogeo']))

    def require_map(self, name, ip):
        if 'script_map' in self.caps or 'map_overlay' in self.caps:
            return
        if name == 'MAP_SOLID_AT' and (self.p.port <= PORT_IDS['ngpc'] or self.p.port >= PORT_IDS['msdos']):
            return
        raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')

    def res_index(self, ident, kind):
        for index, (asset_id, asset_kind, _) in enumerate(self.p.assets):
            if asset_id == ident and asset_kind == kind:
                return index
        return None

    def when_ready(self, ident, kind, call):
        # Undeclared IDs behave as ready, matching the VM.
        index = self.res_index(ident, kind)
        return call if index is None else f'if (maco_res[{index}]) {{ {call} }}'

    def writable_strings(self, include_assignments=False):
        """String variables that receive a value need RAM buffers.

        ``include_assignments`` is used on ports with the ``strings``
        capability so SET_STRING/COPY_VAR copy values instead of aliasing a
        previous buffer. Ports without that capability keep pointer assignment
        for literal fallbacks.
        """
        result = set()
        for word in self.p.words:
            name = OP_NAMES.get(word >> 24)
            a = (word >> 16) & 0x7f
            if name in ('STRING_SUB', 'STRING_TOSTR', 'STRING_SPLIT', 'STRING_FORMAT'):
                result.add(a)
            elif include_assignments and name == 'SET_STRING':
                result.add(a)
            elif include_assignments and name == 'COPY_VAR':
                if a < len(self.p.variables) and self.p.variables[a][2] == VAR_STRING:
                    result.add(a)
            elif (include_assignments and name == 'RESTORE_VAR' and self.p.port >= PORT_IDS['msdos']
                  and self.p.port not in (PORT_IDS['megaduck'], PORT_IDS['plus4'],
                                          PORT_IDS['oric'], PORT_IDS['x16'],
                                          PORT_IDS['dragon'], PORT_IDS['thomson'],
                                          PORT_IDS['uzebox'])):
                if a < len(self.p.variables) and self.p.variables[a][2] == VAR_STRING:
                    result.add(a)
        return result

    def string_operand(self, token, ip):
        if token & 0x80:
            ident = token & 0x7f
            if ident >= len(self.p.texts):
                raise ValueError(f'native AOT: invalid text source at instruction {ip}')
            return f'maco_text_{ident}'
        if token >= len(self.p.variables):
            raise ValueError(f'native AOT: invalid string variable at instruction {ip}')
        if self.p.variables[token][2] != VAR_STRING:
            raise ValueError(f'native AOT: source is not a string at instruction {ip}')
        return f'maco_s{token}'

    def managed(self):
        result = set()
        for word in self.p.words:
            if OP_NAMES.get(word >> 24) == 'LOAD_RESOURCE':
                index = self.res_index((word >> 16) & 255, (word >> 8) & 255)
                if index is not None:
                    result.add(index)
        return result

    def asset_ids(self, kind):
        return [ident for ident, t, _ in self.p.assets if t == kind]

    def split_events(self):
        p = self.p
        count = len(p.words)
        starts = {}
        if p.entry != 0xffff:
            if p.entry >= count:
                raise ValueError('native AOT: invalid WORLD address')
            starts[p.entry] = 'world'
        for i, (create, update, defined) in enumerate(p.blueprints):
            if not defined:
                continue
            for ip, prefix in ((create, 'create'), (update, 'update')):
                if ip == 0xffff:
                    continue
                if ip >= count or ip in starts:
                    raise ValueError('native AOT: invalid or shared event address')
                starts[ip] = f'{prefix}_{i}'
        self.functions = set()
        for word in p.words:
            if OP_NAMES.get(word >> 24) == 'CALL':
                target = word & 0xffff
                if target >= count or target in starts:
                    raise ValueError('native AOT: invalid function address')
                self.functions.add(target)
        starts.update({ip: f'function_{ip}' for ip in self.functions})
        positions = sorted(starts)
        if not positions:
            raise ValueError('native AOT: the program has no events')
        result = []
        for n, begin in enumerate(positions):
            end = positions[n + 1] if n + 1 < len(positions) else count
            result.append((starts[begin], begin, end))
        graph = {begin: {word & 0xffff for word in p.words[begin:end] if OP_NAMES.get(word >> 24) == 'CALL'} for _, begin, end in result}
        # Calls only need an entity-lifecycle guard when the callee (directly or
        # transitively) can spawn or destroy entities.  Pure helper functions
        # keep the caller's slot valid, so skipping the check saves a branch
        # and array lookup after every script call.
        invalidate_ops = {'DESTROY', 'DESTROY_ENTITIES', 'DESTROY_ALL', 'SPAWN'}
        invalidating = {begin for _, begin, end in result
                        if any(OP_NAMES.get(word >> 24) in invalidate_ops
                               for word in p.words[begin:end])}
        changed = True
        while changed:
            previous = set(invalidating)
            invalidating.update(ip for ip, calls in graph.items() if calls & invalidating)
            changed = previous != invalidating
        self.invalidating_functions = invalidating
        self_ops = {'GET_PROP', 'SET_PROP', 'SET_POSITION', 'MOVE_LEFT', 'MOVE_RIGHT', 'MOVE_BY_V0', 'DESTROY', 'COLLISION', 'RANDOM_PROP'}
        needs_self = {begin for _, begin, end in result if any(OP_NAMES.get(word >> 24) in self_ops for word in p.words[begin:end])}
        changed = True
        while changed:
            previous = set(needs_self)
            needs_self.update(ip for ip, calls in graph.items() if calls & needs_self)
            changed = previous != needs_self
        if p.entry in needs_self:
            raise ValueError('native AOT: WORLD calls code that requires an entity')
        def check(ip, stack):
            if ip in stack or len(stack) >= 8:
                raise ValueError('native AOT: recursive or excessively nested script function')
            for target in graph[ip]:
                check(target, stack + (ip,))
        for ip in graph:
            check(ip, ())
        self.event_ranges = result
        self.call_graph = graph
        return result

    def required_entities(self, max_entities):
        """Return the entity slots this script can need, capped by the target.

        Straight-line/acyclic spawns (including helper functions and ON_CREATE
        children) are sized exactly to their worst-case live population.  A
        spawn reachable from ON_UPDATE or from a loop can repeat without a
        static bound, so those scripts keep the full target budget.
        """
        cap = max(1, int(max_entities))
        if not hasattr(self, 'event_ranges'):
            self.split_events()
        p = self.p
        words = p.words
        ranges = self.event_ranges
        range_end = {begin: end for _name, begin, end in ranges}
        op_names = OP_NAMES

        direct_spawn = {}
        for _name, begin, end in ranges:
            direct_spawn[begin] = any(
                op_names.get(words[ip] >> 24) == 'SPAWN' for ip in range(begin, end))

        reaches_spawn = {begin for begin, has in direct_spawn.items() if has}
        changed = True
        while changed:
            changed = False
            for begin, calls in self.call_graph.items():
                if begin not in reaches_spawn and calls & reaches_spawn:
                    reaches_spawn.add(begin)
                    changed = True

        # Events that run every frame (or helpers they call) may spawn an
        # unbounded number of entities over the life of the game.
        for name, begin, _end in ranges:
            if name.startswith('update_') and begin in reaches_spawn:
                return cap

        class _RepeatableSpawn(Exception):
            pass

        active = set()
        costs = {}

        def eval_create(type_id):
            if type_id < 0 or type_id >= len(p.blueprints):
                return 0
            create, _update, defined = p.blueprints[type_id]
            if not defined or create == 0xffff:
                return 0
            return eval_range(create)

        def eval_range(begin):
            if begin in costs:
                return costs[begin]
            if begin in active:
                raise _RepeatableSpawn()
            active.add(begin)
            try:
                end = range_end[begin]
                nodes = {}
                reach = set()
                stack = [begin]
                while stack:
                    ip = stack.pop()
                    if ip in reach or not (begin <= ip < end):
                        continue
                    reach.add(ip)
                    word = words[ip]
                    name = op_names.get(word >> 24, '')
                    a = (word >> 16) & 0xFF
                    imm = word & 0xFFFF
                    succ = []
                    if name == 'JMP':
                        if begin <= imm < end:
                            succ.append(imm)
                    elif name == 'JMP_FALSE':
                        if ip + 1 < end:
                            succ.append(ip + 1)
                        if begin <= imm < end and imm not in succ:
                            succ.append(imm)
                    elif name in ('RET', 'DESTROY'):
                        pass
                    elif ip + 1 < end:
                        succ.append(ip + 1)
                    weight = 0
                    trigger = False
                    if name == 'SPAWN':
                        trigger = True
                        weight = 1 + eval_create(a)
                    elif name == 'CALL' and imm in reaches_spawn:
                        trigger = True
                        weight = eval_range(imm)
                    nodes[ip] = (succ, weight, trigger)
                    for target in succ:
                        if target in reach:
                            continue
                        stack.append(target)

                triggers = [ip for ip in reach if nodes[ip][2]]
                if not triggers:
                    costs[begin] = 0
                    return 0

                reverse = {ip: [] for ip in reach}
                for ip in reach:
                    for target in nodes[ip][0]:
                        if target in reverse:
                            reverse[target].append(ip)
                useful = set(triggers)
                stack = list(triggers)
                while stack:
                    ip = stack.pop()
                    for prev in reverse.get(ip, ()):
                        if prev not in useful:
                            useful.add(prev)
                            stack.append(prev)

                indegree = {ip: 0 for ip in useful}
                for ip in useful:
                    for target in nodes[ip][0]:
                        if target in useful:
                            indegree[target] += 1
                queue = [ip for ip, degree in indegree.items() if degree == 0]
                order = []
                while queue:
                    ip = queue.pop()
                    order.append(ip)
                    for target in nodes[ip][0]:
                        if target in useful:
                            indegree[target] -= 1
                            if indegree[target] == 0:
                                queue.append(target)
                if len(order) != len(useful):
                    raise _RepeatableSpawn()
                best = {}
                for ip in reversed(order):
                    tail = 0
                    for target in nodes[ip][0]:
                        if target in best and best[target] > tail:
                            tail = best[target]
                    best[ip] = nodes[ip][1] + tail
                cost = best.get(begin, 0)
                costs[begin] = cost
                return cost
            finally:
                active.discard(begin)

        try:
            total = eval_range(p.entry) if p.entry != 0xffff else 0
        except _RepeatableSpawn:
            return cap
        return min(cap, max(1, total))

    def translate(self):
        p = self.p
        self.writable = self.writable_strings('strings' in self.caps)
        for ident, scope, kind, name, _ in p.variables:
            if scope != 1:
                raise ValueError('native AOT: only global variables are supported')
            if kind not in (VAR_INT, VAR_LONG, VAR_FLOAT, VAR_DOUBLE, VAR_STRING, VAR_INT_ARRAY):
                raise ValueError(f'native AOT: variable {name} has an unsupported type')
        out = []
        for event, begin, end in self.split_events():
            out.append(self.translate_event(event, begin, end))
        self.event_names = sorted(name for name, _ in out if not name.startswith('function_'))
        self.function_names = sorted(name for name, _ in out if name.startswith('function_'))
        return out

    def translate_event(self, event, begin, end):
        p = self.p
        lines = [f'static void ev_{event}(uint8_t s) {{']
        targets = set()
        decoded = []
        for ip in range(begin, end):
            word = p.words[ip]
            op, a, b, c = word >> 24, (word >> 16) & 255, (word >> 8) & 255, word & 255
            imm = word & 0xffff
            name = OP_NAMES.get(op, f'opcode {op}')
            for reg_field in _REG_USE.get(name, ''):
                reg = {'a': a, 'b': b, 'c': c}[reg_field]
                if reg >= 16:
                    raise ValueError(f'native AOT: invalid register at instruction {ip}')
                self.regs.add(reg)
            if name in ('JMP', 'JMP_FALSE'):
                if not begin <= imm < end:
                    raise ValueError(f'native AOT: cross-event jump at instruction {ip}')
                targets.add(imm)
            decoded.append((ip, name, a, b, c, imm))
        if not decoded or decoded[-1][1] != 'RET':
            raise ValueError(f'native AOT: event {event} must end in RET')
        in_world = event == 'world'
        self.function_context = event.startswith('function_')
        has_self = not in_world
        self.guard_self = False
        constants = self.constant_registers(decoded, targets)
        rendered = [self.statement(ip, name, a, b, c, imm, has_self, constants[ip])
                    for ip, name, a, b, c, imm in decoded]
        rendered = self.forward_expressions(decoded, rendered, targets)
        self.eliminate_dead_registers(decoded, rendered)
        body = []
        dead = False
        for (ip, *_), text in zip(decoded, rendered):
            if ip in targets:
                body.append(f'L{ip}:')
                dead = False
            if text is None or text == ';' or dead:
                continue
            body.append('    ' + text)
            dead = text.startswith('goto ') or (text.endswith('return;') and 'if (' not in text)
        if body and body[-1].endswith(':'):
            body.append('    ;')
        ngpc_guard = self.p.port == PORT_IDS['ngpc']
        guard_assign = None
        if self.guard_self:
            guard_expr = ('s == MACO_NONE ? 0 : maco_gen[s]' if self.function_context
                          else 'maco_gen[s]')
            if ngpc_guard:
                # The NgpCraft TLCS compiler can lose a local across nested
                # calls and fail this guard, hiding script sprites. A static
                # local (events are non-recursive) keeps it in memory.
                lines.append('    static uint8_t g;')
                guard_assign = f'    g = {guard_expr};'
            else:
                lines.append(f'    uint8_t g = {guard_expr};')
        lut = self._fold_lookup_table(event, body) if (self.function_context and not self.guard_self) else None
        if lut is not None:
            lines.extend(lut)
            lines.append('}')
            return event, lines
        used = sorted({int(n) for text in rendered if text for n in re.findall(r'\br(\d+)\b', text)})
        if used:
            lines.append('    int16_t ' + ', '.join(f'r{n}' for n in used) + ';')
        if self.function_context or event == 'world':
            lines.append('    (void)s;')
        if guard_assign is not None:
            lines.append(guard_assign)
        lines += body
        lines.append('}')
        return event, lines

    def _fold_lookup_table(self, event, body):
        """Fold pure ``if (idx == k) { out = const; return; }`` functions into a ROM LUT.

        Valid C89/C99: ``static const int16_t`` is emitted before any statement,
        and out-of-range / sparse indices return the function's default value.
        Saves hundreds of bytes of CODE per lookup function on 8-bit ports.
        """
        stmts = [line.strip() for line in body if line.strip() and not line.strip().endswith(':')]
        if len(stmts) < 13:  # default + at least 4 entries * 3 stmts
            return None
        m_def = re.fullmatch(r'(maco_v\d+)\s*=\s*\((-?\d+)\);', stmts[0])
        if not m_def:
            return None
        out_var, default_val = m_def.group(1), int(m_def.group(2))
        rest = stmts[1:]
        if len(rest) % 3 == 1 and rest[-1] == 'return;':
            rest = rest[:-1]
        if len(rest) % 3 != 0:
            return None
        idx_var = None
        entries = {}
        for i in range(0, len(rest), 3):
            m_if = re.fullmatch(r'if \(!\(\((maco_v\d+)\) == \((-?\d+)\)\)\) goto L\d+;', rest[i])
            m_set = re.fullmatch(rf'{re.escape(out_var)}\s*=\s*\((-?\d+)\);', rest[i + 1])
            if not m_if or not m_set or rest[i + 2] != 'return;':
                return None
            cur_idx, key = m_if.group(1), int(m_if.group(2))
            if key < 0 or key >= 256:
                return None
            if idx_var is None:
                idx_var = cur_idx
            elif idx_var != cur_idx:
                return None
            entries.setdefault(key, int(m_set.group(1)))
        if len(entries) < 4:
            return None
        size = max(entries) + 1
        if len(entries) * 5 < size * 2:  # require >= 40% table density
            return None
        table = [entries.get(k, default_val) for k in range(size)]
        if any(v < -32768 or v > 32767 for v in table):
            return None
        vals = ', '.join(str(v) for v in table)
        lut_name = f'maco_lut_{event}'
        return [
            f'    static const int16_t {lut_name}[{size}] = {{{vals}}};',
            '    (void)s;',
            f'    {out_var} = ((uint16_t){idx_var} < {size}u) ? {lut_name}[{idx_var}] : {default_val};',
        ]

    def forward_expressions(self, decoded, rendered, targets):
        """Fold single-use register definitions into the next statement.

        Registers become C locals; a value computed for the very next
        instruction is inlined (for example ``if (!(maco_v1 == 2)) goto L``)
        so the target compiler sees whole expressions instead of temporaries.
        """
        count = len(decoded)
        index_of = {ip: k for k, (ip, *_) in enumerate(decoded)}
        reads, writes, succ = [], [], []
        for k, (ip, name, a, b, c, imm) in enumerate(decoded):
            fields = _REG_USE.get(name, '')
            regs = {'a': a, 'b': b, 'c': c}
            w = {a} if name in _WRITERS else set()
            r = {regs[f] for f in (fields[1:] if name in _WRITERS else fields)}
            if name == 'SET_FADE_COLOR':
                r = {a, b, c}
            if name == 'MATH':
                arity = 1 if b in (0, 1, 6, 7, 8) else 2 if b in (2, 3, 4) else 3
                r = {c + i for i in range(arity)}
            if name == 'START_SCROLL':
                r = {c, c + 1}
            if name in _MAP_OPS:
                r = {1, 2, 3, 4, 5}
            if name in ('STRING_SUB', 'STRING_FORMAT'):
                r.add(c + 1)
            if name == 'STRING_SPLIT':
                r.add(1)
            reads.append(r)
            writes.append(w)
            if name == 'RET' or (name == 'DESTROY'):
                succ.append([])
            elif name == 'JMP':
                succ.append([index_of[imm]])
            elif name == 'JMP_FALSE':
                succ.append([k + 1, index_of[imm]] if k + 1 < count else [index_of[imm]])
            else:
                succ.append([k + 1] if k + 1 < count else [])
        live_in = [set() for _ in range(count)]
        live_out = [set() for _ in range(count)]
        changed = True
        while changed:
            changed = False
            for k in range(count - 1, -1, -1):
                out = set().union(*(live_in[n] for n in succ[k])) if succ[k] else set()
                new_in = reads[k] | (out - writes[k])
                if out != live_out[k] or new_in != live_in[k]:
                    live_out[k], live_in[k] = out, new_in
                    changed = True
        result = list(rendered)
        for k in range(count - 1):
            ip, name = decoded[k][0], decoded[k][1]
            text = result[k]
            if name not in _PURE or text is None or decoded[k + 1][0] in targets:
                continue
            nxt = None
            reg = decoded[k][2]
            prefix = f'r{reg} = '
            if not text.startswith(prefix) or not text.endswith(';') or text.count(';') != 1:
                continue
            expression_regs = {int(n) for n in re.findall(r'\br(\d+)\b', text[len(prefix):])}
            j = k + 1
            while j < count and decoded[j][0] not in targets and result[j] is not None:
                if reg in reads[j]:
                    break
                if decoded[j][1] not in _PURE or reg in writes[j] or writes[j] & expression_regs:
                    j = count
                    break
                j += 1
            if j >= count or decoded[j][0] in targets or result[j] is None:
                continue
            if decoded[j][1] in ('ARRAY_LOAD', 'ARRAY_STORE'):
                continue
            nxt = result[j]
            if reg in live_out[j] and reg not in writes[j]:
                continue
            pattern = re.compile(rf'\br{reg}\b')
            head, tail = '', nxt
            if writes[j] and nxt.startswith(f'r{decoded[j][2]} = '):
                head, tail = nxt.split(' = ', 1)
                head += ' = '
            if len(pattern.findall(tail)) != 1:
                continue
            expression = '(' + text[len(prefix):-1] + ')'
            result[j] = head + pattern.sub(lambda _: expression, tail)
            result[k] = None
        return result

    def eliminate_dead_registers(self, decoded, rendered):
        """Drop pure register assignments whose value is never read.

        Constant propagation removes some register operands (for example the
        immediate shift count), leaving dead ``rN = k;`` assignments behind.
        """
        count = len(decoded)
        index_of = {ip: k for k, (ip, *_rest) in enumerate(decoded)}
        reads, writes, succ = [], [], []
        pure_assignment = [None] * count
        for k, (ip, name, a, b, c, imm) in enumerate(decoded):
            text = rendered[k]
            if text is None or text.strip() == ';':
                reads.append(set()); writes.append(set()); succ.append([k + 1] if k + 1 < count else [])
                continue
            stripped = text.strip()
            match = re.fullmatch(r'r(\d+) = (.*);', stripped)
            target = int(match.group(1)) if match else None
            body_rx = match.group(2) if match else text
            tokens = re.findall(r'\b[A-Za-z_][A-Za-z0-9_]*\b', body_rx)
            allowed = all(
                re.fullmatch(r'r\d+', token) or re.fullmatch(r'maco_v\d+', token)
                or token in ('int16_t', 'uint16_t', 'uint8_t', 'int', 'maco_res',
                             'maco_key_down', 'maco_key_pressed', 'maco_abs', 'maco_min',
                             'maco_max', 'maco_clamp', 'maco_floor', 'maco_ceil', 'maco_lerp',
                             'maco_array_load', 'maco_array_cells', 'maco_map_solid_at',
                             'maco_platform_level', 'plat_solid')
                or re.fullmatch(r'maco_p[0-5]', token)
                for token in tokens)
            if match and allowed and ';' not in body_rx:
                pure_assignment[k] = target
            write_set = {target} if target is not None else set()
            # Reads come from the RHS of a simple assignment or the whole
            # statement otherwise.  Do not strip ``rN =`` with a regex: that
            # also matches the ``==`` comparison operator in conditions such
            # as ``if (!(r0 == 1))`` and wrongly marks r0 as unread.
            read_set = {int(n) for n in re.findall(r'\br(\d+)\b', body_rx)}
            reads.append(read_set); writes.append(write_set)
            if name in ('RET', 'DESTROY'):
                succ.append([])
            elif name == 'JMP':
                succ.append([index_of[imm]])
            elif name == 'JMP_FALSE':
                succ.append([k + 1, index_of[imm]] if k + 1 < count else [index_of[imm]])
            else:
                succ.append([k + 1] if k + 1 < count else [])
        live_in = [set() for _ in range(count)]
        live_out = [set() for _ in range(count)]
        changed = True
        while changed:
            changed = False
            for k in range(count - 1, -1, -1):
                out = set().union(*(live_in[n] for n in succ[k])) if succ[k] else set()
                new_in = reads[k] | (out - writes[k])
                if out != live_out[k] or new_in != live_in[k]:
                    live_out[k], live_in[k] = out, new_in
                    changed = True
        for k in range(count):
            target = pure_assignment[k]
            if target is None or target in live_out[k]:
                continue
            match = re.fullmatch(r'r\d+ = (.*);', rendered[k].strip())
            if match and target in writes[k]:
                rendered[k] = None

    def constant_registers(self, decoded, targets):
        """Track constant integer registers inside straight-line blocks.

        The compiler emits ``LOADI rN, k`` immediately before variable-count
        shift and division instructions.  Without propagating ``k`` the
        generated C performs a generic 16-bit variable shift (a costly runtime
        loop on 8-bit CPUs) even for the common constant immediate case.
        Control-flow targets clear the state so loop joins stay conservative.
        """
        def signed16(value):
            value &= 0xffff
            return value - 0x10000 if value & 0x8000 else value

        state = {}
        result = {}
        for ip, name, a, b, c, imm in decoded:
            if ip in targets:
                state = {}
            result[ip] = dict(state)
            nxt = dict(state)
            if name == 'LOADI':
                nxt[a] = signed16(imm)
            elif name == 'MOV':
                if b in state:
                    nxt[a] = state[b]
                else:
                    nxt.pop(a, None)
            elif name in ('ADDI', 'SUBI'):
                if b in state:
                    delta = _s8(c) if name == 'ADDI' else -_s8(c)
                    nxt[a] = signed16(state[b] + delta)
                else:
                    nxt.pop(a, None)
            elif name in ('ADD', 'SUB', 'BIT_AND', 'BIT_OR', 'BIT_XOR', 'MUL'):
                if b in state and c in state:
                    x, y = state[b], state[c]
                    if name == 'ADD': value = x + y
                    elif name == 'SUB': value = x - y
                    elif name == 'BIT_AND': value = (x & 0xffff) & (y & 0xffff)
                    elif name == 'BIT_OR': value = (x & 0xffff) | (y & 0xffff)
                    elif name == 'BIT_XOR': value = (x & 0xffff) ^ (y & 0xffff)
                    else: value = x * y
                    nxt[a] = signed16(value)
                else:
                    nxt.pop(a, None)
            elif name in ('DIV', 'MOD'):
                if b in state and c in state and state[c] != 0:
                    x, y = state[b], state[c]
                    quot = abs(x) // abs(y)
                    if (x < 0) != (y < 0): quot = -quot
                    nxt[a] = signed16(quot if name == 'DIV' else x - quot * y)
                elif b in state and c in state and state[c] == 0:
                    nxt[a] = 0
                else:
                    nxt.pop(a, None)
            elif name in ('SHL', 'SHR'):
                if b in state and c in state:
                    count = state[c] & 0xffff
                    nxt[a] = 0 if count >= 16 else signed16(
                        ((state[b] & 0xffff) << count if name == 'SHL'
                         else (state[b] & 0xffff) >> count))
                else:
                    nxt.pop(a, None)
            elif name in _WRITERS:
                nxt.pop(a, None)
            if name in ('JMP', 'JMP_FALSE', 'RET', 'DESTROY'):
                nxt = {}
            state = nxt
        return result

    def array_bounds(self, index, ip):
        if index >= len(self.p.variables):
            raise ValueError(f'native AOT: invalid array at instruction {ip}')
        ident, scope, kind, name, value = self.p.variables[index]
        if kind != VAR_INT_ARRAY:
            raise ValueError(f'native AOT: variable {name} is not an array at instruction {ip}')
        metadata = int(value)
        length = (metadata >> 16) & 0xffff
        base = metadata & 0xffff
        if length <= 0 or base + length > 4096:
            raise ValueError(f'native AOT: invalid array bounds for {name}')
        return base, length

    def var_kind(self, index, ip):
        if index >= len(self.p.variables):
            raise ValueError(f'native AOT: invalid variable at instruction {ip}')
        return self.p.variables[index][2]

    def statement(self, ip, name, a, b, c, imm, has_self, constants=None):
        constants = constants or {}
        simm = _s16(imm)
        small = _s8(c)
        guard = 's != MACO_NONE && (!maco_active[s] || maco_gen[s] != g)' if self.function_context else '!maco_active[s] || maco_gen[s] != g'

        def need_self():
            if not has_self:
                raise ValueError(f'native AOT: {name} requires an entity at instruction {ip}')

        if name == 'NOP': return ';'
        if name == 'LOADI': return f'r{a} = {simm};'
        if name == 'MOV': return f'r{a} = r{b};'
        if name in ('ADD', 'SUB', 'BIT_AND', 'BIT_OR', 'BIT_XOR'):
            sym = {'ADD': '+', 'SUB': '-', 'BIT_AND': '&', 'BIT_OR': '|', 'BIT_XOR': '^'}[name]
            return f'r{a} = (int16_t)(r{b} {sym} r{c});'
        if name in ('ADDI', 'SUBI'):
            sym = '+' if name == 'ADDI' else '-'
            return f'r{a} = (int16_t)(r{b} {sym} ({small}));'
        if name == 'MUL':
            k = constants.get(c)
            if k is not None:
                return f'r{a} = (int16_t)(r{b} * ({k}));'
            return f'r{a} = (int16_t)(r{b} * r{c});'
        if name == 'DIV':
            k = constants.get(c)
            if k == 0: return f'r{a} = 0;'
            if k == 1: return f'r{a} = r{b};'
            if k is not None: return f'r{a} = (int16_t)(r{b} / ({k}));'
            return f'r{a} = r{c} ? (int16_t)(r{b} / r{c}) : 0;'
        if name == 'MOD':
            k = constants.get(c)
            if k == 0: return f'r{a} = 0;'
            if k == 1: return f'r{a} = 0;'
            if k is not None: return f'r{a} = (int16_t)(r{b} % ({k}));'
            return f'r{a} = r{c} ? (int16_t)(r{b} % r{c}) : 0;'
        if name in ('SHL', 'SHR'):
            sym = '<<' if name == 'SHL' else '>>'
            k = constants.get(c)
            if k is not None:
                count = k & 0xffff
                if count >= 16: return f'r{a} = 0;'
                if count == 0: return f'r{a} = r{b};'
                return f'r{a} = (int16_t)((uint16_t)r{b} {sym} ({count}));'
            return f'r{a} = ((uint16_t)r{c} < 16) ? (int16_t)((uint16_t)r{b} {sym} r{c}) : 0;'
        if name in ('CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE'):
            sym = {'CMP_LT': '<', 'CMP_GT': '>', 'CMP_EQ': '==', 'CMP_NE': '!=', 'CMP_LE': '<=', 'CMP_GE': '>='}[name]
            return f'r{a} = r{b} {sym} r{c};'
        if name == 'JMP': return f'goto L{imm};'
        if name == 'JMP_FALSE': return f'if (!r{a}) goto L{imm};'
        if name == 'RET': return 'return;'
        if name == 'CALL':
            if imm not in self.functions:
                raise ValueError(f'native AOT: invalid function call at {ip}')
            if has_self and imm in self.invalidating_functions:
                self.guard_self = True
                return f'ev_function_{imm}(s); if ({guard}) return;'
            return f'ev_function_{imm}(s);'
        if name == 'GET_PROP':
            need_self()
            if b >= 6: raise ValueError(f'native AOT: invalid property at {ip}')
            return f'r{a} = maco_p{b}[s];'
        if name == 'SET_PROP':
            need_self()
            if a >= 6: raise ValueError(f'native AOT: invalid property at {ip}')
            if a == 0: return f'maco_p0[s] = maco_clamp_x(r{b});'
            if a == 1: return f'maco_p1[s] = maco_clamp_y(r{b});'
            return f'maco_p{a}[s] = r{b};'
        if name == 'SET_POSITION':
            need_self()
            return f'maco_p0[s] = maco_clamp_x(r{b}); maco_p1[s] = maco_clamp_y(r{c});'
        if name in ('KEY_DOWN', 'KEY_PRESSED'):
            if b >= 12: return f'r{a} = 0;'
            fn = 'maco_key_down' if name == 'KEY_DOWN' else 'maco_key_pressed'
            return f'r{a} = {fn}({b});'
        if name in ('MOVE_LEFT', 'MOVE_RIGHT'):
            need_self()
            sym = '-' if name == 'MOVE_LEFT' else '+'
            return f'if (maco_key_down({b})) maco_p0[s] = maco_clamp_x(maco_p0[s] {sym} {small});' if b < 12 else ';'
        if name == 'MOVE_BY_V0':
            need_self()
            return 'maco_p0[s] = maco_clamp_x(maco_p0[s] + maco_p4[s]);'
        if name == 'SPAWN':
            if a >= 16 or not self.p.blueprints[a][2]:
                raise ValueError(f'native AOT: spawn of an undeclared entity at {ip}')
            if has_self:
                self.guard_self = True
                return f'maco_spawn({a}, r{b}, r{c}); if ({guard}) return;'
            return f'maco_spawn({a}, r{b}, r{c});'
        if name == 'DESTROY':
            need_self()
            return 'maco_active[s] = 0; return;'
        if name == 'DESTROY_ENTITIES':
            if has_self:
                return f'if (maco_destroy_type({a}, s)) return;'
            return f'(void)maco_destroy_type({a}, MACO_NONE);'
        if name == 'DESTROY_ALL':
            if self.function_context:
                return 'maco_destroy_all(); if (s != MACO_NONE) return;'
            return 'maco_destroy_all(); return;' if has_self else 'maco_destroy_all();'
        if name == 'COLLISION':
            need_self()
            if b >= 16: raise ValueError(f'native AOT: invalid entity at {ip}')
            return f'r{a} = maco_collision(s, {b});'
        if name == 'ARRAY_LOAD':
            base, length = self.array_bounds(b, ip)
            return f'r{a} = maco_array_load({base}, {length}, r{c});'
        if name == 'ARRAY_STORE':
            base, length = self.array_bounds(a, ip)
            return f'maco_array_store({base}, {length}, r{b}, r{c});'
        if name == 'LOAD_VAR':
            kind = self.var_kind(b, ip)
            if kind == VAR_STRING: return f'r{a} = 0;'
            return f'r{a} = maco_v{b};'
        if name == 'STORE_VAR':
            kind = self.var_kind(a, ip)
            if kind == VAR_STRING: return ';'
            return f'maco_v{a} = r{b};'
        if name == 'COPY_VAR':
            ka, kb = self.var_kind(a, ip), self.var_kind(b, ip)
            if ka != kb: return ';'
            if ka == VAR_STRING:
                if a in self.writable:
                    self.require('strings', name, ip)
                    return f'maco_str_copy(maco_s{a}, maco_s{b});'
                return f'maco_s{a} = maco_s{b};'
            return f'maco_v{a} = maco_v{b};'
        if name == 'SET_STRING':
            if self.var_kind(a, ip) != VAR_STRING: return ';'
            if b >= len(self.p.texts): raise ValueError(f'native AOT: invalid text at {ip}')
            if a in self.writable:
                self.require('strings', name, ip)
                return f'maco_str_copy(maco_s{a}, maco_text_{b});'
            return f'maco_s{a} = maco_text_{b};'
        if name == 'STRING_SUB':
            self.require('strings', name, ip)
            if c + 1 >= 16: raise ValueError(f'native AOT: invalid string registers at {ip}')
            if self.var_kind(a, ip) != VAR_STRING: return ';'
            return f'maco_str_sub(maco_s{a}, {self.string_operand(b, ip)}, r{c}, r{c + 1});'
        if name == 'STRING_LEN':
            self.require('strings', name, ip)
            return f'maco_v{a} = maco_str_len({self.string_operand(b, ip)});'
        if name == 'STRING_FIND':
            self.require('strings', name, ip)
            return f'maco_v{a} = maco_str_find({self.string_operand(b, ip)}, {self.string_operand(c, ip)});'
        if name == 'STRING_TONUM':
            self.require('strings', name, ip)
            return f'maco_v{a} = maco_str_tonum({self.string_operand(b, ip)});'
        if name == 'STRING_TOSTR':
            self.require('strings', name, ip)
            if self.var_kind(a, ip) != VAR_STRING: return ';'
            return f'maco_str_tostr(maco_s{a}, r{c});'
        if name == 'STRING_SPLIT':
            self.require('strings', name, ip)
            if self.var_kind(a, ip) != VAR_STRING: return ';'
            return (f'maco_str_split(maco_s{a}, {self.string_operand(b, ip)}, '
                    f'{self.string_operand(c, ip)}, r1);')
        if name == 'STRING_FORMAT':
            self.require('strings', name, ip)
            if c + 1 >= 16: raise ValueError(f'native AOT: invalid string registers at {ip}')
            destination = a & 0x7f
            if self.var_kind(destination, ip) != VAR_STRING: return ';'
            second = f'r{c + 1}' if (a & 0x80) else '0'
            return (f'maco_str_format(maco_s{destination}, {self.string_operand(b, ip)}, '
                    f'r{c}, {second}, {1 if a & 0x80 else 0});')
        if name == 'DRAW_SPRITE':
            return f'maco_draw_sprite((uint8_t)r{a}, r{b}, r{c}, 0);'
        if name == 'DRAW_SPRITE_WORLD':
            return f'maco_draw_sprite_world((uint8_t)r{a}, r{b}, r{c}, 0);'
        if name in ('DRAW_TEXT', 'DRAW_VAR'):
            self.require('text', name, ip)
            if name == 'DRAW_TEXT':
                if a >= len(self.p.texts): raise ValueError(f'native AOT: invalid text at {ip}')
                return f'maco_draw_text(maco_text_{a}, r{b}, r{c});'
            kind = self.var_kind(a, ip)
            if kind == VAR_STRING: return f'maco_draw_text(maco_s{a}, r{b}, r{c});'
            return f'maco_draw_int(maco_v{a}, r{b}, r{c});'
        if name in ('SET_FONT', 'SET_TEXT_COLOR'):
            if name == 'SET_FONT' and self.full_features():
                return f'maco_set_font({a});'
            return ';'
        if name in ('SAVE_VAR', 'RESTORE_VAR'):
            kind = self.var_kind(a, ip)
            if 'save' not in self.caps:
                return ';'  # Persistence falls back to the RAM value on this console.
            if kind == VAR_STRING:
                if not self.full_features():
                    return ';'
                self.require('strings', name, ip)
                fn = 'maco_save_string' if name == 'SAVE_VAR' else 'maco_restore_string'
                return f'{fn}({a}, maco_s{a});'
            self.used.add('save')
            fn = 'maco_save_var' if name == 'SAVE_VAR' else 'maco_restore_var'
            return f'{fn}({a}, &maco_v{a});'
        if name in ('PLAY_SOUND', 'PLAY_MUSIC'):
            if 'audio' not in self.caps: return ';'
            self.used.add('audio')
            call = f'maco_play_sound({a});' if name == 'PLAY_SOUND' else f'maco_play_music({a});'
            return self.when_ready(a, ASSET_SOUND if name == 'PLAY_SOUND' else ASSET_MUSIC, call)
        if name in ('PLAY_SOUND_HANDLE', 'PLAY_MUSIC_HANDLE'):
            if not self.full_features():
                raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')
            if 'audio' not in self.caps: return ';'
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            self.used.add('audio')
            sound = name == 'PLAY_SOUND_HANDLE'
            call = (f'maco_v{a} = maco_play_sound_handle({b});' if sound else
                    f'maco_v{a} = maco_play_music_handle({b});')
            return self.when_ready(b, ASSET_SOUND if sound else ASSET_MUSIC, call)
        if name in ('STOP_SOUND_HANDLE', 'PAUSE_SOUND_HANDLE', 'STOP_MUSIC_HANDLE', 'PAUSE_MUSIC_HANDLE'):
            if not self.full_features():
                raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')
            if 'audio' not in self.caps: return ';'
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            self.used.add('audio')
            function = {'STOP_SOUND_HANDLE': 'maco_stop_sound_handle',
                        'PAUSE_SOUND_HANDLE': 'maco_pause_sound_handle',
                        'STOP_MUSIC_HANDLE': 'maco_stop_music_handle',
                        'PAUSE_MUSIC_HANDLE': 'maco_pause_music_handle'}[name]
            return f'{function}(maco_v{a});'
        if name == 'STOP_MUSIC':
            return 'maco_stop_music();' if 'audio' in self.caps else ';'
        if name == 'STOP_SOUND_EFFECTS':
            return 'maco_stop_sound_effects();' if 'audio' in self.caps else ';'
        if name in ('PLAY_VIDEO', 'PAUSE_VIDEO', 'STOP_VIDEO'):
            self.require('video', name, ip)
            if name == 'STOP_VIDEO' and a == 0:
                return 'maco_stop_video(0);'
            if self.res_index(a, ASSET_VIDEO) is None:
                raise ValueError(f'native AOT: undeclared video asset id {a} at {ip}')
            if name == 'PLAY_VIDEO':
                return self.when_ready(a, ASSET_VIDEO, f'maco_play_video({a}, {1 if b else 0});')
            function = {'PAUSE_VIDEO': 'maco_pause_video',
                        'STOP_VIDEO': 'maco_stop_video'}[name]
            return self.when_ready(a, ASSET_VIDEO, f'{function}({a});')
        if name == 'BENCHMARK_METRICS':
            if (self.var_kind(a, ip) == VAR_STRING or self.var_kind(b, ip) == VAR_STRING or
                    self.var_kind(c, ip) == VAR_STRING):
                return ';'
            if self.full_features():
                return (f'maco_benchmark_tick(); maco_v{a} = maco_benchmark_fps(); '
                        f'maco_v{b} = (int16_t)maco_active_count(); '
                        f'maco_v{c} = (int16_t)maco_drawn_sprites;')
            return (f'maco_v{a} = 60; maco_v{b} = (int16_t)maco_active_count(); '
                    f'maco_v{c} = (int16_t)maco_drawn_sprites;')
        if name == 'RENDER_INFO':
            if self.var_kind(a, ip) == VAR_STRING:
                return ';'
            if b == 3:  # RENDER_INFO_FREE_ENTITIES: free_entities()
                return f'maco_v{a} = (int16_t)(MACO_MAX_ENTITIES - maco_active_count());'
            if not self.full_features():
                if b == 0:
                    return f'maco_v{a} = MACO_MAX_ENTITIES;'
                if b == 1:
                    return f'maco_v{a} = (int16_t)maco_culled_sprites;'
                return f'maco_v{a} = 0;'
            if b == 0:
                return f'maco_v{a} = (int16_t)maco_sprite_limit();'
            if b == 1:
                return f'maco_v{a} = (int16_t)maco_culled_sprites;'
            if b == 2:
                return f'maco_v{a} = maco_render_mode();'
            return ';'
        if name == 'SET_RENDER_MODE':
            return f'maco_set_render_mode(r{a});' if self.full_features() else ';'
        if name == 'DRAW_BACKGROUND':
            self.require('background', name, ip)
            # Keep the public runtime field in sync for platform layers and
            # tests that inspect the single-layer selection.
            return f'maco_background_id = {a}; maco_draw_background({a}, 0);'
        if name == 'DRAW_BACKGROUND_LAYER':
            self.require('background', name, ip)
            return f'maco_draw_background({a}, {b});'
        if name == 'CLEAR_BACKGROUND':
            return 'maco_clear_background();'
        if name == 'SET_FADE_COLOR':
            return f'maco_set_fade_color(r{a}, r{b}, r{c});' if 'fade' in self.caps else ';'
        if name in ('FADE_IN', 'FADE_OUT'):
            if 'fade' not in self.caps: return ';'
            return f'maco_fade({1 if name == "FADE_IN" else 0}, {imm});'
        if name == 'CLEAR_SCENE':
            return 'maco_clear_scene(s);' if has_self else 'maco_clear_scene(MACO_NONE);'
        if name == 'SET_TILEMAP':
            self.require('tilemap', name, ip)
            maps = self.asset_ids(ASSET_TILED)
            if a not in maps: raise ValueError(f'native AOT: undeclared tilemap at {ip}')
            return self.when_ready(a, ASSET_TILED, f'maco_set_tilemap({maps.index(a)});')
        if name == 'CLEAR_TILEMAP':
            return 'maco_tilemap_enabled = 0; maco_platform_level = 0;'
        if name in ('LOAD_RESOURCE', 'UNLOAD_RESOURCE'):
            # Assets are linked into ROM; only the script-visible state changes.
            index = self.res_index(a, b)
            if index is None: return ';'
            if name == 'LOAD_RESOURCE': return f'maco_load_resource({index});'
            return f'maco_unload_resource({index});'
        if name == 'RESOURCE_READY':
            index = self.res_index(c, b)
            return f'r{a} = maco_res[{index}];' if index is not None else f'r{a} = 0;'
        if name == 'RANDOM_PROP':
            need_self()
            if a >= 6: raise ValueError(f'native AOT: invalid property at {ip}')
            return f'maco_p{a}[s] = maco_random_range(r{b}, r{c});'
        if name == 'RANDOM_SEED':
            return f'maco_random_seed(r{a});'
        if name == 'SET_MODE':
            if 'mode' not in self.caps:
                return ';'
            self.used.add('mode')
            return f'maco_set_mode(r{a}, r{b});'
        if name == 'MATH':
            functions = {0: ('sin', 1), 1: ('cos', 1), 2: ('atan2', 2), 3: ('min', 2),
                         4: ('max', 2), 5: ('clamp', 3), 6: ('floor', 1), 7: ('ceil', 1),
                         8: ('abs', 1), 9: ('lerp', 3)}
            if b not in functions:
                raise ValueError(f'native AOT: invalid math function at instruction {ip}')
            fn, arity = functions[b]
            if c + arity > 16:
                raise ValueError(f'native AOT: invalid math registers at instruction {ip}')
            self.math_used.add(fn)
            args = ', '.join(f'r{c + i}' for i in range(arity))
            return f'r{a} = maco_{fn}({args});'
        if name == 'DRAW_STRING':
            if self.var_kind(a, ip) != VAR_STRING:
                return ';'
            self.require('text', name, ip)
            return f'maco_draw_text(maco_s{a}, r{b}, r{c});'
        if name == 'START_SCROLL':
            if not self.full_features():
                raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')
            if a == ASSET_SPRITE:
                sprites = self.asset_ids(ASSET_SPRITE)
                if b not in sprites:
                    raise ValueError(f'native AOT: start_scroll references an undeclared sprite at {ip}')
                source = b
            elif a == ASSET_TILED:
                maps = self.asset_ids(ASSET_TILED)
                if b not in maps:
                    raise ValueError(f'native AOT: start_scroll references an undeclared tilemap at {ip}')
                source = maps.index(b)
            else:
                raise ValueError(f'native AOT: start_scroll requires a sprite or tiled asset at {ip}')
            if c + 1 >= 16:
                raise ValueError(f'native AOT: invalid scroll speed registers at {ip}')
            return f'maco_start_scroll({a}, {source}, r{c}, r{c + 1});'
        if name == 'STOP_SCROLL':
            if not self.full_features():
                raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')
            return 'maco_stop_scroll();'
        if name == 'MAP_CREATE':
            self.require('script_map', name, ip)
            return 'maco_map_create(r1, r2, r3);'
        if name == 'MAP_GENERATE':
            self.require('script_map', name, ip)
            return 'maco_map_generate(r1, r2, r3, r4, r5);'
        if name == 'MAP_FILL':
            self.require('script_map', name, ip)
            return 'maco_map_fill(r1);'
        if name == 'MAP_SET':
            self.require_map(name, ip)
            return 'maco_map_set(r1, r2, r3);'
        if name == 'MAP_SET_SOLID':
            self.require_map(name, ip)
            return 'maco_map_set_solid(r1, r2, r3);'
        if name == 'MAP_GET':
            self.require_map(name, ip)
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            return f'maco_v{a} = maco_map_get(r1, r2);'
        if name == 'MAP_INFO':
            self.require_map(name, ip)
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            return f'maco_v{a} = maco_map_info({b});'
        if name == 'MAP_EVENT_SET':
            self.require_map(name, ip)
            return 'maco_map_event_set(r1, r2, r3);'
        if name == 'MAP_EVENT_GET':
            self.require_map(name, ip)
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            return f'maco_v{a} = maco_map_event_get(r1, r2);'
        if name == 'MAP_EVENT_AT':
            self.require_map(name, ip)
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            return f'maco_v{a} = maco_map_event_at(r1, r2);'
        if name == 'MAP_SOLID_AT':
            self.require_map(name, ip)
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            if (self.p.port == PORT_IDS['nes'] and not self.uses_map_overlay
                    and not self.uses_script_map):
                return f'maco_v{a} = plat_solid(maco_platform_level, r1, r2);'
            return f'maco_v{a} = maco_map_solid_at(r1, r2);'
        if name == 'MAP_ENABLE':
            self.require_map(name, ip)
            return 'maco_map_enable();'
        if name == 'MAP_DISABLE':
            self.require_map(name, ip)
            return 'maco_map_disable();'
        if name == 'MAP_CLEAR_EVENTS':
            self.require_map(name, ip)
            return 'maco_map_clear_events();'
        if name == 'SET_VIDEO_MODE':
            return f'maco_set_video_mode(r{a});'
        if name == 'SET_LAYER_SCROLL':
            return f'maco_set_layer_scroll(r{a}, r{b}, r{c});'
        if name == 'SET_LAYER_AFFINE':
            return 'maco_set_layer_affine(r1, r2, r3, r4, r5, r6);'
        if name == 'SET_HDMA_EFFECT':
            return f'maco_set_hdma_effect(r{a}, r{b}, r{c});'
        if name == 'DRAW_SPRITE_EX':
            return 'maco_draw_sprite_ex(r1, r2, r3, r4, r5, r6, r7, r8);'
        if name == 'SET_BLEND':
            return f'maco_set_blend(r{a}, r{b});'
        if name == 'SET_MOSAIC':
            return f'maco_set_mosaic(r{a});'
        if name == 'SET_WINDOW':
            return 'maco_set_window(r1, r2, r3, r4);'
        if name == 'SET_REVERB':
            return f'maco_set_reverb(r{a});'
        if name == 'SET_AUDIO_PAN':
            return f'maco_set_audio_pan(r{a}, r{b});'
        if name == 'PLATFORM_PHYSICS':
            # Native AOT always runs platform_physics() from maco_core.c.
            return ';'
        if name == 'MODE7_OPTIONS':
            return f'maco_mode7_set_options(r{a}, r{b}, r{c});'
        if name == 'MODE7_HORIZON':
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            return f'maco_v{a} = maco_mode7_horizon();'
        if name == 'MODE7_PROJECT':
            return 'maco_mode7_project(r1, r2, &r3, &r4, &r5, &r6);'
        if name == 'MODE7_UNPROJECT':
            return 'maco_mode7_unproject(r1, r2, &r3, &r4);'
        if name == 'FRAME_DELTA':
            if self.var_kind(a, ip) not in (VAR_INT, VAR_LONG): return ';'
            return f'maco_v{a} = maco_frame_delta();'
        if name == 'MODE7_SUBPX':
            return f'maco_mode7_subpx(r{a}, r{b});'
        raise ValueError(f'native AOT: {name} at instruction {ip} is not supported on this console')


_SIN_LUT = (
    '0, 17, 35, 52, 70, 87, 105, 122, 139, 156, 174, 191, 208, 225, 242, 259, '
    '276, 292, 309, 326, 342, 358, 375, 391, 407, 423, 438, 454, 469, 485, 500, '
    '515, 530, 545, 559, 574, 588, 602, 616, 629, 643, 656, 669, 682, 695, 707, '
    '719, 731, 743, 755, 766, 777, 788, 799, 809, 819, 829, 839, 848, 857, 866, '
    '875, 883, 891, 899, 906, 914, 921, 927, 934, 940, 946, 951, 956, 961, 966, '
    '970, 974, 978, 982, 985, 988, 990, 993, 995, 996, 998, 999, 999, 1000, 1000'
)
_ATAN_LUT = '0, 3, 6, 9, 11, 14, 17, 19, 22, 24, 27, 29, 31, 33, 35, 37, 39, 40, 42, 44, 45'


def trig_lut_source(math_used):
    """Emit trig LUTs only into games that actually call sin/cos/atan2.

    Keeping the tables in the generated translation unit means a console ROM
    without trigonometry pays no ROM bytes and no extra code. When present,
    the table lookup replaces floating-point/libm calls on 8/16-bit CPUs.
    """
    lines = []
    if 'sin' in math_used or 'cos' in math_used:
        lines += [
            '/* 0..90 degree sine LUT (x1000), emitted because the script uses sin/cos. */',
            'static const int16_t maco_sin_table[91] = {' + _SIN_LUT + '};',
            'static int16_t maco_sin(int16_t degrees) {',
            '    int d = degrees % 360;',
            '    if (d < 0) d += 360;',
            '    if (d <= 90) return maco_sin_table[d];',
            '    if (d <= 180) return maco_sin_table[180 - d];',
            '    if (d <= 270) return (int16_t)-maco_sin_table[d - 180];',
            '    return (int16_t)-maco_sin_table[360 - d];',
            '}',
        ]
    if 'cos' in math_used:
        lines += [
            'static int16_t maco_cos(int16_t degrees) {',
            '    return maco_sin((int16_t)(degrees + 90));',
            '}',
        ]
    if 'atan2' in math_used:
        lines += [
            '/* 0..45 degree atan LUT for ratios 0..1000 (step 50), emitted for atan2. */',
            'static const uint8_t maco_atan_table[21] = {' + _ATAN_LUT + '};',
            'static int16_t maco_atan2(int16_t y, int16_t x) {',
            '    int ax = x < 0 ? -x : x, ay = y < 0 ? -y : y;',
            '    int index, angle;',
            '    if (!ax && !ay) return 0;',
            '    /* Scale both operands below 256 so every product fits 16 bits. */',
            '    while (ax > 255 || ay > 255) { ax >>= 1; ay >>= 1; }',
            '    if (!ax) return (int16_t)(y < 0 ? -90 : 90);',
            '    if (ax >= ay) {',
            '        index = ((ay * 100) / ax + 2) / 5;',
            '        if (index > 20) index = 20;',
            '        angle = maco_atan_table[index];',
            '    } else {',
            '        index = ((ax * 100) / ay + 2) / 5;',
            '        if (index > 20) index = 20;',
            '        angle = 90 - maco_atan_table[index];',
            '    }',
            '    if (x < 0) angle = 180 - angle;',
            '    if (y < 0) angle = -angle;',
            '    return (int16_t)angle;',
            '}',
        ]
    if lines:
        lines.append('')
    return lines


def generate(data, port, caps, max_entities, extra_header='', max_array_cells=4096,
             event_segments=False):
    """Return (C source, Program, translator) for ``port``.

    ``max_array_cells`` is the target's hard storage budget. The runtime can
    then reserve only the cells declared by this game rather than a fixed pool.

    ``event_segments`` emits each event as an exported function in its own
    ``E_<event>`` code segment and dispatches through ``maco_thunk_<event>``.
    Script functions stay in the default (fixed) code segment so events in any
    bank can call them directly; the caller must still provide the event thunks
    and map the event segments to code banks.
    """
    program = parse_pcode(data)
    if program.port != PORT_IDS[port]:
        raise ValueError('native AOT: intermediate target does not match selected port')
    uses_map = program_uses_script_map(program)
    uses_generate = program_uses_map_generate(program)
    if uses_map and port not in SCRIPT_MAP_PORTS and port not in MAP_OVERLAY_PORTS:
        raise ValueError(f'native AOT: {port} does not support scripted tilemaps in this runtime')
    if uses_map and port in MAP_OVERLAY_PORTS and uses_generate:
        raise ValueError(f'native AOT: {port} supports map edits on a preloaded Tiled map, but not map_generate/map_create')
    required_cells = required_array_cells(program)
    if required_cells > max_array_cells:
        raise ValueError(f'native AOT: arrays require {required_cells} cells, but {port} supports '
                         f'at most {max_array_cells}')
    tr = Translator(program, caps, max_entities)
    if uses_map and port == 'gba' and not uses_generate:
        # GBA supports in-place map_set patches on preloaded Tiled maps.
        tr.caps.add('map_overlay')
        tr.uses_map_overlay = True
    elif uses_map and port in SCRIPT_MAP_PORTS:
        tr.caps.add('script_map')
        tr.uses_script_map = True
    elif uses_map and port in MAP_OVERLAY_PORTS:
        tr.caps.add('map_overlay')
        tr.uses_map_overlay = True
    events = tr.translate()
    tr.entity_limit = max_entities
    tr.entity_slots = tr.required_entities(max_entities)
    tr.max_entities = tr.entity_slots
    names = {name for name, _ in events}
    function_names = {name for name in names if name.startswith('function_')}
    lines = ['/* Generated by tools/native_aot.py: native C, no P-code interpreter. */',
             '#include "maco_rt.h"', extra_header, '']
    lines += trig_lut_source(tr.math_used)
    string_inits = []
    # WonderSwan's segmented model keeps read-only strings in a far segment;
    # declare them explicitly so passing them to the text API is type-correct.
    far = '__far ' if port == 'wswan' else ''
    for ident, _, kind, name, value in program.variables:
        if kind == VAR_STRING:
            text = value.replace('\\', '\\\\').replace('"', '\\"')
            lines.append(f'static const char {far}maco_str_{ident}[] = "{text}"; /* {name} */')
            if ident in tr.writable:
                lines.append(f'static char maco_sbuf_{ident}[MACO_STRING_MAX];')
                lines.append(f'char *maco_s{ident};')
                string_inits.append(f'    maco_s{ident} = maco_sbuf_{ident};')
                string_inits.append(f'    maco_str_copy(maco_sbuf_{ident}, maco_str_{ident});')
            else:
                lines.append(f'const char {far}*maco_s{ident};')
                string_inits.append(f'    maco_s{ident} = maco_str_{ident};')
        elif kind == VAR_INT_ARRAY:
            continue
        elif kind in (VAR_INT, VAR_LONG):
            v = (int(value) + 32768) % 65536 - 32768
            lines.append(f'int16_t maco_v{ident} = {v}; /* {name} */')
        else:
            v = (int(round(value * 100)) + 32768) % 65536 - 32768
            lines.append(f'int16_t maco_v{ident} = {v}; /* {name} (x100) */')
    if port == 'nes':
        # Text literals are read-only. NROM/data-only MMC3 builds keep them in
        # the fixed RODATA window; code-banked builds move them to the always
        # mapped GAMEDATA window so the fixed bank keeps room for resident code.
        lines += ['#ifdef MACO_NES_CODE_BANKING',
                  '#pragma rodata-name(push, "GAMEDATA")',
                  '#else',
                  '#pragma rodata-name(push, "RODATA")',
                  '#endif']
    for index, (_, text) in enumerate(program.texts):
        safe = text.replace('\\', '\\\\').replace('"', '\\"')
        lines.append(f'static const char {far}maco_text_{index}[] = "{safe}";')
    if port == 'nes':
        lines.append('#pragma rodata-name(pop)')
    managed = tr.managed()
    res = [0 if i in managed else 1 for i in range(len(program.assets))] or [1]
    lines.append(f'uint8_t maco_res[{len(res)}] = {{{", ".join(map(str, res))}}};')
    lines.append(f'const uint8_t maco_res_init[{len(res)}] = {{{", ".join(map(str, res))}}};')
    lines.append(f'const uint8_t maco_asset_count = {len(program.assets)};')
    asset_ids = [asset_id for asset_id, _, _ in program.assets] or [0]
    asset_types = [kind for _, kind, _ in program.assets] or [0]
    lines.append(f'const uint8_t maco_asset_ids[{len(asset_ids)}] = {{' +
                 ', '.join(map(str, asset_ids)) + '};')
    lines.append(f'const uint8_t maco_asset_types[{len(asset_types)}] = {{' +
                 ', '.join(map(str, asset_types)) + '};')
    sprites = {ident: i for i, (ident, kind, _) in reversed(list(enumerate(program.assets))) if kind == ASSET_SPRITE}
    top = max(sprites, default=0)
    lines.append(f'const uint8_t maco_sprite_res[{top + 1}] = {{' +
                 ', '.join(str(sprites[i] + 1 if i in sprites else 0) for i in range(top + 1)) + '};')
    lines.append(f'const uint8_t maco_sprite_max = {top};')
    maps = [i for i, (_, kind, _) in enumerate(program.assets) if kind == ASSET_TILED] or [0]
    lines.append(f'const uint8_t maco_map_res[{len(maps)}] = {{{", ".join(map(str, maps))}}};')
    declaration = '' if event_segments else 'static '
    lines += [f'{declaration}void ev_{name}(uint8_t s);' for name in sorted(names)]
    if event_segments:
        lines += [f'void maco_thunk_{name}(uint8_t s);' for name in sorted(names - function_names)]
    for name, body in events:
        if event_segments:
            body = list(body)
            body[0] = body[0].replace('static void ev_', 'void ev_', 1)
            if name not in function_names:
                body = [f'#pragma code-name(push, "E_{name}")'] + body + ['#pragma code-name(pop)']
        lines += body
    call = 'maco_thunk_' if event_segments else 'ev_'
    lines += ['void maco_event_create(uint8_t s) {', '    switch (maco_type[s]) {']
    lines += [f'    case {i}: {call}create_{i}(s); break;' for i in range(16) if f'create_{i}' in names]
    lines += ['    default: break;', '    }', '}']
    lines += ['void maco_event_update(uint8_t s) {', '    switch (maco_type[s]) {']
    lines += [f'    case {i}: {call}update_{i}(s); break;' for i in range(16) if f'update_{i}' in names]
    lines += ['    default: break;', '    }', '}']
    # Pointer initializers are assigned at run time; some console compilers
    # cannot relocate address constants in initialized data.
    # Consoles without a C startup (for example Neo Geo Pocket) do not copy
    # initialised data from ROM.  Re-apply every scalar/string initializer and
    # the resource map explicitly before the world script runs.
    init_lines = ['void maco_init_vars(void) {', '    uint16_t i;',
                  '    for (i = 0; i < maco_asset_count; ++i) maco_res[i] = maco_res_init[i];']
    init_lines += string_inits
    for ident, _, kind, name, value in program.variables:
        if kind in (VAR_INT, VAR_LONG):
            v = (int(value) + 32768) % 65536 - 32768
            init_lines.append(f'    maco_v{ident} = {v};')
        elif kind in (VAR_FLOAT, VAR_DOUBLE):
            v = (int(round(value * 100)) + 32768) % 65536 - 32768
            init_lines.append(f'    maco_v{ident} = {v};')
    init_lines += ['}']
    lines.append('#ifndef MACO_NO_INIT_VARS')
    lines += init_lines
    lines.append('#endif')
    lines += ['void maco_event_world(void) {'] + [f'    {call}world(MACO_NONE);' if 'world' in names else '', '}']
    # HUD entries are compiled into a fixed draw list.
    lines += ['void maco_draw_hud(void) {']
    for kind, ident, x, y in program.hud:
        if kind == 1 and ident < len(program.texts):
            lines.append(f'    maco_draw_text(maco_text_{ident}, {x}, {y});')
        elif kind == 2 and ident < len(program.variables):
            vk = program.variables[ident][2]
            lines.append(f'    maco_draw_text(maco_s{ident}, {x}, {y});' if vk == VAR_STRING
                         else f'    maco_draw_int(maco_v{ident}, {x}, {y});')
        elif kind == 3 and ident < len(program.variables):
            lines.append(f'    maco_draw_text(maco_s{ident}, {x}, {y});')
    lines += ['}', '']
    return '\n'.join(lines), program, tr
