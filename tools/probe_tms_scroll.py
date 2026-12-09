# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Record TMS9918 beam timing and consecutive scroll screenshots in Mesen."""
import argparse
import re
import subprocess
from pathlib import Path
from test_native_consoles_mesen import ROOT, symbols, LUA


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--port', choices=('sg1000', 'coleco'), default='sg1000')
    args = parser.parse_args()
    folder = ROOT / 'build/exports/native-validation/tms-scroll'
    folder.mkdir(parents=True, exist_ok=True)
    suffix = '.sg' if args.port == 'sg1000' else '.col'
    rom = folder / (args.port + suffix)
    subprocess.run([str(ROOT / 'macoc.exe'), '--port', args.port, str(ROOT / 'examples/platform8bit/main.maco'), str(rom)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    begin, end, state = symbols(args.port, ROOT / 'build/exports' / (args.port + '-native'))
    text = LUA.replace('BEGIN', hex(begin)).replace('END', hex(end)).replace('STATE', hex(state)).replace('CPU', 'sms').replace('MEM', 'smsMemory')
    text = text.replace('START', 'one' if args.port == 'sg1000' else 'l').replace('JUMP', 'one' if args.port == 'sg1000' else 'l')
    text += '''
emu.addMemoryCallback(function()
 if frame == 180 then
  for k,v in pairs(emu.getState()) do if k:lower():find('line') or k:lower():find('cycle') then print('BEAM '..k..'='..tostring(v)) end end
 end
 if frame >= 180 and frame < 188 then
  print('BEAMFRAME '..frame..' '..emu.getState().masterClock)
 end
end, emu.callbackType.exec, ENDADDR, ENDADDR, emu.cpuType.sms)
emu.addEventCallback(function()
 if frame >= 210 and frame < 226 then
  print('SHOT '..frame..' '..emu.takeScreenshot():gsub('.', function(c) return string.format('%02x',c:byte()) end))
 end
end, emu.eventType.endFrame)
'''.replace('ENDADDR', hex(end))
    script = folder / (args.port + '.lua'); script.write_text(text)
    run = subprocess.run([str(args.mesen), '--testrunner', '--enableStdout', '--timeout=120', str(rom), str(script)], capture_output=True, text=True, timeout=180, cwd=ROOT)
    for frame, image in re.findall(r'SHOT (\d+) ([0-9a-f]+)', run.stdout):
        (folder / f'{args.port}-{frame}.png').write_bytes(bytes.fromhex(image))
    log = re.sub(r'(SHOT \d+|SCREENSHOT_HEX) [0-9a-f]+', 'Screenshot saved', run.stdout)
    (folder / (args.port + '.log')).write_text(log + run.stderr)
    print(log)


if __name__ == '__main__':
    main()
