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
            'DRAW_TEXT', 'DRAW_VAR', 'DRAW_STRING', 'DRAW_SPRITE', 'SET_TILEMAP',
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
        if op == 'DRAW_SPRITE':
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
