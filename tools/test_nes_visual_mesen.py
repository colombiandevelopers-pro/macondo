#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise NES platform scrolling and native tone audio in Mesen 2.

Builds the medium and 8-bit platform examples and the ship example. Enemies
are disabled only in emulated RAM during the platform tests, so the player can
walk past the 512-pixel nametable ring boundary and back without dying.

Usage: python tools/test_nes_visual_mesen.py --mesen C:/path/to/Mesen.exe
"""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = {
    'platform': ROOT / 'examples/medium/platform/platform_game.maco',
    'platform8bitcolor': ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    'ship': ROOT / 'examples/beginner/ship/main.maco',
}


def symbol(text, name):
    match = re.search(r'\b_' + re.escape(name) + r'\s+([0-9A-Fa-f]{6})\b', text)
    if not match:
        raise ValueError(f'Cannot locate {name} in NES link map')
    return int(match.group(1), 16)


PLATFORM_LUA = r'''
local mem = emu.memType.nesMemory
local frame, direction, max_x, music, sfx = 0, 1, 0, 0, 0
local forward_cross, backward_cross, blank_run, max_blank = false, false, 0, 0
local min_x_after_reverse, phase = 9999, 1
local chr_changed, level_at, level_blank, level_visible = false, nil, 0, false
emu.addMemoryCallback(function(a,v) if v ~= 0x30 then music = music + 1 end end,
    emu.callbackType.write, 0x4000, 0x4000)
emu.addMemoryCallback(function(a,v) if v ~= 0x30 then sfx = sfx + 1 end end,
    emu.callbackType.write, 0x4004, 0x4004)
emu.addEventCallback(function()
    local input = {}
    if frame >= 120 and emu.read16(STATE, mem) == 0 and frame % 90 < 12 then input.start = true end
    if frame >= 160 then
        if direction == 1 then input.right = true elseif direction == -1 then input.left = true end
    end
    emu.setInput(input, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function()
    frame = frame + 1
    local state = emu.read16(STATE, mem)
    local x = nil
    if state == 1 then
        for i = 0, 7 do
            if emu.read(ACTIVE + i, mem) ~= 0 then
                local typ = emu.read(TYPE + i, mem)
                if typ == 1 then
                    emu.write(ACTIVE + i, 0, mem)
                elseif typ == 0 then
                    x = emu.read16(POS + i * 2, mem)
                end
            end
        end
    end
    if x then
        if x > max_x then max_x = x end
        if phase == 1 and x >= 570 then direction = -1; phase = 2 end
        if phase == 2 and x < min_x_after_reverse then min_x_after_reverse = x end
        if x >= 390 and phase == 1 then forward_cross = true end
        if x < 378 and phase == 2 then backward_cross = true end
        if phase == 2 and backward_cross and x < 240 then direction = 1; phase = 3 end
        if x >= 200 and x <= 580 then
            local buffer = emu.getScreenBuffer()
            local sky = buffer[40 * 256 + 65]
            local same = 0
            for sx = 0, 255, 8 do
                if buffer[225 * 256 + sx + 1] == sky then same = same + 1 end
            end
            if same >= 30 then blank_run = blank_run + 1 else blank_run = 0 end
            if blank_run > max_blank then max_blank = blank_run end
            for i = 0, 15 do
                if emu.read(i, emu.memType.nesChrRam) ~= 0 then chr_changed = true end
            end
        end
    end
    if phase == 3 and emu.read(LEVEL, mem) == 1 and not level_at then
        level_at = frame
        direction = 0
    end
    if level_at then
        local buffer = emu.getScreenBuffer()
        local sky, same = buffer[40 * 256 + 65], 0
        for sx = 0, 255, 8 do
            if buffer[225 * 256 + sx + 1] == sky then same = same + 1 end
        end
        if same >= 30 then level_blank = level_blank + 1 else level_visible = true end
        if frame >= level_at + 100 then
            print(string.format('RESULT max_x=%d reverse_x=%d max_blank=%d level_blank=%d chr_changed=%s music=%d sfx=%d',
                max_x, min_x_after_reverse, max_blank, level_blank, tostring(chr_changed), music, sfx))
            if max_blank > 0 or level_blank > 5 or not level_visible or chr_changed or music < 3 or sfx < 1 then
                emu.stop(1)
            else emu.stop(0) end
        end
    elseif frame >= 3500 then
        print(string.format('TIMEOUT state=%d max_x=%d reverse_x=%d forward=%s backward=%s music=%d sfx=%d',
            state, max_x, min_x_after_reverse, tostring(forward_cross), tostring(backward_cross), music, sfx))
        emu.stop(2)
    end
end, emu.eventType.endFrame)
'''

SHIP_LUA = r'''
local frame, music, sfx = 0, 0, 0
emu.addMemoryCallback(function(a,v) if v ~= 0x30 then music=music+1 end end,
    emu.callbackType.write, 0x4000, 0x4000)
emu.addMemoryCallback(function(a,v) if v ~= 0x30 then sfx=sfx+1 end end,
    emu.callbackType.write, 0x4004, 0x4004)
emu.addEventCallback(function()
    emu.setInput({start=frame>=120 and frame<135, a=frame>=165 and frame<180},0)
end,emu.eventType.inputPolled)
emu.addEventCallback(function()
    frame=frame+1
    if frame==220 then
        local colors, count, chromatic = {}, 0, false
        for _,c in ipairs(emu.getScreenBuffer()) do
            if not colors[c] then
                colors[c]=true; count=count+1
                local r=math.floor(c/65536)%256; local g=math.floor(c/256)%256; local b=c%256
                if r~=g or g~=b then chromatic=true end
            end
        end
        print(string.format('RESULT colors=%d chromatic=%s music=%d sfx=%d',count,tostring(chromatic),music,sfx))
        if count<4 or not chromatic or music<3 or sfx<1 then emu.stop(1) else emu.stop(0) end
    end
end,emu.eventType.endFrame)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / ('macoc.exe' if __import__('os').name == 'nt' else 'macoc'))
    parser.add_argument('--examples', nargs='+', choices=EXAMPLES, default=list(EXAMPLES))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='maco-nes-visual-', dir=ROOT / 'build') as name:
        folder = Path(name)
        for example in args.examples:
            rom, lua = folder / (example + '.nes'), folder / (example + '.lua')
            subprocess.run([str(args.compiler.resolve()), '--port', 'nes', str(EXAMPLES[example]), str(rom)],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            if example == 'ship':
                script = SHIP_LUA
            else:
                mapfile = (ROOT / 'build/exports/nes/game.map').read_text(encoding='ascii')
                script = PLATFORM_LUA
                for token, name in (('STATE', 'maco_v1'), ('ACTIVE', 'maco_active'),
                                    ('TYPE', 'maco_type'), ('POS', 'maco_p0'), ('LEVEL', 'maco_platform_level')):
                    script = script.replace(token, hex(symbol(mapfile, name)))
            lua.write_text(script, encoding='ascii')
            result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout', '--timeout=90',
                                     str(rom), str(lua)], cwd=ROOT, capture_output=True, text=True, timeout=100)
            summary = next((line for line in result.stdout.splitlines()
                            if line.startswith(('RESULT ', 'TIMEOUT '))), None)
            if result.returncode or not summary or summary.startswith('TIMEOUT '):
                raise RuntimeError(f'{example}: Mesen failed ({result.returncode}): {summary}\n{result.stdout}\n{result.stderr}')
            print(f'{example}: {summary}', flush=True)


if __name__ == '__main__':
    main()
