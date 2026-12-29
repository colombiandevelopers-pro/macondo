# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build and exercise an isolated MMC3 bank-switch/NMI prototype in Mesen.

This is not a production mapper and does not change automatic exports.
"""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

import emulator_paths
from nes_mmc3_thunks import EventThunk, emit_event_thunks

ROOT = Path(__file__).resolve().parent.parent
SDK = emulator_paths.config_path('cc65', default='.toolchain/cc65')

LUA = r'''
local mem = emu.memType.nesMemory
local frame, bad, changed_loops, changed_nmis = 0, 0, 0, 0
local previous_loops, previous_nmis = 0, 0
local selector, saw_code_0, saw_code_1, saw_code_2, saw_data_3, saw_data_4, saw_data_5 = 0, false, false, false, false, false, false
emu.addMemoryCallback(function(addr, value)
    if addr == 0x8000 then
        selector = value & 7
    elseif addr == 0x8001 then
        if selector == 6 then
            if value == 0 then saw_code_0 = true end
            if value == 1 then saw_code_1 = true end
            if value == 2 then saw_code_2 = true end
        elseif selector == 7 then
            if value == 3 then saw_data_3 = true end
            if value == 4 then saw_data_4 = true end
            if value == 5 then saw_data_5 = true end
        end
    end
end, emu.callbackType.write, 0x8000, 0x8001)
emu.addEventCallback(function()
    frame = frame + 1
    local loops = emu.read(0x0200, mem)
    local errors = emu.read(0x0201, mem)
    local nmis = emu.read(0x0202, mem)
    local nested = emu.read(0x0206, mem)
    local switching = emu.read(0x0207, mem)
    local overflow = emu.read(0x0208, mem)
    local nmi_event = emu.read(0x020e, mem)
    local data_guard = emu.read(0x020f, mem)
    local cc65_before, cc65_inner, cc65_after = emu.read(0x0209, mem), emu.read(0x020a, mem), emu.read(0x020b, mem)
    local data_byte, restored_byte = emu.read(0x020c, mem), emu.read(0x020d, mem)
    if errors ~= 0 and frame > 3 then bad = errors end
    if loops ~= previous_loops then changed_loops = changed_loops + 1 end
    if nmis ~= previous_nmis then changed_nmis = changed_nmis + 1 end
    previous_loops, previous_nmis = loops, nmis
    if frame == 180 then
        print(string.format('RESULT errors=%d loop_changes=%d nmi_changes=%d nmi_nested=%d nmi_switch=%d nmi_event=%d overflow_guard=%d data_guard=%d cc65=%02x,%02x,%02x data=%02x,%02x code=%s%s%s banks=%s%s%s',
              bad, changed_loops, changed_nmis, nested, switching, nmi_event, overflow, data_guard, cc65_before, cc65_inner, cc65_after,
              data_byte, restored_byte, tostring(saw_code_0), tostring(saw_code_1), tostring(saw_code_2),
              tostring(saw_data_3), tostring(saw_data_4), tostring(saw_data_5)))
        if bad ~= 0 or changed_loops < 20 or changed_nmis < 20 or nested == 0 or switching == 0 or nmi_event == 0 or overflow ~= 1 or data_guard ~= 1 or
           cc65_before ~= 0x21 or cc65_inner ~= 0x43 or cc65_after ~= 0x5a or data_byte ~= 0xd5 or restored_byte ~= 0xd4 or
           not (saw_code_0 and saw_code_1 and saw_code_2 and saw_data_3 and saw_data_4 and saw_data_5) then
            emu.stop(1)
        else
            emu.stop(0)
        end
    end
end, emu.eventType.endFrame)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--cc65', type=Path, default=SDK)
    args = parser.parse_args()
    suffix = '.exe' if os.name == 'nt' else ''
    compiler = args.cc65 / 'bin' / ('cc65' + suffix)
    assembler = args.cc65 / 'bin' / ('ca65' + suffix)
    linker = args.cc65 / 'bin' / ('ld65' + suffix)
    for path in (args.mesen, compiler, assembler, linker):
        if not path.is_file():
            raise SystemExit(f'Missing required executable: {path}')
    (ROOT / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-mmc3-probe-', dir=ROOT / 'build') as name:
        folder = Path(name)
        obj, bank_obj = folder / 'probe.o', folder / 'mmc3_bank.o'
        c_asm, c_obj = folder / 'cc65_probe.s', folder / 'cc65_probe.o'
        thunk_asm, thunk_obj = folder / 'thunks.s', folder / 'thunks.o'
        rom, script, labels = folder / 'probe.nes', folder / 'probe.lua', folder / 'probe.lbl'
        env = os.environ.copy()
        env['CC65_HOME'] = str(args.cc65.resolve())
        subprocess.run([str(assembler.resolve()), '-o', str(obj), str(ROOT / 'tools/nes_mmc3_probe.s')],
                       cwd=ROOT, env=env, check=True)
        subprocess.run([str(assembler.resolve()), '-D', 'MACO_NES_CODE_BANKING=1', '-o', str(bank_obj),
                        str(ROOT / 'src/ports/nes/mmc3_bank.s')], cwd=ROOT, env=env, check=True)
        subprocess.run([str(compiler.resolve()), '-t', 'nes', '-Oirs', '-o', str(c_asm),
                        str(ROOT / 'tools/nes_mmc3_cc65_probe.c')], cwd=ROOT, env=env, check=True)
        subprocess.run([str(assembler.resolve()), '-t', 'nes', '-o', str(c_obj), str(c_asm)],
                       cwd=ROOT, env=env, check=True)
        thunk_asm.write_text(emit_event_thunks([
            EventThunk('probe_outer_thunk', 'probe_cc65_outer', 3),
            EventThunk('probe_inner_thunk', 'probe_cc65_inner', 4),
        ], segment='FIXED'), encoding='ascii')
        subprocess.run([str(assembler.resolve()), '-t', 'nes', '-o', str(thunk_obj), str(thunk_asm)],
                       cwd=ROOT, env=env, check=True)
        subprocess.run([str(linker.resolve()), '-C', str(ROOT / 'tools/nes_mmc3_probe.cfg'),
                        '-Ln', str(labels), '-o', str(rom), str(obj), str(bank_obj), str(c_obj),
                        str(thunk_obj), str(args.cc65 / 'lib/nes.lib')],
                       cwd=ROOT, env=env, check=True)
        label_text = labels.read_text(encoding='ascii')
        for name in ('_maco_mmc3_init', '_maco_mmc3_call', '_maco_mmc3_set_data'):
            match = re.search(r'^al\s+([0-9A-Fa-f]+)\s+\.' + re.escape(name) + r'$', label_text, re.M)
            if not match or not 0xe000 <= int(match.group(1), 16) < 0xfffa:
                raise ValueError(f'MMC3 primitive {name} is not in the fixed last bank')
        image = rom.read_bytes()
        if len(image) != 16 + 64 * 1024 or image[:8] != b'NES\x1a\x04\x00\x41\x00':
            raise ValueError('MMC3 probe has an invalid iNES header or PRG size')
        script.write_text(LUA, encoding='ascii')
        result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout',
                                 '--timeout=90', str(rom), str(script)], cwd=ROOT,
                                capture_output=True, text=True, errors='replace', timeout=100)
        summary = next((line for line in result.stdout.splitlines() if line.startswith('RESULT ')), None)
        if result.returncode or not summary:
            raise RuntimeError(f'Mesen MMC3 probe failed ({result.returncode}):\n{result.stdout}\n{result.stderr}')
        print(summary)


if __name__ == '__main__':
    main()
