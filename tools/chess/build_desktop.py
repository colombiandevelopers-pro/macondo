# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build the Windows prototype without replacing the repository's existing runtime."""
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'tools'))
import emulator_paths

build = root / 'build'
build.mkdir(exist_ok=True)
gcc = emulator_paths.config_path('native_cc', default='gcc')
raylib = emulator_paths.config_path('raylib', default='.toolchain/raylib/raylib-5.5_win64_mingw-w64')
compiler = build / 'macoc-expanded.exe'
runtime = build / 'macorun-expanded.exe'
pcode = build / 'chess-prototype.pcode'
exe = build / 'chess-prototype.exe'

def run(*args):
    subprocess.run([str(x) for x in args], cwd=root, check=True)

run(sys.executable, root / 'tools/chess/make_assets.py')
run(sys.executable, root / 'tools/chess/generate_profiles.py')
run(sys.executable, root / 'tools/chess/generate_pst.py')
run(gcc, '-O2', '-std=c99', 'src/compiler/main_compiler.c', 'src/compiler/preprocessor.c', 'src/compiler/compiler.c', '-o', compiler)
run(gcc, '-O2', '-std=c99', 'src/vm/main_runtime.c', 'src/vm/vm.c', 'src/hal/hal_raylib.c',
    '-I' + str(raylib / 'include'), '-o', runtime, '-L' + str(raylib / 'lib'),
    '-lraylib', '-lopengl32', '-lgdi32', '-lwinmm')
# No --port: the compiler emits raw desktop P-code instead of copying macorun.exe.
run(compiler, 'examples/chess/main.maco', pcode)
shutil.copyfile(runtime, exe)
with exe.open('ab') as out:
    out.write(pcode.read_bytes())
    out.write(b'MCM2EMBED')
run(sys.executable, 'tools/embed_desktop_resources.py', 'examples/chess/main.maco', exe)
shutil.copyfile(raylib / 'lib/raylib.dll', build / 'raylib.dll')
print('Built', exe)
