#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build and exercise Star Dodge on GB and NES using Mesen 2's test runner."""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = {11: 'up movement', 12: 'right movement', 13: 'enemy movement', 14: 'screen output',
            15: 'frame budget', 16: 'music hardware', 17: 'first collision or life',
            18: 'second collision or life', 19: 'game over or life', 20: 'sound effect', 21: 'restart',
            22: 'sprite OAM', 23: 'hardware scroll', 24: 'stale sprite after damage'}


def symbol(text, port, name):
    pattern = (r'([0-9A-Fa-f]{8})\s+_' + name + r'\b' if port == 'gb'
               else r'\b_' + name + r'\s+([0-9A-Fa-f]{6})\b')
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f'Cannot locate {name} in the {port} link map')
    return int(match.group(1), 16)


def make_lua(port, entities, scroll, hits, ticks):
    template = r'''
local mem = emu.memType.@MEM@
local entities, scroll, hits, ticks = @ENTITIES@, @SCROLL@, @HITS@, @TICKS@
local music_writes, sfx_writes, scroll_writes = 0, 0, 0
local frame, x0, y0, enemy0, scroll0, ticks0 = 0, 0, 0, 0, 0, 0
emu.addMemoryCallback(function() music_writes = music_writes + 1 end, emu.callbackType.write, @MUSIC_REG@, @MUSIC_REG@)
emu.addMemoryCallback(function() sfx_writes = sfx_writes + 1 end, emu.callbackType.write, @SFX_REG@, @SFX_REG@)
emu.addMemoryCallback(function() scroll_writes = scroll_writes + 1 end, emu.callbackType.write, @SCROLL_REG@, @SCROLL_REG@)
emu.addEventCallback(function()
  emu.setInput({up=frame>=200 and frame<220, right=frame>=220 and frame<240,
                a=frame>=390 and frame<400},0)
end, emu.eventType.inputPolled)
local function rd(a) return emu.read16(a,mem) end
local function wr(a,v) emu.write16(a,v,mem) end
local function impact()
  wr(entities,70); wr(entities+2,50); wr(entities+10,0)
  wr(entities+14,70); wr(entities+16,50)
end
emu.addEventCallback(function()
  frame=frame+1
  if frame==200 then
    x0=rd(entities); y0=rd(entities+2); enemy0=rd(entities+14); scroll0=emu.read(scroll,mem); ticks0=emu.read(ticks,mem)
  end
  if frame==240 then
    if rd(entities+2)>=y0 then emu.stop(11); return end
    if rd(entities)<=x0 then emu.stop(12); return end
    if rd(entities+14)==enemy0 then emu.stop(13); return end
    local colors, count={},0
    for _,v in ipairs(emu.getScreenBuffer()) do if not colors[v] then colors[v]=true; count=count+1 end end
    if count<2 then emu.stop(14); return end
    if emu.read(@SPRITE_INDEX@, emu.memType.@SPRITE_MEM@) ~= 1 then emu.stop(22); return end
  end
  if frame==300 then
    if (emu.read(scroll,mem)-scroll0)%256 ~= 100 or (emu.read(ticks,mem)-ticks0)%256 ~= 100 then emu.stop(15); return end
    if music_writes<2 then emu.stop(16); return end
    if scroll_writes<10 then emu.stop(23); return end
    wr(hits,0); wr(entities+4,1); wr(entities+10,0)
  end
  if frame==310 or frame==340 or frame==370 then impact() end
  if frame==325 and (rd(hits)~=1 or rd(entities)~=24 or rd(entities+2)~=72 or rd(entities+60)~=0) then emu.stop(17); return end
  if frame==325 and emu.read(24, emu.memType.@SPRITE_MEM@) ~= @HIDDEN_Y@ then emu.stop(24); return end
  if frame==355 and (rd(hits)~=2 or rd(entities+74)~=0) then emu.stop(18); return end
  if frame==385 and (rd(hits)~=3 or rd(entities+4)~=0 or rd(entities+88)~=0) then emu.stop(19); return end
  if frame==385 and sfx_writes<3 then emu.stop(20); return end
  if frame==410 then
    if rd(hits)~=0 or rd(entities+4)~=1 or rd(entities+60)~=4 or rd(entities+74)~=4 or rd(entities+88)~=4 then emu.stop(21); return end
    emu.stop(0)
  end
end,emu.eventType.endFrame)
'''
    values = {'MEM': 'gameboyMemory' if port == 'gb' else 'nesMemory',
              'ENTITIES': entities, 'SCROLL': scroll, 'HITS': hits, 'TICKS': ticks,
              'MUSIC_REG': 0xff12 if port == 'gb' else 0x4000,
              'SFX_REG': 0xff17 if port == 'gb' else 0x4004,
              'SCROLL_REG': 0xff43 if port == 'gb' else 0x2005,
              'SPRITE_MEM': 'gbSpriteRam' if port == 'gb' else 'nesSpriteRam',
              'SPRITE_INDEX': 2 if port == 'gb' else 1,
              'HIDDEN_Y': 0 if port == 'gb' else 240}
    for key, value in values.items():
        template = template.replace('@' + key + '@', str(value))
    return template


def make_profile_lua(frame_done):
    return r'''
local frame, start, previous, period, max_latency = 0, 0, 0, 0, 0
emu.addEventCallback(function()
  frame = frame + 1
  local now = emu.getState().masterClock
  if frame >= 200 then period = now - previous end
  previous = now
  start = now
end, emu.eventType.startFrame)
emu.addEventCallback(function()
  emu.setInput({right=true, up=true},0)
end, emu.eventType.inputPolled)
emu.addMemoryCallback(function()
  if frame >= 200 and frame < 300 then
    local elapsed = emu.getState().masterClock - start
    if elapsed > max_latency then max_latency = elapsed end
  end
end, emu.callbackType.write, @ADDR@, @ADDR@)
emu.addEventCallback(function()
  if frame == 300 then
    if period <= 0 or max_latency <= 0 then emu.stop(255); return end
    emu.stop(math.floor(max_latency * 100 / period + 0.5))
  end
end, emu.eventType.endFrame)
'''.replace('@ADDR@', str(frame_done))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    source = ROOT / 'examples/native_8bit_game/main.maco'
    output = ROOT / 'build/exports'
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-game-test-', dir=ROOT / 'build') as name:
        for port in ('gb', 'nes'):
            rom = output / f'native-game.{port}'
            subprocess.run([str(args.compiler.resolve()), '--port', port, str(source), str(rom)], cwd=ROOT, check=True)
            mapfile = (output / port / 'game.map').read_text(encoding='ascii')
            addresses = [symbol(mapfile, port, key) for key in ('entities', 'scroll_x', 'v0', 'mco_tick')]
            lua = Path(name) / (port + '.lua')
            lua.write_text(make_lua(port, *addresses), encoding='ascii')
            model = '--gameBoy.model=Gameboy' if port == 'gb' else '--nes.region=Ntsc'
            result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--timeout=20', model, str(rom), str(lua)],
                                    cwd=ROOT, timeout=30)
            if result.returncode:
                raise RuntimeError(f'{port.upper()} Mesen test failed: {FAILURES.get(result.returncode, result.returncode)}')
            profile = Path(name) / (port + '-profile.lua')
            profile.write_text(make_profile_lua(addresses[3]), encoding='ascii')
            result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--timeout=20', model, str(rom), str(profile)],
                                    cwd=ROOT, timeout=30)
            if not 0 < result.returncode < 100:
                raise RuntimeError(f'{port.upper()} frame latency profile failed: {result.returncode}')
            print(f'{port.upper()}: controls, graphics, enemies, collisions, lives, restart and audio registers OK; '
                  f'100 updates/100 frames; max frame-start-to-finish latency {result.returncode}% of a frame', flush=True)


if __name__ == '__main__':
    main()
