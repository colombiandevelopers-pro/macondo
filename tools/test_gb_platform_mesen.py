#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build and exercise platform8bitcolor on DMG and CGB hardware in Mesen 2."""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'


def symbol(text, name):
    # GBDK's map truncates global names to nine characters, including '_'.
    short = ('_' + name)[:9]
    match = re.search(r'\b([0-9A-Fa-f]{8})\s+' + re.escape(short) + r'\b', text)
    if not match:
        raise ValueError(f'Cannot locate {name} in Game Boy link map')
    return int(match.group(1), 16)


LUA = r'''
local mem = emu.memType.gameboyMemory
local frame, music, sfx, music_triggers, sfx_triggers = 0, 0, 0, 0, 0
local title_colors, game_colors, level_colors, max_x, level_at = 0, 0, 0, 0, nil
local music_active_frames, sfx_active_frames = 0, 0
emu.addMemoryCallback(function(a,v) if v ~= 0 then music=music+1 end end, emu.callbackType.write, 0xff12, 0xff12)
emu.addMemoryCallback(function(a,v) if v ~= 0 then sfx=sfx+1 end end, emu.callbackType.write, 0xff17, 0xff17)
emu.addMemoryCallback(function(a,v) if v >= 128 then music_triggers=music_triggers+1 end end, emu.callbackType.write, 0xff14, 0xff14)
emu.addMemoryCallback(function(a,v) if v >= 128 then sfx_triggers=sfx_triggers+1 end end, emu.callbackType.write, 0xff19, 0xff19)
local function colors()
  local seen, count = {}, 0
  for _,c in ipairs(emu.getScreenBuffer()) do
    if not seen[c] then seen[c]=true; count=count+1 end
  end
  return count
end
emu.addEventCallback(function()
  emu.setInput({start=frame>=120 and frame<140, right=frame>=180 and not level_at},0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function()
  frame=frame+1
  local channels=emu.read(0xff26,mem)
  if channels % 2 == 1 then music_active_frames=music_active_frames+1 end
  if math.floor(channels / 2) % 2 == 1 then sfx_active_frames=sfx_active_frames+1 end
  if frame==110 then title_colors=colors() end
  local state=emu.read16(STATE,mem)
  if state==1 then
    for i=0,7 do
      if emu.read(ACTIVE+i,mem) ~= 0 then
        local typ=emu.read(TYPE+i,mem)
        if typ==1 then emu.write(ACTIVE+i,0,mem)
        elseif typ==0 then
          local x=emu.read16(POS+i*2,mem)
          if x>max_x then max_x=x end
        end
      end
    end
    if frame==260 then game_colors=colors() end
    if emu.read16(LEVEL,mem)==1 and not level_at then level_at=frame end
  end
  if level_at and frame==level_at+60 then level_colors=colors() end
  if (level_at and frame>=level_at+60) or frame==1800 then
    local nr52=emu.read(0xff26,mem)
    local nr50=emu.read(0xff24,mem)
    local nr51=emu.read(0xff25,mem)
    print(string.format('RESULT frame=%d state=%d title_colors=%d game_colors=%d level_colors=%d max_x=%d level=%s music=%d/%d active=%d sfx=%d/%d active=%d nr52=%02x nr50=%02x nr51=%02x',frame,state,title_colors,game_colors,level_colors,max_x,tostring(level_at ~= nil),music,music_triggers,music_active_frames,sfx,sfx_triggers,sfx_active_frames,nr52,nr50,nr51))
    if state~=1 or title_colors<3 or game_colors<3 or level_colors<3 or not level_at or music<3 or music_triggers<3 or music_active_frames<10 or sfx<1 or sfx_triggers<1 or sfx_active_frames<1 or nr52<128 or nr50~=0x77 or nr51~=0x33 then emu.stop(1) else emu.stop(0) end
  end
end,emu.eventType.endFrame)
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='maco-gb-platform-', dir=ROOT / 'build') as name:
        folder = Path(name)
        rom, lua = folder / 'platform.gb', folder / 'test.lua'
        subprocess.run([str(args.compiler.resolve()), '--port', 'gb', str(SOURCE), str(rom)], cwd=ROOT, check=True)
        mapfile = (ROOT / 'build/exports/gb/game.map').read_text(encoding='ascii')
        script = LUA
        for token, name in (('STATE', 'maco_v1'), ('ACTIVE', 'maco_active'), ('TYPE', 'maco_type'), ('POS', 'maco_p0'), ('LEVEL', 'maco_v4')):
            script = script.replace(token, hex(symbol(mapfile, name)))
        lua.write_text(script, encoding='ascii')
        for model in ('Gameboy', 'GameboyColor'):
            result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout', '--timeout=60', '--gameBoy.model='+model, str(rom), str(lua)], cwd=ROOT, capture_output=True, text=True, timeout=70)
            summary = next((line for line in result.stdout.splitlines() if line.startswith('RESULT ')), None)
            if result.returncode or not summary:
                raise RuntimeError(f'{model}: Mesen failed ({result.returncode}): {summary}\n{result.stdout}\n{result.stderr}')
            print(f'{model}: {summary}', flush=True)


if __name__ == '__main__':
    main()
