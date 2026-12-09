# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Boot exported examples in Mesen and capture input/render evidence.

This checks frame progression and nonblank output, not FPS or game completion.
ColecoVision needs the user's BIOS configured in Mesen. No BIOS is supplied.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
from make_ps1_graphics_header import read_png
from native_aot import parse_pcode

MEMORY = {'gb':'gameboyMemory','gbc':'gameboyMemory','nes':'nesMemory',
          'sms':'smsMemory','gg':'smsMemory','sg1000':'smsMemory','coleco':'smsMemory',
          'gba':'gbaMemory','snes':'snesMemory','pce':'pceMemory'}


def state_address(rom):
    data = parse_pcode(rom.with_suffix('.pcode').read_bytes())
    index = next((v[0] for v in data.variables if v[3] == 'game_state'), None)
    if index is None: return None
    for suffix in ('.map','.lbl','.sym'):
        path = rom.with_suffix(suffix)
        if not path.is_file(): continue
        text = path.read_text(errors='replace')
        match = re.search(rf'\b_?maco_v{index}[ \t]+([0-9A-Fa-f]{{6,8}})\b',text)
        if not match:
            match = re.search(rf'(0x[0-9a-fA-F]+|[0-9A-Fa-f]{{6,8}})[ \t]+\.?_?maco_v{index}\b',text)
        if match: return int(match[1],16)
    raise ValueError(f'{rom}: missing game_state symbol')

ROOT = Path(__file__).resolve().parent.parent
PORTS = {'gb':('.gb','start','a'), 'nes':('.nes','start','a'), 'gbc':('.gbc','start','a'),
         'sms':('.sms','one','one'), 'gg':('.gg','pause','one'), 'pce':('.pce','run','i'),
         'gba':('.gba','start','a'), 'snes':('.sfc','start','a'),
         'sg1000':('.sg','one','one'), 'coleco':('.col','l','l')}
LUA = r'''
local frame = 0
local game_started = false
emu.addEventCallback(function()
  local input = {}
  if frame >= 480 and frame < 486 then input.START = true end
  if frame >= 520 and frame < 550 then input.right = true end
  if frame >= 530 and frame < 536 then input.FIRE = true end
  emu.setInput(input, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function()
  frame = frame + 1
  STATE_PROBE
  if frame == 720 then
    print('FRAMES 720')
    print('GAME_STARTED ' .. tostring(game_started))
    print('PNG_HEX ' .. emu.takeScreenshot():gsub('.', function(c) return string.format('%02x', c:byte()) end))
    emu.stop(0)
  end
end, emu.eventType.endFrame)
'''


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen',required=True,type=Path)
    parser.add_argument('--ports',nargs='+',choices=PORTS,default=list(PORTS))
    parser.add_argument('--examples',nargs='+')
    args=parser.parse_args()
    results=[]
    target=ROOT/'build/exports/portable-examples'
    for port in args.ports:
        ext,start,fire=PORTS[port]
        examples = args.examples or sorted({p.parent.name for base in ('examples/beginner','examples/test') for p in (ROOT/base).glob('*/main.maco')})
        for name in examples:
            rom = target / port / (name + ext)
            if not rom.is_file():
                results.append({'port':port,'example':name,'boot_render_ok':False,'error':'ROM missing'})
                print(port,name,'ROM MISSING',flush=True)
                continue
            try:
                address = state_address(rom)
            except (OSError, ValueError) as error:
                results.append({'port':port,'example':name,'boot_render_ok':False,'error':str(error)})
                print(port,name,'SYMBOLS MISSING',flush=True)
                continue
            probe = '' if address is None else f'if frame >= 480 and emu.read16({address}, emu.memType.{MEMORY[port]}) == 1 then game_started = true end'
            script=rom.with_suffix('.lua')
            script.write_text(LUA.replace('input.START','input.'+start).replace('input.FIRE','input.'+fire).replace('STATE_PROBE',probe),encoding='ascii')
            result=subprocess.run([str(args.mesen.resolve()),'--testrunner','--enableStdout','--timeout=25',str(rom),str(script)],cwd=ROOT,capture_output=True,text=True,timeout=35)
            (rom.with_suffix('.emulator.log')).write_text(result.stdout+result.stderr,encoding='utf-8')
            match=re.search(r'PNG_HEX ([0-9a-fA-F]+)',result.stdout)
            record={'port':port,'example':rom.stem,'returncode':result.returncode,'frames':720 if 'FRAMES 720' in result.stdout else 0,'boot_render_ok':False}
            if match:
                image=rom.with_suffix('.png'); image.write_bytes(bytes.fromhex(match[1]))
                colors={tuple(pixel) for row in read_png(image) for pixel in row}
                record['colors']=len(colors); record['capture']=str(image)
                record['game_started'] = 'GAME_STARTED true' in result.stdout if address is not None else None
                record['boot_render_ok']=result.returncode==0 and record['frames']==720 and (len(colors)>1 or rom.stem=='native_8bit_smoke') and (address is None or record['game_started'])
            results.append(record)
            print(port,rom.stem,'OK' if record['boot_render_ok'] else 'FAILED',flush=True)
    report=target/'mesen-boot-results.json'
    previous=json.loads(report.read_text(encoding='utf-8')) if report.is_file() else []
    combined={(r['port'],r['example']):r for r in previous}
    combined.update({(r['port'],r['example']):r for r in results})
    report.write_text(json.dumps(list(combined.values()),indent=2)+'\n',encoding='utf-8')
    print(f'{sum(r["boot_render_ok"] for r in results)}/{len(results)} boot/render checks; {report}')
    return not results or any(not r['boot_render_ok'] for r in results)


if __name__ == '__main__':
    raise SystemExit(main())
