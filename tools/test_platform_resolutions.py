#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Keep MACONDO_SCREEN_W/H aligned with every native exporter's viewport.

MACONDO_SCREEN_W/H is the script-space viewport (MACO_VIEW_W/H), not always
the physical LCD: Virtual Boy centres 320x224 in 384x224, Playdate centres
320x240 in 400x240, Game.com scales 320x240 onto a 200x160 LCD and PC-88 uses
640x200.  The expected table below is audited against tools/build_*.py and
tools/target_profiles.py so a port can never silently fall back to 320x240 or
keep a stale size.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
HEADER = ROOT / 'src/compiler/platform_preprocessor.h'
EXAMPLES = ROOT / 'examples/common'

# Canonical port order from platform_names[] with its script viewport.
EXPECTED = [
    ('windows', 320, 240), ('linux', 320, 240), ('macos', 320, 240),
    ('gba', 240, 160), ('genesis', 320, 224), ('snes', 320, 240),
    ('ps1', 320, 240), ('dreamcast', 320, 240), ('saturn', 320, 240),
    ('n64', 320, 240), ('jaguar', 320, 240),
    # Neo Geo hardware shows 320x224, but the exporter/profile view is 320x240.
    ('neogeo', 320, 240),
    ('gb', 160, 144), ('nes', 256, 240), ('gbc', 160, 144),
    ('sms', 256, 192), ('gg', 160, 144), ('pce', 256, 224),
    ('sg1000', 256, 192), ('coleco', 256, 192), ('msx', 256, 192),
    ('atari8', 160, 192), ('atari5200', 160, 128),
    # Lynx exports MACO_VIEW_W/H 160x96 (its framebuffer is 160x102).
    ('lynx', 160, 96),
    ('c64', 320, 200), ('wswan', 224, 144), ('zx', 256, 192),
    ('cpc', 320, 200), ('apple2', 280, 192), ('bbc', 160, 192),
    ('vic20', 176, 176), ('atari7800', 160, 64), ('ngpc', 160, 152),
    # Nano runtimes clamp script coordinates to 320x240.
    ('vectrex', 320, 240), ('intv', 320, 240), ('atari2600', 320, 240),
    ('msdos', 320, 240), ('portmaster', 320, 240), ('wasm', 320, 240),
    ('gamecube', 320, 240), ('wii', 320, 240), ('nds', 320, 240),
    ('3ds', 320, 240), ('switch', 320, 240), ('ps2', 320, 240),
    ('psp', 320, 240), ('xbox', 320, 240), ('android', 320, 240),
    ('pcfx', 256, 240), ('3do', 320, 240), ('ti99', 256, 192),
    ('astrocade', 160, 102), ('loopy', 256, 224),
    ('channelf', 128, 64), ('odyssey2', 160, 200),
    ('xbox360', 320, 240),
    # PC-88 renders 640x200; the script viewport matches its GVRAM width.
    ('pc88', 640, 200),
    ('fmtowns', 320, 240), ('cdi', 320, 240), ('pokemini', 96, 64),
    ('coco', 160, 192),
    # X68000 centres its 320x200 viewport in a 512x512 16-colour mode.
    ('x68000', 320, 200),
    ('amiga', 320, 200), ('ps3', 320, 240), ('ngage', 176, 208),
    ('vita', 320, 240),
    # Script view 320x224 centred in the 384x224 stereo VIP framebuffer.
    ('vb', 320, 224),
    # Script view 320x240 centred on the 400x240 1-bit LCD.
    ('playdate', 320, 240),
    ('gw_stm32', 320, 240),
    # Neo Geo CD configures a 320x240 viewport (hardware shows 320x224).
    ('neogeocd', 320, 240),
    ('segacd', 320, 224), ('atarist', 320, 200), ('sega32x', 320, 224),
    ('svision', 160, 160), ('arduboy', 128, 64), ('pockstat', 32, 32),
    ('vmu', 48, 32), ('megaduck', 160, 144), ('plus4', 320, 200),
    ('oric', 304, 200), ('x16', 320, 240), ('dragon', 256, 192),
    ('thomson', 320, 200), ('uzebox', 224, 208), ('pico', 320, 224),
    ('c128', 320, 200), ('msx2', 256, 192), ('samcoupe', 256, 192),
    ('x1', 256, 192), ('zxnext', 256, 192), ('mega65', 320, 200),
    ('cd32', 320, 200),
    # Archimedes exports a 320x200 viewport inside MODE 9 (320x256).
    ('archimedes', 320, 200),
    ('gp32', 320, 240), ('pc98', 320, 200), ('supracan', 320, 200),
    ('vsmile', 320, 240),
    # Game.com scales the 320x240 script space onto its 200x160 LCD.
    ('gamecom', 320, 240),
    ('pippin', 320, 240),
]


def _array(text, name, cast=str):
    match = re.search(re.escape(name) + r'\[\]\s*=\s*\{(.*?)\};', text, re.S)
    if not match:
        raise AssertionError(f'{name}[] not found in {HEADER}')
    body = re.sub(r'/\*.*?\*/', '', match.group(1), flags=re.S)
    body = re.sub(r'//[^\n]*', '', body)
    values = [part.strip().strip('"') for part in body.split(',') if part.strip()]
    return [cast(value) for value in values]


@unittest.skipUnless(COMPILER.is_file(), 'build macoc first')
class PlatformResolutionTests(unittest.TestCase):
    def test_header_tables_cover_every_port_in_alignment(self):
        text = HEADER.read_text(encoding='utf-8')
        names = [name.lower() for name in _array(text, 'platform_names')]
        widths = _array(text, 'platform_screen_w', int)
        heights = _array(text, 'platform_screen_h', int)
        bits = _array(text, 'platform_bits', int)
        self.assertEqual(len(names), 99)
        self.assertEqual(len(set(names)), len(names), 'duplicate platform name')
        self.assertEqual(EXPECTED, [(n, w, h) for n, (w, h) in
                                    zip(names, zip(widths, heights))])
        self.assertEqual(len(bits), len(names), 'platform_bits misaligned')
        self.assertTrue(all(w > 0 and h > 0 for w, h in zip(widths, heights)))
        self.assertIn('platform_screen_w must have one entry per platform name', text)
        self.assertIn('platform_screen_h must have one entry per platform name', text)

    def test_target_profiles_match_script_viewports(self):
        from target_profiles import PROFILES
        text = HEADER.read_text(encoding='utf-8')
        names = [name.lower() for name in _array(text, 'platform_names')]
        widths = _array(text, 'platform_screen_w', int)
        heights = _array(text, 'platform_screen_h', int)
        bits = _array(text, 'platform_bits', int)
        table = {n: (w, h, b) for n, w, h, b in zip(names, widths, heights, bits)}
        for port, profile in PROFILES.items():
            self.assertIn(port, table, port)
            self.assertEqual((profile.view_w, profile.view_h), table[port][:2], port)
            self.assertEqual(profile.bits, table[port][2], port)

    def test_preprocessed_screen_macros_match_every_port(self):
        with tempfile.TemporaryDirectory(prefix='maco-res-', dir=ROOT / 'build') as tmp:
            folder = Path(tmp)
            include = Path(os.path.relpath(EXAMPLES / 'platform_caps.maco', folder)).as_posix()
            source = folder / 'main.maco'
            output = folder / 'out.maco'
            for port, width, height in EXPECTED:
                source.write_text(
                    f'#include "{include}"\n'
                    'int screen_w = MACONDO_SCREEN_W;\n'
                    'int screen_h = MACONDO_SCREEN_H;\n'
                    'int ui_w = MACO_UI_W;\n'
                    'int ui_h = MACO_UI_H;\n'
                    f'#if MACONDO_SCREEN_W == {width} && MACONDO_SCREEN_H == {height} && '
                    f'MACO_UI_W == {width} && MACO_UI_H == {height}\n'
                    'int match = 1;\n'
                    '#else\n'
                    'int match = 0;\n'
                    '#endif\n'
                    'WORLD {}\n', encoding='ascii')
                result = subprocess.run(
                    [str(COMPILER), '--port', port, '--preprocess', str(source), str(output)],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, f'{port}: {result.stderr}')
                preprocessed = output.read_text(encoding='utf-8')
                self.assertIn(f'int screen_w = {width};', preprocessed, port)
                self.assertIn(f'int screen_h = {height};', preprocessed, port)
                self.assertIn(f'int ui_w = {width};', preprocessed, port)
                self.assertIn(f'int ui_h = {height};', preprocessed, port)
                self.assertIn('int match = 1;', preprocessed, port)


if __name__ == '__main__':
    unittest.main()
