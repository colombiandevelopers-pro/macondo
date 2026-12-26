# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end checks for the native PortMaster (aarch64 glibc 2.31) and WebAssembly ports."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
ZIG_EXE = ROOT / ('.toolchain/zig/zig-windows-x86_64-0.14.0/zig.exe' if os.name == 'nt' else 'zig')
PM_SDL_H = ROOT / '.toolchain/portmaster/sysroot/usr/include/SDL2/SDL.h'
EMCC = ROOT / ('.toolchain/emsdk/emsdk-4.0.9/upstream/emscripten/emcc.bat' if os.name == 'nt' else '.toolchain/emsdk/upstream/emscripten/emcc')


def compile_port(port, output):
    result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                            cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return output.read_bytes()


def find_headless_browser():
    for candidate in (
        Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
        Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'),
        Path(r'C:\Program Files\Microsoft\Edge\Application\msedge.exe'),
    ):
        if candidate.is_file():
            return candidate
    for name in ('google-chrome', 'chromium', 'microsoft-edge'):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class PortMasterAndWasmTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp(prefix='maco-pm-wasm-'))

    def tearDown(self):
        shutil.rmtree(self.temp, ignore_errors=True)

    def test_platform_conditionals_for_portmaster_and_wasm(self):
        from native_aot import parse_pcode, PORT_IDS
        from pack_rom_resources import find_assets

        self.assertEqual(PORT_IDS['portmaster'], 37)
        self.assertEqual(PORT_IDS['wasm'], 38)
        for port in ('portmaster', 'wasm'):
            assets = find_assets(SOURCE, port)
            audio = [a for a in assets if a[0] in ('sound', 'music')]
            self.assertEqual(len(audio), 2, port)
            self.assertTrue(all(a[2].endswith('.wav') for a in audio), (port, audio))
            sprites = [a for a in assets if a[0] == 'sprite']
            self.assertTrue(any(a[2].endswith('sky.png') for a in sprites), port)
            maps = [a for a in assets if a[0] == 'tiled']
            self.assertTrue(any(a[2].endswith('level1.json') for a in maps), port)

            pcode_path = self.temp / f'{port}.pcode'
            subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(pcode_path)],
                           cwd=ROOT, check=True, capture_output=True)
            program = parse_pcode(pcode_path.read_bytes())
            self.assertEqual(program.port, PORT_IDS[port])

    def test_portmaster_bundle_glibc_and_optimizations(self):
        if not ZIG_EXE.is_file() or not PM_SDL_H.is_file():
            self.skipTest('PortMaster toolchain not installed')
        from console_binary import validate_native_console_artifact, validate_portmaster_elf

        zip_path = self.temp / 'platform8bit_portmaster.zip'
        compile_port('portmaster', zip_path)
        cfg = (ROOT / 'build/exports/portmaster-native/maco_config.h').read_text(encoding='ascii')
        self.assertIn('#define MACO_ENABLE_ARRAYS 0', cfg)
        self.assertIn('#define MACO_ENABLE_MATH 0', cfg)
        self.assertIn('#define MACO_ENABLE_SCRIPT_MAP 0', cfg)
        self.assertIn('#define MACO_ENABLE_BACKGROUND 1', cfg)
        self.assertIn('#define MACONDO_ARRAY_CELLS 1', cfg)

        with zipfile.ZipFile(zip_path) as zf:
            names = set(zf.namelist())
            self.assertIn('platform8bitcolor.sh', names)
            self.assertIn('platform8bitcolor/platform8bitcolor', names)
            self.assertIn('platform8bitcolor/port.json', names)
            self.assertIn('platform8bitcolor/ASSETS/GRAPHICS.BIN', names)
            self.assertIn('platform8bitcolor/ASSETS/AUDIO.BIN', names)
            self.assertIn('platform8bitcolor/libs/', names)
            self.assertIn('platform8bitcolor/saves/', names)

            launch_sh = zf.read('platform8bitcolor.sh').decode('utf-8')
            self.assertNotIn('\r\n', launch_sh)
            self.assertIn('LD_LIBRARY_PATH="$GAMEDIR/libs:$LD_LIBRARY_PATH"', launch_sh)
            self.assertIn('SDL_GAMECONTROLLERCONFIG', launch_sh)
            self.assertIn('gamecontrollerdb.txt', launch_sh)
            self.assertIn('control.txt', launch_sh)

            manifest = json.loads(zf.read('platform8bitcolor/port.json').decode('utf-8'))
            self.assertEqual(manifest['attr']['arch'], ['aarch64'])

            elf = zf.read('platform8bitcolor/platform8bitcolor')
            validate_native_console_artifact(elf, 'portmaster')
            validate_portmaster_elf(elf, max_glibc=(2, 31))

    def test_wasm_html_and_optimizations(self):
        if not EMCC.is_file():
            self.skipTest('Emscripten SDK not installed')
        from build_port import _extract_single_file_wasm
        from console_binary import validate_native_console_artifact

        html_path = self.temp / 'platform8bit.html'
        html_text = compile_port('wasm', html_path).decode('utf-8')
        self.assertRegex(html_text, r'<canvas\b[^>]*\bid=["\']?canvas\b')
        cfg = (ROOT / 'build/exports/wasm-native/maco_config.h').read_text(encoding='ascii')
        self.assertIn('#define MACO_ENABLE_ARRAYS 0', cfg)
        self.assertIn('#define MACO_ENABLE_MATH 0', cfg)
        self.assertIn('#define MACO_ENABLE_SCRIPT_MAP 0', cfg)
        self.assertIn('#define MACO_ENABLE_BACKGROUND 1', cfg)
        self.assertIn('#define MACONDO_ARRAY_CELLS 1', cfg)

        wasm_bytes = _extract_single_file_wasm(html_text)
        validate_native_console_artifact(wasm_bytes, 'wasm')

        # Alias --port web builds identically.
        web_path = self.temp / 'platform8bit_web.html'
        web_text = compile_port('web', web_path).decode('utf-8')
        validate_native_console_artifact(_extract_single_file_wasm(web_text), 'wasm')

    def test_wasm_headless_browser_boots_and_renders(self):
        if not EMCC.is_file():
            self.skipTest('Emscripten SDK not installed')
        browser = find_headless_browser()
        if browser is None:
            self.skipTest('No Chromium/Edge browser available for headless check')
        from make_ps1_graphics_header import read_png

        html_path = self.temp / 'platform8bit.html'
        compile_port('wasm', html_path)
        self.assertTrue((html_path.parent / 'wasm.mac').is_file(), 'wasm.mac missing')
        shot_path = self.temp / 'shot.png'
        profile_dir = self.temp / 'profile'
        profile_dir.mkdir()
        import functools
        import http.server
        import threading

        class _QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

        handler = functools.partial(_QuietHandler, directory=str(html_path.parent))
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f'http://127.0.0.1:{server.server_address[1]}/{html_path.name}'
            cmd = [
                str(browser),
                '--headless=new',
                '--disable-gpu',
                '--no-sandbox',
                f'--user-data-dir={profile_dir}',
                '--window-size=800,600',
                '--virtual-time-budget=3500',
                f'--screenshot={shot_path}',
                url,
            ]
            subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, timeout=60)
        finally:
            server.shutdown()
            server.server_close()
        self.assertTrue(shot_path.is_file())
        rows = read_png(shot_path)
        # Verify the canvas rendered the sky-blue title screen (distinct from page background #0b111c).
        sky_pixels = sum(
            1 for row in rows for r, g, b, *_ in row
            if b > 180 and g > 120 and r < 140
        )
        self.assertGreater(sky_pixels, 10000, 'Expected sky-blue pixels rendered by WebAssembly canvas')


if __name__ == '__main__':
    unittest.main()
