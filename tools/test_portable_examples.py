# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compiler/resource regression matrix for all beginner and test entry points."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from native_aot import generate, OP_NAMES
from make_native_8bit_assets import build, quantize, SKY_DEFAULT, NesCodeBankingRequired
from make_console_assets import compile_assets
from pack_rom_resources import find_assets, resolve

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / ('macoc.exe' if __import__('os').name == 'nt' else 'macoc')
NATIVE = ('gba', 'genesis', 'snes', 'gb', 'nes', 'gbc', 'sms', 'gg', 'pce', 'sg1000', 'coleco', 'jaguar', 'saturn', 'n64', 'neogeo')
SOURCES = list((ROOT / 'examples/beginner').glob('*/main.maco')) + list((ROOT / 'examples/test').glob('*/main.maco'))


@unittest.skipUnless(COMPILER.is_file(), 'build macoc first')
class PortableExamples(unittest.TestCase):
    def compile(self, source, port, folder):
        output = Path(folder) / 'game.pcode'
        result = subprocess.run([str(COMPILER), '--port', port, str(source), str(output)], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return output.read_bytes()

    def test_every_entry_point_and_target(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as folder:
            for source in SOURCES:
                for port in (*NATIVE, 'windows', 'linux', 'macos'):
                    with self.subTest(example=source.parent.name, port=port):
                        data = self.compile(source, port, folder)
                        if port in NATIVE:
                            caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random'}
                            if port in ('snes', 'n64', 'saturn'):
                                caps.add('background')
                            if port in ('gba', 'genesis', 'snes', 'saturn', 'n64', 'neogeo', 'jaguar'):
                                caps.add('strings')
                            code, program, _ = generate(data, port, caps, 8)
                            self.assertNotIn('vm_step_frame', code)
                            if port in ('gba','genesis','gb','nes','gbc','sms','gg','pce'):
                                try:
                                    build(program.assets, source, port, SKY_DEFAULT)
                                except NesCodeBankingRequired:
                                    if port != 'nes':
                                        raise
                                    build(program.assets, source, port, SKY_DEFAULT,
                                          level_tilesets=True)
                        for kind, ident, path in find_assets(source, port):
                            self.assertTrue(resolve(source, path).is_file(), (source, port, path))

    def test_ship_uses_source_function_not_special_opcode(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as folder:
            code, program, _ = generate(self.compile(ROOT / 'examples/beginner/ship/main.maco', 'sms', folder), 'sms', {'text','audio','fade','random'}, 8)
            self.assertIn('ev_function_', code)
            self.assertIn('maco_spawn(', code)
            self.assertNotIn('RESPAWN_COLLISION', [OP_NAMES[word >> 24] for word in program.words])

    def test_nes_platform_assets_keep_color_and_hardware_palettes(self):
        source = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
        color, rgb = quantize((255, 0, 0), 'nes')
        self.assertLess(color, 64)
        self.assertNotEqual(rgb[0], rgb[1])
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as folder:
            data = self.compile(source, 'nes', folder)
            _, program, _ = generate(data, 'nes', {'text', 'tilemap', 'audio', 'fade', 'save', 'random'}, 8)
            assets = build(program.assets, source, 'nes', SKY_DEFAULT)
        self.assertIn('#define MACO_BG_PALETTES 4', assets)
        self.assertIn('maco_sprite_quadrant_pal', assets)
        self.assertIn('static const uint8_t maco_bg_fade', assets)
        self.assertIn('static const uint8_t maco_spr_fade', assets)
        self.assertNotIn('maco_col_0', assets)

    def test_nes_hud_and_scroll_writes_are_scheduled_safely(self):
        source = (ROOT / 'src/ports/native/plat_nes.c').read_text(encoding='ascii')
        support = (ROOT / 'src/ports/nes/support.s').read_text(encoding='ascii')
        frame = source[source.index('void plat_end_frame'):]
        self.assertIn('if (tiled) draw_hud();\n        ppu_on_all();', frame)
        self.assertIn('queue_frame_update(tiled, stream_needed, stream_edge, camera_col, small_change,', frame)
        self.assertNotIn('ring_rebase', frame)
        self.assertIn('scroll(0, 0);\n    maco_frame_ready = 1;\n    ppu_wait_nmi();', frame)
        self.assertIn('_maco_nes_nmi_split', support)
        self.assertIn('bit $2002', support)
        self.assertIn('set_vram_update(text_buffer)', source)
        self.assertNotIn('if (tiled) draw_hud();\n    if (fade_level', frame)

    def test_medium_platform_excludes_background_for_nes(self):
        source = ROOT / 'examples/medium/platform/platform_game.maco'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as folder:
            data = self.compile(source, 'nes', folder)
            code, program, _ = generate(data, 'nes', {'text', 'tilemap', 'audio', 'fade', 'save', 'random'}, 8)
            assets = build(program.assets, source, 'nes', SKY_DEFAULT)
        ops = [OP_NAMES[word >> 24] for word in program.words]
        self.assertNotIn('DRAW_BACKGROUND', ops)
        self.assertIn('maco_map_0', assets)
        self.assertIn('#define MACO_MUSIC_ID 30', assets)
        self.assertIn('#define MACO_SFX_ID 11', assets)
        self.assertIn('maco_play_music(30)', code)
        self.assertIn('maco_play_sound(11)', code)
        self.assertNotIn('SPR_BACKGROUND', code)

    def test_dreamcast_payloads_are_disc_files_not_c_arrays(self):
        source = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as folder:
            project = Path(folder)
            payload = compile_assets(source, self.compile(source, 'dreamcast', folder), project, 'dreamcast')
            graphics = (project / 'game_console_assets.h').read_text()
            audio = (project / 'game_console_audio.h').read_text()
            self.assertNotIn('static const uint16_t pixels_', graphics)
            self.assertNotIn('static const int16_t pcm_', audio)
            self.assertIn('/cd/ASSETS/GRAPHICS.BIN', graphics)
            self.assertIn('/cd/ASSETS/AUDIO.BIN', audio)
            self.assertGreater((project / 'disc/ASSETS/GRAPHICS.BIN').stat().st_size, 0)
            self.assertEqual((project / 'disc/ASSETS/AUDIO.BIN').stat().st_size, payload['audio_bytes'])

    def test_saturn_payloads_are_disc_files_not_c_arrays(self):
        source = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as folder:
            project = Path(folder)
            payload = compile_assets(source, self.compile(source, 'saturn', folder), project, 'saturn')
            graphics = (project / 'game_console_assets.h').read_text()
            audio = (project / 'game_console_audio.h').read_text()
            self.assertNotIn('static const uint16_t pixels_', graphics)
            self.assertNotIn('static const int16_t pcm_', audio)
            self.assertIn('ASSETS/GRAPHICS.BIN', graphics)
            self.assertIn('ASSETS/AUDIO.BIN', audio)
            self.assertIn('macondo_saturn_read_range', graphics)
            self.assertIn('macondo_saturn_read_range', audio)
            self.assertEqual(payload['asset_storage'], 'disc')
            self.assertGreater((project / 'cd/ASSETS/GRAPHICS.BIN').stat().st_size, 0)
            self.assertEqual((project / 'cd/ASSETS/AUDIO.BIN').stat().st_size, payload['audio_bytes'])

    def test_dreamcast_video_uses_two_buffers_and_no_framebuffer_diagnostics(self):
        backend = (ROOT / 'src/ports/dreamcast/backend.c').read_text()
        self.assertIn('vid_set_mode(DM_640x480, PM_RGB565);', backend)
        self.assertNotIn('vid_set_mode_ex(&mode);', backend)
        self.assertNotIn('DM_320x240 | DM_MULTIBUFFER', backend)
        self.assertIn('INIT_DEFAULT | INIT_QUIET', backend)
        self.assertIn('dbgio_dev_select("scif")', backend)
        # Hardware double buffering: the scene is presented each frame through PVR.
        self.assertIn('pvr_scene_begin();', backend)
        self.assertIn('pvr_scene_finish();', backend)

    def test_penguin_frames_have_three_colors_and_differ(self):
        from make_console_assets import load_image
        frames = [load_image(ROOT / f'examples/beginner/platform8bitcolor/assets/hero_{n}.bmp') for n in ('idle','walk1','walk2')]
        for frame in frames:
            self.assertEqual((len(frame),len(frame[0])), (16,16))
            colors = {tuple(p[:3]) for row in frame for p in row} - {(255,0,255)}
            self.assertEqual(len(colors), 3)
        self.assertNotEqual(frames[0], frames[1]); self.assertNotEqual(frames[1], frames[2])


if __name__ == '__main__':
    unittest.main()
