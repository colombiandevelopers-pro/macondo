# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Check a game against a console profile before exporting it.

No console SDK is needed. For each requested port the tool:

1. compiles the script with ``macoc --port <port>`` (same #if branches,
   assets and P-code as the real export);
2. runs the native AOT translator with the exporter's capabilities and
   budgets (``tools/target_profiles.py``), which rejects unsupported functions;
3. reports the budget: entity types, array cells, preprocessor warnings such
   as the portable fallback scene, and the console notes of the profile.

    python tools/maco_check.py --port gb examples/medium/iron_meridian/main.maco
    python tools/maco_check.py --port 8-bit --port genesis game.maco
    python tools/maco_check.py --all examples/hard/paw_sokoban/main.maco --json report.json

Exit status: 0 when every port passes, 1 when any port fails, 2 on usage errors.
A pass means the export can be translated; it does not replace a test on the
emulator or on real hardware.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import target_profiles  # noqa: E402
from native_aot import VAR_INT_ARRAY, generate, parse_pcode  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')


def _array_cells(program) -> int:
    required = 0
    for variable in program.variables:
        # parse_pcode: (id, scope, type, name, value)
        if len(variable) >= 5 and variable[2] == VAR_INT_ARRAY:
            metadata = int(variable[4]) & 0xffffffff
            required = max(required, (metadata & 0xffff) + (metadata >> 16))
    return required


def compile_for(port: str, source: Path, folder: Path, compiler: Path = COMPILER, strict: bool = False):
    output = folder / f'{source.parent.name}-{port}.pcode'
    command = [str(compiler), '--port', port] + (['--strict'] if strict else []) + [str(source), str(output)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    warnings = [line.split('warning:', 1)[1].strip() for line in result.stderr.splitlines() if ': warning:' in line]
    return result, output, warnings


def check_port(port: str, source: Path, folder: Path, compiler: Path = COMPILER, strict: bool = False) -> Dict:
    profile = target_profiles.get(port)
    report: Dict = {'port': port, 'label': profile.label, 'family': profile.family,
                    'status': 'OK', 'errors': [], 'warnings': [], 'notes': list(profile.notes),
                    'budget': {}}
    result, pcode, warnings = compile_for(port, source, folder, compiler, strict)
    report['warnings'].extend(warnings)
    if result.returncode != 0:
        report['status'] = 'ERROR'
        report['errors'].append((result.stderr or result.stdout).strip() or 'macoc failed')
        return report
    data = pcode.read_bytes()
    program = parse_pcode(data)
    types = sum(1 for blueprint in program.blueprints if blueprint[2])
    cells = _array_cells(program)
    report['budget'] = {
        'entity_slots': profile.entities, 'entity_types': types,
        'array_cells': cells, 'array_cells_max': profile.array_cells,
        'view': f'{profile.view_w}x{profile.view_h}', 'cam_y': profile.cam_y,
        'instructions': len(program.words),
        'sprites_per_line': profile.sprites_per_line,
    }
    try:
        _code, _program, translator = generate(data, port, set(profile.caps), profile.entities,
                                               max_array_cells=profile.array_cells)
        report['budget']['entity_slots_used'] = getattr(translator, 'entity_slots', profile.entities)
        report['budget']['array_cells_reserved'] = translator.array_cells
        report['budget']['script_map'] = bool(getattr(translator, 'uses_script_map', False))
        report['budget']['map_overlay'] = bool(getattr(translator, 'uses_map_overlay', False))
    except ValueError as error:
        report['status'] = 'ERROR'
        report['errors'].append(str(error))
    if types > profile.entities:
        report['warnings'].append(
            f'{types} tipos de entidad con solo {profile.entities} entidades simultaneas: '
            'algunos spawn fallaran en el destino')
    if any('fallback_scene' in warning for warning in warnings):
        report['status'] = 'FALLBACK' if report['status'] == 'OK' else report['status']
    return report


def expand_ports(values: List[str], every: bool) -> List[str]:
    if every:
        return list(target_profiles.PROFILES)
    ports: List[str] = []
    for value in values:
        if value in target_profiles.FAMILIES:
            ports.extend(p.port for p in target_profiles.PROFILES.values() if p.family == value)
        else:
            target_profiles.get(value)
            ports.append(value)
    return list(dict.fromkeys(ports))


def print_report(report: Dict) -> None:
    budget = report.get('budget', {})
    head = f"[{report['port']}] {report['label']} ({report['family']}): {report['status']}"
    if budget:
        used = budget.get('entity_slots_used')
        entity_text = (f"{used}/{budget['entity_slots']} usadas" if used is not None
                       else f"{budget['entity_types']} tipos / {budget['entity_slots']} slots")
        head += (f" | entidades {entity_text}"
                 f" | arrays {budget['array_cells']}/{budget['array_cells_max']}"
                 f" | vista {budget['view']} cam_y={budget['cam_y']}")
    print(head)
    for error in report['errors']:
        print('    ERROR: ' + error.replace('\n', '\n           '))
    for warning in report['warnings']:
        print('    AVISO: ' + warning)
    for note in report['notes']:
        print('    nota:  ' + note)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', type=Path)
    parser.add_argument('--port', action='append', default=[],
                        help='port or family (8-bit, 16-bit, 32-bit, 64-bit); repeatable')
    parser.add_argument('--all', action='store_true', help='every profiled port')
    parser.add_argument('--strict', action='store_true', help='treat #warning as an error')
    parser.add_argument('--compiler', type=Path, default=COMPILER)
    parser.add_argument('--json', type=Path, help='also write the report as JSON')
    args = parser.parse_args(argv)
    if not args.port and not args.all:
        parser.error('use --port PORT (repeatable) or --all')
    if not args.compiler.is_file():
        print(f'Error: compiler not found: {args.compiler}', file=sys.stderr)
        return 2
    source = args.source.resolve()
    if not source.is_file():
        print(f'Error: source not found: {source}', file=sys.stderr)
        return 2
    try:
        ports = expand_ports(args.port, args.all)
    except KeyError as error:
        print(f'Error: {error.args[0]}', file=sys.stderr)
        return 2
    (ROOT / 'build').mkdir(exist_ok=True)
    reports = []
    with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='maco_check_') as name:
        for port in ports:
            report = check_port(port, source, Path(name), args.compiler, args.strict)
            print_report(report)
            reports.append(report)
    failed = [r['port'] for r in reports if r['status'] == 'ERROR']
    fallback = [r['port'] for r in reports if r['status'] == 'FALLBACK']
    print(f'\nResumen: {len(reports) - len(failed) - len(fallback)} OK, {len(fallback)} con escena '
          f'portable, {len(failed)} con errores' + (f' ({", ".join(failed)})' if failed else ''))
    if args.json:
        args.json.write_text(json.dumps({'source': str(source), 'reports': reports}, indent=2,
                                        ensure_ascii=False), encoding='utf-8')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
