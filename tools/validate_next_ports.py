#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Validate the PS2, PSP, Xbox and Android ports with examples/beginner/platform8bitcolor.

The script always checks P-code, AOT translation and platform conditionals. It
also cross-builds the real artifact when the configured SDK is installed; a
missing SDK is reported as "skipped" rather than a validation failure.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from native_aot import PORT_IDS, generate, parse_pcode  # noqa: E402

SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
OUT = ROOT / 'build/exports/next-validation'
COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
PORTS = {
    'ps2': ('.iso', None),
    'psp': ('.pbp', b'\x00PBP'),
    'xbox': ('.xbe', b'XBEH'),
    'android': ('.apk', b'PK\x03\x04'),
}
CAPS = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
        'background', 'script_map', 'mode'}


def run(command, log):
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors='replace')
    log.append('$ ' + ' '.join(str(part) for part in command))
    log.append(result.stdout)
    log.append(result.stderr)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--skip-build', action='store_true', help='only run P-code/AOT checks')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    report = {'source': str(SOURCE.relative_to(ROOT)).replace('\\', '/'), 'ports': {}}
    failures = 0

    for port, (suffix, magic) in PORTS.items():
        entry = {'pcode': False, 'aot': False, 'artifact': False, 'status': 'failed'}
        log = []
        pcode_path = OUT / f'platform8bitcolor-{port}.pcode'
        result = run([str(COMPILER), '--port', port, str(SOURCE), str(pcode_path)], log)
        if result.returncode:
            entry['error'] = 'P-code compilation failed'
            report['ports'][port] = entry
            (OUT / f'{port}.log').write_text('\n'.join(log), encoding='utf-8')
            failures += 1
            continue
        entry['pcode'] = True
        program = parse_pcode(pcode_path.read_bytes())
        entry['target_id'] = program.port
        if program.port != PORT_IDS[port]:
            entry['error'] = f'wrong target id {program.port}'
            failures += 1
            report['ports'][port] = entry
            continue
        code, _, translator = generate(pcode_path.read_bytes(), port, CAPS, 64)
        entry['aot'] = 'void maco_event_world(void)' in code and 'vm_' not in code
        entry['script_map'] = bool(translator.uses_script_map)
        if not entry['aot']:
            entry['error'] = 'AOT translation missing or contains VM code'
            failures += 1
            report['ports'][port] = entry
            continue

        if not args.skip_build:
            artifact = OUT / f'platform8bitcolor-{port}{suffix}'
            result = run([str(COMPILER), '--port', port, str(SOURCE), str(artifact)], log)
            if result.returncode:
                text = (result.stdout + result.stderr).lower()
                entry['status'] = 'skipped' if ('missing ' in text or 'install' in text or 'set ' in text) else 'failed'
                entry['error'] = (result.stderr or result.stdout).strip().splitlines()[-1:]
                if entry['status'] == 'failed':
                    failures += 1
            elif not artifact.is_file():
                entry['status'] = 'failed'
                entry['error'] = 'artifact missing'
                failures += 1
            elif magic is not None and not artifact.read_bytes().startswith(magic):
                entry['status'] = 'failed'
                entry['error'] = 'artifact has the wrong magic'
                failures += 1
            elif port == 'ps2' and (artifact.stat().st_size < 16 * 2048 + 6 or
                                    artifact.read_bytes()[16 * 2048 + 1:16 * 2048 + 6] != b'CD001'):
                entry['status'] = 'failed'
                entry['error'] = 'PS2 ISO missing ISO9660 CD001 signature'
                failures += 1
            else:
                entry['artifact'] = True
                entry['bytes'] = artifact.stat().st_size
                entry['status'] = 'ok'
                if port == 'android':
                    with zipfile.ZipFile(artifact) as archive:
                        entry['has_native_library'] = 'lib/arm64-v8a/libmacondo.so' in archive.namelist()
        else:
            entry['status'] = 'pcode-aot-ok'
        (OUT / f'{port}.log').write_text('\n'.join(str(part) for part in log), encoding='utf-8')
        report['ports'][port] = entry

    report['failures'] = failures
    (OUT / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
