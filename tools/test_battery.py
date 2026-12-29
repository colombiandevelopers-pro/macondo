#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build and run the engine-validation battery on every emulatable port.

The battery (``examples/test/test_battery/main.maco``) draws two bouncing
sprites, prints text and plays looping music plus a periodic effect. For each
port this script:

  1. compiles the ROM/image with ``macoc --port``;
  2. runs it headlessly through a libretro core and captures the last frame
     (PPM) and the stereo audio (WAV);
  3. checks the renderer drew non-black pixels and the audio path emitted
     non-zero samples.

Desktop (``windows``) has no emulator: it is exercised through the real VM
(``src/vm/vm.c``) which reports music/sound/sprite/text draw counts.

A port whose SDK, core or firmware is absent is recorded as SKIP, never FAIL.
Results land in ``build/exports/battery-validation/`` as ``report.json`` and
``report.md``. This is a boot/render/audio smoke check, not a listening test or
physical-hardware certification.

Usage:
  python tools/test_battery.py                 # every port
  python tools/test_battery.py --ports gba,nes,ps1
  python tools/test_battery.py --workers 4
"""
import argparse
import array
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import emulator_paths

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / 'examples/test/test_battery/main.maco'
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
RUNNER = ROOT / 'tools/run_libretro_frame.py'
CC = str(emulator_paths.config_path('native_cc', env='MACO_TEST_CC', default='cc'))
CORES = emulator_paths.cores_dir()
SYSTEM = emulator_paths.system_dir()
OUT = ROOT / 'build/exports/battery-validation'

# port -> runtime description. ``core`` is the libretro core basename; None
# means "build only, no emulator core is available here".
PORTS = [
    dict(port='windows', kind='desktop'),
    dict(port='gb', core='gambatte_libretro', suffix='.gb'),
    dict(port='gbc', core='gambatte_libretro', suffix='.gbc'),
    dict(port='nes', core='nestopia_libretro', suffix='.nes'),
    dict(port='snes', core='snes9x_libretro', suffix='.sfc'),
    dict(port='gba', core='mgba_libretro', suffix='.gba'),
    dict(port='genesis', core='genesis_plus_gx_libretro', suffix='.bin'),
    dict(port='sms', core='genesis_plus_gx_libretro', suffix='.sms'),
    dict(port='gg', core='genesis_plus_gx_libretro', suffix='.gg'),
    dict(port='pce', core='mednafen_pce_fast_libretro', suffix='.pce'),
    dict(port='sg1000', core='gearsystem_libretro', suffix='.sg'),
    dict(port='coleco', core='gearcoleco_libretro', suffix='.col'),
    dict(port='msx', core='bluemsx_libretro', suffix='.rom',
         firmware=['Machines/MSX - C-BIOS/cbios_main_msx1.rom']),
    dict(port='atari8', core='atari800_libretro', suffix='.xex'),
    dict(port='atari5200', core='atari800_libretro', suffix='.a52'),
    dict(port='lynx', core='mednafen_lynx_libretro', suffix='.lnx',
         firmware=['lynxboot.img']),
    dict(port='c64', core='vice_x64_libretro', suffix='.prg'),
    dict(port='wswan', core='mednafen_wswan_libretro', suffix='.ws'),
    dict(port='zx', core='fuse_libretro', suffix='.tap'),
    dict(port='cpc', core='cap32_libretro', suffix='.dsk',
         core_options=['cap32_autorun=enabled'], frames=420),
    dict(port='apple2', core='applewin_libretro', suffix='.dsk'),
    dict(port='bbc', core='b2_libretro', suffix='.ssd'),
    dict(port='vic20', core='vice_xvic_libretro', suffix='.prg', frames=420),
    # ProSystem auto-loads the optional 7800 BIOS when present in system/,
    # which boots to the Atari logo instead of the cartridge; probe with an
    # empty system directory so the cartridge itself is exercised.
    dict(port='atari7800', core='prosystem_libretro', suffix='.a78',
         empty_system=True),
    dict(port='ngpc', core='mednafen_ngp_libretro', suffix='.ngc'),
    dict(port='svision', core='potator_libretro', suffix='.sv'),
    dict(port='arduboy', core='ardens_libretro', suffix='.hex'),
    dict(port='pockstat', core='pokket_libretro', suffix='.gme'),
    dict(port='vmu', core=None, suffix='.vms'),  # no libretro core: validated in MAME svmu
    dict(port='megaduck', core='sameduck_libretro', suffix='.bin'),
    dict(port='plus4', core='vice_xplus4_libretro', suffix='.prg', frames=420),
    dict(port='oric', core=None, suffix='.tap'),  # no libretro core: validated in Oricutron
    dict(port='x16', core=None, suffix='.prg'),  # no libretro core: validated in x16emu
    dict(port='dragon', core=None, suffix='.cas'),  # no libretro core: validated in XRoar
    dict(port='thomson', core=None, suffix='.k7'),  # validated in the Theodore core
    dict(port='uzebox', core='uzem_libretro', suffix='.uze'),
    dict(port='pico', core='picodrive_libretro', suffix='.bin'),
    # C128 mode boots BASIC 7 and autostarts the PRG later than the C64.
    dict(port='c128', core='vice_x128_libretro', suffix='.prg', frames=900),
    # MSX2 boots the C-BIOS MSX2 machine (logo is longer than on MSX1).
    dict(port='msx2', core='bluemsx_libretro', suffix='.rom', frames=420,
         core_options=['bluemsx_msxtype=MSX2 - C-BIOS'],
         firmware=['Machines/MSX2 - C-BIOS/cbios_main_msx2.rom']),
    # The X1 IPL loads the D88 boot disk (IPLROM.X1 in system/xmil).
    dict(port='x1', core='x1_libretro', suffix='.d88', frames=1500,
         firmware=['xmil/IPLROM.X1']),
    # No libretro cores: tools/run_level3_emulators.py (ZEsarUX, MAME, Xemu).
    dict(port='zxnext', core=None, suffix='.nex', runner='zxnext'),
    dict(port='samcoupe', core=None, suffix='.mgt', runner='samcoupe'),
    dict(port='mega65', core=None, suffix='.prg', runner='mega65'),
    dict(port='ps1', core='pcsx_rearmed_libretro', suffix='.cue'),
    dict(port='dreamcast', core='flycast_libretro', suffix='.cdi',
         firmware=['dc/dc_boot.bin', 'dc/dc_flash.bin'],
         kind='hw_emulator', frames=1000),
    dict(port='saturn', core='mednafen_saturn_libretro', suffix='.cue',
         firmware=['mpr-17933.bin']),
    dict(port='n64', core='parallel_n64_libretro', suffix='.z64'),
    dict(port='jaguar', core='virtualjaguar_libretro', suffix='.cof'),
    dict(port='neogeo', core=None, suffix='.zip', kind='mame'),
    dict(port='atari2600', core='stella_libretro', suffix='.a26'),
    dict(port='vectrex', core='vecx_libretro', suffix='.vec', frames=2000,
         min_nonblack=1),
    dict(port='intv', core='freeintv_libretro', suffix='.int',
          firmware=['exec.bin', 'grom.bin'], frames=450),
    # Native homebrew uses NooDS: the melonDS libretro variants currently
    # stall this AOT runtime in their PXI/VCOUNT emulation path.
    dict(port='nds', core='noods_libretro', suffix='.nds', frames=240,
         motion_probe_frames=40, requires_nds_sdk=True),
]


def run(argv, timeout=600):
    result = subprocess.run([str(x) for x in argv], cwd=ROOT,
                            capture_output=True, text=True, errors='replace',
                            timeout=timeout)
    return result


def core_path(core):
    suffix = '.dll' if os.name == 'nt' else ('.dylib' if sys.platform == 'darwin' else '.so')
    return CORES / (core + suffix)


def firmware_ok(spec):
    for name in spec.get('firmware', []):
        if not (SYSTEM / name).is_file():
            return False
    return True


def build(port, workdir):
    suffix = {'windows': '.pcode'}.get(port) or next(
        (s['suffix'] for s in PORTS if s['port'] == port), None) or '.bin'
    out = workdir / ('game' + suffix)
    result = run([COMPILER, '--port', port, MAIN, out])
    if result.returncode != 0:
        return {'build': 'FAIL', 'build_log': (result.stdout + result.stderr)[-4000:]}
    if not out.is_file():
        return {'build': 'FAIL', 'build_log': 'compiler returned 0 but no output file'}
    return {'build': 'OK', 'rom': str(out), 'bytes': out.stat().st_size,
            'build_log': (result.stdout + result.stderr)[-4000:]}


def run_desktop(workdir):
    probe = workdir / ('vm_probe.exe' if os.name == 'nt' else 'vm_probe')
    compile_result = run([CC, '-std=c99', ROOT / 'tools/test_battery_vm.c',
                          ROOT / 'src/vm/vm.c', '-o', probe])
    if compile_result.returncode != 0:
        return {'run': 'FAIL', 'log': compile_result.stdout + compile_result.stderr}
    result = run([probe, str(workdir / 'game.pcode')], timeout=60)
    text = result.stdout + result.stderr
    match = re.search(r'music=(\d+) sounds=(\d+) sprites=(\d+) texts=(\d+) backgrounds=(\d+)', text)
    record = {'run': 'OK' if result.returncode == 0 else 'FAIL', 'log': text[-2000:]}
    if match:
        record.update(music=int(match.group(1)), sounds=int(match.group(2)),
                      sprites=int(match.group(3)), texts=int(match.group(4)),
                      backgrounds=int(match.group(5)))
    return record


def run_external(spec, rom, workdir):
    """Level 3 ports validated by tools/run_level3_emulators.py."""
    stem = workdir / 'frame'
    result = run([sys.executable, str(ROOT / 'tools/run_level3_emulators.py'), spec['runner'],
                  str(rom), str(stem)], timeout=900)
    text = result.stdout + result.stderr
    if result.returncode == 2 or text.startswith('SKIP'):
        return {'run': 'SKIP', 'log': text[-2000:]}
    nonblack_match = re.search(r'non-black pixels (\d+)', text)
    peak_match = re.search(r'audio peak (\d+)', text)
    nonblack = int(nonblack_match.group(1)) if nonblack_match else 0
    peak = int(peak_match.group(1)) if peak_match else 0
    screenshot = 'screenshot saved' in text
    render_ok = nonblack >= spec.get('min_nonblack', 50)
    audio_ok = peak > 0 or screenshot   # Xemu is run with -nosound
    return {'run': 'OK' if result.returncode == 0 and render_ok and audio_ok else 'FAIL',
            'nonblack': nonblack, 'audio_peak': peak, 'render_ok': render_ok,
            'audio_ok': audio_ok, 'log': text[-2000:]}


def run_emulator(spec, rom, workdir):
    if spec.get('no_headless'):
        return {'run': 'SKIP', 'log': 'headless: ' + spec['no_headless']}
    if spec.get('runner'):
        return run_external(spec, rom, workdir)
    core = spec.get('core')
    if not core:
        return {'run': 'SKIP', 'log': 'no libretro core configured for this port'}
    path = core_path(core)
    if not path.is_file():
        return {'run': 'SKIP', 'log': f'missing core: {path}'}
    if not firmware_ok(spec):
        return {'run': 'SKIP', 'log': 'missing firmware/BIOS in ' + str(SYSTEM)}
    frames = spec.get('frames', 300)
    min_nonblack = spec.get('min_nonblack', 50)
    ppm = workdir / 'frame.ppm'
    wav = workdir / 'audio.wav'
    system_dir = SYSTEM
    if spec.get('empty_system'):
        system_dir = workdir / 'empty-system'
        system_dir.mkdir(exist_ok=True)
    options = [a for o in spec.get('core_options', []) for a in ('--core-option', o)]
    result = run([sys.executable, str(RUNNER), str(path), str(rom), str(ppm),
                  '--frames', str(frames), '--audio-wav', str(wav),
                  '--system-dir', str(system_dir), *options], timeout=900)
    text = result.stdout + result.stderr
    nonblack_match = re.search(r'non-black pixels (\d+)', text)
    peak_match = re.search(r'audio peak (\d+)', text)
    nonblack = int(nonblack_match.group(1)) if nonblack_match else 0
    peak = int(peak_match.group(1)) if peak_match else 0
    record = {'frames': frames, 'nonblack': nonblack, 'audio_peak': peak,
              'log': text[-2000:]}
    if result.returncode != 0:
        record['run'] = 'FAIL'
        return record
    render_ok = nonblack >= min_nonblack
    audio_ok = peak > 0
    motion_ok = True
    if spec.get('motion_probe_frames'):
        early = workdir / 'frame-early.ppm'
        probe = run([sys.executable, str(RUNNER), str(path), str(rom), str(early),
                     '--frames', str(spec['motion_probe_frames']),
                     '--system-dir', str(system_dir)], timeout=900)
        if probe.returncode == 0:
            try:
                first, final = early.read_bytes(), ppm_bytes(ppm)
                width, height, first_pixels = parse_ppm(first)
                final_width, final_height, final_pixels = parse_ppm(final)
                y0 = min(64, height)
                y1 = min(192, height)
                if width != final_width or height != final_height or y1 <= y0:
                    changed = 0
                else:
                    start, end = y0 * width * 3, y1 * width * 3
                    changed = sum(
                        first_pixels[i:i + 3] != final_pixels[i:i + 3]
                        for i in range(start, end, 3))
                motion_ok = changed > 0
                record['motion_changed_pixels'] = changed
                record['motion_ok'] = motion_ok
            except (OSError, ValueError):
                motion_ok = False
                record['motion_ok'] = False
        else:
            motion_ok = False
            record['motion_ok'] = False
            record['log'] += '\n[motion] earlier-frame capture failed: ' + (
                probe.stdout + probe.stderr)[-1000:]
    record['run'] = 'OK' if render_ok and audio_ok and motion_ok else 'FAIL'
    record['render_ok'] = render_ok
    record['audio_ok'] = audio_ok
    if not render_ok:
        record['log'] += f'\n[render] {nonblack} non-black pixels < {min_nonblack}'
    if not audio_ok:
        record['log'] += '\n[audio] no non-zero samples captured'
    if not motion_ok:
        record['log'] += '\n[motion] sprite playfield did not change between captures'
    return record


def parse_ppm(data):
    """Return P6 dimensions and RGB bytes, validating the header."""
    parts = data.split(b'\n', 3)
    if len(parts) != 4 or parts[0] != b'P6' or parts[2] != b'255':
        raise ValueError('invalid PPM frame')
    width, height = (int(value) for value in parts[1].split())
    pixels = parts[3]
    if width <= 0 or height <= 0 or len(pixels) != width * height * 3:
        raise ValueError('invalid PPM dimensions')
    return width, height, pixels


def ppm_bytes(path):
    return Path(path).read_bytes()


def run_hw_emulator(spec, rom, workdir):
    """Run GPU-only libretro cores (e.g. Flycast for Dreamcast) via WGL FBO."""
    core = spec.get('core')
    path = core_path(core)
    if not path.is_file():
        return {'run': 'SKIP', 'log': f'missing core: {path}'}
    if not firmware_ok(spec):
        return {'run': 'SKIP', 'log': 'missing firmware/BIOS in ' + str(SYSTEM)}
    harness = OUT / ('console_hw_headless.exe' if os.name == 'nt' else 'console_hw_headless')
    src = ROOT / 'tools/console_hw_headless.c'
    if not harness.is_file() or harness.stat().st_mtime < src.stat().st_mtime:
        compile_res = run([CC, '-O2', str(src), '-o', str(harness), '-lopengl32', '-lgdi32'])
        if compile_res.returncode != 0:
            return {'run': 'FAIL', 'log': compile_res.stdout + compile_res.stderr}
    frames = spec.get('frames', 1000)
    min_nonblack = spec.get('min_nonblack', 50)
    ppm = workdir / 'frame.ppm'
    wav = workdir / 'audio.wav'
    result = run([str(harness), str(path), str(rom), str(ppm), str(frames), str(wav), str(SYSTEM)],
                 timeout=900)
    text = result.stdout + result.stderr
    nonblack_match = re.search(r'non-black pixels (\d+)', text)
    peak_match = re.search(r'audio peak (\d+)', text)
    nonblack = int(nonblack_match.group(1)) if nonblack_match else 0
    peak = int(peak_match.group(1)) if peak_match else 0
    record = {'frames': frames, 'nonblack': nonblack, 'audio_peak': peak,
              'log': text[-2000:]}
    render_ok = nonblack >= min_nonblack
    audio_ok = peak > 0
    record['run'] = 'OK' if (result.returncode == 0 and render_ok and audio_ok) else 'FAIL'
    record['render_ok'] = render_ok
    record['audio_ok'] = audio_ok
    if not render_ok:
        record['log'] += f'\n[render] {nonblack} non-black pixels < {min_nonblack}'
    if not audio_ok:
        record['log'] += '\n[audio] no non-zero samples captured'
    return record


def run_mame_neogeo(spec, rom, workdir):
    """Boot the Neo Geo cart through standalone MAME (software-list).

    The Neo Geo export is a MAME software-list cartridge, so it is exercised
    with MAME rather than a libretro core. Audio is captured with ``-wavwrite``
    and the render is probed by reading the fix-layer and sprite RAM.
    """
    # neogeo_mame in maco.config (MACO_MAME overrides), else the generic mame key.
    mame = (emulator_paths.config_path('neogeo_mame', 'MACO_MAME')
            or emulator_paths.config_path('mame', default='mame'))
    if not mame.is_file():
        return {'run': 'SKIP', 'log': f'missing standalone MAME: {mame}'}
    build_dir = ROOT / 'build/exports/neogeo-native'
    cart_zip = build_dir / 'macondo.zip'
    cart_xml = build_dir / 'macondo.xml'
    if not cart_zip.is_file() or not cart_xml.is_file():
        return {'run': 'SKIP', 'log': 'Neo Geo cart (macondo.zip/macondo.xml) not found'}
    tick_addr = 0
    map_text = (build_dir / 'macondo.map').read_text(errors='replace')
    match = re.search(r'0x([0-9a-fA-F]+)\s+maco_v0\b', map_text)
    if match:
        tick_addr = int(match.group(1), 16)
    (workdir / 'hash').mkdir(parents=True, exist_ok=True)
    (workdir / 'roms' / 'neogeo').mkdir(parents=True, exist_ok=True)
    shutil.copy2(cart_xml, workdir / 'hash' / 'neogeo.xml')
    shutil.copy2(cart_zip, workdir / 'roms' / 'neogeo' / 'game.zip')
    rompath = str(workdir / 'roms')
    bios = mame.parent / 'roms' / 'neogeo.zip'
    if bios.is_file():
        rompath += ';' + str(bios.parent)
    lua = workdir / 'probe.lua'
    lua.write_text(
        'local sp = manager.machine.devices[":maincpu"].spaces["program"]\n'
        'local fix, spr, t0, t1, f = 0, 0, 0, 0, 0\n'
        'emu.register_frame_done(function()\n'
        '  f = f + 1\n'
        f'  if f == 120 then t0 = sp:read_u16({tick_addr}) end\n'
        '  if f == 240 then\n'
        f'    t1 = sp:read_u16({tick_addr})\n'
        '    for i = 0, 0x7FF do\n'
        '      if sp:read_u8(0x300000 + i) ~= 0 then fix = fix + 1 end\n'
        '      if sp:read_u8(0x380000 + i) ~= 0 then spr = spr + 1 end\n'
        '    end\n'
        '    print(string.format("RESULT tick0=%d tick1=%d fix_nonzero=%d spr_nonzero=%d", t0, t1, fix, spr))\n'
        '  end\n'
        'end)\n', encoding='ascii')
    wav = workdir / 'audio.wav'
    result = run([str(mame), 'neogeo', '-cart1', 'neogeo:game',
                  '-rompath', rompath, '-hashpath', str(workdir / 'hash'),
                  '-video', 'none', '-wavwrite', str(wav),
                  '-nothrottle', '-autoboot_delay', '0',
                  '-autoboot_script', str(lua), '-seconds_to_run', '10'], timeout=300)
    text = result.stdout + result.stderr
    record = {'log': text[-2000:], 'audio_peak': wav_peak(wav)}
    match = re.search(r'RESULT tick0=(\d+) tick1=(\d+) fix_nonzero=(\d+) spr_nonzero=(\d+)', text)
    if not match:
        record['run'] = 'FAIL'
        record['log'] += '\n[neogeo] no MAME probe result'
        return record
    tick0, tick1, fix, spr = (int(g) for g in match.groups())
    render_ok = fix > 0 and spr > 0 and tick0 > 0
    audio_ok = record['audio_peak'] > 0
    record.update(nonblack=fix + spr, render_ok=render_ok, audio_ok=audio_ok,
                  run='OK' if render_ok and audio_ok else 'FAIL')
    if not render_ok:
        record['log'] += f'\n[render] fix={fix} spr={spr} tick0={tick0} tick1={tick1}'
    if not audio_ok:
        record['log'] += '\n[audio] no non-zero samples captured'
    return record


def wav_peak(path):
    try:
        with wave.open(str(path), 'rb') as sound:
            count = sound.getnframes()
            width = sound.getsampwidth()
            channels = sound.getnchannels()
            data = sound.readframes(count)
        if width == 2 and data:
            samples = array.array('h', data[:count * channels * 2])
            return max((abs(sample) for sample in samples), default=0)
        return 1 if any(data) else 0
    except (OSError, ValueError):
        return 0


def check(port):
    spec = next(s for s in PORTS if s['port'] == port)
    if spec.get('requires_nds_sdk'):
        suffix = '.exe' if os.name == 'nt' else ''
        nds_cc = (emulator_paths.config_path('devkitarm', default='.toolchain/devkitPro/devkitARM')
                  / 'bin' / f'arm-none-eabi-gcc{suffix}')
    else:
        nds_cc = None
    if nds_cc is not None and not nds_cc.is_file():
        return {'port': port, 'kind': 'emulator', 'core': spec.get('core'),
                'suffix': spec.get('suffix'), 'build': 'SKIP',
                'build_log': 'Missing devkitARM; cannot build the native Nintendo DS ROM.'}
    with tempfile.TemporaryDirectory(prefix=f'battery-{port}-', dir=OUT) as name:
        workdir = Path(name)
        record = {'port': port, 'kind': spec.get('kind', 'emulator'),
                  'core': spec.get('core'), 'suffix': spec.get('suffix')}
        try:
            record.update(build(port, workdir))
        except subprocess.TimeoutExpired:
            record['build'] = 'TIMEOUT'
        if record.get('build') == 'OK':
            if spec.get('kind') == 'desktop':
                record.update(run_desktop(workdir))
            elif spec.get('kind') == 'mame':
                record.update(run_mame_neogeo(spec, Path(record['rom']), workdir))
            elif spec.get('kind') == 'hw_emulator':
                record.update(run_hw_emulator(spec, Path(record['rom']), workdir))
            else:
                record.update(run_emulator(spec, Path(record['rom']), workdir))
            for source, ext in (('frame.ppm', '.ppm'), ('audio.wav', '.wav')):
                src = workdir / source
                if src.is_file():
                    dest = OUT / f'{port}{ext}'
                    os.replace(src, dest)
        return record


def verdict(record):
    if record.get('build') != 'OK':
        return 'SKIP' if record['build'] == 'SKIP' else 'FAIL'
    if record.get('run') == 'OK':
        return 'PASS'
    if record.get('run') == 'SKIP':
        return 'BUILD'
    return 'FAIL'


def markdown(records):
    lines = ['# Engine validation battery - results', '',
             'Automated boot/render/audio smoke check. `PASS` = built and the',
             'emulator rendered non-black pixels and emitted non-zero audio.',
             '`BUILD` = built but not emulated here (no core/firmware, or the core',
             'is not headless-compatible). `FAIL` = a check did not pass.',
             'See `report.json` for the full logs.', '',
              '| Port | Build | Run | Render | Motion | Audio |',
              '| --- | --- | --- | ---: | ---: | ---: |']
    for record in records:
        build = record.get('build', '?')
        run_state = record.get('run', '?')
        if record.get('kind') == 'desktop':
            render = f"music {record.get('music', '?')} / sprites {record.get('sprites', '?')}"
            audio = f"sounds {record.get('sounds', '?')}"
        elif record.get('kind') == 'mame':
            render = f"fix+spr {record.get('nonblack', '?')} non-zero"
            audio = str(record.get('audio_peak', '?'))
        else:
            nonblack = record.get('nonblack')
            peak = record.get('audio_peak')
            render = str(nonblack) if nonblack is not None else '-'
            audio = str(peak) if peak is not None else '-'
        motion = str(record.get('motion_changed_pixels', '-'))
        lines.append(
            f"| {record['port']} | {build} | {run_state} | {render} | {motion} | {audio} |")
    lines += ['', 'Desktop is exercised through the real VM (music/sound/sprite/text',
              'draw counts), not an emulator. Console `Render`/`Audio` columns are',
              'non-black pixels and peak sample from the libretro capture.',
              'Neo Geo render is the non-zero fix-layer/sprite RAM byte count from MAME.']
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ports', default='all',
                        help="comma-separated ports or 'all' (default)")
    parser.add_argument('--workers', type=int, default=1)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    selected = PORTS if args.ports == 'all' else [
        s for s in PORTS if s['port'] in args.ports.split(',')]
    records = []
    if args.workers <= 1:
        for spec in selected:
            record = check(spec['port'])
            print(json.dumps(record), flush=True)
            records.append(record)
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            for record in pool.map(check, [s['port'] for s in selected]):
                print(json.dumps(record), flush=True)
                records.append(record)
    records.sort(key=lambda r: r['port'])
    for record in records:
        record['verdict'] = verdict(record)
    (OUT / 'report.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')
    (OUT / 'report.md').write_text(markdown(records), encoding='utf-8')
    passed = sum(1 for r in records if r['verdict'] == 'PASS')
    built = sum(1 for r in records if r['verdict'] in ('PASS', 'BUILD'))
    failed = sum(1 for r in records if r['verdict'] == 'FAIL')
    print(f'\nBattery: {len(records)} ports, {passed} PASS, {built - passed} BUILD-only, '
          f'{failed} FAIL. Report: {OUT / "report.md"}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
