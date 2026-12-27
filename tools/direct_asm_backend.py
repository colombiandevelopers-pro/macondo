#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Direct P-code -> native assembly backend for Channel F (F8) and Odyssey 2 (8048).

This backend does not embed a bytecode interpreter.  It analyses the AOT
P-code produced by macoc, assigns every entity / variable / temporary to a
fixed static RAM location (zero software stack), folds constants, and emits
native assembly executed by the target CPU.  The generated source is assembled
with naken_asm (``.f8`` / ``.8048``).

The implementation is deliberately restricted to the P-code operations used
by the Macondo example programs.  Unsupported operations fail the build with
an explicit diagnostic instead of silently changing game semantics.
"""
from __future__ import annotations

import math
import struct
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import native_aot
from native_aot import (ASSET_FONT, ASSET_MUSIC, ASSET_SOUND, ASSET_SPRITE,
                        ASSET_TILED, ASSET_TILE, OP_NAMES, PORT_IDS,
                        VAR_DOUBLE, VAR_FLOAT, VAR_INT, VAR_INT_ARRAY,
                        VAR_LONG, VAR_STRING, Translator, parse_pcode)

# Macondo key bits used by the compiler/examples.
KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_FIRE, KEY_B, KEY_ENTER = 0, 1, 2, 3, 4, 5, 6


def _s8(v: int) -> int:
    v &= 0xFF
    return v - 256 if v >= 128 else v


def _s16(v: int) -> int:
    v &= 0xFFFF
    return v - 65536 if v >= 32768 else v


def _wrap16(v: int) -> int:
    return _s16(v & 0xFFFF)


def _decode(word: int):
    op, a, b, c = word >> 24, (word >> 16) & 255, (word >> 8) & 255, word & 255
    imm = word & 0xFFFF
    return OP_NAMES.get(op, f'opcode {op}'), a, b, c, imm, _s16(imm)


def _strings(program):
    return [text for _, text in program.texts]


def _sprite_style(path: str, asset_id: int) -> int:
    p = path.lower().replace('\\', '/')
    name = p.rsplit('/', 1)[-1]
    if 'gem' in name:
        return 2
    if 'star' in name:
        return 3
    if 'coin' in name:
        return 4
    if 'arrow' in name:
        return 5
    if 'orb' in name or 'coin' in name:
        return 6
    if 'enemy' in name or 'blob' in name or 'slime' in name:
        return 7 if 'enemy' in name else 6
    if 'player' in name or 'hero' in name:
        return 1
    if 'spark' in name or 'flip' in name:
        return 5
    # Deterministic fallback by id.
    return 1 + (asset_id % 7)


class BaseDirectCompiler:
    def __init__(self, pcode_bytes: bytes, port: str):
        self.port = port
        self.program = parse_pcode(pcode_bytes)
        if self.program.port != PORT_IDS[port]:
            raise ValueError('direct ASM backend: P-code target does not match selected port')
        self.caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
                     'background', 'script_map', 'mode'}
        self.translator = Translator(self.program, self.caps, 32)
        self.events = self.translator.split_events()
        self.event_map = {begin: (name, begin, end) for name, begin, end in self.events}
        self.functions = {}
        for name, begin, end in self.events:
            if name.startswith('function_'):
                self.functions[begin] = (name, begin, end)
        self.event_by_name = {name: (begin, end) for name, begin, end in self.events}
        self.ops_by_event = {}
        self.targets_by_event = {}
        for name, begin, end in self.events:
            self.ops_by_event[name] = {ip: _decode(self.program.words[ip]) for ip in range(begin, end)}
            targets = set()
            for ip in range(begin, end):
                op, a, b, c, imm, simm = self.ops_by_event[name][ip]
                if op in ('JMP', 'JMP_FALSE'):
                    if not begin <= imm < end:
                        raise ValueError(f'native AOT: cross-event jump at instruction {ip}')
                    targets.add(imm)
            self.targets_by_event[name] = targets
        self.texts = _strings(self.program)
        self._analyze_features()
        self._analyze_capacities()
        self._analyze_variables()
        self._analyze_graphs()
        self._analyze_dynamic_regs()
        self._analyze_draw_sites()

    # ------------------------------------------------------------------
    # Feature analysis
    # ------------------------------------------------------------------
    def _analyze_features(self):
        ops = set()
        for word in self.program.words:
            ops.add(OP_NAMES.get(word >> 24, '?'))
        self.features = {
            'tilemap': 'SET_TILEMAP' in ops,
            'random': any(op in ops for op in ('RANDOM_PROP', 'RANDOM_SEED')),
            'text': any(op in ops for op in ('DRAW_TEXT', 'DRAW_VAR', 'DRAW_STRING')),
            'collision': 'COLLISION' in ops,
            'destroy': any(op in ops for op in ('DESTROY', 'DESTROY_ENTITIES', 'CLEAR_SCENE', 'DESTROY_ALL')),
            'spawn': 'SPAWN' in ops,
            'audio': any(op in ops for op in ('PLAY_SOUND', 'PLAY_MUSIC')),
        }
        allowed = {
            'NOP', 'LOADI', 'MOV', 'ADD', 'SUB', 'ADDI', 'SUBI', 'MUL', 'DIV', 'MOD',
            'BIT_AND', 'BIT_OR', 'BIT_XOR', 'SHL', 'SHR', 'CMP_LT', 'CMP_GT', 'CMP_EQ',
            'CMP_NE', 'CMP_LE', 'CMP_GE', 'JMP', 'JMP_FALSE', 'RET', 'CALL', 'GET_PROP',
            'SET_PROP', 'SET_POSITION', 'KEY_DOWN', 'KEY_PRESSED', 'SPAWN', 'DESTROY',
            'DESTROY_ENTITIES', 'DESTROY_ALL', 'CLEAR_SCENE', 'COLLISION', 'LOAD_VAR',
            'STORE_VAR', 'COPY_VAR', 'SAVE_VAR', 'RESTORE_VAR', 'PLAY_SOUND', 'PLAY_MUSIC',
            'STOP_SOUND_EFFECTS', 'STOP_MUSIC', 'LOAD_RESOURCE', 'UNLOAD_RESOURCE',
            'DRAW_TEXT', 'DRAW_VAR', 'DRAW_STRING', 'DRAW_SPRITE', 'DRAW_SPRITE_WORLD', 'SET_TILEMAP',
            'CLEAR_TILEMAP', 'SET_FADE_COLOR', 'FADE_IN', 'FADE_OUT', 'SET_FONT',
            'SET_TEXT_COLOR', 'MATH', 'RANDOM_PROP', 'RANDOM_SEED', 'SET_MODE',
            'SET_RENDER_MODE', 'DRAW_BACKGROUND', 'DRAW_BACKGROUND_LAYER', 'CLEAR_BACKGROUND',
            'STOP_SCROLL', 'START_SCROLL',
        }
        # MAP_* needs explicit validation; not used by the three reference games.
        map_ops = {op for op in ops if op.startswith('MAP_')}
        if map_ops:
            raise ValueError(f'direct ASM backend: unsupported map operations {sorted(map_ops)}')
        unsupported = {op for op in ops if op not in allowed and not op.startswith('opcode ')}
        if unsupported:
            raise ValueError(f'direct ASM backend: unsupported P-code operations {sorted(unsupported)}')

    # ------------------------------------------------------------------
    # Spawn capacities (static CFG dataflow over SPAWN / destroy effects)
    # ------------------------------------------------------------------
    def _analyze_capacities(self):
        defined_types = [i for i, (_c, _u, d) in enumerate(self.program.blueprints) if d]
        max_spawn = {i: 0 for i in range(16)}
        any_spawn = set()
        for name, begin, end in self.events:
            ops = self.ops_by_event[name]
            targets = self.targets_by_event[name]
            if begin == end:
                continue
            # Check DAG (all jumps forward) to allow precise forward max dataflow.
            acyclic = True
            for ip in range(begin, end):
                op, a, b, c, imm, simm = ops[ip]
                if op in ('JMP', 'JMP_FALSE') and targets and imm <= ip and op == 'JMP_FALSE':
                    acyclic = False
                if op == 'JMP' and imm <= ip:
                    acyclic = False
            incoming = {begin: tuple([0] * 16)}
            work = [begin]
            if not acyclic:
                # Conservative fallback: count all spawns in this event.
                counts = [0] * 16
                for ip in range(begin, end):
                    op = ops[ip][0]
                    if op == 'SPAWN':
                        counts[ops[ip][1]] += 1
                    elif op == 'DESTROY_ENTITIES':
                        counts[ops[ip][1]] = 0
                    elif op == 'CLEAR_SCENE':
                        counts = [0] * 16
                for t, v in enumerate(counts):
                    max_spawn[t] = max(max_spawn[t], v)
                continue
            order = []
            seen = set()
            stack = [begin]
            while stack:
                ip = stack.pop()
                if ip in seen:
                    continue
                seen.add(ip)
                order.append(ip)
                if ip in ops:
                    op, a, b, c, imm, simm = ops[ip]
                    succ = []
                    if op in ('RET',):
                        succ = []
                    elif op == 'JMP':
                        succ = [imm]
                    elif op == 'JMP_FALSE':
                        succ = [imm] + ([ip + 1] if ip + 1 < end else [])
                    elif op == 'DESTROY':
                        succ = [ip + 1] if ip + 1 < end else []
                    else:
                        succ = [ip + 1] if ip + 1 < end else []
                    for s in succ:
                        if s not in incoming:
                            incoming[s] = tuple([0] * 16)
                            stack.append(s)
            payload = {begin: tuple([0] * 16)}
            # relax elementwise max until stable (works for DAG/loops conservatively)
            for _ in range(64):
                changed = False
                for ip in range(begin, end):
                    if ip not in payload and ip not in incoming:
                        continue
                    state = list(payload.get(ip, (0,) * 16))
                    op, a, b, c, imm, simm = ops[ip]
                    out = list(state)
                    if op == 'SPAWN':
                        out[a & 15] += 1
                        any_spawn.add(a & 15)
                    elif op == 'DESTROY_ENTITIES':
                        out[a & 15] = 0
                    elif op == 'CLEAR_SCENE':
                        out = [0] * 16
                    succ = []
                    if op == 'JMP':
                        succ = [imm]
                    elif op == 'JMP_FALSE':
                        succ = [imm] + ([ip + 1] if ip + 1 < end else [])
                    elif op in ('RET',):
                        succ = []
                    else:
                        succ = [ip + 1] if ip + 1 < end else []
                    for s in succ:
                        if s not in ops:
                            continue
                        old = list(payload.get(s, incoming.get(s, (0,) * 16)))
                        new = [max(x, y) for x, y in zip(old, out)]
                        if tuple(new) != tuple(payload.get(s, ())):
                            payload[s] = tuple(new)
                            changed = True
                    for t in range(16):
                        max_spawn[t] = max(max_spawn[t], out[t])
                if not changed:
                    break
        self.capacities = {}
        for t in range(16):
            if max_spawn[t] > 0:
                self.capacities[t] = max_spawn[t]
            elif t in defined_types and any_spawn and max_spawn[t] == 0:
                # Blueprint defined and possibly spawned but only on paths we
                # could not see: keep one slot to stay honest.
                self.capacities[t] = 0
        # Ensure a blueprint that is spawned has at least one slot; informational
        # runtime spawn of unknown type remains a no-op.
        for t in any_spawn:
            self.capacities[t] = max(1, self.capacities.get(t, 0))
        # Slots ordered by blueprint type.
        self.slot_ranges = {}
        self.slot_types = []
        slot = 0
        for t in sorted(self.capacities):
            cap = self.capacities[t]
            self.slot_ranges[t] = (slot, slot + cap)
            self.slot_types.extend([t] * cap)
            slot += cap
        self.slot_count = slot
        if self.slot_count == 0:
            # Programs without entities still get one dummy slot so indexing
            # helpers remain safe if a stray self instruction exists.
            self.slot_count = 1
            self.slot_types = [0]
        if self.slot_count > 16:
            raise ValueError(f'direct ASM backend: {self.slot_count} static entity slots exceed the 16-slot budget')
        self.slot_base = {t: self.slot_ranges[t][0] for t in self.slot_ranges}

    # ------------------------------------------------------------------
    # Global variable storage planning
    # ------------------------------------------------------------------
    def _analyze_variables(self):
        p = self.program
        ops_used = set()
        store_modes = defaultdict(list)
        load_users = defaultdict(list)
        for name, begin, end in self.events:
            ops = self.ops_by_event[name]
            labels = self.targets_by_event[name]
            env = {}
            for ip in range(begin, end):
                if ip in labels:
                    env.clear()
                op, a, b, c, imm, simm = ops[ip]
                if op == 'LOADI':
                    env[a] = simm
                elif op == 'MOV':
                    if b in env:
                        env[a] = env[b]
                    else:
                        env.pop(a, None)
                elif op in ('ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'BIT_AND', 'BIT_OR', 'BIT_XOR',
                            'SHL', 'SHR', 'CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE',
                            'CMP_GE', 'ADDI', 'SUBI'):
                    env.pop(a, None)
                elif op in ('GET_PROP', 'GET_PROP', 'KEY_DOWN', 'KEY_PRESSED', 'COLLISION',
                            'LOAD_VAR', 'ARRAY_LOAD', 'RESOURCE_READY', 'MATH'):
                    env.pop(a, None)
                elif op == 'STORE_VAR':
                    if a < len(p.variables):
                        kind = p.variables[a][2]
                        if kind != VAR_STRING:
                            if b in env:
                                store_modes[a].append(('const', env[b]))
                            else:
                                store_modes[a].append(('dyn', None))
                elif op == 'SAVE_VAR' or op == 'RESTORE_VAR':
                    pass
                elif op in ('RET', 'DESTROY'):
                    env.clear()
                elif op == 'CALL' or op == 'CLEAR_SCENE':
                    env.clear()
        self.var_specs = {}
        self.var_order = []
        packed_cursor = 0
        flags_count = 0
        specs = {}
        for ident, scope, kind, name, init in p.variables:
            if kind in (VAR_STRING,):
                specs[ident] = {'kind': 'string', 'name': name}
                continue
            if kind not in (VAR_INT, VAR_LONG, VAR_FLOAT, VAR_DOUBLE, VAR_INT_ARRAY):
                raise ValueError(f'direct ASM backend: unsupported variable type for {name}')
            if kind == VAR_INT_ARRAY:
                # Arrays are not exercised by the reference games.
                raise ValueError(f'direct ASM backend: script array {name} is unsupported')
            modes = store_modes.get(ident, [])
            all_const = bool(modes) and all(m[0] == 'const' for m in modes)
            maxv = max([m[1] for m in modes if m[0] == 'const'], default=0)
            if all_const and 0 <= min([m[1] for m in modes], default=0) and maxv <= 3:
                bits = max(1, (maxv + 1).bit_length() - 1) if maxv else 1
                # values 0..maxv need ceil(log2(maxv+1)) bits
                bits = max(1, int(math.ceil(math.log2(maxv + 1)))) if maxv > 0 else 1
                specs[ident] = {'kind': 'packed', 'name': name, 'bits': bits,
                                'initial': int(init) if isinstance(init, (int, float)) else 0}
            else:
                specs[ident] = {'kind': 'word', 'name': name, 'bytes': 2,
                                'initial': int(init) if isinstance(init, (int, float)) else 0}
        # Group packed variables into flag bytes.
        flag_byte = 0
        used_bits = 0
        packed_bytes = 0
        packed_layout = []
        for ident, spec in specs.items():
            if spec['kind'] != 'packed':
                continue
            bits = spec['bits']
            if used_bits + bits > 8:
                packed_bytes += 1
                flag_byte += 1
                used_bits = 0
            spec['byte_index'] = flag_byte
            spec['shift'] = used_bits
            used_bits += bits
            spec['mask'] = (1 << bits) - 1
            packed_layout.append(ident)
        if used_bits or any(s['kind'] == 'packed' for s in specs.values()):
            packed_bytes = max(1, flag_byte + 1) if any(s['kind'] == 'packed' for s in specs.values()) else 0
        # Count required bytes for packed flags.
        if any(s['kind'] == 'packed' for s in specs.values()):
            max_byte = max(s['byte_index'] for s in specs.values() if s['kind'] == 'packed')
            packed_bytes = max_byte + 1
        self.var_specs = specs
        self.packed_var_count = packed_bytes
        self.packed_vars = packed_layout
        # Decide initial values (all reference variables start at 0/small).
        self.var_order = [ident for ident in specs if specs[ident]['kind'] in ('word', 'packed')]

    # ------------------------------------------------------------------
    # Graph values and sprite style remapping
    # ------------------------------------------------------------------
    def _analyze_graphs(self):
        # Collect constant values assigned to property 2.  Dynamic props are not
        # used by the reference games; graph 0 means hidden.
        graph_values = set()
        for name, begin, end in self.events:
            ops = self.ops_by_event[name]
            labels = self.targets_by_event[name]
            env = {}
            for ip in range(begin, end):
                if ip in labels:
                    env.clear()
                op, a, b, c, imm, simm = ops[ip]
                if op == 'LOADI':
                    env[a] = simm
                elif op == 'MOV':
                    if b in env:
                        env[a] = env[b]
                    else:
                        env.pop(a, None)
                elif op in ('ADD', 'SUB', 'ADDI', 'SUBI', 'MUL', 'DIV', 'MOD', 'BIT_AND',
                            'BIT_OR', 'BIT_XOR', 'SHL', 'SHR', 'CMP_LT', 'CMP_GT',
                            'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE', 'GET_PROP', 'LOAD_VAR',
                            'KEY_DOWN', 'KEY_PRESSED', 'COLLISION', 'MATH', 'RANDOM_PROP'):
                    env.pop(a, None)
                elif op == 'SET_PROP' and a == 2:
                    if b in env:
                        graph_values.add(env[b])
                elif op == 'SET_PROP' and a == 2:
                    pass
            env.clear()
        graph_values.discard(0)
        graph_values = sorted(v for v in graph_values if isinstance(v, int))
        if len(graph_values) > 14:
            raise ValueError(f'direct ASM backend: {len(graph_values)} distinct sprite graphs exceed 14')
        # Dense code 0 = hidden, 1..N = real graphs, 15 = pending-create marker.
        self.graph_map = {0: 0}
        for i, val in enumerate(graph_values, 1):
            self.graph_map[val] = i
        asset_by_id = {}
        for ident, kind, path in self.program.assets:
            if kind == ASSET_SPRITE:
                asset_by_id.setdefault(ident, path)
        self.graph_styles = {0: 0}
        for i, val in enumerate(graph_values, 1):
            path = asset_by_id.get(val, '')
            self.graph_styles[i] = _sprite_style(path, val)
        self.graph_count = len(graph_values) + 1

    # ------------------------------------------------------------------
    # Dynamic P-code register analysis
    # ------------------------------------------------------------------
    def _analyze_dynamic_regs(self):
        """Find P-code registers that can hold a dynamic (non-constant) value.

        Mirrors the linear constant tracker used by the code generator: labels
        clear the known-constant state, pure arithmetic is folded when both
        operands are known, and side-effecting instructions mark operands that
        are not known constants.
        """
        dyn = set()

        def pure_eval(op, b, c, vb, vc):
            try:
                if op == 'ADD': v = vb + vc
                elif op == 'SUB': v = vb - vc
                elif op == 'MUL': v = vb * vc
                elif op == 'DIV':
                    if vc == 0: return 0
                    q = abs(vb) // abs(vc)
                    v = -q if (vb < 0) != (vc < 0) else q
                elif op == 'MOD':
                    if vc == 0: return 0
                    q = abs(vb) // abs(vc)
                    q = -q if (vb < 0) != (vc < 0) else q
                    v = vb - q * vc
                elif op == 'BIT_AND': v = (vb & 0xFFFF) & (vc & 0xFFFF)
                elif op == 'BIT_OR': v = (vb & 0xFFFF) | (vc & 0xFFFF)
                elif op == 'BIT_XOR': v = (vb & 0xFFFF) ^ (vc & 0xFFFF)
                elif op == 'SHL': v = 0 if (vc & 0xFFFF) >= 16 else ((vb & 0xFFFF) << (vc & 0xFFFF))
                elif op == 'SHR': v = 0 if (vc & 0xFFFF) >= 16 else ((vb & 0xFFFF) >> (vc & 0xFFFF))
                elif op == 'CMP_LT': v = int(vb < vc)
                elif op == 'CMP_GT': v = int(vb > vc)
                elif op == 'CMP_EQ': v = int(vb == vc)
                elif op == 'CMP_NE': v = int(vb != vc)
                elif op == 'CMP_LE': v = int(vb <= vc)
                elif op == 'CMP_GE': v = int(vb >= vc)
                else: return None
                return _wrap16(v)
            except Exception:
                return None

        def eval_math(fn, args):
            try:
                vals = []
                for a in args:
                    if a is None:
                        return None
                    vals.append(a)
                if fn == 0 or fn == 1:
                    deg = vals[0] % 360
                    deg = 90 if fn == 1 else deg
                    table = [0, 17, 35, 52, 70, 87, 105, 122, 139, 156, 174, 191, 208, 225, 242, 259,
                             276, 292, 309, 326, 342, 358, 375, 391, 407, 423, 438, 454, 469, 485, 500,
                             515, 530, 545, 559, 574, 588, 602, 616, 629, 643, 656, 669, 682, 695, 707,
                             719, 731, 743, 755, 766, 777, 788, 799, 809, 819, 829, 839, 848, 857, 866,
                             875, 883, 891, 899, 906, 914, 921, 927, 934, 940, 946, 951, 956, 961, 966,
                             970, 974, 978, 982, 985, 988, 990, 993, 995, 996, 998, 999, 999, 1000, 1000]
                    if fn == 1:
                        # cos(x) = sin(x+90)
                        d = (vals[0] + 90) % 360
                    else:
                        d = deg
                    if d <= 90: return table[d]
                    if d <= 180: return table[180 - d]
                    if d <= 270: return -table[d - 180]
                    return -table[360 - d]
                if fn == 3: return min(vals[0], vals[1])
                if fn == 4: return max(vals[0], vals[1])
                if fn == 5: return min(max(vals[0], vals[1]), vals[2])
                if fn == 8: return -vals[0] if vals[0] < 0 else vals[0]
            except Exception:
                return None
            return None

        def mark(op, rs, env):
            for r in rs:
                if r not in env:
                    dyn.add(r)

        def scan_event(name, begin, end):
            ops = self.ops_by_event[name]
            labels = self.targets_by_event[name]
            env = {}
            for ip in range(begin, end):
                if ip in labels:
                    env.clear()
                op, a, b, c, imm, simm = ops[ip]
                if op == 'NOP':
                    pass
                elif op == 'LOADI':
                    env[a] = simm
                elif op == 'MOV':
                    if b in env:
                        env[a] = env[b]
                    else:
                        dyn.add(b); dyn.add(a); env.pop(a, None)
                elif op in ('ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'BIT_AND', 'BIT_OR',
                            'BIT_XOR', 'SHL', 'SHR', 'CMP_LT', 'CMP_GT', 'CMP_EQ',
                            'CMP_NE', 'CMP_LE', 'CMP_GE'):
                    if b in env and c in env:
                        v = pure_eval(op, b, c, env[b], env[c])
                        if v is None:
                            dyn.update((b, c, a)); env.pop(a, None)
                        else:
                            env[a] = v
                    else:
                        mark(op, (b, c, a), env); env.pop(a, None)
                elif op in ('ADDI', 'SUBI'):
                    if b in env:
                        delta = _s8(c) if op == 'ADDI' else -_s8(c)
                        env[a] = _wrap16(env[b] + delta)
                    else:
                        dyn.update((b, a)); env.pop(a, None)
                elif op == 'MATH':
                    arity = 1 if b in (0, 1, 6, 7, 8) else 2 if b in (2, 3, 4) else 3
                    args = [env.get(c + i) for i in range(arity)]
                    v = eval_math(b, args)
                    if v is None:
                        for i in range(arity):
                            if c + i not in env: dyn.add(c + i)
                        dyn.add(a); env.pop(a, None)
                    else:
                        env[a] = _wrap16(v)
                elif op == 'JMP_FALSE':
                    if a not in env:
                        dyn.add(a)
                elif op == 'JMP':
                    env.clear()
                elif op == 'RET':
                    env.clear()
                elif op == 'CALL':
                    env.clear()
                elif op == 'GET_PROP':
                    env.pop(a, None); dyn.add(a)
                elif op in ('KEY_DOWN', 'KEY_PRESSED', 'COLLISION', 'LOAD_VAR'):
                    env.pop(a, None); dyn.add(a)
                elif op == 'SET_PROP':
                    if b not in env:
                        dyn.add(b)
                elif op == 'SET_POSITION':
                    mark(op, (b, c), env)
                elif op == 'SPAWN':
                    mark(op, (b, c), env)
                elif op == 'STORE_VAR':
                    if b not in env:
                        dyn.add(b)
                elif op == 'DRAW_TEXT':
                    mark(op, (b, c), env)
                elif op == 'DRAW_VAR':
                    mark(op, (b, c), env)
                elif op == 'DRAW_STRING':
                    mark(op, (b, c), env)
                elif op == 'CLEAR_SCENE':
                    env.clear()
                elif op == 'DESTROY':
                    env.clear()
                elif op == 'DESTROY_ENTITIES':
                    pass
                elif op == 'RANDOM_PROP':
                    mark(op, (b, c), env)

        for name, begin, end in self.events:
            scan_event(name, begin, end)
        self.dynamic_regs = sorted(r for r in dyn if r < 16)

    def _analyze_draw_sites(self):
        # F8 draws text immediately during events; O2 uses masks/sites later.
        pass

    # ------------------------------------------------------------------
    # Names
    # ------------------------------------------------------------------
    _SIN_LUT = (0, 17, 35, 52, 70, 87, 105, 122, 139, 156, 174, 191, 208, 225, 242, 259,
                276, 292, 309, 326, 342, 358, 375, 391, 407, 423, 438, 454, 469, 485, 500,
                515, 530, 545, 559, 574, 588, 602, 616, 629, 643, 656, 669, 682, 695, 707,
                719, 731, 743, 755, 766, 777, 788, 799, 809, 819, 829, 839, 848, 857, 866,
                875, 883, 891, 899, 906, 914, 921, 927, 934, 940, 946, 951, 956, 961, 966,
                970, 974, 978, 982, 985, 988, 990, 993, 995, 996, 998, 999, 999, 1000, 1000)

    def _fold_pure(self, op, vb, vc):
        try:
            if op == 'ADD': v = vb + vc
            elif op == 'SUB': v = vb - vc
            elif op == 'MUL': v = vb * vc
            elif op == 'DIV':
                if vc == 0: return 0
                q = abs(vb) // abs(vc)
                v = -q if (vb < 0) != (vc < 0) else q
            elif op == 'MOD':
                if vc == 0: return 0
                q = abs(vb) // abs(vc)
                q = -q if (vb < 0) != (vc < 0) else q
                v = vb - q * vc
            elif op == 'BIT_AND': v = (vb & 0xFFFF) & (vc & 0xFFFF)
            elif op == 'BIT_OR': v = (vb & 0xFFFF) | (vc & 0xFFFF)
            elif op == 'BIT_XOR': v = (vb & 0xFFFF) ^ (vc & 0xFFFF)
            elif op == 'SHL': v = 0 if (vc & 0xFFFF) >= 16 else ((vb & 0xFFFF) << (vc & 0xFFFF))
            elif op == 'SHR': v = 0 if (vc & 0xFFFF) >= 16 else ((vb & 0xFFFF) >> (vc & 0xFFFF))
            elif op == 'CMP_LT': v = int(vb < vc)
            elif op == 'CMP_GT': v = int(vb > vc)
            elif op == 'CMP_EQ': v = int(vb == vc)
            elif op == 'CMP_NE': v = int(vb != vc)
            elif op == 'CMP_LE': v = int(vb <= vc)
            elif op == 'CMP_GE': v = int(vb >= vc)
            else: raise ValueError(f'unsupported pure op {op}')
            return _wrap16(v)
        except Exception as e:
            if isinstance(e, ValueError):
                raise
            raise ValueError(f'cannot fold {op}') from e

    def _eval_math_static(self, fn, args):
        if any(a is None for a in args):
            return None
        vals = list(args)
        if fn in (0, 1):
            d = (vals[0] + (90 if fn == 1 else 0)) % 360
            table = self._SIN_LUT
            if d <= 90: return table[d]
            if d <= 180: return table[180 - d]
            if d <= 270: return -table[d - 180]
            return -table[360 - d]
        if fn == 3:
            return min(vals[0], vals[1])
        if fn == 4:
            return max(vals[0], vals[1])
        if fn == 5:
            return min(max(vals[0], vals[1]), vals[2])
        if fn == 8:
            return -vals[0] if vals[0] < 0 else vals[0]
        if fn == 6:
            return (vals[0] // 100) * 100 if vals[0] >= 0 else -((-vals[0] + 99) // 100) * 100 * -1
        return None

    def event_self_type(self, name: str):
        if name.startswith('create_') or name.startswith('update_'):
            try:
                return int(name.split('_', 1)[1])
            except ValueError:
                return None
        return None

# ============================================================================
# Fairchild Channel F (F8 / 3850) direct backend
# ============================================================================

class F8Compiler(BaseDirectCompiler):
    """Direct P-code -> naken_asm .f8 assembly for the Channel F."""

    W, H = 128, 64

    def __init__(self, pcode_bytes: bytes):
        super().__init__(pcode_bytes, 'channelf')
        self._layout()
        self.lines: List[str] = []
        self.label_counter = 0
        self.used_calls = set()
        self.used_key_bits = set()

    # ------------------------------------------------------------------
    # Static memory plan: 64 bytes of scratchpad, zero software stack.
    #   r0..r5   leaf-helper scratch
    #   r6..r11  up to three 16-bit P-code temporaries (lo,hi)
    #   r12,r13  K (event return address PC1)
    #   r14,r15  Q helper scratch
    #   16..63   persistent game state (entities, variables, active mask...)
    # ------------------------------------------------------------------
    def _layout(self):
        dyn = self.dynamic_regs
        self.temp_map = {}
        direct_pairs = [(6, 7), (8, 9), (10, 11)]
        spill_cursor = 16
        for i, reg in enumerate(dyn[:3]):
            self.temp_map[reg] = ('direct', direct_pairs[i][0], direct_pairs[i][1])
        for reg in dyn[3:]:
            if spill_cursor + 2 > 64:
                raise ValueError('Channel F F8 scratchpad overflow allocating temporaries')
            self.temp_map[reg] = ('ram', spill_cursor, spill_cursor + 1)
            spill_cursor += 2
        self.direct_temp_used = len(dyn[:3])
        cursor = spill_cursor
        blocks = {}

        def alloc(name, size):
            nonlocal cursor
            if cursor + size > 64:
                raise ValueError(
                    f'Channel F F8 scratchpad overflow: need {size} more bytes for {name} '
                    f'(static state exceeds 64 B scratchpad)')
            blocks[name] = cursor
            cursor += size
            return blocks[name]

        # Entity records are contiguous 4-byte blocks (x,y,attrs,b3).
        alloc('entities', 4 * self.slot_count)
        self.addr = blocks
        self.var_addrs = {}
        for ident in self.var_order:
            spec = self.var_specs[ident]
            if spec['kind'] == 'word':
                self.var_addrs[ident] = alloc(f'var_{ident}', 2)
            else:
                self.var_addrs[ident] = None
        if self.packed_var_count:
            packed_base = alloc('packed', self.packed_var_count)
            for ident in self.packed_vars:
                self.var_addrs[ident] = packed_base + self.var_specs[ident]['byte_index']
        alloc('active', max(1, (self.slot_count + 7) // 8))
        alloc('keys', 1)
        alloc('pressed', 1)
        alloc('cur_slot', 1)
        if self.features['audio']:
            alloc('audio', 1)
        if self.features['tilemap']:
            alloc('tilemap', 1)
        if self.features['random']:
            alloc('random', 2)
            alloc('bg_dirty', 1)
        self.persistent_end = cursor
        # Main-loop scratch flag: use r10 when a third temp slot is free,
        # otherwise reserve static bytes after the game state.
        self.main_scratch = []
        if self.direct_temp_used < 3:
            self.main_scratch = [10, 11]
        else:
            while len(self.main_scratch) < 2:
                if cursor >= 64:
                    raise ValueError('Channel F F8 scratchpad overflow allocating main-loop scratch')
                self.main_scratch.append(cursor)
                cursor += 1
            self.persistent_end = cursor
        self.max_rom_bytes = 64 * 1024

    # ------------------------------------------------------------------
    # Assembly primitives
    # ------------------------------------------------------------------
    def _ldv(self, addr: int) -> str:
        return f'  lisu {addr >> 3}\n  lisl {addr & 7}\n  lr a, s'

    def _stv(self, addr: int) -> str:
        return f'  lisu {addr >> 3}\n  lisl {addr & 7}\n  lr s, a'

    def _ld_byte(self, addr: int) -> str:
        if addr <= 11:
            return f'  lr a, {addr}'
        return self._ldv(addr)

    def _st_byte(self, addr: int) -> str:
        if addr <= 11:
            return f'  lr {addr}, a'
        return self._stv(addr)

    def _imm_a(self, value: int) -> str:
        value &= 0xFF
        if value == 0:
            return '  clr'
        if value <= 15:
            return f'  lis {value}'
        return f'  li {value}'

    def _imm_reg(self, reg: int, value: int) -> str:
        return self._imm_a(value) + f'\n  lr {reg}, a'

    def _imm16_regs(self, base: int, value: int) -> str:
        value = _wrap16(value)
        lo, hi = value & 0xFF, (value >> 8) & 0xFF
        return self._imm_reg(base, lo) + '\n' + self._imm_reg(base + 1, hi)

    def _temp_addr(self, reg: int):
        if reg not in self.temp_map:
            raise ValueError(f'F8 backend: P-code register r{reg} has no allocated temporary')
        return self.temp_map[reg]

    def _load_temp16_to_regs(self, reg: int, base: int) -> str:
        _kind, lo, hi = self._temp_addr(reg)
        return (self._ld_byte(lo) + f'\n  lr {base}, a\n' +
                self._ld_byte(hi) + f'\n  lr {base + 1}, a')

    def _store_regs_to_temp16(self, base: int, reg: int) -> str:
        _kind, lo, hi = self._temp_addr(reg)
        return (f'  lr a, {base}\n' + self._st_byte(lo) +
                f'\n  lr a, {base + 1}\n' + self._st_byte(hi))

    def _load_operand_to_regs(self, env, reg: int, base: int) -> str:
        if reg in env:
            return self._imm16_regs(base, env[reg])
        return self._load_temp16_to_regs(reg, base)

    def _fresh_label(self, stem='L') -> str:
        self.label_counter += 1
        return f'{stem}_{self.label_counter}'

    # ------------------------------------------------------------------
    # Entity field access helpers (leaf helpers: base register must be r0..r5)
    # ------------------------------------------------------------------
    def _ent_base_to(self, reg: int) -> List[str]:
        return [self._ldv(self.addr['cur_slot']), '  sl 1', '  sl 1',
                f'  ai {self.addr["entities"]}', f'  lr {reg}, a']

    def _ent_load(self, base_reg: int, off: int, dst_reg: int) -> List[str]:
        lines = [f'  lr a, {base_reg}']
        if off:
            lines.append(f'  ai {off}')
        lines += ['  lr is, a', '  lr a, s', f'  lr {dst_reg}, a']
        return lines

    def _ent_store(self, base_reg: int, off: int, src_reg: int) -> List[str]:
        lines = [f'  lr a, {base_reg}']
        if off:
            lines.append(f'  ai {off}')
        lines += ['  lr is, a', f'  lr a, {src_reg}', '  lr s, a']
        return lines

    # ------------------------------------------------------------------
    # Top-level emission
    # ------------------------------------------------------------------
    def generate(self) -> str:
        self.lines = []
        self.label_counter = 0
        self.used_calls = set()
        self.event_labels = {}
        for name, begin, end in self.events:
            self.event_labels[name] = 'ev_' + name.replace('-', '_')
        self._emit_header_and_start()
        self._emit_events()
        self._emit_main_loop()
        self._emit_helpers()
        self._emit_data()
        asm_lines = self._relax_branches(self.lines)
        return '.f8\n.org 0x0800\n.db 0x55, 0x2B\n' + '\n'.join(asm_lines) + '\n'

    def _relax_branches(self, lines: List[str]) -> List[str]:
        """Expand far conditional branches into inverse-branch + absolute JMP.
        Short forward branches over a few lines stay compact.  Backward loop
        branches are expanded; all generated loop targets reload A."""
        import re
        inv = {'bz': 'bnz', 'bnz': 'bz', 'bp': 'bm', 'bm': 'bp',
               'bc': 'bnc', 'bnc': 'bc'}
        out = []
        counter = 0
        for i, line in enumerate(lines):
            m = re.match(r'^(\s*)(bz|bnz|bp|bm|bc|bnc)\s+(\S+)\s*$', line)
            if not m:
                out.append(line)
                continue
            indent, mn, target = m.groups()
            near = False
            for j in range(i + 1, min(len(lines), i + 21)):
                if lines[j].strip() == f'{target}:':
                    near = True
                    break
            if near:
                out.append(line)
                continue
            counter += 1
            skip = f'far_{counter}'
            out.append(f'{indent}{inv[mn]} {skip}')
            out.append(f'{indent}jmp {target}')
            out.append(f'{skip}:')
        return out

    def _emit(self, text: str):
        if text is None:
            return
        for line in str(text).splitlines():
            self.lines.append(line)

    def _call(self, label: str):
        if label.startswith('rt_'):
            self.used_calls.add(label)
        self._emit(f'  pi {label}')

    def _emit_branch_if_false_after_z(self, target_label: str):
        skip = self._fresh_label('brskip')
        self._emit(f'  bnz {skip}')
        self._emit(f'  jmp {target_label}')
        self._emit(f'{skip}:')

    def _emit_check_slot_active(self, slot: int, skip_label: str):
        addr = self.addr['active'] + (slot >> 3)
        mask = 1 << (slot & 7)
        self._emit(self._ldv(addr))
        self._emit(f'  ni {mask}')
        self._emit(f'  bz {skip_label}')

    def _emit_check_slot_ready(self, slot: int, skip_label: str):
        self._emit_check_slot_active(slot, skip_label)
        ent = self.addr['entities'] + 4 * slot
        self._emit(self._ldv(ent + 1))
        self._emit('  ni 0x3C')
        self._emit('  ci 0x3C')
        self._emit(f'  bz {skip_label}')

    def _emit_set_cur_slot_const(self, slot: int):
        self._emit(self._imm_a(slot))
        self._emit(self._stv(self.addr['cur_slot']))

    def _emit_header_and_start(self):
        self._emit('start:')
        self._emit('  di')
        # Clear persistent region 16..63 in 8-byte banks.
        self._emit('  clr')
        for bank in range(2, 8):
            self._emit(f'  lisu {bank}')
            self._emit('  lisl 0')
            for _ in range(8):
                self._emit('  lr [isar]+, a')
        self._emit('  clr')
        for reg in range(6, 12):
            self._emit(f'  lr {reg}, a')
        # Non-zero initial variables (all reference variables start at zero,
        # but keep this generic for future programs).
        for ident in self.var_order:
            spec = self.var_specs[ident]
            init = int(spec.get('initial', 0))
            if not init:
                continue
            addr = self.var_addrs[ident]
            if spec['kind'] == 'word':
                self._emit(self._imm_reg(0, init & 0xFF))
                self._emit(f'  lr a, 0')
                self._emit(self._st_byte(addr))
                self._emit(self._imm_a((init >> 8) & 0xFF))
                self._emit(self._st_byte(addr + 1))
            elif spec['kind'] == 'packed':
                val = (init & spec['mask']) << spec['shift']
                if val:
                    self._emit(self._ld_byte(addr))
                    self._emit(f'  oi {val}')
                    self._emit(self._st_byte(addr))
        if self.features['random']:
            self._emit(self._imm_a(0x5D))
            self._emit(self._stv(self.addr['random']))
            self._emit('  clr')
            self._emit(self._stv(self.addr['random'] + 1))
        if self.features['audio']:
            self._emit(self._imm_a(0x40))
            self._emit(self._stv(self.addr['audio']))
        if self.features['tilemap']:
            # Mark the background dirty so the main loop paints it once.
            self._emit(self._imm_a(0x80))
            self._emit(self._stv(self.addr['tilemap']))
        else:
            self._call('rt_clear_bg')
        if 'world' in self.event_labels:
            self._call(self.event_labels['world'])
        self._emit('  jmp pending_entry')

    def _emit_events(self):
        for name, begin, end in self.events:
            if name.startswith('function_'):
                continue
            self.event_prefix = name
            self.event_name = name
            self.event_label = self.event_labels[name]
            self.has_self = name != 'world'
            self.self_type = self.event_self_type(name)
            self._emit(f'{self.event_label}:')
            self._emit('  lr k, pc1')
            env = {}
            self._emit_block(begin, end, name, env, '', top=True)
            self._emit(f'{self.event_label}_end:')
            self._emit('  lr pc1, k')
            self._emit('  pop')

    def _emit_block(self, begin: int, end: int, src_event: str, env: dict,
                    prefix: str, top: bool):
        ops = self.ops_by_event[src_event]
        labels = self.targets_by_event[src_event]
        ret_label = f'{self.event_label}_end' if top else self._fresh_label('fnret')
        ips = list(range(begin, end))
        k = 0
        while k < len(ips):
            ip = ips[k]
            if ip in labels:
                env.clear()
            if not top and ip == begin:
                env.clear()
            op, a, b, c, imm, simm = ops[ip]
            local = f'L_{prefix or src_event}_{ip}'
            self._emit(f'{local}:')
            if op in ('CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE',
                      'KEY_DOWN', 'KEY_PRESSED', 'COLLISION'):
                nxt_ip = ips[k + 1] if k + 1 < len(ips) else None
                fused = False
                if nxt_ip is not None and nxt_ip == ip + 1 and nxt_ip not in labels:
                    nop, na, nb, nc, nimm, nsimm = ops[nxt_ip]
                    if nop == 'JMP_FALSE' and na == a:
                        fused = True
                if fused:
                    target = f'L_{prefix or src_event}_{nimm}'
                    if op.startswith('CMP_') and b in env and c in env:
                        code = {'CMP_LT': '<', 'CMP_GT': '>', 'CMP_EQ': '==',
                                'CMP_NE': '!=', 'CMP_LE': '<=', 'CMP_GE': '>='}[op]
                        vb, vc = env[b], env[c]
                        v = int({'<': vb < vc, '>': vb > vc, '==': vb == vc,
                                 '!=': vb != vc, '<=': vb <= vc, '>=': vb >= vc}[code])
                        env[a] = v
                        if not v:
                            env.clear()
                            self._emit(f'  jmp {target}')
                    else:
                        env.pop(a, None)
                        self._emit_condition_call(op, a, b, c, env)
                        self._emit_branch_if_false_after_z(target)
                    k += 2
                    continue
            self._lower_op(op, a, b, c, imm, simm, ip, env, src_event, prefix,
                           top, ret_label, labels)
            k += 1
        if not top:
            self._emit(f'{ret_label}:')

    def _emit_condition_call(self, op, a, b, c, env):
        if op.startswith('CMP_'):
            code = {'CMP_LT': 0, 'CMP_GT': 1, 'CMP_EQ': 2, 'CMP_NE': 3,
                    'CMP_LE': 4, 'CMP_GE': 5}[op]
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._emit(self._load_operand_to_regs(env, c, 2))
            self._emit(self._imm_reg(4, code))
            self._call('rt_cmp16')
            return
        if op == 'KEY_DOWN':
            if b >= 7:
                self._emit('  clr')
                self._emit('  ci 0')
                return
            self._emit(self._ldv(self.addr['keys']))
            self._emit(f'  ni {1 << b}')
            self._emit('  ci 0')
            return
        if op == 'KEY_PRESSED':
            if b >= 7:
                self._emit('  clr')
                self._emit('  ci 0')
                return
            self._emit(self._ldv(self.addr['pressed']))
            self._emit(f'  ni {1 << b}')
            self._emit('  ci 0')
            return
        if op == 'COLLISION':
            if b >= 16 or b not in self.slot_ranges:
                self._emit('  clr')
                self._emit('  ci 0')
                return
            self._call(f'rt_collide_{b}')
            return
        raise ValueError(f'F8 backend: unsupported condition {op}')

    # ------------------------------------------------------------------
    # P-code instruction lowering
    # ------------------------------------------------------------------
    def _lower_op(self, op, a, b, c, imm, simm, ip, env, src_event, prefix, top,
                  ret_label, labels):
        def lbl(target_ip):
            return f'L_{prefix or src_event}_{target_ip}'

        if op == 'NOP':
            return
        if op == 'LOADI':
            env[a] = _wrap16(simm)
            return
        if op == 'MOV':
            if b in env:
                env[a] = env[b]
                return
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._emit(self._store_regs_to_temp16(0, a))
            env.pop(a, None)
            return
        if op in ('ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'BIT_AND', 'BIT_OR', 'BIT_XOR',
                  'SHL', 'SHR', 'CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE'):
            if b in env and c in env:
                env[a] = self._fold_pure(op, env[b], env[c])
                return
            if op in ('ADD', 'SUB'):
                self._emit(self._load_operand_to_regs(env, b, 0))
                self._emit(self._load_operand_to_regs(env, c, 2))
                self._call('rt_add16' if op == 'ADD' else 'rt_sub16')
                self._emit(self._store_regs_to_temp16(0, a))
                env.pop(a, None)
                return
            if op.startswith('CMP_'):
                code = {'CMP_LT': 0, 'CMP_GT': 1, 'CMP_EQ': 2, 'CMP_NE': 3,
                        'CMP_LE': 4, 'CMP_GE': 5}[op]
                self._emit(self._load_operand_to_regs(env, b, 0))
                self._emit(self._load_operand_to_regs(env, c, 2))
                self._emit(self._imm_reg(4, code))
                self._call('rt_cmp16')
                self._emit(self._store_regs_to_temp16(0, a))
                env.pop(a, None)
                return
            raise ValueError(f'F8 backend: dynamic {op} at {src_event}:{ip} is not supported')
        if op in ('ADDI', 'SUBI'):
            small = _s8(c)
            if b in env:
                val = env[b] + small if op == 'ADDI' else env[b] - small
                env[a] = _wrap16(val)
                return
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._emit(self._imm16_regs(2, small))
            self._call('rt_add16' if op == 'ADDI' else 'rt_sub16')
            self._emit(self._store_regs_to_temp16(0, a))
            env.pop(a, None)
            return
        if op == 'JMP':
            env.clear()
            self._emit(f'  jmp {lbl(imm)}')
            return
        if op == 'JMP_FALSE':
            if a in env:
                if env[a]:
                    return
                env.clear()
                self._emit(f'  jmp {lbl(imm)}')
                return
            skip = self._fresh_label('jf')
            self._emit(self._load_temp16_to_regs(a, 0))
            self._emit('  lr a, 0')
            self._emit('  ci 0')
            self._emit(f'  bnz {skip}')
            self._emit(f'  jmp {lbl(imm)}')
            self._emit(f'{skip}:')
            env.pop(a, None)
            return
        if op == 'RET':
            self._emit(f'  jmp {ret_label}')
            return
        if op == 'CALL':
            if imm not in self.functions:
                raise ValueError(f'F8 backend: invalid CALL target {imm}')
            fname, fbegin, fend = self.functions[imm]
            call_prefix = f'{prefix or src_event}_c{fbegin}_{self.label_counter}'
            self._emit_block(fbegin, fend, fname, {}, call_prefix, top=False)
            return
        if op == 'GET_PROP':
            if b > 5:
                raise ValueError(f'F8 backend: invalid property {b}')
            self._call(f'rt_gp{b}')
            self._emit(self._store_regs_to_temp16(0, a))
            env.pop(a, None)
            return
        if op == 'SET_PROP':
            if a > 5:
                raise ValueError(f'F8 backend: invalid property {a}')
            if a == 2:
                if b not in env:
                    raise ValueError(f'F8 backend: dynamic graph value at {src_event}:{ip} is unsupported')
                dense = self.graph_map.get(env[b], 0)
                self._emit(self._imm16_regs(0, dense))
                self._call('rt_sp2')
            else:
                self._emit(self._load_operand_to_regs(env, b, 0))
                self._call(f'rt_sp{a}')
            return
        if op == 'SET_POSITION':
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._call('rt_sp0')
            self._emit(self._load_operand_to_regs(env, c, 0))
            self._call('rt_sp1')
            return
        if op in ('KEY_DOWN', 'KEY_PRESSED'):
            if b >= 7:
                self._emit('  clr')
                self._emit('  lr 0, a')
                self._emit('  clr')
                self._emit('  lr 1, a')
                self._emit(self._store_regs_to_temp16(0, a))
                env.pop(a, None)
                return
            src = 'keys' if op == 'KEY_DOWN' else 'pressed'
            zlab = self._fresh_label('keyz')
            dlab = self._fresh_label('keyd')
            self._emit(self._ldv(self.addr[src]))
            self._emit(f'  ni {1 << b}')
            self._emit(f'  bz {zlab}')
            self._emit('  lis 1')
            self._emit('  lr 0, a')
            self._emit(f'  jmp {dlab}')
            self._emit(f'{zlab}:')
            self._emit('  clr')
            self._emit('  lr 0, a')
            self._emit(f'{dlab}:')
            self._emit('  clr')
            self._emit('  lr 1, a')
            self._emit(self._store_regs_to_temp16(0, a))
            env.pop(a, None)
            return
        if op == 'SPAWN':
            if a not in self.capacities or self.capacities[a] <= 0:
                raise ValueError(f'F8 backend: SPAWN of undeclared/zero-capacity blueprint {a}')
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._emit(self._load_operand_to_regs(env, c, 2))
            self._call(f'rt_spawn_{a}')
            return
        if op == 'DESTROY':
            self._call('rt_destroy_self')
            env.clear()
            self._emit(f'  jmp {ret_label}')
            return
        if op == 'DESTROY_ENTITIES':
            if a in self.slot_ranges:
                self._call(f'rt_destroy_type_{a}')
            if self.self_type == a:
                self._emit(f'  jmp {ret_label}')
            return
        if op == 'DESTROY_ALL':
            self._call('rt_destroy_all')
            if self.has_self:
                self._emit(f'  jmp {ret_label}')
            return
        if op == 'CLEAR_SCENE':
            self._call('rt_clear_scene_keep' if self.has_self else 'rt_clear_scene_all')
            return
        if op == 'COLLISION':
            if b >= 16 or b not in self.slot_ranges:
                self._emit('  clr')
                self._emit('  lr 0, a')
                self._emit('  clr')
                self._emit('  lr 1, a')
                self._emit(self._store_regs_to_temp16(0, a))
                env.pop(a, None)
                return
            self._call(f'rt_collide_{b}')
            self._emit(self._store_regs_to_temp16(0, a))
            env.pop(a, None)
            return
        if op == 'LOAD_VAR':
            if b >= len(self.program.variables):
                raise ValueError(f'F8 backend: invalid variable {b}')
            kind = self.program.variables[b][2]
            if kind == VAR_STRING:
                self._emit('  clr')
                self._emit('  lr 0, a')
                self._emit('  clr')
                self._emit('  lr 1, a')
            else:
                self._call(f'rt_ldvar_{b}')
            self._emit(self._store_regs_to_temp16(0, a))
            env.pop(a, None)
            return
        if op == 'STORE_VAR':
            if a >= len(self.program.variables):
                raise ValueError(f'F8 backend: invalid variable {a}')
            kind = self.program.variables[a][2]
            if kind == VAR_STRING:
                return
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._call(f'rt_stvar_{a}')
            return
        if op in ('COPY_VAR', 'SAVE_VAR', 'RESTORE_VAR'):
            return
        if op in ('PLAY_SOUND', 'PLAY_MUSIC', 'STOP_SOUND_EFFECTS', 'STOP_MUSIC'):
            return
        if op in ('LOAD_RESOURCE', 'UNLOAD_RESOURCE'):
            return
        if op == 'SET_TILEMAP':
            maps = [ident for ident, kind, _ in self.program.assets if kind == ASSET_TILED]
            if a not in maps:
                raise ValueError(f'F8 backend: undeclared tilemap asset {a}')
            level = maps.index(a) & 1
            self._emit(self._imm_reg(0, level))
            self._call('rt_set_tilemap')
            return
        if op == 'CLEAR_TILEMAP':
            if self.features['tilemap']:
                self._emit(self._imm_a(0))
                self._emit(self._stv(self.addr['tilemap']))
            return
        if op in ('SET_FADE_COLOR', 'FADE_IN', 'FADE_OUT', 'SET_FONT', 'SET_TEXT_COLOR',
                  'SET_RENDER_MODE', 'SET_MODE', 'DRAW_BACKGROUND', 'DRAW_BACKGROUND_LAYER',
                  'CLEAR_BACKGROUND', 'START_SCROLL', 'STOP_SCROLL'):
            return
        if op == 'MATH':
            arity = 1 if b in (0, 1, 6, 7, 8) else 2 if b in (2, 3, 4) else 3
            args = [env.get(c + i) for i in range(arity)]
            v = self._eval_math_static(b, args)
            if v is None:
                raise ValueError(f'F8 backend: dynamic MATH at {src_event}:{ip} is unsupported')
            env[a] = _wrap16(v)
            return
        if op == 'DRAW_TEXT':
            if a >= len(self.texts):
                raise ValueError(f'F8 backend: invalid text id {a}')
            if b not in env or c not in env:
                raise ValueError(f'F8 backend: dynamic text coordinates at {src_event}:{ip} are unsupported')
            x, y = self._map_text_xy(env[b], env[c], len(self.texts[a]))
            self._emit(self._imm_reg(0, x))
            self._emit(self._imm_reg(1, y))
            self._emit(f'  dci T_text_{a}')
            self._call('rt_draw_text')
            return
        if op == 'DRAW_VAR':
            if b not in env or c not in env:
                raise ValueError(f'F8 backend: dynamic HUD coordinates at {src_event}:{ip} are unsupported')
            kind = self.program.variables[a][2] if a < len(self.program.variables) else VAR_INT
            if kind == VAR_STRING:
                return
            x = min(int(env[b]), self.W - 24)
            y = int(env[c])
            if y > self.H - 5:
                y = y % (self.H - 5)
            x = max(0, x)
            y = max(0, y)
            self._call(f'rt_ldvar_{a}')
            self._emit(self._imm_reg(2, x))
            self._emit(self._imm_reg(3, y))
            self._call('rt_draw_int')
            return
        if op == 'DRAW_STRING':
            raise ValueError('F8 backend: DRAW_STRING is not supported')
        if op in ('DRAW_SPRITE', 'DRAW_SPRITE_WORLD'):
            return
        if op == 'RANDOM_PROP':
            if a > 5:
                raise ValueError(f'F8 backend: invalid property {a}')
            self._emit(self._load_operand_to_regs(env, b, 0))
            self._emit(self._load_operand_to_regs(env, c, 2))
            self._call('rt_random_range')
            self._call(f'rt_sp{a}')
            return
        if op == 'RANDOM_SEED':
            self._emit(self._load_operand_to_regs(env, a, 0))
            self._call('rt_random_seed')
            return
        raise ValueError(f'F8 backend: unsupported opcode {op} at {src_event}:{ip}')

    def _map_text_xy(self, x: int, y: int, length: int):
        max_x = self.W - 4 * length - 4
        x = max(0, min(int(x), max(0, max_x)))
        if y > self.H - 5:
            y = y % (self.H - 5)
        y = max(0, int(y))
        return x, y

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def _emit_main_loop(self):
        scratch_flag = self.main_scratch[0]
        self._emit('pending_entry:')
        self._emit('pending_again:')
        self._emit('  clr')
        self._emit(self._st_byte(scratch_flag))
        for s in range(self.slot_count):
            t = self.slot_types[s]
            cname = f'create_{t}'
            has_create = (t in self.capacities and self.capacities[t] > 0 and
                          cname in self.event_labels)
            nxt = self._fresh_label('pendskip')
            self._emit_check_slot_active(s, nxt)
            ent = self.addr['entities'] + 4 * s
            self._emit(self._ld_byte(ent + 1))
            self._emit('  ni 0x3C')
            self._emit('  ci 0x3C')
            self._emit(f'  bnz {nxt}')
            self._emit(self._ld_byte(ent + 1))
            self._emit('  ni 0x03')
            self._emit(self._st_byte(ent + 1))
            if has_create:
                self._emit_set_cur_slot_const(s)
                self._call(self.event_labels[cname])
                self._emit('  lis 1')
                self._emit(self._st_byte(scratch_flag))
            self._emit(f'{nxt}:')
        again_done = self._fresh_label('pend_done')
        self._emit(self._ld_byte(scratch_flag))
        self._emit('  ci 0')
        self._emit(f'  bz {again_done}')
        self._emit('  jmp pending_again')
        self._emit(f'{again_done}:')
        self._emit('main_frame:')
        if self.features['tilemap']:
            skipdirty = self._fresh_label('bgok')
            self._emit(self._ldv(self.addr['tilemap']))
            self._emit('  ni 0x80')
            self._emit(f'  bz {skipdirty}')
            self._emit(self._ldv(self.addr['tilemap']))
            self._emit('  ni 0x7F')
            self._emit(self._stv(self.addr['tilemap']))
            self._call('rt_clear_bg')
            self._emit(f'{skipdirty}:')
        if 'bg_dirty' in self.addr:
            skipbg = self._fresh_label('bgok2')
            self._emit(self._ldv(self.addr['bg_dirty']))
            self._emit('  ci 0')
            self._emit(f'  bz {skipbg}')
            self._emit('  clr')
            self._emit(self._stv(self.addr['bg_dirty']))
            self._call('rt_clear_bg')
            self._emit(f'{skipbg}:')
        self._call('rt_poll_input')
        if self.features['tilemap']:
            if 0 in self.slot_ranges:
                lo, hi = self.slot_ranges[0]
                for s in range(lo, hi):
                    nxt = self._fresh_label('phe')
                    self._emit_check_slot_active(s, nxt)
                    self._emit_set_cur_slot_const(s)
                    self._call('rt_phys_hero')
                    self._emit(f'{nxt}:')
            if 1 in self.slot_ranges:
                lo, hi = self.slot_ranges[1]
                for s in range(lo, hi):
                    nxt = self._fresh_label('phb')
                    self._emit_check_slot_active(s, nxt)
                    self._emit_set_cur_slot_const(s)
                    self._call('rt_phys_blob')
                    self._emit(f'{nxt}:')
            if 2 in self.slot_ranges and 'update_2' in self.event_labels:
                lo, hi = self.slot_ranges[2]
                for s in range(lo, hi):
                    nxt = self._fresh_label('phg')
                    self._emit_check_slot_ready(s, nxt)
                    self._emit_set_cur_slot_const(s)
                    self._call(self.event_labels['update_2'])
                    self._emit(f'{nxt}:')
        for s in range(self.slot_count):
            t = self.slot_types[s]
            uname = f'update_{t}'
            if uname not in self.event_labels:
                continue
            if self.features['tilemap'] and t == 2:
                continue
            nxt = self._fresh_label('uskip')
            self._emit_check_slot_ready(s, nxt)
            self._emit_set_cur_slot_const(s)
            self._call(self.event_labels[uname])
            self._emit(f'{nxt}:')
        self._call('rt_render_sprites')
        if self.features['audio']:
            self._emit(self._ldv(self.addr['audio']))
            self._emit('  xi 0xC0')
            self._emit(self._stv(self.addr['audio']))
            self._emit('  outs 5')
        self._emit('  jmp pending_entry')

    # ------------------------------------------------------------------
    # Static data tables
    # ------------------------------------------------------------------
    _FONT_GLYPHS = {
        ' ': ('...', '...', '...', '...', '...'),
        '0': ('###', '#.#', '#.#', '#.#', '###'),
        '1': ('.#.', '##.', '.#.', '.#.', '###'),
        '2': ('###', '..#', '###', '#..', '###'),
        '3': ('###', '..#', '###', '..#', '###'),
        '4': ('#.#', '#.#', '###', '..#', '..#'),
        '5': ('###', '#..', '###', '..#', '###'),
        '6': ('###', '#..', '###', '#.#', '###'),
        '7': ('###', '..#', '..#', '..#', '..#'),
        '8': ('###', '#.#', '###', '#.#', '###'),
        '9': ('###', '#.#', '###', '..#', '###'),
        'A': ('.#.', '#.#', '###', '#.#', '#.#'),
        'B': ('##.', '#.#', '##.', '#.#', '##.'),
        'C': ('###', '#..', '#..', '#..', '###'),
        'D': ('##.', '#.#', '#.#', '#.#', '##.'),
        'E': ('###', '#..', '##.', '#..', '###'),
        'F': ('###', '#..', '##.', '#..', '#..'),
        'G': ('###', '#..', '#.#', '#.#', '###'),
        'H': ('#.#', '#.#', '###', '#.#', '#.#'),
        'I': ('###', '.#.', '.#.', '.#.', '###'),
        'J': ('..#', '..#', '..#', '#.#', '.#.'),
        'K': ('#.#', '#.#', '##.', '#.#', '#.#'),
        'L': ('#..', '#..', '#..', '#..', '###'),
        'M': ('#.#', '###', '###', '#.#', '#.#'),
        'N': ('##.', '#.#', '#.#', '#.#', '#.#'),
        'O': ('###', '#.#', '#.#', '#.#', '###'),
        'P': ('###', '#.#', '###', '#..', '#..'),
        'Q': ('###', '#.#', '#.#', '###', '..#'),
        'R': ('###', '#.#', '##.', '#.#', '#.#'),
        'S': ('###', '#..', '###', '..#', '###'),
        'T': ('###', '.#.', '.#.', '.#.', '.#.'),
        'U': ('#.#', '#.#', '#.#', '#.#', '###'),
        'V': ('#.#', '#.#', '#.#', '#.#', '.#.'),
        'W': ('#.#', '#.#', '###', '###', '#.#'),
        'X': ('#.#', '#.#', '.#.', '#.#', '#.#'),
        'Y': ('#.#', '#.#', '.#.', '.#.', '.#.'),
        'Z': ('###', '..#', '.#.', '#..', '###'),
        '+': ('...', '.#.', '###', '.#.', '...'),
        '-': ('...', '...', '###', '...', '...'),
        ':': ('...', '.#.', '...', '.#.', '...'),
        '.': ('...', '...', '...', '...', '.#.'),
        '?': ('###', '..#', '.##', '...', '.#.'),
    }

    _SHAPE_ROWS = {
        0: (0, 0, 0, 0, 0, 0, 0, 0),
        1: (0x18, 0x3C, 0x5A, 0x7E, 0x24, 0x7E, 0x42, 0x00),  # player
        2: (0x18, 0x3C, 0x7E, 0xFF, 0x7E, 0x3C, 0x18, 0x00),  # gem
        3: (0x08, 0x4A, 0x2C, 0xFF, 0x2C, 0x4A, 0x08, 0x00),  # star
        4: (0x00, 0x3C, 0x7E, 0x7E, 0x7E, 0x3C, 0x00, 0x00),  # coin
        5: (0x18, 0x30, 0x7F, 0xFF, 0x7F, 0x30, 0x18, 0x00),  # arrow
        6: (0x00, 0x3C, 0x7E, 0x7E, 0x7E, 0x3C, 0x00, 0x00),  # orb/blob
        7: (0x7E, 0xDB, 0xFF, 0x5A, 0x7E, 0x24, 0x42, 0x00),  # enemy
    }

    @staticmethod
    def _reverse_byte(v: int) -> int:
        out = 0
        for i in range(8):
            if v & (1 << i):
                out |= 1 << (7 - i)
        return out

    def _emit_data(self):
        # Four font groups of 16 characters x 5 rows; row bits 0..2 are
        # columns left-to-right.
        for gi in range(4):
            self._emit(f'T_font{gi}:')
            for within in range(16):
                idx = (gi << 4) | within
                ch = ' '
                if 1 <= idx <= 26:
                    ch = chr(ord('A') + idx - 1)
                elif 48 <= idx <= 57:
                    ch = chr(ord('0') + idx - 48)
                elif idx == (ord('+') & 0x3F):
                    ch = '+'
                elif idx == (ord('-') & 0x3F):
                    ch = '-'
                elif idx == (ord(':') & 0x3F):
                    ch = ':'
                elif idx == (ord('.') & 0x3F):
                    ch = '.'
                elif idx == (ord('?') & 0x3F):
                    ch = '?'
                elif idx == (ord(' ') & 0x3F):
                    ch = ' '
                rows = self._FONT_GLYPHS.get(ch, self._FONT_GLYPHS[' '])
                vals = []
                for r in range(5):
                    b = 0
                    for col in range(3):
                        if rows[r][col] == '#':
                            b |= 1 << col
                    vals.append(b)
                self._emit('  .db ' + ', '.join(f'0x{v:02X}' for v in vals))
        self._emit('T_bitmasks:')
        self._emit('  .db 1, 2, 4, 8, 16, 32, 64, 128, 0, 0, 0, 0, 0, 0, 0, 0')
        self._emit('T_shapes:')
        normal = []
        for dense in range(16):
            style = self.graph_styles.get(dense, 0)
            rows = list(self._SHAPE_ROWS.get(style, self._SHAPE_ROWS[0]))
            normal.append(rows)
            self._emit('  .db ' + ', '.join(f'0x{int(r) & 0xFF:02X}' for r in rows))
        self._emit('T_shapes_flip:')
        for rows in normal:
            self._emit('  .db ' + ', '.join(f'0x{self._reverse_byte(int(r) & 0xFF):02X}' for r in rows))
        self._emit('T_colors:')
        colors = []
        for dense in range(16):
            style = self.graph_styles.get(dense, 0)
            if style == 1:
                c = 3
            elif style in (2, 3, 7):
                c = 2
            elif style in (4, 5, 6):
                c = 1
            else:
                c = 0
            colors.append(((~c) & 3) << 6)
        self._emit('  .db ' + ', '.join(f'0x{b:02X}' for b in colors))
        for i, text in enumerate(self.texts):
            self._emit(f'T_text_{i}:')
            data = [ord(ch) & 0xFF for ch in text] + [0]
            for off in range(0, len(data), 16):
                self._emit('  .db ' + ', '.join(f'0x{b:02X}' for b in data[off:off + 16]))

    # ------------------------------------------------------------------
    # Helper dispatch / emission
    # ------------------------------------------------------------------
    def _emit_helpers(self):
        for label in sorted(self.used_calls):
            asm = self._helper_asm(label)
            self._emit(f'{label}:')
            self._emit(asm)

    def _helper_asm(self, label: str) -> str:
        if label == 'rt_poll_input':
            return self._helper_poll_input()
        if label == 'rt_add16':
            return self._helper_add16()
        if label == 'rt_sub16':
            return self._helper_sub16()
        if label == 'rt_cmp16':
            return self._helper_cmp16()
        if label == 'rt_clear_bg':
            return self._helper_clear_bg()
        if label == 'rt_clear_scene_all':
            return self._helper_clear_scene(keep=False)
        if label == 'rt_clear_scene_keep':
            return self._helper_clear_scene(keep=True)
        if label == 'rt_destroy_all':
            return self._helper_destroy_all()
        if label == 'rt_destroy_self':
            return self._helper_destroy_self()
        if label.startswith('rt_destroy_type_'):
            return self._helper_destroy_type(int(label.rsplit('_', 1)[1]))
        if label == 'rt_set_tilemap':
            return self._helper_set_tilemap()
        if label.startswith('rt_gp'):
            return self._helper_get_prop(int(label[5:]))
        if label.startswith('rt_sp') and label[5:].isdigit():
            return self._helper_set_prop(int(label[5:]))
        if label.startswith('rt_spawn_'):
            return self._helper_spawn(int(label.rsplit('_', 1)[1]))
        if label.startswith('rt_collide_'):
            return self._helper_collide(int(label.rsplit('_', 1)[1]))
        if label.startswith('rt_ldvar_'):
            return self._helper_load_var(int(label.rsplit('_', 1)[1]))
        if label.startswith('rt_stvar_'):
            return self._helper_store_var(int(label.rsplit('_', 1)[1]))
        if label == 'rt_random_range':
            return self._helper_random_range()
        if label == 'rt_random_seed':
            return self._helper_random_seed()
        if label == 'rt_phys_hero':
            return self._helper_phys_hero()
        if label == 'rt_phys_blob':
            return self._helper_phys_blob()
        if label == 'rt_erase_sprites':
            return self._helper_sprites(erase=True)
        if label == 'rt_render_sprites':
            return self._helper_sprites(erase=False)
        if label == 'rt_draw_text':
            return self._helper_draw_text()
        if label == 'rt_draw_int':
            return self._helper_draw_int()
        raise ValueError(f'F8 backend: unknown runtime helper {label}')

    # ------------------------------------------------------------------
    # Leaf runtime helpers (preserve r6..r11 and K when invoked from events)
    # ------------------------------------------------------------------
    def _helper_poll_input(self) -> str:
        lines = ['  clr', '  outs 0', '  clr', '  outs 1', '  ins 1', '  com',
                 '  lr 0, a', '  clr', '  lr 1, a']
        mapping = [(1, 0), (0, 1), (3, 2), (2, 3), (5, 4), (6, 4), (7, 6)]
        for hw, key in mapping:
            skip = self._fresh_label('inmap')
            lines += [f'  lr a, 0', f'  ni {1 << hw}', f'  bz {skip}',
                      '  lr a, 1', f'  oi {1 << key}', '  lr 1, a', f'{skip}:']
        lines += [self._ldv(self.addr['keys']), '  com', '  lr 2, a',
                  '  lr a, 1', '  ns 2', '  lr 2, a',
                  '  lr a, 1', self._stv(self.addr['keys']),
                  '  lr a, 2', self._stv(self.addr['pressed']),
                  '  pop']
        return '\n'.join(lines)

    def _helper_add16(self) -> str:
        return '\n'.join([
            '  lr a, 0', '  as 2', '  lr 0, a',
            '  lr a, 3', '  lnk', '  lr 4, a',
            '  lr a, 1', '  as 4', '  lr 1, a',
            '  pop'])

    def _helper_sub16(self) -> str:
        return '\n'.join([
            '  lr a, 2', '  com', '  lr 2, a',
            '  lr a, 0', '  as 2', '  lr 4, a',
            '  clr', '  lnk', '  lr 2, a',
            '  lr a, 4', '  inc', '  lr 4, a',
            '  clr', '  lnk', '  lr 5, a',
            '  lr a, 5', '  as 2', '  lr 2, a',
            '  lr a, 3', '  com', '  lr 3, a',
            '  lr a, 1', '  as 3', '  lr 1, a',
            '  lr a, 1', '  as 2', '  lr 5, a',
            '  lr a, 4', '  lr 0, a',
            '  lr a, 5', '  lr 1, a',
            '  pop'])

    def _helper_cmp16(self) -> str:
        lt0 = self._fresh_label('cmplt0')
        ltset = self._fresh_label('cmplts')
        ltdone = self._fresh_label('cmpltd')
        eqdone = self._fresh_label('cmpeqd')
        op_lt = self._fresh_label('cmp_lt')
        op_gt = self._fresh_label('cmp_gt')
        op_eq = self._fresh_label('cmp_eq')
        op_ne = self._fresh_label('cmp_ne')
        op_le = self._fresh_label('cmp_le')
        op_ge = self._fresh_label('cmp_ge')
        finish = self._fresh_label('cmpfin')
        lines = [
            '  lr a, 4', '  lr qu, a',
            # diff = a - b into r4/r5 (a in r0/r1, b in r2/r3)
            '  lr a, 2', '  com', '  lr 2, a',
            '  lr a, 0', '  as 2', '  lr 4, a',
            '  clr', '  lnk', '  lr 2, a',
            '  lr a, 4', '  inc', '  lr 4, a',
            '  clr', '  lnk', '  lr 5, a',
            '  lr a, 5', '  as 2', '  lr 2, a',
            '  lr a, 3', '  com', '  lr 3, a',
            '  lr a, 1', '  as 3', '  lr 1, a',
            '  lr a, 1', '  as 2', '  lr 5, a',
            # lt flag (r2): diff_hi negative
            '  lr a, 5', '  ni 0x80', f'  bz {lt0}',
            '  lis 1', '  lr 2, a', f'  jmp {ltset}',
            f'{lt0}:', '  clr', '  lr 2, a',
            f'{ltset}:',
            # eq flag (r3): diff_hi == 0 and diff_lo == 0
            '  clr', '  lr 3, a',
            '  lr a, 5', '  ci 0', f'  bnz {eqdone}',
            '  lr a, 4', '  ci 0', f'  bnz {eqdone}',
            '  lis 1', '  lr 3, a',
            f'{eqdone}:',
            '  lr a, qu',
            '  ci 0', f'  bz {op_lt}',
            '  ci 1', f'  bz {op_gt}',
            '  ci 2', f'  bz {op_eq}',
            '  ci 3', f'  bz {op_ne}',
            '  ci 4', f'  bz {op_le}',
            f'  jmp {op_ge}',
            f'{op_lt}:', '  lr a, 2', '  lr 0, a', f'  jmp {finish}',
            f'{op_eq}:', '  lr a, 3', '  lr 0, a', f'  jmp {finish}',
            f'{op_ne}:', '  lr a, 3', '  xi 1', '  lr 0, a', f'  jmp {finish}',
            f'{op_le}:', '  lr a, 2', '  as 3', '  lr 0, a', f'  jmp {finish}',
            f'{op_ge}:', '  lr a, 2', '  xi 1', '  lr 0, a', f'  jmp {finish}',
            f'{op_gt}:', '  lr a, 2', '  as 3', '  xi 1', '  lr 0, a', f'  jmp {finish}',
            f'{finish}:',
            '  clr', '  lr 1, a',
            '  lr a, 0', '  ci 0',
            '  pop',
        ]
        return '\n'.join(lines)

    def _helper_load_var(self, ident: int) -> str:
        spec = self.var_specs.get(ident)
        if spec is None or spec['kind'] == 'string':
            return '  clr\n  lr 0, a\n  clr\n  lr 1, a\n  pop'
        if spec['kind'] == 'word':
            addr = self.var_addrs[ident]
            return '\n'.join([self._ld_byte(addr), '  lr 0, a',
                              self._ld_byte(addr + 1), '  lr 1, a', '  pop'])
        addr = self.var_addrs[ident]
        lines = [self._ld_byte(addr)]
        for _ in range(spec['shift']):
            lines.append('  sr 1')
        lines += [f'  ni {spec["mask"]}', '  lr 0, a', '  clr', '  lr 1, a', '  pop']
        return '\n'.join(lines)

    def _helper_store_var(self, ident: int) -> str:
        spec = self.var_specs.get(ident)
        if spec is None or spec['kind'] == 'string':
            return '  pop'
        if spec['kind'] == 'word':
            addr = self.var_addrs[ident]
            return '\n'.join(['  lr a, 0', self._st_byte(addr),
                              '  lr a, 1', self._st_byte(addr + 1), '  pop'])
        addr = self.var_addrs[ident]
        keep = (~(spec['mask'] << spec['shift'])) & 0xFF
        lines = [self._ld_byte(addr), f'  ni {keep}', '  lr 4, a',
                 '  lr a, 0', f'  ni {spec["mask"]}']
        for _ in range(spec['shift']):
            lines.append('  sl 1')
        lines += ['  lr 2, a', '  lr a, 4', '  as 2', self._st_byte(addr), '  pop']
        return '\n'.join(lines)

    def _helper_get_prop(self, prop: int) -> str:
        lines = self._ent_base_to(5)
        if prop == 0:
            lines += self._ent_load(5, 0, 0)
            lines += self._ent_load(5, 1, 1)
            lines += ['  lr a, 1', '  ni 3', '  lr 1, a', '  pop']
            return '\n'.join(lines)
        if prop == 1:
            lines += self._ent_load(5, 2, 0)
            lines += ['  clr', '  lr 1, a', '  pop']
            return '\n'.join(lines)
        if prop == 2:
            lines += self._ent_load(5, 1, 2)
            lines += ['  lr a, 2', '  sr 1', '  sr 1', '  ni 0x0F', '  lr 0, a',
                      '  clr', '  lr 1, a', '  pop']
            return '\n'.join(lines)
        if prop == 3:
            z = self._fresh_label('flipz')
            d = self._fresh_label('flipd')
            lines += self._ent_load(5, 1, 2)
            lines += ['  lr a, 2', '  ni 0x40', f'  bz {z}', '  lis 1', '  lr 0, a', f'  jmp {d}',
                      f'{z}:', '  clr', '  lr 0, a', f'{d}:', '  clr', '  lr 1, a', '  pop']
            return '\n'.join(lines)
        if prop == 4:
            neg = self._fresh_label('v0neg')
            done = self._fresh_label('v0done')
            lines += self._ent_load(5, 3, 4)
            lines += ['  lr a, 4', '  ni 7', '  lr 4, a', '  ni 4', f'  bnz {neg}',
                      '  lr a, 4', '  lr 0, a', '  clr', '  lr 1, a', f'  jmp {done}',
                      f'{neg}:', '  lr a, 4', '  oi 0xF8', '  lr 0, a',
                      '  li 0xFF', '  lr 1, a',
                      f'{done}:', '  pop']
            return '\n'.join(lines)
        if prop == 5:
            pos = self._fresh_label('v1pos')
            done = self._fresh_label('v1done')
            lines += self._ent_load(5, 1, 2)
            lines += self._ent_load(5, 3, 3)
            lines += ['  lr a, 2', '  sr 1', '  sr 1', '  ni 0x20', '  lr 4, a',
                      '  lr a, 3', '  sr 1', '  sr 1', '  sr 1', '  ni 0x1F', '  lr 2, a',
                      '  lr a, 4', '  as 2', '  lr 1, a',
                      '  lr a, 1', '  ni 0x20', f'  bz {pos}',
                      '  lr a, 1', '  oi 0xC0', '  lr 0, a', '  li 0xFF', '  lr 1, a',
                      f'  jmp {done}',
                      f'{pos}:', '  lr a, 1', '  lr 0, a', '  clr', '  lr 1, a',
                      f'{done}:', '  pop']
            return '\n'.join(lines)
        raise ValueError(f'F8 backend: invalid property {prop}')

    def _helper_set_prop(self, prop: int) -> str:
        lines = self._ent_base_to(5)
        if prop == 0:
            pos = self._fresh_label('xp')
            valid = self._fresh_label('xval')
            clamp = self._fresh_label('xcl')
            store = self._fresh_label('xst')
            lines += ['  lr a, 1', '  ni 0x80', f'  bz {pos}',
                      '  clr', '  lr 0, a', '  lr 1, a', f'  jmp {store}',
                      f'{pos}:',
                      '  lr a, 1', '  ci 0', f'  bz {valid}',
                      '  lr a, 1', '  ci 1', f'  bz {valid}',
                      '  lr a, 1', '  ci 2', f'  bnz {clamp}',
                      '  lr a, 0', '  ai 0x7F', f'  bnc {valid}',
                      f'{clamp}:', '  li 0x80', '  lr 0, a', '  li 2', '  lr 1, a',
                      f'{valid}:',
                      f'{store}:']
            lines += self._ent_store(5, 0, 0)
            lines += ['  lr a, 1', '  ni 3', '  lr 3, a']
            lines += self._ent_load(5, 1, 2)
            lines += ['  lr a, 2', '  ni 0xFC', '  lr 2, a', '  lr a, 2', '  as 3', '  lr 2, a']
            lines += self._ent_store(5, 1, 2)
            lines += ['  pop']
            return '\n'.join(lines)
        if prop == 1:
            zero = self._fresh_label('yz')
            clamp = self._fresh_label('ycl')
            done = self._fresh_label('yd')
            lines += ['  lr a, 1', '  ni 0x80', f'  bnz {zero}',
                      '  lr a, 1', '  ci 0', f'  bnz {clamp}',
                      '  lr a, 0', '  ai 0x0F', f'  bc {clamp}',
                      f'  jmp {done}',
                      f'{zero}:', '  clr', '  lr 0, a', f'  jmp {done}',
                      f'{clamp}:', '  li 240', '  lr 0, a',
                      f'{done}:']
            lines += self._ent_store(5, 2, 0)
            lines += ['  pop']
            return '\n'.join(lines)
        if prop == 2:
            lines += ['  lr a, 0', '  ni 0x0F', '  sl 1', '  sl 1', '  lr 4, a']
            lines += self._ent_load(5, 1, 2)
            lines += ['  lr a, 2', '  ni 0xC3', '  lr 3, a', '  lr a, 3', '  as 4', '  lr 3, a']
            lines += self._ent_store(5, 1, 3)
            lines += ['  pop']
            return '\n'.join(lines)
        if prop == 3:
            lines += ['  lr a, 0', '  ni 1', '  sl 4', '  sl 1', '  sl 1', '  lr 4, a']
            lines += self._ent_load(5, 1, 2)
            lines += ['  lr a, 2', '  ni 0xBF', '  lr 3, a', '  lr a, 3', '  as 4', '  lr 3, a']
            lines += self._ent_store(5, 1, 3)
            lines += ['  pop']
            return '\n'.join(lines)
        if prop == 4:
            lines += ['  lr a, 0', '  ni 7', '  lr 4, a']
            lines += self._ent_load(5, 3, 2)
            lines += ['  lr a, 2', '  ni 0xF8', '  lr 3, a', '  lr a, 3', '  as 4', '  lr 3, a']
            lines += self._ent_store(5, 3, 3)
            lines += ['  pop']
            return '\n'.join(lines)
        if prop == 5:
            # b1 bit7 <- v1 bit5
            lines += ['  lr a, 0', '  ni 0x20', '  sl 1', '  sl 1', '  lr 4, a']
            lines += self._ent_load(5, 1, 2)
            lines += ['  lr a, 2', '  ni 0x7F', '  lr 3, a', '  lr a, 3', '  as 4', '  lr 3, a']
            lines += self._ent_store(5, 1, 3)
            # b3 bits3..7 <- v1 low 5 bits
            lines += ['  lr a, 0', '  ni 0x1F', '  sl 1', '  sl 1', '  sl 1', '  lr 4, a']
            lines += self._ent_load(5, 3, 2)
            lines += ['  lr a, 2', '  ni 0x07', '  lr 3, a', '  lr a, 3', '  as 4', '  lr 3, a']
            lines += self._ent_store(5, 3, 3)
            lines += ['  pop']
            return '\n'.join(lines)
        raise ValueError(f'F8 backend: invalid property {prop}')

    def _helper_spawn(self, t: int) -> str:
        lo, hi = self.slot_ranges[t]
        done = self._fresh_label(f'sp{t}_done')
        lines = []
        for idx, s in enumerate(range(lo, hi)):
            nxt = self._fresh_label(f'sp{t}_next{idx}')
            addr = self.addr['active'] + (s >> 3)
            mask = 1 << (s & 7)
            lines += [self._ld_byte(addr), f'  ni {mask}', f'  bnz {nxt}']
            # Mark active.
            lines += [self._ld_byte(addr), f'  oi {mask}', self._st_byte(addr)]
            ent = self.addr['entities'] + 4 * s
            # Clamp x (r0/r1) to 0..640.
            xpos = self._fresh_label('spxpos')
            xcl = self._fresh_label('spxcl')
            xok = self._fresh_label('spxok')
            lines += ['  lr a, 1', '  ni 0x80', f'  bz {xpos}',
                      '  clr', '  lr 0, a', '  lr 1, a', f'  jmp {xok}',
                      f'{xpos}:',
                      '  lr a, 1', '  ci 0', f'  bz {xok}',
                      '  lr a, 1', '  ci 1', f'  bz {xok}',
                      '  lr a, 1', '  ci 2', f'  bnz {xcl}',
                      '  lr a, 0', '  ai 0x7F', f'  bnc {xok}',
                      f'{xcl}:', '  li 0x80', '  lr 0, a', '  li 2', '  lr 1, a',
                      f'{xok}:']
            # Clamp y (r2/r3) to 0..240.
            yzero = self._fresh_label('spyz')
            ypos = self._fresh_label('spyp')
            ycl = self._fresh_label('spycl')
            yok = self._fresh_label('spyok')
            lines += ['  lr a, 3', '  ni 0x80', f'  bnz {yzero}',
                      '  lr a, 3', '  ci 0', f'  bnz {ycl}',
                      f'  jmp {ypos}',
                      f'{yzero}:', '  clr', '  lr 2, a', f'  jmp {yok}',
                      f'{ypos}:',
                      '  lr a, 2', '  ai 0x0F', f'  bc {ycl}',
                      f'  jmp {yok}',
                      f'{ycl}:', '  li 240', '  lr 2, a',
                      f'{yok}:']
            # Store xlo, xhi|pending(0x3C), ylo, b3=0.
            lines += [f'  lr a, 0', self._st_byte(ent)]
            lines += ['  lr a, 1', '  ni 3', '  oi 0x3C', self._st_byte(ent + 1)]
            lines += ['  lr a, 2', self._st_byte(ent + 2)]
            lines += ['  clr', self._st_byte(ent + 3)]
            lines += [f'  jmp {done}', f'{nxt}:']
        lines += [f'{done}:', '  pop']
        return '\n'.join(lines)

    def _helper_collide(self, t: int) -> str:
        lo, hi = self.slot_ranges[t]
        hit = self._fresh_label(f'col{t}_hit')
        finish = self._fresh_label(f'col{t}_fin')
        lines = []
        for idx, s in enumerate(range(lo, hi)):
            nxt = self._fresh_label(f'col{t}_next{idx}')
            # skip if target slot inactive
            addr = self.addr['active'] + (s >> 3)
            mask = 1 << (s & 7)
            lines += [self._ld_byte(addr), f'  ni {mask}', f'  bz {nxt}']
            # skip if self slot == s
            lines += [self._ldv(self.addr['cur_slot']), f'  ci {s}', f'  bz {nxt}']
            ent = self.addr['entities'] + 4 * s
            # self x in r0/r1
            lines += self._ent_base_to(5)
            lines += self._ent_load(5, 0, 0)
            lines += self._ent_load(5, 1, 1)
            lines += ['  lr a, 1', '  ni 3', '  lr 1, a']
            # target x in r2/r3
            lines += [self._ld_byte(ent), '  lr 2, a',
                      self._ld_byte(ent + 1), '  ni 3', '  lr 3, a']
            # diff = self_x - target_x in r4/r5
            lines += ['  lr a, 2', '  com', '  lr 2, a',
                      '  lr a, 0', '  as 2', '  lr 4, a',
                      '  clr', '  lnk', '  lr 2, a',
                      '  lr a, 4', '  inc', '  lr 4, a',
                      '  clr', '  lnk', '  lr 5, a',
                      '  lr a, 5', '  as 2', '  lr 2, a',
                      '  lr a, 3', '  com', '  lr 3, a',
                      '  lr a, 1', '  as 3', '  lr 1, a',
                      '  lr a, 1', '  as 2', '  lr 5, a']
            # add 13 and require 0 <= diff+13 <= 26
            lines += ['  lr a, 4', '  ai 13', '  lr 4, a',
                      '  lr a, 5', '  lnk', '  lr 5, a',
                      '  lr a, 5', '  ci 0', f'  bnz {nxt}',
                      '  lr a, 4', '  ai 0xE5', f'  bc {nxt}']
            # self y in r0/r1=0
            lines += self._ent_base_to(5)
            lines += self._ent_load(5, 2, 0)
            lines += ['  clr', '  lr 1, a']
            # target y in r2/r3
            lines += [self._ld_byte(ent + 2), '  lr 2, a', '  clr', '  lr 3, a']
            lines += ['  lr a, 2', '  com', '  lr 2, a',
                      '  lr a, 0', '  as 2', '  lr 4, a',
                      '  clr', '  lnk', '  lr 2, a',
                      '  lr a, 4', '  inc', '  lr 4, a',
                      '  clr', '  lnk', '  lr 5, a',
                      '  lr a, 5', '  as 2', '  lr 2, a',
                      '  lr a, 3', '  com', '  lr 3, a',
                      '  lr a, 1', '  as 3', '  lr 1, a',
                      '  lr a, 1', '  as 2', '  lr 5, a',
                      '  lr a, 4', '  ai 13', '  lr 4, a',
                      '  lr a, 5', '  lnk', '  lr 5, a',
                      '  lr a, 5', '  ci 0', f'  bnz {nxt}',
                      '  lr a, 4', '  ai 0xE5', f'  bc {nxt}',
                      f'  jmp {hit}', f'{nxt}:']
        lines += [f'  clr', '  lr 0, a', '  lr 1, a', f'  jmp {finish}',
                  f'{hit}:', '  lis 1', '  lr 0, a', '  clr', '  lr 1, a',
                  f'{finish}:', '  lr a, 0', '  ci 0', '  pop']
        return '\n'.join(lines)

    def _helper_destroy_self(self) -> str:
        lines = [self._ldv(self.addr['cur_slot']), '  lr 0, a']
        lines += ['  lr a, 0', '  ni 7', '  lr 1, a',
                  '  dci T_bitmasks', '  adc', '  lm', '  lr 2, a',
                  '  lr a, 2', '  com', '  lr 3, a']
        # ISAR = active + (slot>>3)
        lines += ['  lr a, 0', '  sr 1', '  sr 1', '  sr 1',
                  f'  ai {self.addr["active"]}', '  lr is, a']
        lines += ['  lr a, s', '  ns 3', '  lr s, a', '  pop']
        return '\n'.join(lines)

    def _helper_destroy_type(self, t: int) -> str:
        lo, hi = self.slot_ranges[t]
        lines = []
        for bank in range((self.slot_count + 7) // 8):
            keep = 0xFF
            for s in range(lo, hi):
                if s // 8 == bank:
                    keep &= ~(1 << (s & 7)) & 0xFF
            if keep == 0xFF:
                continue
            addr = self.addr['active'] + bank
            if keep == 0:
                lines += ['  clr', self._st_byte(addr)]
            else:
                lines += [self._ld_byte(addr), f'  ni 0x{keep:02X}', self._st_byte(addr)]
        lines += ['  pop']
        return '\n'.join(lines)

    def _helper_destroy_all(self) -> str:
        nbytes = max(1, (self.slot_count + 7) // 8)
        lines = []
        for b in range(nbytes):
            lines += ['  clr', self._st_byte(self.addr['active'] + b)]
        lines += ['  pop']
        return '\n'.join(lines)

    def _helper_clear_scene(self, keep: bool) -> str:
        nbytes = max(1, (self.slot_count + 7) // 8)
        lines = []
        if not keep:
            for b in range(nbytes):
                lines += ['  clr', self._st_byte(self.addr['active'] + b)]
        elif nbytes == 1:
            lines += [self._ldv(self.addr['cur_slot']), '  lr 0, a',
                      '  lr a, 0', '  ni 7', '  lr 1, a',
                      '  dci T_bitmasks', '  adc', '  lm',
                      self._st_byte(self.addr['active'])]
        else:
            hi = self._fresh_label('cshi')
            done = self._fresh_label('csdone')
            lines += [self._ldv(self.addr['cur_slot']), '  lr 0, a',
                      '  lr a, 0', '  ni 7', '  lr 1, a',
                      '  dci T_bitmasks', '  adc', '  lm', '  lr 2, a',
                      '  lr a, 0', '  sr 1', '  sr 1', '  sr 1', f'  bnz {hi}',
                      '  lr a, 2', self._st_byte(self.addr['active']),
                      '  clr', self._st_byte(self.addr['active'] + 1), f'  jmp {done}',
                      f'{hi}:', '  clr', self._st_byte(self.addr['active']),
                      '  lr a, 2', self._st_byte(self.addr['active'] + 1), f'{done}:']
        if self.features['tilemap']:
            lines += ['  li 0x80', self._st_byte(self.addr['tilemap'])]
        lines += ['  pop']
        return '\n'.join(lines)

    def _helper_set_tilemap(self) -> str:
        return '\n'.join(['  lr a, 0', '  ni 1', '  oi 0x80',
                          self._st_byte(self.addr['tilemap']), '  pop'])

    def _helper_random_range(self) -> str:
        # r0/r1 low, r2/r3 high (positive 0..255); result in r0/r1.
        lines = [self._ldv(self.addr['random']), '  lr 5, a',
                 # state = 5*state + 1 (mod 256)
                 '  lr a, 5', '  sl 1', '  sl 1', '  lr 3, a',
                 '  lr a, 5', '  as 3', '  ai 1', '  lr 5, a',
                 '  lr a, 5', self._stv(self.addr['random']),
                 # span = high - low + 1
                 '  lr a, 0', '  com', '  inc', '  lr 3, a',
                 '  lr a, 2', '  as 3', '  ai 1', '  lr 4, a']
        loop = self._fresh_label('rrloop')
        done = self._fresh_label('rrdone')
        lines += [f'{loop}:',
                  '  lr a, 4', '  com', '  inc', '  lr 3, a',
                  '  lr a, 5', '  as 3', '  lr 2, a',
                  f'  bnc {done}',
                  '  lr a, 2', '  lr 5, a',
                  f'  jmp {loop}',
                  f'{done}:',
                  '  lr a, 0', '  as 5', '  lr 0, a',
                  '  clr', '  lr 1, a']
        if 'bg_dirty' in self.addr:
            lines += ['  lis 1', self._stv(self.addr['bg_dirty'])]
        lines += ['  pop']
        return '\n'.join(lines)

    def _helper_random_seed(self) -> str:
        z = self._fresh_label('rsd0')
        d = self._fresh_label('rsdd')
        return '\n'.join(['  lr a, 0', '  ci 0', f'  bz {z}', '  lr a, 0', f'  jmp {d}',
                          f'{z}:', '  lis 1', f'{d}:',
                          self._stv(self.addr['random']), '  clr',
                          self._stv(self.addr['random'] + 1), '  pop'])

    def _helper_phys_hero(self) -> str:
        # Top-level helper; horizontal movement +/-2 and clamp 8..632.
        lines = self._ent_base_to(5)
        lines += self._ent_load(5, 0, 0)
        lines += self._ent_load(5, 1, 1)
        lines += ['  lr a, 1', '  ni 3', '  lr 1, a']
        nol = self._fresh_label('phnol')
        lines += [self._ldv(self.addr['keys']), '  ni 1', f'  bz {nol}',
                  '  lr a, 0', '  ai 0xFE', '  lr 0, a',
                  '  lr a, 1', '  lnk', '  ai 0xFF', '  lr 1, a', f'{nol}:']
        nor = self._fresh_label('phnor')
        lines += [self._ldv(self.addr['keys']), '  ni 2', f'  bz {nor}',
                  '  lr a, 0', '  ai 2', '  lr 0, a',
                  '  lr a, 1', '  lnk', '  lr 1, a', f'{nor}:']
        # Clamp x to 8..632 (0x0278).
        neg = self._fresh_label('phneg')
        high_ok = self._fresh_label('phhok')
        clamp_x = self._fresh_label('phclx')
        after_lo = self._fresh_label('phafterlo')
        lines += ['  lr a, 1', '  ni 0x80', f'  bnz {neg}',
                  '  lr a, 1', '  ci 0', f'  bnz {high_ok}',
                  '  lr a, 0', '  ai 0xF8', f'  bc {after_lo}',
                  f'{neg}:', '  lis 8', '  lr 0, a', '  clr', '  lr 1, a',
                  f'  jmp {after_lo}',
                  f'{high_ok}:',
                  '  lr a, 1', '  ci 1', f'  bz {after_lo}',
                  '  lr a, 1', '  ci 2', f'  bnz {clamp_x}',
                  '  lr a, 0', '  ai 0x87', f'  bnc {after_lo}',
                  f'{clamp_x}:', '  li 0x78', '  lr 0, a', '  li 2', '  lr 1, a',
                  f'{after_lo}:']
        # Store x.
        lines += self._ent_store(5, 0, 0)
        lines += self._ent_load(5, 1, 2)
        lines += ['  lr a, 1', '  ni 3', '  lr 3, a',
                  '  lr a, 2', '  ni 0xFC', '  lr 2, a', '  lr a, 2', '  as 3', '  lr 2, a']
        lines += self._ent_store(5, 1, 2)
        lines += ['  pop']
        return '\n'.join(lines)

    def _helper_phys_blob(self) -> str:
        # Top-level helper: x += sign-extended v0 (0 -> 1); bounce at 48/600.
        lines = self._ent_base_to(6)
        lines += self._ent_load(6, 0, 0)
        lines += self._ent_load(6, 1, 1)
        lines += ['  lr a, 1', '  ni 3', '  lr 1, a']
        lines += self._ent_load(6, 3, 4)
        lines += ['  lr a, 4', '  ni 7', '  lr 2, a']
        zero = self._fresh_label('pbzero')
        neg = self._fresh_label('pbneg')
        add = self._fresh_label('pbadd')
        lines += ['  lr a, 2', '  ci 0', f'  bz {zero}',
                  '  lr a, 2', '  ni 4', f'  bnz {neg}',
                  '  lr a, 2', '  lr 3, a', '  clr', '  lr 3, a', f'  jmp {add}',
                  f'{zero}:', '  lis 1', '  lr 2, a', '  clr', '  lr 3, a',
                  f'  jmp {add}',
                  f'{neg}:', '  lr a, 2', '  oi 0xF8', '  lr 2, a',
                  '  li 0xFF', '  lr 3, a',
                  f'{add}:',
                  '  lr a, 0', '  as 2', '  lr 0, a',
                  '  lr a, 3', '  lnk', '  lr 4, a',
                  '  lr a, 1', '  as 4', '  lr 1, a']
        notneg = self._fresh_label('pbnotneg')
        chk600 = self._fresh_label('pbchk600')
        setone = self._fresh_label('pbone')
        setminus = self._fresh_label('pbminus')
        done = self._fresh_label('pbdone')
        lines += ['  lr a, 1', '  ni 0x80', f'  bz {notneg}',
                  f'  jmp {setone}',
                  f'{notneg}:',
                  '  lr a, 1', '  ci 0', f'  bnz {chk600}',
                  '  lr a, 0', '  ai 0xD0', f'  bnc {setone}',
                  f'  jmp {done}',
                  f'{chk600}:',
                  '  lr a, 1', '  ci 1', f'  bz {done}',
                  '  lr a, 1', '  ci 2', f'  bnz {setminus}',
                  '  lr a, 0', '  ai 0xA7', f'  bnc {done}',
                  f'  jmp {setminus}',
                  f'{setone}:', '  lis 1', '  lr 2, a', '  clr', '  lr 3, a',
                  f'  jmp {done}',
                  f'{setminus}:', '  li 7', '  lr 2, a', '  li 0xFF', '  lr 3, a',
                  f'{done}:']
        # Store x and v0.
        lines += self._ent_store(6, 0, 0)
        lines += self._ent_load(6, 1, 4)
        lines += ['  lr a, 4', '  ni 0xFC', '  lr 4, a',
                  '  lr a, 1', '  ni 3', '  lr 3, a',
                  '  lr a, 4', '  as 3', '  lr 4, a']
        lines += self._ent_store(6, 1, 4)
        lines += self._ent_load(6, 3, 4)
        lines += ['  lr a, 4', '  ni 0xF8', '  lr 4, a',
                  '  lr a, 2', '  ni 7', '  lr 3, a',
                  '  lr a, 4', '  as 3', '  lr 4, a']
        lines += self._ent_store(6, 3, 4)
        lines += ['  pop']
        return '\n'.join(lines)

    def _helper_clear_bg(self) -> str:
        lines = []
        if self.features['audio']:
            lines += [self._ldv(self.addr['audio']), '  lr 5, a']
        else:
            lines += ['  clr', '  lr 5, a']
        lines += ['  clr', '  lr 0, a']
        rowloop = self._fresh_label('cbgrow')
        xloop = self._fresh_label('cbgx')
        lines += [f'{rowloop}:']
        if self.features['tilemap']:
            sky = self._fresh_label('cbgsky')
            cset = self._fresh_label('cbgc')
            lines += ['  lr a, 0', '  ai 0xC8', f'  bm {sky}',
                      '  li 0x00', '  lr 2, a', f'  jmp {cset}',
                      f'{sky}:', '  li 0xC0', '  lr 2, a',
                      f'{cset}:', '  lr a, 2', '  outs 1']
        else:
            lines += ['  li 0xC0', '  outs 1']
        lines += ['  lr a, 0', '  com', '  ni 0x3F', '  as 5', '  outs 5',
                  '  clr', '  lr 1, a',
                  f'{xloop}:',
                  '  lr a, 1', '  com', '  ni 0x7F', '  outs 4',
                  '  li 0x60', '  outs 0', '  li 0x40', '  outs 0',
                  '  lr a, 1', '  inc', '  lr 1, a',
                  f'  ci 128', f'  bnz {xloop}',
                  # Palette marker: colour 1 at x=126 => frozen palette group 1.
                  '  li 0x80', '  outs 1', '  li 1', '  outs 4',
                  '  li 0x60', '  outs 0', '  li 0x40', '  outs 0',
                  '  lr a, 0', '  inc', '  lr 0, a',
                  '  ci 64', f'  bnz {rowloop}',
                  '  pop']
        return '\n'.join(lines)

    def _helper_sprites(self, erase: bool = False) -> str:
        if erase:
            return '  pop'
        lines_out: List[str] = []
        if self.features['audio']:
            lines_out += [self._ldv(self.addr['audio']), '  lr 5, a']
        else:
            lines_out += ['  clr', '  lr 5, a']
        # Camera scroll for tilemap mode: negative scroll in r6/r7.
        if self.features['tilemap'] and 0 in self.slot_ranges:
            hs = self.slot_ranges[0][0]
            addr = self.addr['active'] + (hs >> 3)
            mask = 1 << (hs & 7)
            ent = self.addr['entities'] + 4 * hs
            sc0 = self._fresh_label('sc0')
            geq = self._fresh_label('scgeq')
            ok = self._fresh_label('scok')
            clamp = self._fresh_label('scclamp')
            done = self._fresh_label('scdone')
            lines_out += [self._ld_byte(addr), f'  ni {mask}', f'  bz {sc0}']
            lines_out += [self._ld_byte(ent), '  lr 1, a',
                          self._ld_byte(ent + 1), '  ni 3', '  lr 2, a']
            lines_out += ['  lr a, 2', '  ci 0', f'  bnz {geq}',
                          '  lr a, 1', '  ai 0x60', f'  bnc {sc0}',
                          f'{geq}:',
                          '  lr a, 1', '  ai 0x60', '  lr 1, a',
                          '  lr a, 2', '  lnk', '  ai 0xFF', '  lr 2, a',
                          '  lr a, 2', '  ci 0', f'  bz {ok}',
                          '  lr a, 2', '  ci 1', f'  bnz {clamp}',
                          '  lr a, 1', '  ai 0xBF', f'  bc {clamp}',
                          f'  jmp {ok}',
                          f'{clamp}:', '  li 0x40', '  lr 1, a', '  lis 1', '  lr 2, a',
                          f'{ok}:',
                          '  lr a, 1', '  com', '  inc', '  lr 6, a',
                          '  lr a, 2', '  com', '  lnk', '  lr 7, a',
                          f'  jmp {done}',
                          f'{sc0}:', '  clr', '  lr 6, a', '  lr 7, a',
                          f'{done}:']
        elif self.features['tilemap']:
            lines_out += ['  clr', '  lr 6, a', '  lr 7, a']

        next_slot = self._fresh_label('spn')
        slot_loop = self._fresh_label('spl')
        pl: List[str] = ['  clr', '  lr 0, a', f'{slot_loop}:']
        pl += ['  lr a, 0', '  ni 7', '  lr 9, a',
               '  dci T_bitmasks', '  adc', '  lm', '  lr 9, a',
               '  lr a, 0', '  sr 1', '  sr 1', '  sr 1',
               f'  ai {self.addr["active"]}', '  lr is, a',
               '  lr a, s', '  ns 9', f'  bz {next_slot}',
               '  lr a, 0', '  sl 1', '  sl 1',
               f'  ai {self.addr["entities"]}', '  lr 9, a',
               '  lr a, 9', '  lr is, a', '  lr a, s', '  lr 1, a',
               '  lr a, 9', '  ai 1', '  lr is, a', '  lr a, s', '  lr 4, a',
               '  lr a, 9', '  ai 2', '  lr is, a', '  lr a, s', '  lr 3, a',
               '  lr a, 4', '  sr 1', '  sr 1', '  ni 0x0F', '  lr 8, a',
               '  lr a, 8', '  ci 0', f'  bz {next_slot}',
               '  lr a, 8', '  ci 15', f'  bz {next_slot}',
               '  lr a, 4', '  ni 3', '  lr 2, a']
        if self.features['tilemap']:
            xvalid = self._fresh_label('sp_xval')
            xnohi = self._fresh_label('sp_xnohi')
            pl += ['  lr a, 1', '  as 6', '  lr 1, a',
                   '  lr a, 7', '  lnk', '  lr 9, a',
                   '  lr a, 2', '  as 9', '  lr 2, a',
                   '  lr a, 2', '  ni 0x80', f'  bnz {next_slot}',
                   '  lr a, 2', '  ci 0', f'  bz {xvalid}',
                   '  lr a, 2', '  ci 1', f'  bnz {next_slot}',
                   '  lr a, 1', '  ai 0xBF', f'  bc {next_slot}',
                   f'{xvalid}:',
                   '  lr a, 1', '  sr 1', '  sr 1', '  lr 1, a',
                   '  lr a, 2', '  ci 0', f'  bz {xnohi}',
                   '  lr a, 1', '  oi 0x40', '  lr 1, a',
                   f'{xnohi}:',
                   '  lr a, 1', '  ai 24', '  lr 1, a',
                   '  lr a, 3', '  sr 1', '  sr 1', '  lr 3, a']
        else:
            xlo = self._fresh_label('sp_xlo')
            xdone = self._fresh_label('sp_xdone')
            xclamp = self._fresh_label('sp_xclamp')
            xok2 = self._fresh_label('sp_xok2')
            xminok = self._fresh_label('sp_xminok')
            pl += ['  lr a, 2', '  ci 0', f'  bz {xlo}',
                   '  li 112', '  lr 1, a', f'  jmp {xdone}',
                   f'{xlo}:',
                   '  lr a, 1', '  sr 1', '  sr 1', '  lr 10, a',
                   '  lr a, 10', '  com', '  inc', '  lr 9, a',
                   '  lr a, 1', '  as 9', '  lr 1, a',
                   '  lr a, 1', '  ai 0x8F', f'  bc {xclamp}',
                   f'  jmp {xok2}',
                   f'{xclamp}:', '  li 112', '  lr 1, a',
                   f'{xok2}:',
                   '  lr a, 1', '  ai 0xFE', f'  bc {xminok}',
                   '  li 2', '  lr 1, a',
                   f'{xminok}:',
                   f'{xdone}:',
                   '  lr a, 3', '  lr 2, a',
                   '  lr a, 2', '  sr 1', '  lr 10, a',
                   '  lr a, 10', '  com', '  inc', '  lr 9, a',
                   '  lr a, 3', '  as 9', '  lr 3, a',
                   '  lr a, 2', '  sr 1', '  sr 1', '  sr 1', '  sr 1', '  lr 10, a',
                   '  lr a, 10', '  com', '  inc', '  lr 9, a',
                   '  lr a, 3', '  as 9', '  lr 3, a']
        syok = self._fresh_label('sp_syok')
        pl += ['  lr a, 3', '  ai 0xC8', f'  bm {syok}',
               '  li 56', '  lr 3, a', f'{syok}:']
        # Save dense graph code in Qu; erase margin box uses Ql as loop counter.
        pl += ['  lr a, 8', '  lr qu, a',
               '  lr a, 1', '  ai 0xFE', '  lr 2, a']
        ylow = self._fresh_label('sp_ylow')
        yzero = self._fresh_label('sp_yzero')
        ydone = self._fresh_label('sp_ydone')
        pl += ['  lr a, 3', '  ai 0xC9', f'  bm {ylow}',
               '  li 54', '  lr 9, a', f'  jmp {ydone}',
               f'{ylow}:',
               '  lr a, 3', '  ci 0', f'  bz {yzero}',
               '  lr a, 3', '  ai 0xFF', '  lr 9, a', f'  jmp {ydone}',
               f'{yzero}:', '  clr', '  lr 9, a',
               f'{ydone}:']
        if not self.features['tilemap']:
            pl += ['  li 0xC0', '  outs 1']
        rowloop = self._fresh_label('sp_erow')
        colloop = self._fresh_label('sp_ecol')
        pl += ['  lr a, 9', '  lr 11, a',
               '  clr', '  lr 10, a',
               f'{rowloop}:']
        if self.features['tilemap']:
            esky = self._fresh_label('sp_esky')
            ecset = self._fresh_label('sp_ecset')
            pl += ['  lr a, 11', '  ai 0xC8', f'  bm {esky}',
                   '  li 0x00', '  outs 1', f'  jmp {ecset}',
                   f'{esky}:', '  li 0xC0', '  outs 1',
                   f'{ecset}:']
        pl += ['  lr a, 11', '  com', '  ni 0x3F', '  as 5', '  outs 5',
               '  lr a, 2', '  lr 1, a',
               '  clr', '  lr ql, a',
               f'{colloop}:',
               '  lr a, 1', '  com', '  ni 0x7F', '  outs 4',
               '  li 0x60', '  outs 0', '  li 0x40', '  outs 0',
               '  lr a, 1', '  inc', '  lr 1, a',
               '  lr a, ql', '  inc', '  lr ql, a', '  ci 12', f'  bnz {colloop}',
               '  lr a, 11', '  inc', '  lr 11, a',
               '  lr a, 10', '  inc', '  lr 10, a', '  ci 10', f'  bnz {rowloop}']
        # Restore sx and dense, then draw the shape at the new position.
        pl += ['  lr a, 2', '  ai 2', '  lr 1, a',
               '  lr a, qu', '  lr 8, a']
        shapes_ready = self._fresh_label('sp_shready')
        shapes_norm = self._fresh_label('sp_shnorm')
        rn_row = self._fresh_label('sp_rrow')
        rn_col = self._fresh_label('sp_rcol')
        rn_skip = self._fresh_label('sp_rskip')
        pl += ['  lr a, 8', '  dci T_colors', '  adc', '  lm', '  outs 1',
               '  lr a, 4', '  ni 0x40', f'  bz {shapes_norm}',
               '  dci T_shapes_flip', f'  jmp {shapes_ready}',
               f'{shapes_norm}:', '  dci T_shapes',
               f'{shapes_ready}:',
               '  lr a, 8', '  sl 1', '  sl 1', '  sl 1', '  adc',
               '  clr', '  lr 2, a',
               f'{rn_row}:',
               '  lm', '  lr 10, a',
               '  lr a, 3', '  com', '  ni 0x3F', '  as 5', '  outs 5',
               '  lr a, 1', '  lr 11, a',
               '  clr', '  lr 9, a',
               f'{rn_col}:',
               '  lr a, 10', '  ni 1', f'  bz {rn_skip}',
               '  lr a, 11', '  com', '  ni 0x7F', '  outs 4',
               '  li 0x60', '  outs 0', '  li 0x40', '  outs 0',
               f'{rn_skip}:',
               '  lr a, 10', '  sr 1', '  lr 10, a',
               '  lr a, 11', '  inc', '  lr 11, a',
               '  lr a, 9', '  inc', '  lr 9, a', '  ci 8', f'  bnz {rn_col}',
               '  lr a, 3', '  inc', '  lr 3, a',
               '  lr a, 2', '  inc', '  lr 2, a', '  ci 8', f'  bnz {rn_row}']
        pl += [f'{next_slot}:',
               '  lr a, 0', '  inc', '  lr 0, a',
               f'  ci {self.slot_count}', f'  bnz {slot_loop}']
        lines_out += pl
        lines_out += ['  pop']
        return '\n'.join(lines_out)

    def _helper_draw_text(self) -> str:
        # x=r0, y=r1, DC0 -> zero-terminated string.  Draw sites have no live
        # P-code temporaries, so r2..r11 may be used as scratch.
        nextc = self._fresh_label('dt_next')
        drawg = self._fresh_label('dt_glyph')
        rowloop = self._fresh_label('dt_row')
        rowdone = self._fresh_label('dt_rdone')
        done = self._fresh_label('dt_done')
        lines = []
        if self.features['audio']:
            lines += [self._ldv(self.addr['audio']), '  lr 10, a']
        else:
            lines += ['  clr', '  lr 10, a']
        lines += ['  li 0x80', '  outs 1',  # colour 1 for text pixels
                  '  lr q, dc0',
                  '  lr a, ql', '  lr 6, a',
                  '  lr a, qu', '  lr 7, a',
                  f'{nextc}:',
                  '  lr a, 7', '  lr qu, a',
                  '  lr a, 6', '  lr ql, a',
                  '  lr dc0, q', '  lm', '  lr 2, a',
                  '  lr q, dc0',
                  '  lr a, ql', '  lr 6, a',
                  '  lr a, qu', '  lr 7, a',
                  '  lr a, 2', '  ci 0', f'  bz {done}',
                  '  lr a, 2', '  ni 0x3F', '  lr 9, a',
                  # offset = (within) * 5 in r3
                  '  lr a, 9', '  ni 0x0F', '  lr 3, a',
                  '  sl 1', '  sl 1', '  lr 2, a',
                  '  lr a, 3', '  as 2', '  lr 3, a',
                  # group = idx >> 4 in r9
                  '  lr a, 9', '  sr 1', '  sr 1', '  sr 1', '  sr 1', '  lr 9, a']
        lbls = [self._fresh_label(f'dt_t{gi}') for gi in range(4)]
        for gi in range(4):
            lines += [f'  lr a, 9', f'  ci {gi}', f'  bz {lbls[gi]}']
        lines += [f'  jmp {lbls[0]}']
        for gi in range(4):
            lines += [f'{lbls[gi]}:',
                      '  lr a, 3', f'  dci T_font{gi}', '  adc',
                      f'  jmp {drawg}']
        lines += [f'{drawg}:',
                  '  lr a, 1', '  lr 4, a',   # current y
                  '  lis 5', '  lr 8, a',      # row count
                  f'{rowloop}:',
                  '  lm', '  lr 3, a',
                  '  lr a, 4', '  com', '  ni 0x3F', '  as 10', '  outs 5',
                  '  lr a, 0', '  lr 11, a',
                  '  clr', '  lr 9, a',
                  f'{rowloop}_col:',
                  '  lr a, 3', '  ni 1', f'  bz {rowloop}_skip',
                  '  lr a, 11', '  com', '  ni 0x7F', '  outs 4',
                  '  li 0x60', '  outs 0', '  li 0x40', '  outs 0',
                  f'{rowloop}_skip:',
                  '  lr a, 3', '  sr 1', '  lr 3, a',
                  '  lr a, 11', '  inc', '  lr 11, a',
                  '  lr a, 9', '  inc', '  lr 9, a', '  ci 3',
                  f'  bnz {rowloop}_col',
                  '  lr a, 4', '  inc', '  lr 4, a',
                  '  lr a, 8', '  ai 0xFF', '  lr 8, a',
                  f'  bnz {rowloop}',
                  f'{rowdone}:',
                  '  lr a, 0', '  ai 4', '  lr 0, a',
                  '  ai 0x88', f'  bp {done}',
                  f'  jmp {nextc}',
                  f'{done}:', '  pop']
        return '\n'.join(lines)

    def _helper_draw_int(self) -> str:
        # r0/r1 value (0..32767), r2 x, r3 y.  Draws decimal digits.
        lines = []
        if self.features['audio']:
            lines += [self._ldv(self.addr['audio']), '  lr 10, a']
        else:
            lines += ['  clr', '  lr 10, a']
        lines += ['  li 0x80', '  outs 1',
                  '  lr a, 2', '  lr 8, a',    # x cursor
                  '  lr a, 3', '  lr 9, a',    # y top
                  '  clr', '  lr 7, a']        # printed flag
        for place in (10000, 1000, 100, 10, 1):
            neg = (-place) & 0xFFFF
            nlo, nhi = neg & 0xFF, (neg >> 8) & 0xFF
            subloop = self._fresh_label(f'di_s{place}')
            substop = self._fresh_label(f'di_st{place}')
            gstart = self._fresh_label(f'di_g{place}')
            after = self._fresh_label(f'di_a{place}')
            rowloop = self._fresh_label(f'di_r{place}')
            colloop = self._fresh_label(f'di_c{place}')
            rowbits = self._fresh_label(f'di_rb{place}')
            lines += ['  clr', '  lr 4, a',   # digit counter
                      f'{subloop}:',
                      self._imm_reg(2, nlo),
                      self._imm_reg(3, nhi),
                      '  lr a, 0', '  as 2', '  lr 5, a',       # carry low in flags
                      '  lr a, 3', '  lnk', '  lr 2, a',
                      '  lr a, 1', '  as 2', '  lr 11, a',      # candidate hi
                      '  lr a, 11', '  ni 0x80', f'  bnz {substop}',
                      '  lr a, 5', '  lr 0, a',
                      '  lr a, 11', '  lr 1, a',
                      '  lr a, 4', '  inc', '  lr 4, a',
                      f'  jmp {subloop}',
                      f'{substop}:']
            if place != 1:
                lines += ['  lr a, 4', '  ci 0', f'  bnz {gstart}',
                          '  lr a, 7', '  ci 0', f'  bz {after}',
                          f'{gstart}:']
            else:
                lines += [f'{gstart}:']
            lines += ['  lis 1', '  lr 7, a',
                      # offset = digit * 5, font group 3
                      '  lr a, 4', '  ni 0x0F', '  lr 4, a',
                      '  sl 1', '  sl 1', '  lr 2, a',
                      '  lr a, 4', '  as 2', '  lr 2, a',
                      '  lr a, 2', '  dci T_font3', '  adc',
                      '  lr a, 9', '  lr 6, a',
                      '  lis 5', '  lr 5, a',
                      f'{rowloop}:',
                      '  lm', '  lr 3, a',
                      '  lr a, 6', '  com', '  ni 0x3F', '  as 10', '  outs 5',
                      '  lr a, 8', '  lr 11, a',
                      '  clr', '  lr 2, a',
                      f'{colloop}:',
                      '  lr a, 3', '  ni 1', f'  bz {rowbits}',
                      '  lr a, 11', '  com', '  ni 0x7F', '  outs 4',
                      '  li 0x60', '  outs 0', '  li 0x40', '  outs 0',
                      f'{rowbits}:',
                      '  lr a, 3', '  sr 1', '  lr 3, a',
                      '  lr a, 11', '  inc', '  lr 11, a',
                      '  lr a, 2', '  inc', '  lr 2, a', '  ci 3',
                      f'  bnz {colloop}',
                      '  lr a, 6', '  inc', '  lr 6, a',
                      '  lr a, 5', '  ai 0xFF', '  lr 5, a',
                      f'  bnz {rowloop}',
                      '  lr a, 8', '  ai 4', '  lr 8, a',
                      f'{after}:']
        lines += ['  pop']
        return '\n'.join(lines)

# ============================================================================
# Magnavox Odyssey 2 / Philips Videopac (Intel 8048 + 8244 VDC) backend
# ============================================================================

class _O2Asm:
    """Small absolute-address 8048 assembler/layout engine.

    Naken_asm handles the final encoding, but the 8048 needs page-safe
    conditional branches, explicit MB latches before every absolute JMP/CALL
    and a hard 3 KiB cartridge limit.  This helper computes exact addresses,
    expands far branches (inverse short branch + sel mbX + JMP), patches page
    crossing padding and renders numeric operands.
    """

    def __init__(self):
        self.items: List[dict] = []
        self.labels: Dict[str, int] = {}
        self.label_counter = 0
        self.allow_overflow = False

    def fresh(self, stem: str = 'L') -> str:
        self.label_counter += 1
        return f'{stem}_{self.label_counter}'

    def label(self, name: str):
        self.items.append({'kind': 'label', 'name': name})

    def org(self, addr: int):
        self.items.append({'kind': 'org', 'addr': int(addr)})

    def data(self, data: bytes):
        self.items.append({'kind': 'data', 'bytes': bytes(data)})

    def ins(self, text: str):
        s = text.strip()
        size = 2 if '#' in s else 1
        item = {'kind': 'ins', 'text': s, 'size': size}
        self.items.append(item)
        return item

    def branch(self, cc: str, target: str, local_mb: bool = False):
        self.items.append({'kind': 'branch', 'cc': cc, 'target': target,
                           'pad': 0, 'size': 2, 'far': False,
                           'local_mb': bool(local_mb)})

    def jump(self, target: str, local_mb: bool = False):
        self.items.append({'kind': 'jump' if not local_mb else 'ljump',
                           'target': target})

    def call(self, target: str, local_mb: bool = False):
        item = {'kind': 'call' if not local_mb else 'lcall',
                'target': target}
        self.items.append(item)
        return item

    def org_align(self, addr: int):
        self.items.append({'kind': 'org_align', 'addr': int(addr), '_pad': False})

    def layout(self):
        # Fixed point: branch near/far and page padding can change sizes.
        for _ in range(400):
            addr = 0x400
            labels: Dict[str, int] = {}
            changed = False
            last_org = 0x400
            for it in self.items:
                k = it['kind']
                if k == 'org':
                    a = it['addr']
                    if a < last_org:
                        raise ValueError(f'Odyssey2 backend: non-monotonic .org 0x{a:04X}')
                    if addr > a and not getattr(self, 'allow_overflow', False):
                        raise ValueError(
                            f'Odyssey2 backend: code/data overlaps .org 0x{a:04X} '
                            f'(previous segment ended at 0x{addr:04X})')
                    addr = a
                    last_org = a
                elif k == 'org_align':
                    a = it['addr']
                    if addr < a:
                        it['_pad'] = True
                        addr = a
                    else:
                        it['_pad'] = False
                elif k == 'label':
                    name = it['name']
                    if name in labels:
                        raise ValueError(f'Odyssey2 backend: duplicate label {name}')
                    labels[name] = addr
                elif k == 'ins':
                    it['_addr'] = addr
                    addr += it['size']
                elif k == 'data':
                    it['_addr'] = addr
                    b = it['bytes']
                    it['_size'] = len(b)
                    addr += len(b)
                elif k in ('jump', 'call'):
                    it['_addr'] = addr
                    addr += 3
                elif k in ('ljump', 'lcall'):
                    it['_addr'] = addr
                    addr += 2
                elif k == 'branch':
                    it['_addr'] = addr
                    it['_opcode_pos'] = addr + it['pad']
                    addr += it['pad'] + it['size']
                else:
                    raise ValueError(f'Odyssey2 asm: unknown item {k}')
            # Resolve branch sizing / page alignment.
            for it in self.items:
                if it['kind'] != 'branch':
                    continue
                target = labels.get(it['target'])
                if target is None:
                    raise ValueError(f"Odyssey2 backend: undefined label {it['target']}")
                it['_target_addr'] = target
                # Recompute current opcode position after padding in this pass.
                pos = it['_opcode_pos']
                far_len = 4 if it.get('local_mb') else 5
                if it['far']:
                    # Never shrink a branch back to near (monotonic layout
                    # avoids oscillation when expansions move page boundaries).
                    new_pad = it['pad']
                    while (pos & 0xFF) + far_len > 0xFF:
                        new_pad += 1
                        pos += 1
                    new_size = far_len
                    new_far = True
                else:
                    near_ok = (((pos & 0xFF) + 1 <= 0xFF) and
                               ((target & 0xFF00) == (pos & 0xFF00)))
                    if near_ok:
                        new_pad = 0
                        new_size = 2
                        new_far = False
                    else:
                        new_pad = 0
                        while (pos & 0xFF) + far_len > 0xFF:
                            new_pad += 1
                            pos += 1
                        new_size = far_len
                        new_far = True
                if (new_pad != it['pad'] or new_size != it['size'] or
                        new_far != it['far']):
                    it['pad'] = new_pad
                    it['size'] = new_size
                    it['far'] = new_far
                    changed = True
            if not changed:
                break
        else:
            raise ValueError('Odyssey2 backend: branch layout did not converge')
        # Final pass to record addresses and check limits.
        addr = 0x400
        labels = {}
        last_org = 0x400
        max_addr = 0x400
        for it in self.items:
            k = it['kind']
            if k == 'org':
                a = it['addr']
                if a < last_org:
                    raise ValueError(f'Odyssey2 backend: non-monotonic .org 0x{a:04X}')
                if addr > a and not getattr(self, 'allow_overflow', False):
                    raise ValueError(
                        f'Odyssey2 backend: overlap before .org 0x{a:04X} '
                        f'(ended at 0x{addr:04X})')
                addr = a
                last_org = a
            elif k == 'org_align':
                a = it['addr']
                if addr < a:
                    it['_pad'] = True
                    addr = a
                else:
                    it['_pad'] = False
            elif k == 'label':
                labels[it['name']] = addr
            elif k == 'ins':
                it['_addr'] = addr
                addr += it['size']
            elif k == 'data':
                it['_addr'] = addr
                addr += it['_size']
            elif k in ('jump', 'call'):
                it['_addr'] = addr
                addr += 3
            elif k in ('ljump', 'lcall'):
                it['_addr'] = addr
                addr += 2
            elif k == 'branch':
                it['_addr'] = addr
                pos = addr + it['pad']
                it['_opcode_pos'] = pos
                far_len = 4 if it.get('local_mb') else 5
                if not it['far']:
                    if ((pos & 0xFF) + 1 > 0xFF or
                            (it['_target_addr'] & 0xFF00) != (pos & 0xFF00)):
                        raise ValueError('Odyssey2 backend: near branch page mismatch')
                else:
                    if (pos & 0xFF) + far_len > 0xFF:
                        raise ValueError('Odyssey2 backend: far branch page mismatch')
                    if it.get('local_mb') and it['_target_addr'] < 0x800:
                        raise ValueError('Odyssey2 backend: local-MB branch target below 0x800')
                addr += it['pad'] + it['size']
            max_addr = max(max_addr, addr)
        for name, a in labels.items():
            if (name.startswith('rt_') or name.startswith('o2_stream')) and a < 0x800:
                raise ValueError(
                    f'Odyssey2 backend: runtime helper {name} at 0x{a:04X} is below '
                    f'the 0x800 MB1 boundary')
        self.labels = labels
        self.end_addr = max_addr
        if max_addr > 0x1000 and not self.allow_overflow:
            raise ValueError(
                f'Odyssey2 backend: ROM overflow {max_addr - 0x400} bytes '
                f'(3 KiB cartridge limit is 3072 bytes, ends at 0x{max_addr:04X})')

    def render(self) -> str:
        self.layout()
        out = ['.8048', '.org 0x0400']
        text_addrs: Dict[str, int] = {}
        if any(it['kind'] == 'label' for it in self.items):
            for it in self.items:
                if it['kind'] == 'label':
                    text_addrs[it['name']] = self.labels[it['name']]
        for it in self.items:
            k = it['kind']
            if k == 'org':
                out.append(f'.org 0x{it["addr"]:04X}')
            elif k == 'org_align':
                if it.get('_pad'):
                    out.append(f'.org 0x{it["addr"]:04X}')
            elif k == 'label':
                out.append(f'; {it["name"]} @ 0x{self.labels[it["name"]]:04X}')
            elif k == 'data':
                b = it['bytes']
                for off in range(0, len(b), 16):
                    chunk = b[off:off + 16]
                    out.append('  .db ' + ', '.join(f'0x{x:02X}' for x in chunk))
            elif k == 'ins':
                out.append('  ' + it['text'])
            elif k in ('jump', 'call'):
                target = self.labels.get(it['target'])
                if target is None:
                    raise ValueError(f"Odyssey2 asm: undefined label {it['target']}")
                out.append('  sel mb1' if target & 0x800 else '  sel mb0')
                out.append(f'  {"jmp" if k == "jump" else "call"} 0x{target:04X}')
            elif k in ('ljump', 'lcall'):
                target = self.labels.get(it['target'])
                if target is None:
                    raise ValueError(f"Odyssey2 asm: undefined label {it['target']}")
                out.append(f'  {"jmp" if k == "ljump" else "call"} 0x{target:04X}')
            elif k == 'branch':
                target = it['_target_addr']
                for _ in range(it['pad']):
                    out.append('  nop')
                if not it['far']:
                    out.append(f'  {it["cc"]} 0x{target:04X}')
                else:
                    inv = {'jz': 'jnz', 'jnz': 'jz', 'jc': 'jnc', 'jnc': 'jc'}[it['cc']]
                    pos = it['_opcode_pos']
                    far_len = 4 if it.get('local_mb') else 5
                    skip = pos + far_len
                    out.append(f'  {inv} 0x{skip:04X}')
                    if not it.get('local_mb'):
                        out.append('  sel mb1' if target & 0x800 else '  sel mb0')
                    out.append(f'  jmp 0x{target:04X}')
        # Pad the physical 3 KiB image to 0x1000 (the cartridge maps
        # 0x400..0xFFF; naive raw output stops at the last emitted byte).
        if self.end_addr < 0x1000:
            out.append('.org 0x0FFF')
            out.append('  .db 0x00')
        return '\n'.join(out) + '\n'


class O2Compiler(BaseDirectCompiler):
    """Direct P-code -> naken_asm .8048 assembly for the Odyssey 2."""

    # Hardware cset glyph indices derived from the VDC character ROM layout
    # (indices only; glyph data stays inside the O2EM/console character ROM).
    GLYPH_MAP = {
        '0': 0, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7,
        '8': 8, '9': 9, ':': 10, ' ': 12, '?': 13, 'L': 14, 'P': 15,
        '+': 16, 'W': 17, 'E': 18, 'R': 19, 'T': 20, 'U': 21, 'I': 22,
        'O': 23, 'Q': 24, 'S': 25, 'D': 26, 'F': 27, 'G': 28, 'H': 29,
        'J': 30, 'K': 31, 'A': 32, 'Z': 33, 'X': 34, 'C': 35, 'V': 36,
        'B': 37, 'M': 38, '.': 39, '-': 40, '=': 43, 'Y': 44, 'N': 45,
    }
    HEX_GLYPHS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 32, 37, 35, 26, 18, 27)
    # Leaf helpers (no helper calls) relocated after the page-F stream data
    # into otherwise unused cartridge tail bytes, keeping main code <= 0xE00.
    RELOCATE_HELPERS = {
        'rt_spawn_0', 'rt_spawn_1', 'rt_spawn_2', 'rt_spawn_3',
        'rt_spawn_4', 'rt_spawn_5', 'rt_clear_scene_keep',
        'rt_destroy_type_2', 'rt_frame_begin',
    }
    RELOCATE_HOLE_E = ('rt_spawn_0', 'rt_spawn_1', 'rt_spawn_2')
    RELOCATE_HOLE_F = ('rt_spawn_3', 'rt_spawn_4', 'rt_spawn_5')
    RELOCATE_TAIL_E = ('rt_clear_scene_keep', 'rt_destroy_type_2')
    RELOCATE_TAIL_F = ('rt_frame_begin',)
    # Page layout:
    #   E: main code may use 0xE00..0xE1F; 0xE20 hex lookup, 0xE24..0xE2F
    #      spawn stubs, 0xE30..0xE3F hex glyph table, 0xE40..0xE5B stream
    #      writer, 0xE5C.. data + tail helpers (32 bytes reserved max).
    #   F: 0xF00..0xF1B stream writer, 0xF20 joy lookup, 0xF24..0xF2F spawn
    #      stubs, 0xF30..0xF3F joy table, 0xF40.. data + tail helpers
    #      (34 bytes reserved max).
    PAGE_E = 0x0E00
    PAGE_F = 0x0F00
    PAGE_E_STREAM = PAGE_E + 0x40
    PAGE_E_DATA = PAGE_E + 0x5C
    PAGE_F_DATA = PAGE_F + 0x40
    PAGE_E_TAIL_RESERVE = 32
    PAGE_F_TAIL_RESERVE = 34
    PAGE_E_DATA_CAP = 0x100 - 0x5C - PAGE_E_TAIL_RESERVE
    PAGE_F_DATA_CAP = 0x100 - 0x40 - PAGE_F_TAIL_RESERVE

    def __init__(self, pcode_bytes: bytes):
        super().__init__(pcode_bytes, 'odyssey2')
        self._layout_storage()
        self.asm = _O2Asm()
        self.used_calls = set()
        self.page_data = [bytearray(), bytearray()]
        self.page_used = [0, 0]
        self.stream_requests = []
        self.next_pair = 0
        self.next_single = 0
        self.cur_event_end = 0
        self.cur_event_name = ''
        self.cur_self_type = None
        self.cur_has_self = False
        self.emitted_helpers = set()
        self.function_labels = {}
        self.event_labels = {}
        self.in_helper = False
        self.latch_known = None

    # ------------------------------------------------------------------
    # Static external RAM plan (128 bytes of 6810 RAM at 0x00..0x7F)
    # ------------------------------------------------------------------
    def _layout_storage(self):
        self.ext_cursor = 0
        self.addr = {}

        def alloc(name, size):
            addr = self.ext_cursor
            if addr + size > 0x80:
                raise ValueError(
                    f'Odyssey2 backend: external 6810 RAM overflow allocating {name} '
                    f'({addr + size} > 128 bytes)')
            self.addr[name] = addr
            self.ext_cursor += size
            return addr

        alloc('entities', 4 * self.slot_count)
        self.var_addrs = {}
        for ident in self.var_order:
            spec = self.var_specs[ident]
            if spec['kind'] == 'word':
                self.var_addrs[ident] = alloc(f'var_{ident}', 2)
            else:
                # Each O2 small script variable gets its own raw byte. The
                # external 6810 RAM has space, and avoiding bit packing makes
                # every store a plain byte write and every compare a byte XOR.
                addr = alloc(f'var_{ident}', 1)
                self.var_addrs[ident] = addr
                spec['shift'] = 0
                spec['o2_raw_byte'] = True
        alloc('active', self.slot_count)
        alloc('keys', 1)
        alloc('pressed', 1)
        alloc('cur_slot', 1)
        alloc('pend_flag', 1)
        if self.features['random']:
            alloc('random', 2)
        # Dynamic P-code registers: two direct pairs (R4/R5, R6/R7) and any
        # extra register spilled to external RAM.
        self.temp_map = {}
        self.direct_pairs_used = 0
        dyn = self.dynamic_regs
        for i, reg in enumerate(dyn[:2]):
            base = 4 + 2 * i
            self.temp_map[reg] = ('reg', base, base + 1)
            self.direct_pairs_used += 1
        for reg in dyn[2:]:
            lo = alloc(f'spill_r{reg}', 2)
            self.temp_map[reg] = ('ext', lo, lo + 1)
        self.state_end = self.ext_cursor
        if self.state_end < 1:
            self.state_end = 1
        # Internal RAM usage (user area 32..63):
        #   32..47 render sprite buffer (16 bytes: 4 sprites x 4 regs)
        #   48..59 render overflow glyph buffer (3 single chars x 4 regs)
        #   60..63 free for other helpers
        #   spawn/collision helpers use transient 36..47/32..35.
        if self.slot_count > 16:
            raise ValueError('Odyssey2 backend: static slot budget exceeded')

    # ------------------------------------------------------------------
    # Assembly helpers
    # ------------------------------------------------------------------
    def _fresh(self, stem='L'):
        return self.asm.fresh(stem)

    def _ins(self, text):
        self.asm.ins(text)

    def _label(self, name):
        self.asm.label(name)
        if not self.in_helper and not name.startswith('L_'):
            self.latch_known = None

    def _branch(self, cc, target):
        # Conditional branches preserve the MB latch on the fall-through path;
        # targets reset the tracked latch when their label is emitted.
        self.asm.branch(cc, target, local_mb=self.in_helper)

    def _jump(self, target):
        self.asm.jump(target, local_mb=self.in_helper)
        if not self.in_helper:
            self.latch_known = None

    def _call(self, label):
        self.used_calls.add(label)
        if self.in_helper:
            return self.asm.call(label, local_mb=True)
        is_helper = label.startswith('rt_') or label.startswith('o2_')
        if is_helper:
            if self.latch_known == 1:
                # Helper code lives above 0x800 and preserves MB1; after any
                # prior helper call in this straight-line block no new SEL is
                # needed before the CALL.
                item = self.asm.call(label, local_mb=True)
            else:
                item = self.asm.call(label, local_mb=False)
            self.latch_known = 1
        else:
            item = self.asm.call(label, local_mb=False)
            self.latch_known = None
        return item

    @staticmethod
    def _imm_lines_a(value):
        value &= 0xFF
        if value == 0:
            return ['clr a']
        return [f'mov a, #0x{value:02X}']

    def _emit_imm_a(self, value):
        for line in self._imm_lines_a(value):
            self._ins(line)

    def _emit_imm_reg(self, reg, value):
        self._ins(f'mov r{reg}, #0x{value & 0xFF:02X}')

    def _emit_store_ext_a(self, addr):
        self._ins(f'mov r0, #0x{addr:02X}')
        self._ins('movx @r0, a')

    def _emit_load_ext_a(self, addr, reg_ptr=0):
        self._ins(f'mov r{reg_ptr}, #0x{addr:02X}')
        self._ins(f'movx a, @r{reg_ptr}')

    def _emit_clear_ext(self, addr, count, ptr_reg=0, count_reg=2):
        if count <= 0:
            return
        self._ins(f'mov r{ptr_reg}, #0x{addr:02X}')
        self._ins(f'mov r{count_reg}, #0x{count:02X}')
        lbl = self._fresh('clear')
        self._label(lbl)
        self._ins('clr a')
        self._ins(f'movx @r{ptr_reg}, a')
        self._ins(f'inc r{ptr_reg}')
        self._ins(f'dec r{count_reg}')
        self._ins(f'mov a, r{count_reg}')
        self._branch('jnz', lbl)
        self._label(lbl + '_done')

    def _temp_kind(self, reg):
        if reg not in self.temp_map:
            raise ValueError(f'Odyssey2 backend: P-code register r{reg} has no static temporary')
        return self.temp_map[reg]

    def _load_temp_to_scratch(self, reg, dst_lo, dst_hi):
        kind, a, b = self._temp_kind(reg)
        if kind == 'reg':
            self._ins(f'mov a, r{a}')
            self._ins(f'mov r{dst_lo}, a')
            self._ins(f'mov a, r{b}')
            self._ins(f'mov r{dst_hi}, a')
        else:
            if dst_lo == 2:
                # Preserve R0/R1 (the other operand) while using R0 as the
                # MOVX pointer; XCH stages the restored R0 through R2.
                self._ins('mov a, r0')
                self._ins('mov r2, a')
                self._ins(f'mov r0, #0x{b:02X}')
                self._ins('movx a, @r0')
                self._ins('mov r3, a')
                self._ins(f'mov r0, #0x{a:02X}')
                self._ins('movx a, @r0')
                self._ins('xch a, r2')
                self._ins('mov r0, a')
            else:
                # Load high byte first through R0 then low; works for R0/R1.
                self._ins(f'mov r0, #0x{b:02X}')
                self._ins('movx a, @r0')
                self._ins(f'mov r{dst_hi}, a')
                self._ins(f'mov r0, #0x{a:02X}')
                self._ins('movx a, @r0')
                self._ins(f'mov r{dst_lo}, a')

    def _store_scratch_to_temp(self, reg, src_lo, src_hi):
        kind, a, b = self._temp_kind(reg)
        if kind == 'reg':
            self._ins(f'mov a, r{src_lo}')
            self._ins(f'mov r{a}, a')
            self._ins(f'mov a, r{src_hi}')
            self._ins(f'mov r{b}, a')
        else:
            # Save lo/hi through internal scratch? R0/R1 are pointer regs and
            # may coincide with source; move through R? Use internal RAM 36/37
            # only when needed. Here callers pass src pair in R0/R1 mostly.
            if (src_lo, src_hi) == (0, 1):
                self._ins('mov a, r0')
                self._ins('mov r1, a')  # wrong if R1 needed below; handled below
            # Robust sequence: copy source bytes to internal RAM 32/33 using R0.
            # This routine is only used for spilled dynamic registers.
            self._ins(f'mov r0, #0x{a:02X}')
            self._ins(f'movx a, @r0')
            raise AssertionError('unreachable')
        return

    def _store_result_R0R1_to_temp(self, reg):
        kind, a, b = self._temp_kind(reg)
        if kind == 'reg':
            self._ins(f'mov a, r0')
            self._ins(f'mov r{a}, a')
            self._ins(f'mov a, r1')
            self._ins(f'mov r{b}, a')
        else:
            # Save low byte in internal RAM 32 while storing high, then write
            # both back with fresh pointers (R0/R1 are safe after saving both
            # via R? Use R2/R3? They may hold other scratch; use internal with
            # R0/R1 carefully: copy R0->R2, R1->R3? R2/R3 scratch free at call sites).
            self._ins('mov a, r0')
            self._ins('mov r2, a')
            self._ins('mov a, r1')
            self._ins('mov r3, a')
            self._ins(f'mov r0, #0x{a:02X}')
            self._ins('mov a, r2')
            self._ins('movx @r0, a')
            self._ins(f'mov r0, #0x{b:02X}')
            self._ins('mov a, r3')
            self._ins('movx @r0, a')

    def _load_operand_to_scratch(self, env, reg, dst_lo, dst_hi):
        if reg in env:
            v = _wrap16(env[reg])
            self._emit_imm_reg(dst_lo, v & 0xFF)
            self._emit_imm_reg(dst_hi, (v >> 8) & 0xFF)
        else:
            self._load_temp_to_scratch(reg, dst_lo, dst_hi)

    def _load_constant_to_scratch(self, value, dst_lo, dst_hi):
        v = _wrap16(value)
        self._emit_imm_reg(dst_lo, v & 0xFF)
        self._emit_imm_reg(dst_hi, (v >> 8) & 0xFF)

    def _load_operand_low_to_R0(self, env, reg):
        if reg in env:
            self._emit_imm_reg(0, env[reg] & 0xFF)
            return
        kind, a, b = self._temp_kind(reg)
        if kind == 'reg':
            self._ins(f'mov a, r{a}')
            self._ins('mov r0, a')
        else:
            self._ins(f'mov r0, #0x{a:02X}')
            self._ins('movx a, @r0')
            self._ins('mov r0, a')

    # ------------------------------------------------------------------
    # Page table / stream allocation (MOVP tables live in page E/F)
    # ------------------------------------------------------------------
    def _alloc_page_data(self, raw: bytes, what: str = 'stream'):
        raw = bytes(raw)
        n = len(raw)
        if n == 0:
            raise ValueError('Odyssey2 backend: empty page table allocation')
        if n > max(self.PAGE_E_DATA_CAP, self.PAGE_F_DATA_CAP):
            raise ValueError(
                f'Odyssey2 backend: {what} is {n} bytes; exceeds page data area')
        req = {'raw': raw, 'what': what, 'n': n, 'fixups': []}
        self.stream_requests.append(req)
        return req

    def _resolve_streams(self):
        reqs = self.stream_requests
        sizes = [r['n'] for r in reqs]
        total = sum(sizes)
        cap_e = self.PAGE_E_DATA_CAP
        cap_f = self.PAGE_F_DATA_CAP
        # Exact subset-sum packing: E gets a subset <= cap_e and F the rest
        # <= cap_f, preferring the fullest E page.  This handles the tight
        # 3 KiB case where a greedy allocator strands large text streams.
        sums = {0: 0}
        for i, s in enumerate(sizes):
            for sm, mask in list(sums.items()):
                ns = sm + s
                if ns <= cap_e and ns not in sums:
                    sums[ns] = mask | (1 << i)
        best = None
        for sm in sorted(sums, reverse=True):
            if total - sm <= cap_f:
                best = (sm, sums[sm])
                break
        if best is None:
            raise ValueError(
                f'Odyssey2 backend: page E/F stream tables overflow (total '
                f'{total} bytes; E cap {cap_e}, F cap {cap_f}; '
                f'sizes {sizes})')
        _sm, mask = best
        bases = (0x5C, 0x40)
        used = [0, 0]
        self.page_data = [bytearray(), bytearray()]
        for i, req in enumerate(reqs):
            page = 0 if ((mask >> i) & 1) else 1
            low = bases[page] + used[page]
            used[page] += req['n']
            self.page_data[page] += req['raw']
            req['page'] = page
            req['low'] = low
        self.page_used = used
        for req in reqs:
            for kind, item in req['fixups']:
                if kind == 'mov':
                    item['text'] = f'mov r2, #0x{req["low"]:02X}'
                    item['size'] = 2
                elif kind == 'call':
                    item['target'] = 'o2_stream_E' if req['page'] == 0 else 'o2_stream_F'
                else:
                    raise ValueError(f'Odyssey2 backend: bad stream fixup {kind}')

    def _stream_call(self, chunks, what='text stream'):
        raw = bytearray()
        for dest, data in chunks:
            if len(data) == 0:
                continue
            if len(data) > 255:
                raise ValueError('Odyssey2 backend: stream chunk too large')
            raw.append(dest & 0xFF)
            raw.append(len(data))
            raw += data
        raw += b'\x00\x00'
        req = self._alloc_page_data(raw, what)
        mov_item = self.asm.ins('mov r2, #0x00')
        call_item = self._call('o2_stream_E')
        req['fixups'].append(('mov', mov_item))
        req['fixups'].append(('call', call_item))

    # ------------------------------------------------------------------
    # Coordinate mapping and text helpers
    # ------------------------------------------------------------------
    def _map_text_y(self, sy: int, var: bool = False) -> int:
        # VDC character glyphs are 7 ink rows doubled to 14 output scanlines.
        # Scale the 200-line script space by 7/4 so 8-pixel text rows stay
        # separated (sy=8 -> 14 scanlines) while all titles remain on screen.
        y = 4 + (int(sy) * 7) // 4
        if y < 2:
            y = 2
        if y > 230:
            y = 230
        y &= 0xFE
        return y

    def _map_text_x(self, sx: int) -> int:
        if self.features['tilemap']:
            return max(0, int(sx) >> 1)
        return max(0, int(sx))

    def _reset_text_alloc(self):
        self.next_pair = 0
        self.next_single = 0

    def _glyph_ptr(self, glyph: int, y: int):
        ptr = (glyph * 8 - (y >> 1)) & 0x1FF
        return ptr & 0xFF, (ptr >> 8) & 1

    def _emit_draw_static_text(self, text_id: int, sx: int, sy: int):
        if text_id >= len(self.texts):
            raise ValueError(f'Odyssey2 backend: invalid text id {text_id}')
        glyphs = []
        for ch in self.texts[text_id]:
            if ch == ' ':
                continue
            if ch not in self.GLYPH_MAP:
                raise ValueError(
                    f'Odyssey2 backend: character {ch!r} in text {text_id} has no '
                    f'VDC character-ROM glyph mapping')
            glyphs.append(self.GLYPH_MAP[ch])
        if not glyphs:
            return
        y = self._map_text_y(sy)
        base_x = self._map_text_x(sx)
        n = len(glyphs)
        chunks = []
        if n >= 5 and self.next_pair < 2:
            pair = self.next_pair
            self.next_pair += 1
            suffix_n = max(0, n - 8)
            if suffix_n:
                last_start = base_x + 64 + 8 * (suffix_n - 1)
            else:
                last_start = base_x + 8 * (min(n, 8) - 1)
            if last_start > 148:
                base_x -= last_start - 148
            base_x = max(0, base_x)
            pair_base = 0x40 if pair == 0 else 0x60
            g8 = glyphs[:8] + [12] * max(0, 8 - n)
            data32 = bytearray()
            for quad_x, glist in ((base_x + 8, (g8[0], g8[2], g8[4], g8[6])),
                                  (base_x + 16, (g8[1], g8[3], g8[5], g8[7]))):
                for g in glist:
                    pl, ph = self._glyph_ptr(g, y)
                    data32 += bytes((y, quad_x & 0xFF, pl, 0x0E | ph))
            chunks.append((pair_base, bytes(data32)))
            suffix = glyphs[8:]
            if suffix:
                if self.next_single + len(suffix) > 12:
                    raise ValueError('Odyssey2 backend: single-char VDC slot overflow')
                slot0 = self.next_single
                self.next_single += len(suffix)
                data = bytearray()
                for i, g in enumerate(suffix):
                    xg = base_x + 64 + 8 * i + 8
                    pl, ph = self._glyph_ptr(g, y)
                    data += bytes((y, xg & 0xFF, pl, 0x0E | ph))
                chunks.append((0x10 + 4 * slot0, bytes(data)))
        else:
            if self.next_single + n > 12:
                raise ValueError(
                    f'Odyssey2 backend: static text needs {n} single VDC chars, '
                    f'only {12 - self.next_single} free')
            last_start = base_x + 8 * (n - 1)
            if last_start > 148:
                base_x -= last_start - 148
            base_x = max(0, base_x)
            slot0 = self.next_single
            self.next_single += n
            data = bytearray()
            for i, g in enumerate(glyphs):
                xg = base_x + 8 * i + 8
                pl, ph = self._glyph_ptr(g, y)
                data += bytes((y, xg & 0xFF, pl, 0x0E | ph))
            chunks.append((0x10 + 4 * slot0, bytes(data)))
        self._stream_call(chunks, f'text {text_id}')

    def _emit_draw_var(self, var_id: int, sx: int, sy: int):
        if var_id >= len(self.program.variables):
            raise ValueError(f'Odyssey2 backend: invalid variable {var_id}')
        kind = self.program.variables[var_id][2]
        if kind == VAR_STRING:
            return
        if self.next_single + 4 > 12:
            raise ValueError('Odyssey2 backend: no single VDC slots for draw_var')
        slot0 = self.next_single
        self.next_single += 4
        x = self._map_text_x(sx)
        max_x = 148 - 8 * 3
        if x > max_x:
            x = max_x
        if x < 0:
            x = 0
        y = self._map_text_y(sy)
        dest = 0x10 + 4 * slot0
        self._call(f'rt_ldvar_{var_id}')
        self._emit_imm_reg(2, dest)
        self._emit_imm_reg(3, y)
        self._emit_imm_a(x + 8)
        self._call('rt_draw_var')

    # ------------------------------------------------------------------
    # Comparison / condition lowering (fused with JMP_FALSE)
    # ------------------------------------------------------------------
    @staticmethod
    def _swap_cmp(op: str) -> str:
        return {'CMP_LT': 'CMP_GT', 'CMP_GT': 'CMP_LT', 'CMP_LE': 'CMP_GE',
                'CMP_GE': 'CMP_LE', 'CMP_EQ': 'CMP_EQ', 'CMP_NE': 'CMP_NE'}[op]

    def _operand_is_direct(self, env, reg):
        if reg in env:
            return False, None
        kind, a, b = self._temp_kind(reg)
        if kind == 'reg':
            return True, (a, b)
        return False, None

    def _operand_is_const(self, env, reg):
        return reg in env

    def _emit_sub_const_scratch(self, op, rlo, rhi, k, target):
        """Branch to target when (temp op K) is false. rlo/rhi are temp regs."""
        if op in ('CMP_EQ', 'CMP_NE'):
            if k == 0:
                self._ins(f'mov a, r{rlo}')
                self._ins(f'orl a, r{rhi}')
            else:
                klo, khi = k & 0xFF, (k >> 8) & 0xFF
                if klo == 0:
                    self._ins(f'mov a, r{rlo}')
                else:
                    self._ins(f'mov a, r{rlo}')
                    self._ins(f'xrl a, #0x{klo:02X}')
                self._ins('mov r0, a')
                if khi == 0:
                    self._ins(f'mov a, r{rhi}')
                else:
                    self._ins(f'mov a, r{rhi}')
                    self._ins(f'xrl a, #0x{khi:02X}')
                self._ins('orl a, r0')
            # EQ true when A==0; branch_false when nonzero -> jnz.
            self._branch('jnz' if op == 'CMP_EQ' else 'jz', target)
            return
        # Signed ordering: rewrite as sign of temp - C.
        if op in ('CMP_LT', 'CMP_GE'):
            c = _wrap16(k)
        else:  # GT / LE -> compare against K+1
            c = _wrap16(k + 1)
        c_neg = (-c) & 0xFFFF
        nlo, nhi = c_neg & 0xFF, (c_neg >> 8) & 0xFF
        if c == 0:
            self._ins(f'mov a, r{rhi}')
            self._ins('anl a, #0x80')
        else:
            self._ins(f'mov a, r{rlo}')
            self._ins(f'add a, #0x{nlo:02X}')
            self._ins(f'mov a, r{rhi}')
            self._ins(f'addc a, #0x{nhi:02X}')
            self._ins('anl a, #0x80')
        # condition true = sign bit set for LT/LE; clear for GE/GT.
        if op in ('CMP_LT', 'CMP_LE'):
            # branch false when sign clear -> jz
            self._branch('jz', target)
        else:
            # GE/GT condition true when sign clear; false when set -> jnz
            self._branch('jnz', target)

    def _emit_sub_direct_direct(self, op, x, y, target):
        xlo, xhi = x
        ylo, yhi = y
        if op in ('CMP_EQ', 'CMP_NE'):
            self._ins(f'mov a, r{xlo}')
            self._ins(f'xrl a, r{ylo}')
            self._ins('mov r0, a')
            self._ins(f'mov a, r{xhi}')
            self._ins(f'xrl a, r{yhi}')
            self._ins('orl a, r0')
            self._branch('jnz' if op == 'CMP_EQ' else 'jz', target)
            return
        if op in ('CMP_GT', 'CMP_LE'):
            x, y = y, x
            xlo, xhi = x
            ylo, yhi = y
        # diff = X - Y in 16-bit; negate Y into R0/R1 then add X.
        self._ins(f'mov a, r{ylo}')
        self._ins('cpl a')
        self._ins('add a, #0x01')
        self._ins('mov r0, a')
        self._ins(f'mov a, r{yhi}')
        self._ins('cpl a')
        self._ins('addc a, #0x00')
        self._ins('mov r1, a')
        self._ins('mov a, r0')
        self._ins(f'add a, r{xlo}')
        self._ins('mov r0, a')  # keep carry? MOV doesn't alter carry
        self._ins('mov a, r1')
        self._ins(f'addc a, r{xhi}')
        self._ins('anl a, #0x80')
        # LT/GT compute a difference whose sign bit set means the condition
        # is true; GE/LE swap the operands so sign clear means true.
        if op in ('CMP_LT', 'CMP_GT'):
            self._branch('jz', target)
        else:
            self._branch('jnz', target)

    def _emit_cmp_branch_false(self, op, b, c, env, target):
        b_const = b in env
        c_const = c in env
        if b_const and c_const:
            vb, vc = _wrap16(env[b]), _wrap16(env[c])
            res = {'CMP_LT': vb < vc, 'CMP_GT': vb > vc, 'CMP_EQ': vb == vc,
                   'CMP_NE': vb != vc, 'CMP_LE': vb <= vc, 'CMP_GE': vb >= vc}[op]
            if not res:
                self._jump(target)
            return
        if c_const:
            k = env[c]
            if not b_const:
                ok, pair = self._operand_is_direct(env, b)
                if ok:
                    self._emit_sub_const_scratch(op, pair[0], pair[1], k, target)
                    return
            # Spill / fallback materialize into scratch R0/R1/R2/R3.
            self._load_operand_to_scratch(env, b, 0, 1)
            self._load_constant_to_scratch(k, 2, 3)
            # Treat R2/R3 as constant? Use generic scratch-diff with R0/R1 and R2/R3
            self._emit_sub_scratch_generic(op, (0, 1), (2, 3), target)
            return
        if b_const:
            # Swap relation so constant is on right.
            self._emit_cmp_branch_false(self._swap_cmp(op), c, b, env, target)
            return
        # Both dynamic.
        ok_b, pair_b = self._operand_is_direct(env, b)
        ok_c, pair_c = self._operand_is_direct(env, c)
        if ok_b and ok_c:
            self._emit_sub_direct_direct(op, pair_b, pair_c, target)
            return
        self._load_operand_to_scratch(env, b, 0, 1)
        self._load_operand_to_scratch(env, c, 2, 3)
        self._emit_sub_scratch_generic(op, (0, 1), (2, 3), target)

    def _emit_sub_scratch_generic(self, op, x, y, target):
        # Here x/y are scratch register pairs; same algorithm as direct regs.
        self._emit_sub_direct_direct(op, x, y, target)

    def _emit_condition_branch_false(self, op, b, c, env, target):
        if op.startswith('CMP_'):
            self._emit_cmp_branch_false(op, b, c, env, target)
            return
        if op in ('KEY_DOWN', 'KEY_PRESSED'):
            if b >= 7:
                self._jump(target)
                return
            addr = self.addr['keys'] if op == 'KEY_DOWN' else self.addr['pressed']
            self._emit_load_ext_a(addr)
            self._ins(f'anl a, #0x{1 << b:02X}')
            self._branch('jz', target)
            return
        if op == 'COLLISION':
            if b >= 16 or b not in self.slot_ranges:
                self._jump(target)
                return
            self._call(f'rt_collide_{b}')
            self._branch('jz', target)
            return
        raise ValueError(f'Odyssey2 backend: unsupported fused condition {op}')

    def _emit_branch_if_false_A(self, target):
        self._branch('jz', target)

    # ------------------------------------------------------------------
    # P-code events and lowering
    # ------------------------------------------------------------------
    def _event_label(self, name):
        return 'ev_' + name.replace('-', '_')

    def _emit_events(self):
        for name, begin, end in self.events:
            self._reset_text_alloc()
            self.cur_event_name = name
            self.cur_event_end = end
            self.cur_self_type = self.event_self_type(name)
            self.cur_has_self = name != 'world'
            if name.startswith('function_'):
                self.function_labels[begin] = self._event_label(name)
            self.event_labels[name] = self._event_label(name)
        for name, begin, end in self.events:
            label = self._event_label(name)
            self.cur_event_name = name
            self.cur_event_end = end
            self.cur_self_type = self.event_self_type(name)
            self.cur_has_self = name != 'world'
            self._reset_text_alloc()
            self._label(label)
            env = {}
            self._emit_event_linear(begin, end, name, env)
            self._label(label + '_end')
            self._ins('ret')

    def _emit_event_linear(self, begin, end, src_event, env):
        ops = self.ops_by_event[src_event]
        labels = self.targets_by_event[src_event]
        prefix = src_event
        k = begin
        while k < end:
            ip = k
            if ip in labels:
                env.clear()
                self._reset_text_alloc()
                self.latch_known = None
            op, a, b, c, imm, simm = ops[ip]
            local = f'L_{prefix}_{ip}'
            self._label(local)
            # Peephole fusions for the recurring P-code statement idioms.
            advanced = self._try_fuse_event_pattern(k, end, ops, labels, env, src_event, prefix)
            if advanced is not None:
                k = advanced
                continue
            if op in ('CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE',
                      'KEY_DOWN', 'KEY_PRESSED', 'COLLISION'):
                nxt_ip = ip + 1
                fused = False
                if nxt_ip < end and nxt_ip not in labels:
                    nb = ops[nxt_ip]
                    if nb[0] == 'JMP_FALSE' and nb[1] == a:
                        fused = True
                        target_ip = nb[4]
                        target = f'L_{prefix}_{target_ip}'
                if fused:
                    self._emit_condition_branch_false(op, b, c, env, target)
                    env.pop(a, None)
                    k += 2
                    continue
                raise ValueError(
                    f'Odyssey2 backend: unfused condition {op} at {src_event}:{ip}')
            self._lower_event_op(op, a, b, c, imm, simm, ip, env, src_event, prefix)
            k += 1

    @staticmethod
    def _norm_cmp_op(op):
        return {'CMP_LT': 'CMP_LT', 'CMP_GT': 'CMP_GT', 'CMP_EQ': 'CMP_EQ',
                'CMP_NE': 'CMP_NE', 'CMP_LE': 'CMP_LE', 'CMP_GE': 'CMP_GE'}.get(op)

    def _try_fuse_event_pattern(self, ip, end, ops, labels, env, src_event, prefix):
        # Pattern C: GET_PROP t,prop ; ADDI/SUBI t,t,delta ; SET_PROP prop,t
        if ip + 2 < end:
            o0 = ops[ip]
            if o0[0] == 'GET_PROP' and ip + 1 not in labels and ip + 2 not in labels:
                o1 = ops[ip + 1]
                o2 = ops[ip + 2]
                if (o1[0] in ('ADDI', 'SUBI') and o1[1] == o0[1] and o1[2] == o0[1] and
                        o2[0] == 'SET_PROP' and o2[1] == o0[2] and o2[2] == o0[1]):
                    prop = o0[2]
                    small = _s8(o1[3])
                    delta = small if o1[0] == 'ADDI' else -small
                    label = f'rt_adj_{prop}_{"p" if delta >= 0 else "m"}{abs(delta)}'
                    self._call(label)
                    env.pop(o0[1], None)
                    return ip + 3
        # Patterns A/B: (GET_PROP|LOAD_VAR) t,... ; LOADI c,K ; CMP op,res,b,c ; JMP_FALSE
        if ip + 3 < end:
            o0, o1, o2, o3 = ops[ip], ops[ip + 1], ops[ip + 2], ops[ip + 3]
            if (o0[0] in ('GET_PROP', 'LOAD_VAR') and o1[0] == 'LOADI' and
                    o2[0].startswith('CMP_') and o3[0] == 'JMP_FALSE' and
                    o3[1] == o2[1]):
                if any(q in labels for q in (ip + 1, ip + 2, ip + 3)):
                    return None
                t = o0[1]
                cst = o1[1]
                kconst = o1[5]
                cmp_dest = o2[1]
                cb, cc = o2[2], o2[3]
                if t == cst or cmp_dest == cst:
                    return None
                if cb == t and cc == cst:
                    opn = o2[0]
                elif cb == cst and cc == t:
                    opn = self._swap_cmp(o2[0])
                else:
                    return None
                target = f'L_{prefix}_{o3[4]}'
                if o0[0] == 'GET_PROP':
                    self._call(f'rt_gp{o0[2]}')
                    self._emit_sub_const_scratch(opn, 0, 1, kconst, target)
                else:
                    var_id = o0[2]
                    spec = self.var_specs.get(var_id)
                    if spec is None or spec['kind'] != 'packed' or opn not in ('CMP_EQ', 'CMP_NE'):
                        return None
                    kk = _s16(kconst)
                    if kk < 0 or kk > spec['mask']:
                        cond_true = (opn == 'CMP_NE')
                        if not cond_true:
                            self._jump(target)
                    else:
                        if spec.get('o2_raw_byte'):
                            maskbits = 0xFF
                            valbits = kk & 0xFF
                        else:
                            maskbits = (spec['mask'] << spec['shift']) & 0xFF
                            valbits = (kk << spec['shift']) & 0xFF
                        addr = self.var_addrs[var_id]
                        self._ins(f'mov r0, #0x{addr:02X}')
                        self._ins('movx a, @r0')
                        if maskbits != 0xFF:
                            self._ins(f'anl a, #0x{maskbits:02X}')
                        if valbits:
                            self._ins(f'xrl a, #0x{valbits:02X}')
                        # EQ true when A==0; branch false when nonzero -> jnz.
                        self._branch('jnz' if opn == 'CMP_EQ' else 'jz', target)
                env[cst] = _wrap16(kconst)
                env.pop(t, None)
                if cmp_dest != t:
                    env.pop(cmp_dest, None)
                return ip + 4
        return None

    def _lower_event_op(self, op, a, b, c, imm, simm, ip, env, src_event, prefix):
        def lbl(target_ip):
            return f'L_{prefix}_{target_ip}'

        if op == 'NOP':
            return
        if op == 'LOADI':
            env[a] = _wrap16(simm)
            return
        if op == 'MOV':
            if b in env:
                env[a] = env[b]
                return
            self._load_operand_to_scratch(env, b, 0, 1)
            self._store_result_R0R1_to_temp(a)
            env.pop(a, None)
            return
        if op in ('ADD', 'SUB'):
            if b in env and c in env:
                env[a] = self._fold_pure(op, env[b], env[c])
                return
            self._load_operand_to_scratch(env, b, 0, 1)
            self._load_operand_to_scratch(env, c, 2, 3)
            self._call('rt_add16' if op == 'ADD' else 'rt_sub16')
            self._store_result_R0R1_to_temp(a)
            env.pop(a, None)
            return
        if op in ('MUL', 'DIV', 'MOD', 'BIT_AND', 'BIT_OR', 'BIT_XOR', 'SHL', 'SHR'):
            if b in env and c in env:
                env[a] = self._fold_pure(op, env[b], env[c])
                return
            raise ValueError(f'Odyssey2 backend: dynamic {op} at {src_event}:{ip} is unsupported')
        if op in ('ADDI', 'SUBI'):
            small = _s8(c)
            if b in env:
                val = env[b] + small if op == 'ADDI' else env[b] - small
                env[a] = _wrap16(val)
                return
            # Inline 16-bit add/sub constant for direct temporary pairs.
            ok_b, pair_b = self._operand_is_direct(env, b)
            ok_a, pair_a = self._operand_is_direct(env, a)
            if ok_b and ok_a:
                blo, bhi = pair_b
                alo, ahi = pair_a
                delta = small if op == 'ADDI' else -small
                delta16 = _wrap16(delta)
                nlo, nhi = delta16 & 0xFF, (delta16 >> 8) & 0xFF
                if nlo == 0:
                    if alo != blo:
                        self._ins(f'mov a, r{blo}')
                        self._ins(f'mov r{alo}, a')
                    self._ins('clr c')
                    self._ins(f'mov a, r{bhi}')
                    self._ins(f'addc a, #0x{nhi:02X}')
                    self._ins(f'mov r{ahi}, a')
                else:
                    self._ins(f'mov a, r{blo}')
                    self._ins(f'add a, #0x{nlo:02X}')
                    self._ins(f'mov r{alo}, a')
                    self._ins(f'mov a, r{bhi}')
                    self._ins(f'addc a, #0x{nhi:02X}')
                    self._ins(f'mov r{ahi}, a')
                env.pop(a, None)
                return
            self._load_operand_to_scratch(env, b, 0, 1)
            delta = _wrap16(small if op == 'ADDI' else -small)
            self._load_constant_to_scratch(delta, 2, 3)
            self._call('rt_add16')
            self._store_result_R0R1_to_temp(a)
            env.pop(a, None)
            return
        if op in ('CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE'):
            # Fused comparisons are consumed by _emit_event_linear.
            raise ValueError(f'Odyssey2 backend: unfused {op} at {src_event}:{ip}')
        if op == 'JMP':
            env.clear()
            self._jump(lbl(imm))
            return
        if op == 'JMP_FALSE':
            if a in env:
                if env[a]:
                    return
                env.clear()
                self._jump(lbl(imm))
                return
            ok, pair = self._operand_is_direct(env, a)
            if ok:
                self._ins(f'mov a, r{pair[0]}')
                self._ins(f'orl a, r{pair[1]}')
            else:
                self._load_temp_to_scratch(a, 0, 1)
                self._ins('mov a, r0')
                self._ins('orl a, r1')
            self._branch('jz', lbl(imm))
            env.pop(a, None)
            return
        if op == 'RET':
            # All RETs in the reference programs are tail returns; event
            # routines emit one RET at their end. Early returns become RET.
            ops = self.ops_by_event[src_event]
            if not all(ops[q][0] in ('RET', 'NOP') for q in range(ip + 1, self.cur_event_end)):
                self._ins('ret')
            env.clear()
            return
        if op == 'CALL':
            if imm not in self.function_labels:
                raise ValueError(f'Odyssey2 backend: invalid CALL target {imm}')
            self._call(self.function_labels[imm])
            return
        if op == 'GET_PROP':
            if b > 5:
                raise ValueError(f'Odyssey2 backend: invalid property {b}')
            self._call(f'rt_gp{b}')
            self._store_result_R0R1_to_temp(a)
            env.pop(a, None)
            return
        if op == 'SET_PROP':
            if a > 5:
                raise ValueError(f'Odyssey2 backend: invalid property {a}')
            if a == 2:
                if b not in env:
                    raise ValueError(f'Odyssey2 backend: dynamic graph value at {src_event}:{ip}')
                dense = self.graph_map.get(env[b], 0)
                self._emit_imm_reg(0, dense & 0xFF)
                self._call('rt_sp2')
            else:
                self._load_operand_low_to_R0(env, b)
                self._call(f'rt_sp{a}')
            return
        if op == 'SET_POSITION':
            self._load_operand_low_to_R0(env, b)
            self._call('rt_sp0')
            self._load_operand_low_to_R0(env, c)
            self._call('rt_sp1')
            return
        if op in ('KEY_DOWN', 'KEY_PRESSED'):
            raise ValueError(f'Odyssey2 backend: unfused {op} at {src_event}:{ip}')
        if op == 'SPAWN':
            if a not in self.capacities or self.capacities[a] <= 0:
                raise ValueError(f'Odyssey2 backend: SPAWN of undeclared/zero-capacity blueprint {a}')
            if b not in env or c not in env:
                raise ValueError(
                    f'Odyssey2 backend: dynamic SPAWN coordinates at {src_event}:{ip} '
                    f'are unsupported by the static 8048 allocator')
            x = max(0, min(640, int(env[b])))
            y = max(0, min(240, int(env[c])))
            self._emit_imm_reg(0, x & 0xFF)
            self._emit_imm_reg(1, (x >> 8) & 0xFF)
            self._emit_imm_reg(2, y & 0xFF)
            self._call(f'rt_spawn_{a}')
            return
        if op == 'DESTROY':
            self._call('rt_destroy_self')
            env.clear()
            self._ins('ret')
            return
        if op == 'DESTROY_ENTITIES':
            if a in self.slot_ranges:
                self._call(f'rt_destroy_type_{a}')
            if self.cur_self_type == a:
                self._ins('ret')
            return
        if op == 'DESTROY_ALL':
            self._call('rt_destroy_all')
            if self.cur_has_self:
                self._ins('ret')
            return
        if op == 'CLEAR_SCENE':
            self._call('rt_clear_scene_keep' if self.cur_has_self else 'rt_clear_scene_all')
            return
        if op == 'COLLISION':
            raise ValueError(f'Odyssey2 backend: unfused COLLISION at {src_event}:{ip}')
        if op == 'LOAD_VAR':
            if b >= len(self.program.variables):
                raise ValueError(f'Odyssey2 backend: invalid variable {b}')
            self._call(f'rt_ldvar_{b}')
            self._store_result_R0R1_to_temp(a)
            env.pop(a, None)
            return
        if op == 'STORE_VAR':
            if a >= len(self.program.variables):
                raise ValueError(f'Odyssey2 backend: invalid variable {a}')
            kind = self.program.variables[a][2]
            if kind == VAR_STRING:
                return
            spec = self.var_specs.get(a)
            if spec is not None and spec['kind'] == 'packed':
                self._load_operand_low_to_R0(env, b)
            else:
                self._load_operand_to_scratch(env, b, 0, 1)
            self._call(f'rt_stvar_{a}')
            return
        if op in ('COPY_VAR', 'SAVE_VAR', 'RESTORE_VAR'):
            return
        if op in ('PLAY_SOUND', 'PLAY_MUSIC', 'STOP_SOUND_EFFECTS', 'STOP_MUSIC'):
            return
        if op in ('LOAD_RESOURCE', 'UNLOAD_RESOURCE'):
            return
        if op in ('SET_TILEMAP', 'CLEAR_TILEMAP'):
            return
        if op in ('SET_FADE_COLOR', 'FADE_IN', 'FADE_OUT', 'SET_FONT', 'SET_TEXT_COLOR',
                  'SET_RENDER_MODE', 'SET_MODE', 'DRAW_BACKGROUND', 'DRAW_BACKGROUND_LAYER',
                  'CLEAR_BACKGROUND', 'START_SCROLL', 'STOP_SCROLL'):
            return
        if op == 'MATH':
            arity = 1 if b in (0, 1, 6, 7, 8) else 2 if b in (2, 3, 4) else 3
            args = [env.get(c + i) for i in range(arity)]
            v = self._eval_math_static(b, args)
            if v is None:
                raise ValueError(f'Odyssey2 backend: dynamic MATH at {src_event}:{ip} is unsupported')
            env[a] = _wrap16(v)
            return
        if op == 'DRAW_TEXT':
            if a >= len(self.texts):
                raise ValueError(f'Odyssey2 backend: invalid text id {a}')
            if b not in env or c not in env:
                raise ValueError(
                    f'Odyssey2 backend: dynamic text coordinates at {src_event}:{ip} '
                    f'are unsupported')
            self._emit_draw_static_text(a, int(env[b]), int(env[c]))
            return
        if op == 'DRAW_VAR':
            if b not in env or c not in env:
                raise ValueError(
                    f'Odyssey2 backend: dynamic HUD coordinates at {src_event}:{ip} '
                    f'are unsupported')
            self._emit_draw_var(a, int(env[b]), int(env[c]))
            return
        if op == 'DRAW_STRING':
            raise ValueError('Odyssey2 backend: DRAW_STRING is not supported')
        if op in ('DRAW_SPRITE', 'DRAW_SPRITE_WORLD'):
            return
        if op == 'RANDOM_PROP':
            if a > 5:
                raise ValueError(f'Odyssey2 backend: invalid property {a}')
            self._load_operand_to_scratch(env, b, 0, 1)
            self._load_operand_to_scratch(env, c, 2, 3)
            self._call('rt_random_range')
            self._call(f'rt_sp{a}')
            return
        if op == 'RANDOM_SEED':
            return
        raise ValueError(f'Odyssey2 backend: unsupported opcode {op} at {src_event}:{ip}')

    # ------------------------------------------------------------------
    # Startup / main loop / top-level generation
    # ------------------------------------------------------------------
    def _build_init_stream(self):
        chunks = []
        # Unlock display and program background/audio/static sprite shapes.
        chunks.append((0xA0, bytes((0x00,))))
        chunks.append((0xA3, bytes((0x08,))))  # dark blue background
        if self.features['audio']:
            chunks.append((0xA7, bytes((0x55, 0xAA, 0x55, 0xAF))))
        shapes = bytes((
            0x18, 0x3C, 0x7E, 0xFF, 0xFF, 0x7E, 0x3C, 0x18,
            0xFF, 0x81, 0xBD, 0x81, 0x81, 0xBD, 0x81, 0xFF,
            0x00, 0x3C, 0x7E, 0x7E, 0x7E, 0x7E, 0x3C, 0x00,
            0x18, 0x18, 0x7E, 0xFF, 0x7E, 0x18, 0x18, 0x00,
        ))
        chunks.append((0x80, shapes))
        raw = bytearray()
        for dest, data in chunks:
            raw.append(dest & 0xFF)
            raw.append(len(data))
            raw += data
        raw += b'\x00\x00'
        req = self._alloc_page_data(raw, 'VDC init stream')
        return req

    def _emit_header_and_start(self):
        self._label('o2_reset')
        self._jump('o2_start')
        for i in range(4):
            self._jump('o2_irq_nop')
        self._label('o2_irq_nop')
        self._ins('retr')
        self._label('o2_start')
        self._ins('dis i')
        self._ins('dis tcnti')
        self._emit_imm_a(0x88)
        self._ins('outl p1, a')
        # Clear all persistent external RAM (entities, variables, flags, temp).
        self._emit_clear_ext(0, self.state_end)
        if self.features['random']:
            self._ins(f'mov r0, #0x{self.addr["random"]:02X}')
            self._emit_imm_a(0x5D)
            self._ins('movx @r0, a')
            self._ins('inc r0')
            self._emit_imm_a(0)
            self._ins('movx @r0, a')
        # Program VDC background, audio and shapes once.
        req = self._build_init_stream()
        mov_item = self.asm.ins('mov r2, #0x00')
        call_item = self._call('o2_stream_E')
        req['fixups'].append(('mov', mov_item))
        req['fixups'].append(('call', call_item))
        if 'world' in self.event_labels:
            self._call(self.event_labels['world'])
        self._jump('pending_entry')

    def _pending_rounds(self):
        # Longest create-cascade path (including CALLed functions).
        def spawn_types(event_name, seen=None):
            seen = set() if seen is None else set(seen)
            if event_name not in self.event_by_name or event_name in seen:
                return set()
            seen.add(event_name)
            bg, en = self.event_by_name[event_name]
            out = set()
            for ip in range(bg, en):
                op, a, b, c, imm, simm = self.ops_by_event[event_name][ip]
                if op == 'SPAWN':
                    out.add(a)
                elif op == 'CALL' and imm in self.functions:
                    fname = self.functions[imm][0]
                    out |= spawn_types(fname, seen)
            return out
        edges = {t: spawn_types(f'create_{t}') for t in self.capacities}
        max_chain = 0
        def chain(t, seen):
            if t in seen:
                return 0
            seen = seen | {t}
            best = 0
            for u in edges.get(t, ()):
                best = max(best, chain(u, seen))
            return 1 + best
        for t in edges:
            max_chain = max(max_chain, chain(t, set()))
        # A pass handles one pending marker per slot; chain length bounds rounds.
        return max(1, max_chain)

    def _emit_pending_pass(self):
        rounds = self._pending_rounds()
        self._ins(f'mov r0, #0x{self.addr["pend_flag"]:02X}')
        self._emit_imm_a(rounds)
        self._ins('movx @r0, a')
        self._label('pending_again')
        for s in range(self.slot_count):
            t = self.slot_types[s]
            nxt = self._fresh(f'pend_skip{s}')
            # state[s] == 2 (bit1 set) means pending create.
            self._ins(f'mov r0, #0x{self.addr["active"] + s:02X}')
            self._ins('movx a, @r0')
            self._ins('anl a, #0x02')
            self._branch('jz', nxt)
            self._ins('dec a')            # 2 -> 1 (ready)
            self._ins('movx @r0, a')
            cname = f'create_{t}'
            if t in self.capacities and self.capacities[t] > 0 and cname in self.event_labels:
                self._emit_imm_a(s)
                self._emit_store_ext_a(self.addr['cur_slot'])
                self._call(self.event_labels[cname])
            self._label(nxt)
        self._ins(f'mov r0, #0x{self.addr["pend_flag"]:02X}')
        self._ins('movx a, @r0')
        self._ins('add a, #0xFF')
        self._ins('movx @r0, a')
        self._branch('jnz', 'pending_again')

    def _emit_main_loop(self):
        self._label('pending_entry')
        self._label('main_frame')
        self._call('rt_frame_begin')
        self._call('rt_poll_input')
        for s in range(self.slot_count):
            t = self.slot_types[s]
            uname = f'update_{t}'
            cname = f'create_{t}'
            has_update = uname in self.event_labels
            has_create = (t in self.capacities and self.capacities[t] > 0 and
                          cname in self.event_labels)
            if not has_update and not has_create:
                continue
            nxt = self._fresh(f'uskip{s}')
            # state[s]: 0 inactive, 1 ready, 2 pending create.
            self._ins(f'mov r0, #0x{self.addr["active"] + s:02X}')
            self._ins('movx a, @r0')
            self._branch('jz', nxt)
            self._ins('mov r1, a')
            self._emit_imm_a(s)
            self._emit_store_ext_a(self.addr['cur_slot'])
            if has_create and has_update:
                notpend = self._fresh(f'notpend{s}')
                self._ins('mov a, r1')
                self._ins('dec a')        # ready(1)->0, pending(2)->1
                self._branch('jz', notpend)
                self._ins(f'mov r0, #0x{self.addr["active"] + s:02X}')
                self._ins('movx @r0, a')  # store ready=1
                self._call(self.event_labels[cname])
                self._label(notpend)
            elif has_create:
                self._ins('mov a, r1')
                self._ins('dec a')
                fskip = self._fresh(f'cskip{s}')
                self._branch('jz', fskip)
                self._ins(f'mov r0, #0x{self.addr["active"] + s:02X}')
                self._ins('movx @r0, a')
                self._call(self.event_labels[cname])
                self._label(fskip)
            if has_update:
                if self.features['tilemap'] and t == 0:
                    self._call('rt_phys_hero')
                if self.features['tilemap'] and t == 1:
                    self._call('rt_phys_blob')
                self._call(self.event_labels[uname])
            self._label(nxt)
        self._call('rt_render_sprites')
        self._jump('pending_entry')

    # ------------------------------------------------------------------
    # Helper dispatch
    # ------------------------------------------------------------------
    def _emit_used_helpers(self):
        emitted_any = False
        self.in_helper = True
        if any(l.startswith('rt_spawn_') for l in self.used_calls):
            self.used_calls.add('rt_spawn_common')
        while True:
            pending = sorted(self.used_calls - self.emitted_helpers)
            pending = [p for p in pending if p.startswith('rt_')]
            if not pending:
                break
            if not emitted_any:
                # Every helper lives above 0x800 so its internal absolute
                # JMP/CALLs can rely on MB1 already selected by the caller.
                self.asm.org_align(0x800)
                emitted_any = True
            for label in pending:
                self.emitted_helpers.add(label)
                if label in self.RELOCATE_HELPERS:
                    continue
                self._label(label)
                body = self._helper_asm(label)
                # helper body is emitted directly into the current item stream
                self._emit_helper_body(label, body)
        self.in_helper = False

    def _emit_helper_body(self, label, body):
        if isinstance(body, str):
            for line in body.splitlines():
                line = line.strip()
                if not line or line.startswith(';'):
                    continue
                if line.endswith(':'):
                    self._label(line[:-1])
                else:
                    self._ins(line)
            return
        # Callable that emits items directly.
        body()

    def _helper_asm(self, label):
        if label == 'rt_frame_begin':
            return self._helper_frame_begin
        if label == 'rt_poll_input':
            return self._helper_poll_input
        if label == 'rt_render_sprites':
            return self._helper_render_sprites
        if label == 'rt_phys_hero':
            return self._helper_phys_hero
        if label == 'rt_phys_blob':
            return self._helper_phys_blob
        if label == 'rt_ent_base':
            return self._helper_ent_base
        if label == 'rt_add16':
            return self._helper_add16
        if label == 'rt_sub16':
            return self._helper_sub16
        if label == 'rt_draw_var':
            return self._helper_draw_var
        if label == 'rt_random_range':
            return self._helper_random_range
        if label == 'rt_destroy_self':
            return self._helper_destroy_self
        if label == 'rt_destroy_all':
            return self._helper_destroy_all
        if label == 'rt_clear_scene_keep':
            return lambda: self._helper_clear_scene(True)
        if label == 'rt_clear_scene_all':
            return lambda: self._helper_clear_scene(False)
        if label.startswith('rt_adj_'):
            parts = label.split('_')
            prop = int(parts[2])
            delta = int(parts[3][1:]) * (1 if parts[3][0] == 'p' else -1)
            return lambda: self._helper_adjust_prop(prop, delta)
        if label.startswith('rt_gp') and label[5:].isdigit():
            return lambda: self._helper_get_prop(int(label[5:]))
        if label.startswith('rt_sp') and label[5:].isdigit():
            return lambda: self._helper_set_prop(int(label[5:]))
        if label == 'rt_spawn_common':
            return self._helper_spawn_common
        if label.startswith('rt_spawn_'):
            return lambda: self._helper_spawn_stub(int(label.rsplit('_', 1)[1]))
        if label == 'rt_collide_common':
            return self._helper_collide_common
        if label.startswith('rt_collide_'):
            return lambda: self._helper_collide_stub(int(label.rsplit('_', 1)[1]))
        if label.startswith('rt_ldvar_'):
            return lambda: self._helper_load_var(int(label.rsplit('_', 1)[1]))
        if label.startswith('rt_stvar_'):
            return lambda: self._helper_store_var(int(label.rsplit('_', 1)[1]))
        if label.startswith('rt_destroy_type_'):
            return lambda: self._helper_destroy_type(int(label.rsplit('_', 1)[1]))
        raise ValueError(f'Odyssey2 backend: unknown runtime helper {label}')

    def _emit_pages(self):
        # Page E: hex lookup, spawn stubs, glyph table, stream writer, data/tail.
        self.in_helper = True
        self.asm.org(self.PAGE_E + 0x20)
        self._label('o2_hex_lookup')
        self._ins('add a, #0x30')
        self._ins('movp a, @a')
        self._ins('ret')
        # Gap E24..E2F: tiny spawn stubs (4 bytes each).
        e_gap = [l for l in self.RELOCATE_HOLE_E if l in self.used_calls]
        if e_gap:
            self.asm.org(self.PAGE_E + 0x24)
            for label in e_gap:
                self._label(label)
                self._emit_helper_body(label, self._helper_asm(label))
        self.asm.org(self.PAGE_E + 0x30)
        self.asm.data(bytes(self.HEX_GLYPHS))
        self.asm.org(self.PAGE_E_STREAM)
        self._label('o2_stream_E')
        self._emit_stream_helper_body()
        self.asm.org(self.PAGE_E_DATA)
        if self.page_data[0]:
            self.asm.data(bytes(self.page_data[0]))
        e_tail = [l for l in self.RELOCATE_TAIL_E if l in self.used_calls]
        if e_tail:
            self.asm.org(self.PAGE_E_DATA + self.page_used[0])
            for label in e_tail:
                self._label(label)
                self._emit_helper_body(label, self._helper_asm(label))
        # Page F: second copy of stream writer sharing page-F tables.
        self.asm.org(self.PAGE_F)
        self._label('o2_stream_F')
        self._emit_stream_helper_body()
        self.asm.org(self.PAGE_F + 0x20)
        self._label('o2_joy_lookup')
        self._ins('add a, #0x30')
        self._ins('movp a, @a')
        self._ins('ret')
        f_gap = [l for l in self.RELOCATE_HOLE_F if l in self.used_calls]
        if f_gap:
            self.asm.org(self.PAGE_F + 0x24)
            for label in f_gap:
                self._label(label)
                self._emit_helper_body(label, self._helper_asm(label))
        self.asm.org(self.PAGE_F + 0x30)
        joy = []
        for n in range(16):
            mask = 0
            if n & 1:
                mask |= 0x04      # Up
            if n & 2:
                mask |= 0x02      # Right
            if n & 4:
                mask |= 0x08      # Down
            if n & 8:
                mask |= 0x01      # Left
            joy.append(mask)
        self.asm.data(bytes(joy))
        self.asm.org(self.PAGE_F_DATA)
        if self.page_data[1]:
            self.asm.data(bytes(self.page_data[1]))
        f_tail = [l for l in self.RELOCATE_TAIL_F if l in self.used_calls]
        if f_tail:
            self.asm.org(self.PAGE_F_DATA + self.page_used[1])
            for label in f_tail:
                self._label(label)
                self._emit_helper_body(label, self._helper_asm(label))
        self.in_helper = False

    def _emit_stream_helper_body(self):
        chunk = self._fresh('stream_chunk')
        loop = self._fresh('stream_loop')
        done = self._fresh('stream_done')
        self._ins('mov a, #0x90')
        self._ins('outl p1, a')
        self._label(chunk)
        self._ins('mov a, r2')
        self._ins('movp a, @a')
        self._ins('inc r2')
        self._ins('mov r0, a')
        self._ins('mov a, r2')
        self._ins('movp a, @a')
        self._ins('inc r2')
        self._branch('jz', done)
        self._ins('mov r3, a')
        self._label(loop)
        self._ins('mov a, r2')
        self._ins('movp a, @a')
        self._ins('inc r2')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('dec r3')
        self._ins('mov a, r3')
        self._branch('jnz', loop)
        self._jump(chunk)
        self._label(done)
        self._ins('mov a, #0x88')
        self._ins('outl p1, a')
        self._ins('ret')

    # ------------------------------------------------------------------
    # Runtime helper bodies (event-called helpers preserve R4..R7)
    # ------------------------------------------------------------------
    def _helper_frame_begin(self):
        loop = self._fresh('fb_clear')
        self._ins('mov a, #0x90')
        self._ins('outl p1, a')
        self._ins('mov r0, #0xA0')
        self._ins('clr a')
        self._ins('movx @r0, a')
        self._ins('mov r0, #0x10')
        self._ins('mov r2, #0x1C')
        self._label(loop)
        # 0xFE is off-screen for characters, quads and hardware sprites in
        # the VDC/emulator; y=0 would still draw stale quads at the top edge.
        self._ins('mov a, #0xFE')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('inc r0')
        self._ins('inc r0')
        self._ins('inc r0')
        self._ins('dec r2')
        self._ins('mov a, r2')
        self._branch('jnz', loop)
        self._ins('mov a, #0x88')
        self._ins('outl p1, a')
        self._ins('ret')

    def _helper_poll_input(self):
        self._ins('mov a, #0x01')
        self._ins('outl p2, a')
        self._ins('mov a, #0x98')
        self._ins('outl p1, a')
        self._ins('ins a, bus')
        self._ins('cpl a')
        self._ins('mov r0, a')
        self._ins('mov a, #0x88')
        self._ins('outl p1, a')
        # Low four joystick bits (U/R/D/L) map through the page-F table.
        self._ins('mov a, r0')
        self._ins('anl a, #0x0F')
        self._call('o2_joy_lookup')
        self._ins('mov r1, a')
        skip = self._fresh('pin_act')
        self._ins('mov a, r0')
        self._ins('anl a, #0x10')
        self._branch('jz', skip)
        self._ins('mov a, r1')
        self._ins('orl a, #0x50')        # Action -> FIRE + ENTER
        self._ins('mov r1, a')
        self._label(skip)
        self._ins(f'mov r0, #0x{self.addr["keys"]:02X}')
        self._ins('movx a, @r0')
        self._ins('cpl a')
        self._ins('anl a, r1')
        self._ins('mov r2, a')
        self._ins(f'mov r0, #0x{self.addr["pressed"]:02X}')
        self._ins('mov a, r2')
        self._ins('movx @r0, a')
        self._ins(f'mov r0, #0x{self.addr["keys"]:02X}')
        self._ins('mov a, r1')
        self._ins('movx @r0, a')
        self._ins('ret')

    def _helper_add16(self):
        self._ins('mov a, r0')
        self._ins('add a, r2')
        self._ins('mov r0, a')
        self._ins('mov a, r1')
        self._ins('addc a, r3')
        self._ins('mov r1, a')
        self._ins('ret')

    def _helper_sub16(self):
        self._ins('mov a, r2')
        self._ins('cpl a')
        self._ins('add a, #0x01')
        self._ins('mov r2, a')
        self._ins('mov a, r3')
        self._ins('cpl a')
        self._ins('addc a, #0x00')
        self._ins('mov r3, a')
        self._ins('mov a, r0')
        self._ins('add a, r2')
        self._ins('mov r0, a')
        self._ins('mov a, r1')
        self._ins('addc a, r3')
        self._ins('mov r1, a')
        self._ins('ret')

    def _helper_destroy_self(self):
        self._ins('mov r0, #0x%02X' % self.addr['cur_slot'])
        self._ins('movx a, @r0')
        self._ins(f'add a, #0x{self.addr["active"]:02X}')
        self._ins('mov r0, a')
        self._ins('clr a')
        self._ins('movx @r0, a')
        self._ins('ret')

    def _helper_destroy_all(self):
        self._ins('clr a')
        self._ins(f'mov r0, #0x{self.addr["active"]:02X}')
        self._ins(f'mov r2, #0x{self.slot_count:02X}')
        loop = self._fresh('da')
        self._label(loop)
        self._ins('clr a')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('dec r2')
        self._ins('mov a, r2')
        self._branch('jnz', loop)
        self._ins('ret')

    def _helper_destroy_type(self, t):
        lo, hi = self.slot_ranges[t]
        self._ins('clr a')
        for s in range(lo, hi):
            self._ins(f'mov r0, #0x{self.addr["active"] + s:02X}')
            self._ins('movx @r0, a')
        self._ins('ret')

    def _helper_clear_scene(self, keep: bool):
        loop = self._fresh('cs')
        self._ins(f'mov r0, #0x{self.addr["active"]:02X}')
        self._ins(f'mov r2, #0x{self.slot_count:02X}')
        self._label(loop)
        self._ins('clr a')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('dec r2')
        self._ins('mov a, r2')
        self._branch('jnz', loop)
        if keep:
            self._ins(f'mov r0, #0x{self.addr["cur_slot"]:02X}')
            self._ins('movx a, @r0')
            self._ins(f'add a, #0x{self.addr["active"]:02X}')
            self._ins('mov r0, a')
            self._emit_imm_a(1)
            self._ins('movx @r0, a')
        self._ins('ret')

    def _ent_base_to(self, reg):
        self._ins('mov r0, #0x%02X' % self.addr['cur_slot'])
        self._ins('movx a, @r0')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins(f'mov r{reg}, a')

    def _read_ent_field(self, base_reg, off, ptr_reg=0):
        if off == 0:
            self._ins(f'mov a, r{base_reg}')
        else:
            self._ins(f'mov a, r{base_reg}')
            self._ins(f'add a, #0x{off:02X}')
        self._ins(f'mov r{ptr_reg}, a')
        self._ins(f'movx a, @r{ptr_reg}')

    def _write_ent_field_ptr(self, field_addr_reg, src_reg):
        self._ins(f'mov a, r{field_addr_reg}')
        self._ins(f'movx @r{field_addr_reg}, a' if False else 'nop')

    def _helper_ent_base(self):
        self._ins('mov r0, #0x%02X' % self.addr['cur_slot'])
        self._ins('movx a, @r0')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r1, a')
        self._ins('ret')

    def _helper_get_prop(self, prop):
        self._call('rt_ent_base')
        self._ins('mov a, r1')
        self._ins('mov r2, a')
        if prop == 0:
            self._read_ent_field(2, 0)
            self._ins('mov r3, a')
            self._read_ent_field(2, 1)
            self._ins('anl a, #0x03')
            self._ins('mov r1, a')
            self._ins('mov a, r3')
            self._ins('mov r0, a')
            self._ins('ret')
            return
        if prop == 1:
            self._read_ent_field(2, 2)
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._ins('ret')
            return
        if prop == 2:
            self._read_ent_field(2, 1)
            self._ins('anl a, #0x3C')
            self._ins('clr c')
            self._ins('rrc a')
            self._ins('rrc a')
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._ins('ret')
            return
        if prop == 3:
            self._read_ent_field(2, 1)
            self._ins('anl a, #0x40')
            self._ins('swap a')
            self._ins('clr c')
            self._ins('rrc a')
            self._ins('rrc a')
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._ins('ret')
            return
        if prop == 4:
            pos = self._fresh('gp4pos')
            done = self._fresh('gp4done')
            self._read_ent_field(2, 3)
            self._ins('anl a, #0x07')
            self._ins('mov r3, a')
            self._ins('anl a, #0x04')
            self._branch('jz', pos)
            self._ins('mov a, r3')
            self._ins('orl a, #0xF8')
            self._ins('mov r0, a')
            self._ins('mov a, #0xFF')
            self._ins('mov r1, a')
            self._jump(done)
            self._label(pos)
            self._ins('mov a, r3')
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._label(done)
            self._ins('ret')
            return
        if prop == 5:
            pos = self._fresh('gp5pos')
            done = self._fresh('gp5done')
            self._read_ent_field(2, 1)
            self._ins('anl a, #0x80')
            self._ins('clr c')
            self._ins('rrc a')
            self._ins('rrc a')
            self._ins('mov r3, a')
            self._read_ent_field(2, 3)
            self._ins('clr c')
            self._ins('rrc a')
            self._ins('rrc a')
            self._ins('rrc a')
            self._ins('anl a, #0x1F')
            self._ins('orl a, r3')
            self._ins('mov r3, a')
            self._ins('anl a, #0x20')
            self._branch('jz', pos)
            self._ins('mov a, r3')
            self._ins('orl a, #0xC0')
            self._ins('mov r0, a')
            self._ins('mov a, #0xFF')
            self._ins('mov r1, a')
            self._jump(done)
            self._label(pos)
            self._ins('mov a, r3')
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._label(done)
            self._ins('ret')
            return
        raise ValueError(f'Odyssey2 backend: invalid property {prop}')

    def _helper_set_prop(self, prop):
        # Value arrives in R0 (low byte); O2 P-code props in the reference
        # games stay in 0..255 (x/y are screen coordinates, graph/flip/v0/v1
        # are compact values). Compute entity base in R1.
        self._ins('mov a, r0')
        self._ins('mov r2, a')
        self._call('rt_ent_base')
        if prop == 0:
            # Store x low byte and clear the x-high bits in b1.
            self._ins('mov a, r1')
            self._ins('mov r0, a')
            self._ins('mov a, r2')
            self._ins('movx @r0, a')
            self._ins('mov a, r1')
            self._ins('add a, #0x01')
            self._ins('mov r0, a')
            self._ins('movx a, @r0')
            self._ins('anl a, #0xFC')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        if prop == 1:
            self._ins('mov a, r1')
            self._ins('add a, #0x02')
            self._ins('mov r0, a')
            self._ins('mov a, r2')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        if prop == 2:
            self._ins('mov a, r1')
            self._ins('add a, #0x01')
            self._ins('mov r0, a')
            self._ins('movx a, @r0')
            self._ins('anl a, #0xC3')
            self._ins('mov r1, a')
            self._ins('mov a, r2')
            self._ins('anl a, #0x0F')
            self._ins('rl a')
            self._ins('rl a')
            self._ins('orl a, r1')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        if prop == 3:
            self._ins('mov a, r1')
            self._ins('add a, #0x01')
            self._ins('mov r0, a')
            self._ins('movx a, @r0')
            self._ins('anl a, #0xBF')
            self._ins('mov r1, a')
            self._ins('mov a, r2')
            self._ins('anl a, #0x01')
            self._ins('swap a')
            self._ins('rl a')
            self._ins('rl a')
            self._ins('orl a, r1')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        if prop == 4:
            self._ins('mov a, r1')
            self._ins('add a, #0x03')
            self._ins('mov r0, a')
            self._ins('movx a, @r0')
            self._ins('anl a, #0xF8')
            self._ins('mov r1, a')
            self._ins('mov a, r2')
            self._ins('anl a, #0x07')
            self._ins('orl a, r1')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        if prop == 5:
            # b1 bit7 <- value bit5
            self._ins('mov a, r1')
            self._ins('add a, #0x01')
            self._ins('mov r0, a')
            self._ins('movx a, @r0')
            self._ins('anl a, #0x7F')
            self._ins('mov r3, a')
            self._ins('mov a, r2')
            self._ins('anl a, #0x20')
            self._ins('rl a')
            self._ins('rl a')
            self._ins('orl a, r3')
            self._ins('movx @r0, a')
            # b3 bits3..7 <- value low 5 bits
            self._ins('mov a, r1')
            self._ins('add a, #0x03')
            self._ins('mov r0, a')
            self._ins('movx a, @r0')
            self._ins('anl a, #0x07')
            self._ins('mov r3, a')
            self._ins('mov a, r2')
            self._ins('anl a, #0x1F')
            self._ins('rl a')
            self._ins('rl a')
            self._ins('rl a')
            self._ins('orl a, r3')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        raise ValueError(f'Odyssey2 backend: invalid property {prop}')

    def _helper_load_var(self, ident):
        spec = self.var_specs.get(ident)
        if spec is None or spec['kind'] == 'string':
            self._ins('clr a')
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._ins('ret')
            return
        addr = self.var_addrs[ident]
        if spec['kind'] == 'word':
            self._ins(f'mov r0, #0x{addr + 1:02X}')
            self._ins('movx a, @r0')
            self._ins('mov r1, a')
            self._ins(f'mov r0, #0x{addr:02X}')
            self._ins('movx a, @r0')
            self._ins('mov r0, a')
            self._ins('ret')
            return
        if spec.get('o2_raw_byte'):
            self._ins(f'mov r1, #0x{addr:02X}')
            self._ins('movx a, @r1')
            self._ins('mov r0, a')
            self._ins('clr a')
            self._ins('mov r1, a')
            self._ins('ret')
            return
        self._ins(f'mov r0, #0x{addr:02X}')
        self._ins('movx a, @r0')
        for _ in range(spec['shift']):
            self._ins('clr c')
            self._ins('rrc a')
        self._ins(f'anl a, #0x{spec["mask"]:02X}')
        self._ins('mov r0, a')
        self._ins('clr a')
        self._ins('mov r1, a')
        self._ins('ret')

    def _helper_store_var(self, ident):
        spec = self.var_specs.get(ident)
        if spec is None or spec['kind'] == 'string':
            self._ins('ret')
            return
        addr = self.var_addrs[ident]
        if spec['kind'] == 'word':
            self._ins('mov a, r0')
            self._ins('mov r2, a')
            self._ins('mov a, r1')
            self._ins('mov r3, a')
            self._ins(f'mov r0, #0x{addr:02X}')
            self._ins('mov a, r2')
            self._ins('movx @r0, a')
            self._ins(f'mov r0, #0x{addr + 1:02X}')
            self._ins('mov a, r3')
            self._ins('movx @r0, a')
            self._ins('ret')
            return
        mask = spec['mask']
        if spec.get('o2_raw_byte'):
            self._ins('mov a, r0')
            self._ins(f'anl a, #0x{mask:02X}')
            self._ins(f'mov r1, #0x{addr:02X}')
            self._ins('movx @r1, a')
            self._ins('ret')
            return
        shift = spec['shift']
        keep = (~(mask << shift)) & 0xFF
        self._ins('mov a, r0')
        self._ins('mov r2, a')
        self._ins(f'mov r0, #0x{addr:02X}')
        self._ins('movx a, @r0')
        self._ins('anl a, #0x%02X' % keep)
        self._ins('mov r3, a')
        self._ins('mov a, r2')
        self._ins(f'anl a, #0x{mask:02X}')
        for _ in range(shift):
            self._ins('rl a')
        self._ins('orl a, r3')
        self._ins('movx @r0, a')
        self._ins('ret')

    def _helper_random_range(self):
        loop = self._fresh('rr_mod')
        done = self._fresh('rr_done')
        self._ins('mov a, r0')
        self._ins('mov r1, #0x20')
        self._ins('mov @r1, a')          # internal[0x20]=low byte
        # span = high - low + 1
        self._ins('mov a, r0')
        self._ins('cpl a')
        self._ins('add a, #0x01')
        self._ins('mov r3, a')
        self._ins('mov a, r2')
        self._ins('add a, r3')
        self._ins('add a, #0x01')
        self._ins('mov r1, #0x21')
        self._ins('mov @r1, a')          # internal[0x21]=span
        # LCG state = (5*state + 1) & 0xFF
        self._ins(f'mov r0, #0x{self.addr["random"]:02X}')
        self._ins('movx a, @r0')
        self._ins('mov r2, a')
        self._ins('add a, r2')
        self._ins('mov r3, a')
        self._ins('add a, r3')
        self._ins('add a, r2')
        self._ins('add a, #0x01')
        self._ins('mov r2, a')
        self._ins('movx @r0, a')
        # state %= span by repeated subtraction
        self._ins('mov r1, #0x21')
        self._ins('mov a, @r1')
        self._ins('mov r3, a')
        self._ins('cpl a')
        self._ins('add a, #0x01')
        self._ins('mov r1, a')
        self._label(loop)
        self._ins('mov a, r2')
        self._ins('add a, r1')
        self._branch('jnc', done)
        self._ins('mov r2, a')
        self._jump(loop)
        self._label(done)
        self._ins('mov r0, #0x20')
        self._ins('mov a, @r0')
        self._ins('add a, r2')
        self._ins('mov r0, a')
        self._ins('clr a')
        self._ins('mov r1, a')
        self._ins('ret')

    def _helper_draw_var(self):
        loop = self._fresh('dv_loop')
        # Entry: A=x (with VDC +8 offset), R0/R1=value, R2=dest, R3=y.
        # Write the four VDC single-character slots directly while the bus is
        # switched to the VDC; no internal staging copy is required.
        self._ins('mov r6, a')           # x
        self._ins('mov a, r3')
        self._ins('mov r5, a')           # y
        self._ins('mov a, r1')
        self._ins('mov r3, a')           # value hi
        self._ins('mov a, r2')
        self._ins('mov r1, a')           # VDC destination pointer
        self._ins('mov a, r0')
        self._ins('mov r2, a')           # value lo
        self._ins('mov a, #0x90')
        self._ins('outl p1, a')
        self._ins('mov r7, #0x04')
        self._label(loop)
        # digit = high nibble of R3; shift 16-bit value left by 4
        self._ins('mov a, r3')
        self._ins('swap a')
        self._ins('anl a, #0x0F')
        self._ins('mov r0, a')           # digit
        self._ins('mov a, r2')
        self._ins('swap a')
        self._ins('anl a, #0x0F')
        self._ins('mov r4, a')           # old R2 high nibble
        self._ins('mov a, r3')
        self._ins('swap a')
        self._ins('anl a, #0xF0')
        self._ins('orl a, r4')
        self._ins('mov r3, a')
        self._ins('mov a, r2')
        self._ins('swap a')
        self._ins('anl a, #0xF0')
        self._ins('mov r2, a')
        self._ins('mov a, r0')
        self._call('o2_hex_lookup')      # A = glyph index
        # ptr = (glyph*8 - y/2) mod 512; G<64 -> RLC x3 gives low byte and carry=page bit
        self._ins('clr c')
        self._ins('rlc a')
        self._ins('rlc a')
        self._ins('rlc a')
        self._ins('mov r0, a')
        self._ins('clr a')
        self._ins('addc a, #0x00')
        self._ins('mov r4, a')           # glyph page bit
        self._ins('mov a, r5')
        self._ins('clr c')
        self._ins('rr a')                # y/2 (y is even)
        self._ins('cpl a')
        self._ins('inc a')
        self._ins('add a, r0')           # ptr low; carry = no borrow
        self._ins('mov r0, a')
        self._ins('clr a')
        self._ins('addc a, #0x00')
        self._ins('xrl a, r4')
        self._ins('xrl a, #0x01')
        self._ins('orl a, #0x0E')
        self._ins('mov r4, a')           # attr
        # write [y,x,ptr,attr] straight into the VDC character slot
        self._ins('mov a, r5')
        self._ins('movx @r1, a')
        self._ins('inc r1')
        self._ins('mov a, r6')
        self._ins('movx @r1, a')
        self._ins('inc r1')
        self._ins('mov a, r0')
        self._ins('movx @r1, a')
        self._ins('inc r1')
        self._ins('mov a, r4')
        self._ins('movx @r1, a')
        self._ins('inc r1')
        self._ins('mov a, r6')
        self._ins('add a, #0x08')
        self._ins('mov r6, a')
        self._ins('dec r7')
        self._ins('mov a, r7')
        self._branch('jnz', loop)
        self._ins('mov a, #0x88')
        self._ins('outl p1, a')
        self._ins('ret')

    def _emit_add_const_R0R1(self, delta):
        d = _wrap16(delta)
        nlo, nhi = d & 0xFF, (d >> 8) & 0xFF
        if nlo == 0:
            self._ins('clr c')
            self._ins('mov a, r1')
            self._ins(f'addc a, #0x{nhi:02X}')
            self._ins('mov r1, a')
        else:
            self._ins('mov a, r0')
            self._ins(f'add a, #0x{nlo:02X}')
            self._ins('mov r0, a')
            self._ins('mov a, r1')
            self._ins(f'addc a, #0x{nhi:02X}')
            self._ins('mov r1, a')

    def _helper_adjust_prop(self, prop, delta):
        self._call(f'rt_gp{prop}')
        self._emit_add_const_R0R1(delta)
        self._call(f'rt_sp{prop}')
        self._ins('ret')

    def _helper_spawn_stub(self, t):
        lo, hi = self.slot_ranges[t]
        packed = ((lo & 0x0F) << 4) | (hi & 0x0F)
        self._ins(f'mov r3, #0x{packed:02X}')
        self.used_calls.add('rt_spawn_common')
        self._jump('rt_spawn_common')

    def _helper_spawn_common(self):
        # All registers are free scratch here: spawn sites are statement
        # boundaries with no live dynamic P-code temporaries.
        loop = self._fresh('spawn_loop')
        nxt = self._fresh('spawn_next')
        # Entry: R0=xlo, R1=xhi, R2=ylo, R3=(start<<4)|end.
        self._ins('mov a, r0')
        self._ins('mov r6, a')           # xlo
        self._ins('mov a, r1')
        self._ins('mov r7, a')           # xhi
        self._ins('mov a, r2')
        self._ins('mov r5, a')           # ylo
        self._ins('mov a, r3')
        self._ins('swap a')
        self._ins('anl a, #0x0F')
        self._ins('mov r2, a')           # current slot
        self._ins('mov a, r3')
        self._ins('anl a, #0x0F')
        self._ins('mov r3, a')           # end slot
        self._label(loop)
        self._ins('mov a, r2')
        self._ins(f'add a, #0x{self.addr["active"]:02X}')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._branch('jnz', nxt)
        self._ins('mov a, #0x02')        # pending create
        self._ins('movx @r0, a')
        self._ins('mov a, r2')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r0, a')
        self._ins('mov a, r6')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r7')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r5')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('clr a')
        self._ins('movx @r0, a')
        self._ins('ret')
        self._label(nxt)
        self._ins('inc r2')
        self._ins('mov a, r2')
        self._ins('xrl a, r3')
        self._branch('jnz', loop)
        self._ins('ret')

    def _helper_collide_stub(self, t):
        lo, hi = self.slot_ranges[t]
        packed = ((lo & 0x0F) << 4) | (hi & 0x0F)
        self._ins(f'mov r3, #0x{packed:02X}')
        self.used_calls.add('rt_collide_common')
        self._jump('rt_collide_common')

    def _helper_collide_common(self):
        # Called only as a fused condition (the P-code result register is dead
        # at every collision site in the reference programs), so all registers
        # are free scratch; no preserving shim or internal RAM traffic.
        loop = self._fresh('col_loop')
        skip = self._fresh('col_skip')
        done = self._fresh('col_done')
        # Unpack range: high nibble=start -> R6, low nibble=end -> R7.
        self._ins('mov a, r3')
        self._ins('swap a')
        self._ins('anl a, #0x0F')
        self._ins('mov r6, a')
        self._ins('mov a, r3')
        self._ins('anl a, #0x0F')
        self._ins('mov r7, a')
        # Self slot -> R2, xlo -> R5, xhi -> R4, y -> R3.
        self._ins(f'mov r0, #0x{self.addr["cur_slot"]:02X}')
        self._ins('movx a, @r0')
        self._ins('mov r2, a')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r5, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('anl a, #0x03')
        self._ins('mov r4, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('mov r3, a')
        self._label(loop)
        self._ins('mov a, r6')
        self._ins('xrl a, r7')
        self._branch('jz', done)
        self._ins('mov a, r6')
        self._ins(f'add a, #0x{self.addr["active"]:02X}')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._branch('jz', skip)
        self._ins('mov a, r6')
        self._ins('xrl a, r2')
        self._branch('jz', skip)
        # Load target xlo/xhi (target slot in R6).
        self._ins('mov a, r6')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r1, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('anl a, #0x03')
        self._ins('mov r0, a')
        # diff_x = self_x - target_x; require -13 <= diff <= 13.
        self._ins('mov a, r1')
        self._ins('cpl a')
        self._ins('add a, #0x01')
        self._ins('mov r1, a')
        self._ins('mov a, r0')
        self._ins('cpl a')
        self._ins('addc a, #0x00')
        self._ins('mov r0, a')
        self._ins('mov a, r5')
        self._ins('add a, r1')
        self._ins('mov r1, a')
        self._ins('mov a, r4')
        self._ins('addc a, r0')
        self._ins('mov r0, a')
        self._ins('mov a, r1')
        self._ins('add a, #13')
        self._ins('mov r1, a')
        self._ins('mov a, r0')
        self._ins('addc a, #0x00')
        self._branch('jnz', skip)
        self._ins('mov a, r1')
        self._ins('add a, #0xE5')
        self._branch('jc', skip)
        # Load target y; 8-bit wrap range check works for y in 0..240.
        self._ins('mov a, r6')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r0, a')
        self._ins('inc r0')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('mov r1, a')
        self._ins('cpl a')
        self._ins('inc a')
        self._ins('mov r1, a')
        self._ins('mov a, r3')
        self._ins('add a, r1')
        self._ins('add a, #13')
        self._ins('add a, #0xE5')
        self._branch('jc', skip)
        self._emit_imm_a(1)
        self._ins('ret')
        self._label(skip)
        self._ins('inc r6')
        self._jump(loop)
        self._label(done)
        self._ins('clr a')
        self._ins('ret')

    def _helper_phys_hero(self):
        # Main-loop helper; all registers may be clobbered.
        self._ins(f'mov r0, #0x{self.addr["cur_slot"]:02X}')
        self._ins('movx a, @r0')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r4, a')
        self._ins('mov a, r4')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r5, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('anl a, #0x03')
        self._ins('mov r6, a')
        self._ins(f'mov r0, #0x{self.addr["keys"]:02X}')
        self._ins('movx a, @r0')
        self._ins('mov r3, a')
        nol = self._fresh('ph_nol')
        nor = self._fresh('ph_nor')
        chkmax = self._fresh('ph_cmax')
        after = self._fresh('ph_after')
        self._ins('mov a, r3')
        self._ins('anl a, #0x01')
        self._branch('jz', nol)
        self._ins('mov a, r5')
        self._ins('add a, #0xFE')
        self._ins('mov r5, a')
        self._ins('mov a, r6')
        self._ins('addc a, #0xFF')
        self._ins('mov r6, a')
        self._label(nol)
        self._ins('mov a, r3')
        self._ins('anl a, #0x02')
        self._branch('jz', nor)
        self._ins('mov a, r5')
        self._ins('add a, #0x02')
        self._ins('mov r5, a')
        self._ins('mov a, r6')
        self._ins('addc a, #0x00')
        self._ins('mov r6, a')
        self._label(nor)
        # x < 8 -> clamp 8 (diff = x-8 sign test).
        self._ins('mov a, r5')
        self._ins('add a, #0xF8')
        self._ins('mov a, r6')
        self._ins('addc a, #0xFF')
        self._ins('anl a, #0x80')
        self._branch('jz', chkmax)
        self._ins('mov r5, #0x08')
        self._ins('clr a')
        self._ins('mov r6, a')
        self._jump(after)
        self._label(chkmax)
        # x >= 633 -> clamp 632 (diff = x-633 sign test).
        self._ins('mov a, r5')
        self._ins('add a, #0x87')
        self._ins('mov a, r6')
        self._ins('addc a, #0xFD')
        self._ins('anl a, #0x80')
        self._branch('jnz', after)
        self._ins('mov r5, #0x78')
        self._ins('mov r6, #0x02')
        self._label(after)
        self._ins('mov a, r4')
        self._ins('mov r0, a')
        self._ins('mov a, r5')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('anl a, #0xFC')
        self._ins('mov r1, a')
        self._ins('mov a, r6')
        self._ins('anl a, #0x03')
        self._ins('orl a, r1')
        self._ins('movx @r0, a')
        self._ins('ret')

    def _helper_phys_blob(self):
        # Main-loop helper: x += sign-extended v0 (0 -> +1); bounce at 48/600.
        self._ins(f'mov r0, #0x{self.addr["cur_slot"]:02X}')
        self._ins('movx a, @r0')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r4, a')
        self._ins('mov a, r4')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r5, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('anl a, #0x03')
        self._ins('mov r6, a')
        self._ins('mov a, r4')
        self._ins('add a, #0x03')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('anl a, #0x07')
        self._ins('mov r2, a')
        zero = self._fresh('pb_zero')
        neg = self._fresh('pb_neg')
        add = self._fresh('pb_add')
        self._ins('mov a, r2')
        self._branch('jz', zero)
        self._ins('anl a, #0x04')
        self._branch('jnz', neg)
        self._ins('clr a')
        self._ins('mov r3, a')
        self._jump(add)
        self._label(zero)
        self._ins('mov r2, #0x01')
        self._ins('clr a')
        self._ins('mov r3, a')
        self._jump(add)
        self._label(neg)
        self._ins('mov a, r2')
        self._ins('orl a, #0xF8')
        self._ins('mov r2, a')
        self._ins('mov a, #0xFF')
        self._ins('mov r3, a')
        self._label(add)
        self._ins('mov a, r5')
        self._ins('add a, r2')
        self._ins('mov r5, a')
        self._ins('mov a, r6')
        self._ins('addc a, r3')
        self._ins('mov r6, a')
        # x > 600 (x-601 >= 0) -> v0=-1; x < 48 (x-48 < 0) -> v0=+1.
        over_fall = self._fresh('pb_over')
        set_pos = self._fresh('pb_pos')
        set_neg = self._fresh('pb_negv')
        store = self._fresh('pb_store')
        self._ins('mov a, r5')
        self._ins('add a, #0xA7')
        self._ins('mov a, r6')
        self._ins('addc a, #0xFD')
        self._ins('anl a, #0x80')
        self._branch('jz', set_neg)
        self._ins('mov a, r5')
        self._ins('add a, #0xD0')
        self._ins('mov a, r6')
        self._ins('addc a, #0xFF')
        self._ins('anl a, #0x80')
        self._branch('jnz', set_pos)
        self._jump(store)
        self._label(set_pos)
        self._ins('mov r2, #0x01')
        self._jump(store)
        self._label(set_neg)
        self._ins('mov r2, #0x07')
        self._label(store)
        self._ins('mov a, r4')
        self._ins('mov r0, a')
        self._ins('mov a, r5')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('movx a, @r0')
        self._ins('anl a, #0xFC')
        self._ins('mov r1, a')
        self._ins('mov a, r6')
        self._ins('anl a, #0x03')
        self._ins('orl a, r1')
        self._ins('movx @r0, a')
        self._ins('mov a, r4')
        self._ins('add a, #0x03')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('anl a, #0xF8')
        self._ins('mov r1, a')
        self._ins('mov a, r2')
        self._ins('anl a, #0x07')
        self._ins('orl a, r1')
        self._ins('movx @r0, a')
        self._ins('ret')

    def _helper_render_sprites(self):
        clr = self._fresh('rs_clr')
        loop = self._fresh('rs_loop')
        nxt = self._fresh('rs_next')
        y_ok = self._fresh('rs_yok')
        x_ok = self._fresh('rs_xok')
        overflow = self._fresh('rs_ov')
        inc_vis = self._fresh('rs_iv')
        copy_spr = self._fresh('rs_cs')
        copy_ov = self._fresh('rs_co')
        if self.features['tilemap']:
            x_hi0 = self._fresh('rs_hi0')
            x_hi85 = self._fresh('rs_hi1')
        # Clear staging buffer internal 0x20..0x3B (28 bytes).
        self._ins('mov r0, #0x20')
        self._ins('mov r2, #0x1C')
        self._label(clr)
        self._ins('clr a')
        self._ins('mov @r0, a')
        self._ins('inc r0')
        self._ins('dec r2')
        self._ins('mov a, r2')
        self._branch('jnz', clr)
        self._ins('clr a')
        self._ins('mov r4, a')           # slot index
        self._ins('mov r5, a')           # visible count
        self._label(loop)
        self._ins('mov a, r4')
        self._ins(f'add a, #0x{self.addr["active"]:02X}')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._branch('jz', nxt)
        # Entity base -> R2
        self._ins('mov a, r4')
        self._ins('rl a')
        self._ins('rl a')
        self._ins(f'add a, #0x{self.addr["entities"]:02X}')
        self._ins('mov r2, a')
        # b1 -> R3; hide when graph field is zero.
        self._ins('mov a, r2')
        self._ins('add a, #0x01')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r3, a')
        self._ins('mov a, r3')
        self._ins('anl a, #0x3C')
        self._branch('jz', nxt)
        # xlo -> R6
        self._ins('mov a, r2')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r6, a')
        # xhi -> R7
        self._ins('mov a, r3')
        self._ins('anl a, #0x03')
        self._ins('mov r7, a')
        # y -> R3 (clamp >224 to 224)
        self._ins('mov a, r2')
        self._ins('add a, #0x02')
        self._ins('mov r0, a')
        self._ins('movx a, @r0')
        self._ins('mov r3, a')
        # X mapping.
        if self.features['tilemap']:
            self._ins('mov a, r7')
            self._branch('jz', x_hi0)
            self._ins('mov a, r7')
            self._ins('xrl a, #0x01')
            self._branch('jz', x_hi85)
            self._jump(nxt)
            self._label(x_hi0)
            self._ins('mov a, r6')
            self._ins('clr c')
            self._ins('rrc a')
            self._ins('mov r6, a')
            self._jump(x_ok)
            self._label(x_hi85)
            self._ins('mov a, r6')
            self._ins('clr c')
            self._ins('rrc a')
            self._ins('add a, #0x80')
            self._ins('mov r6, a')
            self._ins('add a, #0x67')    # carry if x >= 153
            self._branch('jc', nxt)
        else:
            self._ins('mov a, r7')
            self._branch('jnz', nxt)
            self._ins('mov a, r6')
            self._ins('add a, #0x67')
            self._branch('jc', nxt)
        self._label(x_ok)
        # VDC object X registers are offset by 8 (active area starts at x=8).
        self._ins('mov a, r6')
        self._ins('add a, #0x08')
        self._ins('mov r6, a')
        # Select hardware sprite (first four) or overflow single-char slot.
        self._ins('mov a, r5')
        self._ins('anl a, #0x04')
        self._branch('jnz', overflow)
        # hardware sprite buffer offset = 0x20 + 4*visible
        self._ins('mov a, r4')
        self._ins('anl a, #0x07')
        self._ins('rl a')
        self._ins('rl a')
        self._ins('rl a')
        self._ins('mov r2, a')           # sprite attr color bits3..5 = c<<3
        self._ins('mov a, r5')
        self._ins('rl a')
        self._ins('rl a')
        self._ins('add a, #0x20')
        self._ins('mov r0, a')
        self._ins('mov a, r3')
        self._ins('mov @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r6')
        self._ins('mov @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r2')
        self._ins('mov @r0, a')
        self._jump(inc_vis)
        self._label(overflow)
        self._ins('mov a, r5')
        self._ins('add a, #0xFC')        # idx = visible - 4
        self._ins('mov r2, a')
        # fixed glyph 55 at cset offset 0x1B8; ptr low = 0xB8 - y/2, page=1
        self._ins('mov a, r3')
        self._ins('anl a, #0xFE')
        self._ins('mov r3, a')
        self._ins('mov a, r3')
        self._ins('clr c')
        self._ins('rr a')
        self._ins('cpl a')
        self._ins('inc a')
        self._ins('add a, #0xB8')
        self._ins('mov r7, a')           # ptr low
        self._ins('mov a, r4')
        self._ins('anl a, #0x07')
        self._ins('rl a')
        self._ins('orl a, #0x01')        # color white-ish + page bit 1
        self._ins('mov r1, a')           # attr
        self._ins('mov a, r2')
        self._ins('rl a')
        self._ins('rl a')
        self._ins('add a, #0x30')        # internal 48 + 4*idx
        self._ins('mov r0, a')
        self._ins('mov a, r3')
        self._ins('mov @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r6')
        self._ins('mov @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r7')
        self._ins('mov @r0, a')
        self._ins('inc r0')
        self._ins('mov a, r1')
        self._ins('mov @r0, a')
        self._label(inc_vis)
        self._ins('mov a, r5')
        self._ins('inc a')
        self._ins('mov r5, a')
        self._label(nxt)
        self._ins('inc r4')
        self._ins('mov a, r4')
        self._ins('xrl a, #0x%02X' % self.slot_count)
        self._branch('jnz', loop)
        # Switch to VDC and flush staging buffers.
        self._ins('mov a, #0x90')
        self._ins('outl p1, a')
        self._ins('mov r0, #0x00')
        self._ins('mov r1, #0x20')
        self._ins('mov r2, #0x10')
        self._label(copy_spr)
        self._ins('mov a, @r1')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('inc r1')
        self._ins('dec r2')
        self._ins('mov a, r2')
        self._branch('jnz', copy_spr)
        self._ins('mov r0, #0x34')
        self._ins('mov r1, #0x30')
        self._ins('mov r2, #0x0C')
        self._label(copy_ov)
        self._ins('mov a, @r1')
        self._ins('movx @r0, a')
        self._ins('inc r0')
        self._ins('inc r1')
        self._ins('dec r2')
        self._ins('mov a, r2')
        self._branch('jnz', copy_ov)
        self._ins('mov r0, #0xA0')
        self._ins('mov a, #0x20')
        self._ins('movx @r0, a')
        self._ins('mov a, #0x88')
        self._ins('outl p1, a')
        self._ins('ret')

    def generate(self) -> str:
        self.asm = _O2Asm()
        self.asm.allow_overflow = getattr(self, 'debug_overflow', False)
        self.used_calls = set()
        self.page_data = [bytearray(), bytearray()]
        self.page_used = [0, 0]
        self.stream_requests = []
        self.emitted_helpers = set()
        self.function_labels = {}
        self.event_labels = {}
        for name, begin, _end in self.events:
            self.event_labels[name] = self._event_label(name)
            if name.startswith('function_'):
                self.function_labels[begin] = self._event_label(name)
        self.in_helper = False
        self.latch_known = None
        self._emit_header_and_start()
        self._emit_events()
        self._emit_main_loop()
        self._emit_used_helpers()
        self._resolve_streams()
        self._emit_pages()
        return self.asm.render()
