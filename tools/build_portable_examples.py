# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Export each beginner/test entry point; serialize each port's shared build folder.

Reports SDK/build failures honestly. This is a build test, not a hardware test.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
EXTENSIONS = {'gb':'.gb','nes':'.nes','gbc':'.gbc','sms':'.sms','gg':'.gg','pce':'.pce',
              'gba':'.gba','genesis':'.bin','snes':'.sfc','sg1000':'.sg','coleco':'.col',
              'windows':'.exe','dreamcast':'.cdi','neogeo':'.zip'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ports', nargs='+', choices=EXTENSIONS, default=list(EXTENSIONS)[:11])
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--examples', nargs='+', help='Entry-point directory names to build (default: all)')
    args = parser.parse_args()
    root = ROOT / 'build/exports/portable-examples'
    root.mkdir(parents=True, exist_ok=True)
    sources = sorted((ROOT / 'examples/beginner').glob('*/main.maco')) + sorted((ROOT / 'examples/test').glob('*/main.maco'))
    if args.examples:
        sources = [source for source in sources if source.parent.name in args.examples]
    compiler = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
    def build_port(port):
        results = []
        target = root / port
        target.mkdir(exist_ok=True)
        for source in sources:
            name = source.parent.name
            pcode = target / (name + '.pcode')
            output = target / (name + EXTENSIONS[port])
            commands = [[str(compiler),'--port',port,str(source),str(pcode)],
                        [sys.executable,str(ROOT/'tools/build_port.py'),port,str(source),str(pcode),str(output)]]
            record = {'example':name,'port':port,'output':str(output),'built':False}
            with (target / (name + '.log')).open('w', encoding='utf-8') as log:
                for command in commands:
                    result = subprocess.run(command,cwd=ROOT,stdout=log,stderr=log)
                    if result.returncode:
                        record['returncode'] = result.returncode
                        break
                else:
                    record['built'] = output.is_file()
                    import shutil
                    build = ROOT / 'build/exports' / (port + '-native' if port in ('sg1000','coleco') else port)
                    for suffix in ('.map','.noi','.lbl'):
                        symbols = build / ('game' + suffix)
                        if symbols.is_file():
                            shutil.copy2(symbols, output.with_suffix(suffix))
                    if port == 'snes':
                        symbols = ROOT / 'src/ports/snes_native/macondo_snes.sym'
                        if symbols.is_file(): shutil.copy2(symbols, output.with_suffix('.sym'))
            results.append(record)
            print(port, name, 'OK' if record['built'] else 'FAILED', flush=True)
        return results
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = [record for group in pool.map(build_port,args.ports) for record in group]
    report = root / 'build-results.json'
    previous = json.loads(report.read_text(encoding='utf-8')) if report.is_file() else []
    combined = {(r['port'], r['example']): r for r in previous}
    combined.update({(r['port'], r['example']): r for r in results})
    report.write_text(json.dumps(list(combined.values()),indent=2)+'\n',encoding='utf-8')
    failures = [r for r in results if not r['built']]
    print(f'{len(results)-len(failures)}/{len(results)} exports built. Logs: {root}')
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
