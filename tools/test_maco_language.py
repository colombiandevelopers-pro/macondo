# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compiler acceptance/rejection checks for the extended MACO subset."""
from pathlib import Path
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
compiler = Path(os.environ.get('MACO_TEST_COMPILER', root / 'build/macoc-expanded.exe')).resolve()
cases = [
    ('array-over-budget', 'int a[4097];\nWORLD {\n}\n', False, None),
    ('array-initializer', 'int a[4] = 1;\nWORLD {\n}\n', False, None),
    ('array-duplicate', 'int a[4];\nint a[4];\nWORLD {\n}\n', False, None),
    ('array-save', 'int a[4];\nWORLD {\nsave_var(a);\n}\n', False, None),
    ('unknown-function', 'WORLD {\ncall(unknown);\n}\n', False, None),
    ('bad-expression', 'int x=0;\nWORLD {\nx = 2 && 3;\n}\n', False, None),
    ('bad-initializer', 'int a[4];\nint b=a[0];\nWORLD {\n}\n', False, None),
    ('bad-while', 'int x=0;\nWORLD {\nwhile (x < 3)\nx += 1;\n}\n', False, None),
    ('unsupported-break', 'WORLD {\nbreak;\n}\n', False, None),
    ('function-local', 'FUNCTION a() {\nint x=0;\n}\nWORLD {\n}\n', False, None),
    ('unsupported-port', 'int a[4];\nWORLD {\n}\n', False, 'snes'),
    ('forward-call', 'FUNCTION a() {\ncall(b);\n}\nFUNCTION b() {\nreturn;\n}\nWORLD {\ncall(a);\n}\n', True, None),
]
with tempfile.TemporaryDirectory(dir=root / 'build') as tmp:
    tmp = Path(tmp)
    for name, source, success, port in cases:
        src = tmp / (name + '.maco')
        output = tmp / (name + '.pcode')
        src.write_text(source, encoding='ascii')
        cmd = [str(compiler)]
        if port:
            cmd += ['--port', port]
        cmd += [str(src), str(output)]
        result = subprocess.run(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if (result.returncode == 0) != success:
            raise AssertionError(f'{name}: unexpected result {result.returncode}:\n{result.stdout}')
print('OK: compiler acceptance/rejection cases')
