# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Differential gameplay test: desktop VM (with target profile) vs native AOT.

The same P-code (compiled with ``macoc --port <port>``) runs in two programs
built for the host with the bundled MinGW compiler:

* ``parity_vm_probe``: the real desktop VM (src/vm/vm.c) with
  ``--profile-spec`` of the port;
* a native probe: the C emitted by ``native_aot.generate`` for that port plus
  the shared console core ``src/ports/native/maco_core.c``.

Both receive the scripted buttons of ``tools/parity_input.h`` and the same
synthetic floor. After every frame they print every active entity (slot,
type, x, y, graph, flip, v0, v1) and every integer variable. Any difference is
a gameplay divergence between the desktop test and the console export; the
report shows the first frame where it happens.

    python tools/test_profile_parity.py                       # unit test suite
    python tools/test_profile_parity.py --port gb --frames 900 examples/medium/iron_meridian/main.maco
    python tools/test_profile_parity.py --port 8-bit --all-examples

Graphics, audio and the hardware sprite limits are not compared: they do not
change the game state. Platform-specific pixel output still needs an emulator.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
import target_profiles  # noqa: E402
from native_aot import VAR_INT, VAR_LONG, feature_defines, generate, parse_pcode  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
CC = emulator_paths.config_path('native_cc', default='gcc')
if not CC.is_file():
    CC = Path('gcc')
EXE = '.exe' if os.name == 'nt' else ''

# Host versions of the console services. Only the symbols that the generated
# game and maco_core.c leave undefined are emitted (weak symbols are not
# reliable on MinGW/PE), so a stub can never replace real core code.
STUB_HEADER = '#include "maco_rt.h"\n#include "parity_input.h"\n'
NATIVE_STUBS = {
    'maco_key_down': 'uint8_t maco_key_down(uint8_t key) { return (uint8_t)parity_down(key); }',
    'maco_key_pressed': 'uint8_t maco_key_pressed(uint8_t key) { return (uint8_t)parity_pressed(key); }',
    'maco_draw_text': 'void maco_draw_text(MACO_TEXT text, int16_t x, int16_t y) { (void)text; (void)x; (void)y; }',
    'maco_draw_int': 'void maco_draw_int(int16_t value, int16_t x, int16_t y) { (void)value; (void)x; (void)y; }',
    'maco_play_sound': 'void maco_play_sound(uint8_t id) { (void)id; }',
    'maco_play_music': 'void maco_play_music(uint8_t id) { (void)id; }',
    'maco_stop_music': 'void maco_stop_music(void) {}',
    'maco_stop_sound_effects': 'void maco_stop_sound_effects(void) {}',
    'maco_set_fade_color': 'void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }',
    'maco_set_mode': 'void maco_set_mode(int16_t w, int16_t h) { (void)w; (void)h; }',
    'maco_fade': 'void maco_fade(uint8_t fade_in, uint16_t frames) { (void)fade_in; (void)frames; }',
    'maco_save_var': 'static int16_t parity_saves[256]; static uint8_t parity_saved[256];\n'
                     'void maco_save_var(uint8_t id, int16_t *v) { parity_saves[id] = *v; parity_saved[id] = 1; }\n'
                     'void maco_restore_var(uint8_t id, int16_t *v) { if (parity_saved[id]) *v = parity_saves[id]; }',
    'plat_init': 'void plat_init(void) {}',
    # Same order as plat_console.c/plat_gbdk.c: world bounds, script map,
    # overlay patches, then the level table (here the shared synthetic floor).
    'plat_solid': '''uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    (void)level;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        if (x < 0 || x >= (int16_t)(maco_script_map_w << 4) || y >= (int16_t)(maco_script_map_h * 16)) return 1;
        if (y < 0) return 0;
        int cell = (y >> 4) * (int)maco_script_map_w + (x >> 4);
        uint8_t solid = maco_script_map_solid[cell];
        return solid == 0xFF ? 0 : solid;
    }
#endif
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_MAP_OVERLAY
    { int16_t o = maco_overlay_solid((int16_t)(x >> 4), (int16_t)(y >> 4)); if (o >= 0) return (uint8_t)o; }
#endif
    return (uint8_t)parity_solid(x, y);
}''',
    'plat_begin_frame': 'void plat_begin_frame(void) {}',
    'plat_draw_sprite': 'void plat_draw_sprite(uint8_t g, int16_t x, int16_t y, uint8_t f) { (void)g; (void)x; (void)y; (void)f; }',
    'plat_end_frame': '''void plat_end_frame(uint8_t t, int16_t x) {
    (void)x;
#if MACO_SCRIPT_MAP
    if (t && maco_script_map_active) maco_world_width = (int16_t)(maco_script_map_w << 4);
#elif defined(MACO_WIDE_MAPS)
    if (t) maco_world_width = (int16_t)(maco_map_widths[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0] << 4);
#endif
}''',
    'plat_clear_scene': 'void plat_clear_scene(void) {}',
    'plat_stop_music_if': 'void plat_stop_music_if(uint8_t id) { (void)id; }',
    'plat_map_dirty': 'void plat_map_dirty(uint8_t tx, uint8_t ty) { (void)tx; (void)ty; }',
    'plat_map_dirty_all': 'void plat_map_dirty_all(void) {}',
    'plat_map_base_tile': 'uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) { (void)tx; (void)ty; return 0; }',
    'maco_map_solid_at': 'int16_t maco_map_solid_at(int16_t px, int16_t py) { return (int16_t)plat_solid(maco_platform_level, px, py); }',
    'maco_benchmark_tick': 'void maco_benchmark_tick(void) {}',
    'maco_benchmark_fps': 'int16_t maco_benchmark_fps(void) { return 60; }',
    'maco_set_render_mode': 'void maco_set_render_mode(int16_t mode) { (void)mode; }',
    'maco_render_mode': 'int16_t maco_render_mode(void) { return 0; }',
    'maco_start_scroll': 'void maco_start_scroll(uint8_t t, uint8_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; }',
    'maco_stop_scroll': 'void maco_stop_scroll(void) {}',
    'maco_set_font': 'void maco_set_font(uint8_t id) { (void)id; }',
    'maco_play_sound_handle': 'int16_t maco_play_sound_handle(uint8_t id) { (void)id; return -1; }',
    'maco_play_music_handle': 'int16_t maco_play_music_handle(uint8_t id) { (void)id; return -1; }',
    'maco_stop_sound_handle': 'void maco_stop_sound_handle(int16_t h) { (void)h; }',
    'maco_pause_sound_handle': 'void maco_pause_sound_handle(int16_t h) { (void)h; }',
    'maco_stop_music_handle': 'void maco_stop_music_handle(int16_t h) { (void)h; }',
    'maco_pause_music_handle': 'void maco_pause_music_handle(int16_t h) { (void)h; }',
    'maco_save_string': 'void maco_save_string(uint8_t id, char* v) { (void)id; (void)v; }',
    'maco_restore_string': 'void maco_restore_string(uint8_t id, char* v) { (void)id; (void)v; }',
}
STUB_ALIASES = {'maco_restore_var': 'maco_save_var'}


class ProbeError(RuntimeError):
    pass


def _run(command, cwd, what):
    result = subprocess.run([str(c) for c in command], cwd=cwd, capture_output=True, text=True)
    if result.returncode != 0:
        raise ProbeError(f'{what} failed ({result.returncode}):\n{result.stdout}{result.stderr}'[-4000:])
    return result


def build_vm_probe(folder: Path) -> Path:
    exe = folder / ('parity_vm_probe' + EXE)
    sources = [ROOT / 'tools/parity_vm_probe.c', ROOT / 'tools/parity_input.h', ROOT / 'src/vm/vm.c',
               ROOT / 'src/vm/vm.h', ROOT / 'src/vm/bytecode.h']
    if not exe.is_file() or exe.stat().st_mtime < max(s.stat().st_mtime for s in sources):
        _run([CC, '-std=c99', '-O1', ROOT / 'tools/parity_vm_probe.c', ROOT / 'src/vm/vm.c', '-o', exe],
             ROOT, 'VM probe build')
    return exe


def native_harness(program, translator, frames: int) -> str:
    variables = [v for v in program.variables if v[2] in (VAR_INT, VAR_LONG)]
    var_dump = ''.join(f'    fprintf(out, " v{ident}=%d", (int)maco_v{ident});\n'
                       for ident, *_rest in variables)
    return rf'''
#include <stdio.h>
#include "parity_input.h"
int parity_frame;
int main(int argc, char** argv) {{
    int f; uint8_t i;
    FILE* out = fopen(argv[1], "w");
    (void)argc;
    if (!out) return 2;
    parity_frame = 0;
    maco_native_start();
    for (f = 0; f < {frames}; f++) {{
        parity_frame = f;
        step_frame();
        fprintf(out, "F%d", f);
        for (i = 0; i < maco_pool_count; i++) {{
            if (!maco_active[i]) continue;
            fprintf(out, " %u:%u,%d,%d,%d,%d,%d,%d", i, maco_type[i], maco_p0[i], maco_p1[i], maco_p2[i],
                    maco_p3[i], maco_p4[i], maco_p5[i]);
        }}
        fprintf(out, " |");
{var_dump}        fputc('\n', out);
        render_frame();
        plat_begin_frame();
    }}
    fclose(out);
    return 0;
}}
'''


def build_native_probe(data: bytes, port: str, folder: Path, frames: int) -> Path:
    profile = target_profiles.get(port)
    code, program, translator = generate(data, port, set(profile.caps), profile.entities,
                                         max_array_cells=profile.array_cells)
    map_count = sum(1 for _ident, kind, _rel in program.assets if kind == 4)
    # Same switches as the exporters (build_port.py writes the translator flags).
    overlay = bool(getattr(translator, 'uses_map_overlay', False))
    script_map = bool(getattr(translator, 'uses_script_map', False))
    config = [
        '#ifndef MACO_CONFIG_H', '#define MACO_CONFIG_H',
        f'#define MACO_MAX_ENTITIES {profile.entities}',
        f'#define MACO_VIEW_W {profile.view_w}', f'#define MACO_VIEW_H {profile.view_h}',
        f'#define MACO_CAM_Y {profile.cam_y}',
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}',
        f'#define MACO_MAP_COUNT {map_count}',
        f'#define MACO_USE_STRINGS {1 if "strings" in profile.caps else 0}',
        f'#define MACO_SCRIPT_MAP {1 if script_map else 0}',
        *(['#define MACO_SCRIPT_MAP_W 192'] if script_map and port in ('gba', 'genesis') else []),
        f'#define MACO_MAP_OVERLAY {1 if overlay else 0}',
    ]
    if overlay:
        config += ['#define MACO_MAP_PATCHES 64', '#define MACO_MAP_COMPACT_PATCHES 1']
    if profile.family == '8-bit':
        config.append('#define MACONDO_LOW_RESOURCE 1')
    config.append('#endif')
    (folder / 'maco_config.h').write_text('\n'.join(config) + '\n' + feature_defines(translator), encoding='ascii')
    (folder / 'game.c').write_text(code + '\n#include "maco_core.c"\n' + native_harness(program, translator, frames),
                                   encoding='ascii')
    exe = folder / ('native_probe' + EXE)
    command = [CC, '-std=c99', '-O1', '-w', '-I' + str(folder), '-I' + str(ROOT / 'src/ports/native'),
               '-I' + str(ROOT / 'tools'), folder / 'game.c', folder / 'stubs.c', '-o', exe]
    needed: set = set()
    for stale in ('parity.sav', 'macondo.sav'):
        (folder / stale).unlink(missing_ok=True)
    for _attempt in range(3):
        stubs = [NATIVE_STUBS[name] for name in sorted(needed)]
        (folder / 'stubs.c').write_text(STUB_HEADER + '\n'.join(stubs) + '\n', encoding='ascii')
        result = subprocess.run([str(c) for c in command], cwd=folder, capture_output=True, text=True)
        if result.returncode == 0:
            return exe
        missing = set(re.findall(r"undefined reference to `(\w+)'", result.stdout + result.stderr))
        missing = {STUB_ALIASES.get(name, name) for name in missing}
        unknown = missing - set(NATIVE_STUBS)
        if unknown or not (missing - needed):
            raise ProbeError('native probe build failed:\n' + (result.stdout + result.stderr)[-4000:])
        needed |= missing
    raise ProbeError('native probe build failed: unresolved stubs')


def _entities(line: str) -> Dict[str, str]:
    body = line.split('|')[0].split()[1:]
    return {item.split(':')[0]: item.split(':')[1] for item in body}


def _variables(line: str) -> Dict[str, str]:
    return dict(item.split('=') for item in line.split('|')[1].split())


def compare_traces(vm_lines: List[str], native_lines: List[str], program=None) -> Optional[Dict]:
    names = {f'v{v[0]}': v[3] for v in program.variables} if program else {}
    for index, (a, b) in enumerate(zip(vm_lines, native_lines)):
        if a == b:
            continue
        ea, eb = _entities(a), _entities(b)
        va, vb = _variables(a), _variables(b)
        diffs = []
        for slot in sorted(set(ea) | set(eb), key=int):
            if ea.get(slot) != eb.get(slot):
                diffs.append(f'slot {slot}: vm={ea.get(slot, "-")} native={eb.get(slot, "-")}')
        for key in sorted(set(va) | set(vb)):
            if va.get(key) != vb.get(key):
                diffs.append(f'{names.get(key, key)}: vm={va.get(key)} native={vb.get(key)}')
        return {'frame': index, 'differences': diffs, 'vm': a, 'native': b}
    if len(vm_lines) != len(native_lines):
        return {'frame': min(len(vm_lines), len(native_lines)), 'differences': ['trace length differs'],
                'vm': '', 'native': ''}
    return None


def run_parity(source: Path, port: str, frames: int = 600, work: Optional[Path] = None) -> Dict:
    """Return {'port', 'source', 'divergence' (None when identical), 'vm_report'}."""
    profile = target_profiles.get(port)
    owner = None
    if work is None:
        owner = tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='parity_')
        work = Path(owner.name)
    try:
        folder = work / f'{source.parent.name}-{port}'
        folder.mkdir(parents=True, exist_ok=True)
        pcode = folder / 'game.pcode'
        _run([COMPILER, '--port', port, source, pcode], ROOT, 'macoc')
        data = pcode.read_bytes()
        program = parse_pcode(data)
        vm_exe = build_vm_probe(work)
        native_exe = build_native_probe(data, port, folder, frames)
        vm_trace, native_trace = folder / 'vm.txt', folder / 'native.txt'
        vm_result = _run([vm_exe, pcode, profile.runtime_spec(), frames, vm_trace], folder, 'VM probe')
        _run([native_exe, native_trace], folder, 'native probe')
        divergence = compare_traces(vm_trace.read_text().splitlines(), native_trace.read_text().splitlines(),
                                    program)
        return {'port': port, 'source': str(source), 'divergence': divergence,
                'vm_report': [line for line in vm_result.stdout.splitlines() if line.startswith('[Perfil')]}
    finally:
        if owner is not None:
            owner.cleanup()


def example_sources() -> List[Path]:
    result = []
    for group in ('medium', 'hard'):
        for folder in sorted((ROOT / 'examples' / group).iterdir()):
            for name in ('main.maco', 'platform_game.maco'):
                if (folder / name).is_file():
                    result.append(folder / name)
                    break
    return result


def print_result(result: Dict) -> None:
    name = Path(result['source']).parent.name
    divergence = result['divergence']
    if divergence is None:
        print(f'[{result["port"]}] {name}: mismo estado en VM y AOT nativo')
    else:
        print(f'[{result["port"]}] {name}: DIVERGE en el frame {divergence["frame"]}')
        for line in divergence['differences'][:12]:
            print('    ' + line)
    for line in result['vm_report']:
        if 'simulando' not in line:
            print('    ' + line)


@unittest.skipUnless(COMPILER.is_file(), 'build compiler first')
class Parity(unittest.TestCase):
    def check(self, relative, port, frames=600):
        result = run_parity(ROOT / relative, port, frames)
        divergence = result['divergence']
        self.assertIsNone(divergence, None if divergence is None else
                          f'frame {divergence["frame"]}: ' + '; '.join(divergence['differences'][:8]))

    def test_platform_8bit_color_on_gb(self):
        self.check('examples/beginner/platform8bitcolor/main.maco', 'gb')

    def test_ship_on_sms(self):
        self.check('examples/beginner/ship/main.maco', 'sms')

    def test_iron_meridian_on_nes(self):
        self.check('examples/medium/iron_meridian/main.maco', 'nes')

    def test_paw_sokoban_on_genesis(self):
        self.check('examples/hard/paw_sokoban/main.maco', 'genesis')

    def test_divergence_is_reported(self):
        vm = ['F0 0:1,10,10,0,0,0,0 | v0=1']
        native = ['F0 0:1,12,10,0,0,0,0 | v0=2']
        found = compare_traces(vm, native)
        self.assertEqual(found['frame'], 0)
        self.assertEqual(len(found['differences']), 2)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('sources', nargs='*', type=Path)
    parser.add_argument('--port', action='append', default=[], help='port or family; repeatable')
    parser.add_argument('--all-examples', action='store_true', help='examples/medium and examples/hard')
    parser.add_argument('--frames', type=int, default=900)
    args = parser.parse_args(argv)
    if not args.sources and not args.all_examples:
        return unittest.main(argv=[sys.argv[0]])
    from maco_check import expand_ports
    ports = expand_ports(args.port or ['gb'], False)
    sources = [s.resolve() for s in args.sources] + (example_sources() if args.all_examples else [])
    failures = 0
    with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='parity_') as name:
        for source in sources:
            for port in ports:
                try:
                    result = run_parity(source, port, args.frames, Path(name))
                except ProbeError as error:
                    print(f'[{port}] {source.parent.name}: ERROR {str(error).splitlines()[0]}')
                    failures += 1
                    continue
                print_result(result)
                failures += result['divergence'] is not None
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
