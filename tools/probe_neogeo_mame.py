# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless MAME palette/input probe for the native Neo Geo cartridge."""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main():
    folder = ROOT / 'build/exports/native-validation/profile-neogeo'
    (folder / 'hash').mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copy2(folder / 'roms/platform8bit_neogeo.xml', folder / 'hash/neogeo.xml')
    text = (ROOT / 'build/exports/neogeo-native/macondo.map').read_text()
    state = int(re.search(r'(0x[0-9a-f]+)\s+maco_v1\s', text)[1], 16)
    lua = folder / 'probe.lua'
    lua.write_text('''local frame=0
local space=manager.machine.devices[":maincpu"].spaces["program"]
local coins,starts={},{ }
for name,share in pairs(manager.machine.memory.shares) do print('SHARE '..name..' '..share.size) end
for name,region in pairs(manager.machine.memory.regions) do
 print('REGION '..name..' '..region.size)
 if name:find('sprites') then local s=''; for i=18*128,18*128+15 do s=s..string.format('%02x',region:read_u8(i)) end; print('ROMTILE18 '..s) end
 if name:find('zoomy') then local s=''; for i=0xff00,0xff0f do s=s..string.format('%02x',region:read_u8(i)) end; print('ZOOMFULL '..s) end
end
for tag,port in pairs(manager.machine.ioport.ports) do
 for name,field in pairs(port.fields) do
  if name:lower():find('coin 1') then coins[#coins+1]=field end
  if name:lower():find('1 player start') or name:lower():find('p1 start') then starts[#starts+1]=field end
 end
end
print('FIELDS coin='..#coins..' start='..#starts)
emu.register_frame_done(function()
 frame=frame+1
 local phase=frame%120
 for _,field in ipairs(coins) do field:set_value(frame>=300 and phase<6 and 1 or 0) end
 for _,field in ipairs(starts) do field:set_value(frame>=360 and phase>=60 and phase<66 and 1 or 0) end
 if frame%60==0 then
  print(string.format('FRAME %d state=%d palette0=%04x sky=%04x bios_start=%02x p1=%02x p2=%02x',frame,space:read_u16(STATE),space:read_u16(0x400002),space:read_u16(0x4001e2),space:read_u8(0x10fdac),space:read_u8(0x300000),space:read_u8(0x380000)))
 end
 if frame==900 then
  print('RESULT state='..space:read_u16(STATE))
  local ok,err=pcall(function() manager.machine.video:snapshot() end)
  if not ok then print(err) end
  manager.machine:exit()
 end
end)
'''.replace('STATE', hex(state)))
    # neogeo_mame in maco.config (MACO_MAME overrides); its roms/ folder holds neogeo.zip.
    exe = emulator_paths.config_path('neogeo_mame', 'MACO_MAME')
    if exe is None or not exe.is_file():
        print(f'Neo Geo MAME not found: {exe}; set neogeo_mame in maco.config')
        return 1
    command = [str(exe), 'neogeo', '-cart1', 'neogeo:platform8bit_neogeo', '-rompath',
               str(exe.parent/'roms')+';'+str(folder/'roms'), '-hashpath',str(folder/'hash'),
               '-cfg_directory',str(folder/'cfg'),'-nvram_directory',str(folder/'nvram'),
               '-snapshot_directory',str(folder/'probe-snap'),'-skip_gameinfo','-video','none','-sound','none','-nothrottle',
               '-seconds_to_run','20','-autoboot_delay','0','-autoboot_script',str(lua)]
    result=subprocess.run(command,cwd=folder,capture_output=True,text=True,timeout=120)
    (folder/'probe.log').write_text(result.stdout+result.stderr)
    print(result.stdout+result.stderr)
    return 0 if 'RESULT state=1' in result.stdout else 1


if __name__=='__main__':
    raise SystemExit(main())
