#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Desktop builtin parity for the high-resource native framebuffer ports.

MS-DOS, PortMaster, WebAssembly and the devkitPro/next-console targets share
the same native runtime. These checks compile one script that uses every
desktop-only builtin and verify that the AOT translator emits native calls
instead of rejecting the export or silently dropping the operation.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_aot import generate  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
CAPS = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
        'background', 'script_map', 'mode'}
PORTS = ('msdos', 'portmaster', 'wasm', 'gamecube', 'wii', 'nds', '3ds',
         'switch', 'ps2', 'psp', 'xbox', 'android')

SOURCE = '''
ASSET sprite 1 "unused.bmp";
ASSET tiled 2 "unused.json";
ASSET sound 3 "unused.wav";
ASSET music 4 "unused.wav";
ASSET font 5 "unused.ttf";
int fps=0;
int ents=0;
int draws=0;
int mode=0;
int limit=0;
int culled=0;
int handle=0;
int music_handle=0;
string title="PARITY";
ENTITY Controller {
    ON_CREATE
    set_position(12, 34);
    set_render_mode(1);
    set_font(5);
    start_scroll(sprite, 1, 1, 0);
    stop_scroll();
    start_scroll(tiled, 2, 1, 0);
    handle = play_sound(3);
    music_handle = play_music(4);
    stop_sound(handle);
    pause_sound(handle);
    stop_music(music_handle);
    pause_music(music_handle);
    save_var(title);
    restore_var(title);
}
WORLD {
    benchmark_metrics(fps, ents, draws);
    get_render_mode(mode);
    sprite_limit(limit);
    culled_sprites(culled);
    spawn(Controller, 10, 20);
}
'''


def pcode(source, port, output):
    subprocess.run([str(COMPILER), '--port', port, str(source), str(output)],
                   cwd=ROOT, check=True, capture_output=True)
    return output.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class DesktopParityTests(unittest.TestCase):
    def test_full_builtin_set_is_translated_on_high_resource_ports(self):
        with tempfile.TemporaryDirectory(prefix='maco-parity-', dir=ROOT / 'build') as temp:
            directory = Path(temp)
            source = directory / 'parity.maco'
            source.write_text(SOURCE, encoding='ascii')
            for port in PORTS:
                data = pcode(source, port, directory / f'{port}.pcode')
                code, _, _ = generate(data, port, CAPS, 64)
                self.assertIn('maco_start_scroll(1, 1,', code, port)
                self.assertIn('maco_start_scroll(4, 0,', code, port)
                self.assertIn('maco_stop_scroll();', code, port)
                self.assertIn('maco_set_render_mode(', code, port)
                self.assertIn('maco_render_mode()', code, port)
                self.assertIn('maco_sprite_limit()', code, port)
                self.assertIn('maco_benchmark_tick();', code, port)
                self.assertIn('maco_play_sound_handle(3)', code, port)
                self.assertIn('maco_play_music_handle(4)', code, port)
                self.assertIn('maco_stop_sound_handle(', code, port)
                self.assertIn('maco_pause_music_handle(', code, port)
                self.assertIn('maco_set_font(5)', code, port)
                self.assertIn('maco_save_string(', code, port)
                self.assertIn('maco_restore_string(', code, port)
                self.assertIn('maco_p0[s] = maco_clamp_x((12));', code, port)
                self.assertIn('maco_p1[s] = maco_clamp_y((34));', code, port)

    def test_host_decodes_ogg_and_mp3_for_the_same_ports(self):
        from audio_decode import HOST_DECODE_PORTS
        for port in PORTS:
            self.assertIn(port, HOST_DECODE_PORTS)


if __name__ == '__main__':
    unittest.main()
