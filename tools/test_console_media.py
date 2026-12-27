# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Console graphics/audio conversion, binary containers and native C regressions."""
import binascii
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
import xml.etree.ElementTree as ET
import zipfile

from console_binary import elf32_sections, jaguar_coff, validate_native_elf
from console_colors import quantize
from console_font import rows
from make_console_assets import compile_assets, rgba16
from make_console_audio import compile_audio
from make_platform_animations import write_bmp
from pack_neogeo import crom_images, pack, srom_font

ROOT = Path(__file__).resolve().parent.parent
CC = os.environ.get('MACO_TEST_CC') or shutil.which('gcc')


def pcode_assets(entries):
    data = bytearray(31590)
    struct.pack_into('<IHBBHHH', data, 0, 0x4d434d32, 1, 9, 0, 0, len(entries), 0)
    for i, (ident, kind, path) in enumerate(entries):
        offset = 94+i*130
        value = str(path).encode()
        if len(value) >= 128:
            raise ValueError('Test asset path too long')
        data[offset:offset+2] = bytes([ident, kind])
        data[offset+2:offset+2+len(value)] = value
    return data


def simple_elf(base=0x4000):
    names = b'\0.text\0.bss\0.shstrtab\0'
    data = bytearray(56+len(names))
    data[:16] = b'\x7fELF\x01\x02\x01' + bytes(9)
    table = (len(data)+3)&~3
    struct.pack_into('>HH5I6H', data, 16, 2, 4, 1, base, 0, table, 0, 52, 0, 0, 40, 4, 3)
    data[52:56] = bytes.fromhex('4e714e75')
    data[56:56+len(names)] = names
    data.extend(bytes(table-len(data)))
    sections = [(0,)*10, (1,1,6,base,52,4,0,0,2,0), (7,8,3,base+8,0,16,0,0,8,0), (12,3,0,0,56,len(names),0,0,1,0)]
    for section in sections:
        data.extend(struct.pack('>10I', *section))
    return bytes(data)


class SmokeValidationTests(unittest.TestCase):
    def test_sparse_jaguar_output_is_not_a_passing_raster_probe(self):
        from validate_console_ports import check_smoke
        result = check_smoke({'returncode':0,'metrics':['frames=360 nonblack=131 audio_nonzero=0 output=frame.ppm']},'raster')
        self.assertEqual(result['returncode'],1)
        result = check_smoke({'returncode':0,'metrics':['frames=360 nonblack=64000 audio_nonzero=0 output=frame.ppm']},'raster')
        self.assertEqual(result['returncode'],0)

    def test_silent_video_frame_does_not_pass_pcm_validation(self):
        from validate_console_ports import check_smoke
        result = check_smoke({'returncode':0,'metrics':['frames=360 nonblack=2000 audio_nonzero=0 output=frame.ppm']},'audio')
        self.assertEqual(result['returncode'],1)
        result = check_smoke({'returncode':0,'metrics':['frames=360 nonblack=2000 audio_nonzero=189602 output=frame.ppm']},'audio')
        self.assertEqual(result['returncode'],0)


class BinaryTests(unittest.TestCase):
    def test_jaguar_coff_offsets_and_entry(self):
        elf = simple_elf()
        machine, entry, sections = elf32_sections(elf)
        self.assertEqual((machine, entry, sections['.bss']['size']), (4, 0x4000, 16))
        image = bytes.fromhex('4e714e75')
        cof = jaguar_coff(elf, image)
        self.assertEqual(cof[:2], b'\x01\x50')
        self.assertEqual(struct.unpack_from('>I', cof, 0x18)[0], 4)
        self.assertEqual(struct.unpack_from('>II', cof, 0x24), (0x4000, 0x4000))
        self.assertEqual(cof[0xa8:], image)

    def test_native_cpu_and_memory_budget(self):
        self.assertEqual(validate_native_elf(simple_elf(), 'jaguar'), 0x4000)
        with self.assertRaisesRegex(ValueError, 'CPU'):
            validate_native_elf(simple_elf(), 'n64')
        with self.assertRaisesRegex(ValueError, 'memory budget'):
            validate_native_elf(simple_elf(0x1fc000), 'jaguar')

    def test_malformed_elf_and_wrong_jaguar_base(self):
        for value in (b'', bytes(100), simple_elf()[:-1]):
            with self.assertRaises(ValueError):
                elf32_sections(value)
        with self.assertRaises(ValueError):
            jaguar_coff(simple_elf(0x8000), b'abcd')

    def test_neogeo_chips_word_swap_hashes_and_determinism(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            program = bytearray(512)
            program[0x100:0x108] = b'NEO-GEO\0'
            program[:4] = b'\x01\x02\x03\x04'
            first, second = root/'first.zip', root/'second.zip'
            chips = pack(bytes(program), first)
            pack(bytes(program), second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as archive:
                self.assertEqual(len(archive.namelist()), 6)
                self.assertEqual(archive.read('1337-p1.p1')[:4], b'\x02\x01\x04\x03')
                self.assertEqual(len(archive.read('1337-p1.p1')), 64*1024)
                self.assertEqual(len(archive.read('1337-s1.s1')), 128*1024)
            xml = ET.parse(first.with_suffix('.xml'))
            for rom in xml.findall('.//rom'):
                self.assertEqual(rom.attrib['crc'], f'{binascii.crc32(chips[rom.attrib["name"]]) & 0xffffffff:08x}')

    def test_neogeo_rejects_non_program(self):
        with tempfile.TemporaryDirectory() as name:
            with self.assertRaises(ValueError):
                pack(b'invalid', Path(name)/'bad.zip')


class GraphicsTests(unittest.TestCase):
    def test_canonical_alpha_and_black(self):
        self.assertEqual(rgba16((255,0,255)), 0)
        self.assertEqual(rgba16((255,255,255,0)), 0)
        self.assertEqual(rgba16((0,0,0)), 1)
        self.assertEqual(rgba16((255,255,255)), 65535)

    def test_palette_reduction_retains_transparency(self):
        colors = [0,1,65535] + [((i<<11)|1) for i in range(32)]
        palette, indices = quantize(colors)
        self.assertEqual(len(palette), 16)
        self.assertEqual(indices[0], 0)
        self.assertNotEqual(indices[1], 0)
        self.assertTrue(all(0 <= i < 16 for i in indices))
        self.assertEqual((palette, indices), quantize(colors))

    def test_neogeo_crom_bitplanes_and_font(self):
        image = {'width':16, 'height':16, 'pixels':[65535]*256}
        c1, c2 = crom_images([image])
        duplicate_c1, duplicate_c2 = crom_images([image, image])
        self.assertEqual((duplicate_c1, duplicate_c2), (c1, c2))
        self.assertEqual(c1[:64], bytes(64))
        self.assertEqual(c1[64:128], bytes([255,0])*32)
        self.assertEqual(c2[:128], bytes(128))
        font = srom_font()
        self.assertEqual(font[32*32:33*32], bytes(32))
        self.assertNotEqual(font[65*32:66*32], bytes(32))
        self.assertEqual(rows(ord('a')), rows(ord('A')))

    def test_neogeo_identical_images_share_c_rom_tiles(self):
        with tempfile.TemporaryDirectory(prefix='cm') as name:
            root = Path(name)
            pixels = [[(255, 0, 0)] * 16 for _ in range(16)]
            first, second = root / 'first.bmp', root / 'second.bmp'
            write_bmp(first, pixels)
            write_bmp(second, pixels)
            game = root / 'game.maco'
            game.write_text('WORLD {}\n')
            result = compile_assets(game, pcode_assets([(1, 1, first), (2, 1, second)]), root, 'neogeo')
            self.assertEqual(len(result['images']), 1)
            self.assertEqual(result['assets'][0]['image'], result['assets'][1]['image'])

    def test_neogeo_shared_tiles_emit_per_image_remaps(self):
        white, red = 65535, 0xF801
        image_a = {'width': 32, 'height': 16,
                   'pixels': [white if x < 16 or x % 16 < 8 else red
                              for y in range(16) for x in range(32)]}
        image_b = {'width': 32, 'height': 16, 'pixels': [white] * (32 * 16)}
        _, _, maps = crom_images([image_a, image_b], include_maps=True)
        self.assertEqual(maps[0][0], maps[1][0])
        self.assertNotEqual(maps[0][1], maps[1][1])
        self.assertEqual(len({tile for image_map in maps for tile in image_map}), 2)

    def test_neogeo_asset_header_uses_shared_tile_remap(self):
        with tempfile.TemporaryDirectory(prefix='cm') as name:
            root = Path(name)
            red, blue, green = (255, 0, 0), (0, 0, 255), (0, 255, 0)
            first = root / 'first.bmp'
            second = root / 'second.bmp'
            write_bmp(first, [[red] * 16 + [blue] * 16 for _ in range(16)])
            write_bmp(second, [[red] * 16 + [green] * 16 for _ in range(16)])
            game = root / 'game.maco'
            game.write_text('WORLD {}\n')
            result = compile_assets(game, pcode_assets([(1, 1, first), (2, 1, second)]), root, 'neogeo')
            self.assertEqual(result['images'][0]['native_tile_map'][0],
                             result['images'][1]['native_tile_map'][0])
            header = (root / 'game_console_assets.h').read_text(encoding='utf-8')
            self.assertIn('native_tile_map_0', header)
            self.assertIn('native_tile_map_1', header)
            if CC:
                check = root / 'remap_compile.c'
                check.write_text('#define MACONDO_NEOGEO 1\n#include "game_console_assets.h"\n'
                                 'int check_remap(void) { return console_image_tile(&console_images[0], 0); }\n',
                                 encoding='ascii')
                subprocess.run([CC, '-std=c99', '-Wall', '-Wextra', '-I' + str(root),
                                '-I' + str(ROOT / 'src/ports/common'), '-c', str(check),
                                '-o', str(root / 'remap_compile.o')], check=True)
            program = bytearray(512)
            program[0x100:0x108] = b'NEO-GEO\0'
            pack(bytes(program), root / 'remapped.zip', images=result['images'])

    def test_bmp_and_tiled_conversion_with_diagonal_flip(self):
        with tempfile.TemporaryDirectory(prefix='cm') as name:
            root = Path(name)
            bitmap = root/'s.bmp'
            write_bmp(bitmap, [[(255,0,0),(0,255,0)],[(0,0,255),(255,0,255)]])
            game = root/'game.maco'; game.write_text('WORLD {}\n')
            map_path = root/'m.json'
            doc = {'width':2,'height':1,'tilewidth':2,'tileheight':2,'orientation':'orthogonal',
                   'tilesets':[{'firstgid':1,'tilewidth':2,'tileheight':2,'columns':1,'tilecount':1,'image':'s.bmp'}],
                   'layers':[{'type':'tilelayer','data':[1,0x20000001]},{'type':'objectgroup','objects':[]}]}
            map_path.write_text(json.dumps(doc))
            result = compile_assets(game, pcode_assets([(1,1,bitmap),(2,4,map_path)]), root, 'n64')
            self.assertEqual(result['maps'], 1)
            self.assertEqual(len(result['images']), 2)
            self.assertEqual(result['images'][1]['pixels'][1], rgba16((0,0,255)))
            header = (root/'game_console_assets.h').read_text()
            self.assertIn('static const ConsoleMap', header)
            doc['layers'][0]['data'][0] = 999
            map_path.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, 'gid'):
                compile_assets(game, pcode_assets([(2,4,map_path)]), root, 'n64')

    def test_missing_image_rejected(self):
        with tempfile.TemporaryDirectory(prefix='cm') as name:
            root = Path(name)
            with self.assertRaisesRegex(ValueError, 'Missing console asset'):
                compile_assets(root/'game.maco', pcode_assets([(1,1,root/'missing.bmp')]), root, 'n64')


class DiscAndSaveHeaderTests(unittest.TestCase):
    def test_dreamcast_ip_fields_and_crc(self):
        from package_dreamcast import make_ip
        ip=make_ip(bytes(32768),'MACONDO TEST')
        self.assertEqual(len(ip),32768)
        self.assertEqual(ip[:16],b'SEGA SEGAKATANA'.ljust(16,b' '))
        self.assertEqual(ip[0x60:0x70],b'1ST_READ.BIN    ')
        self.assertEqual(ip[0x20:0x24],f'{binascii.crc_hqx(ip[0x40:0x50],0xffff):04X}'.encode())
        with self.assertRaises(ValueError): make_ip(bytes(512))
        with self.assertRaises(ValueError): make_ip(bytes(32768),'BAD\\nTITLE'.replace('\\n','\n'))

    def test_n64_eeprom_homebrew_header(self):
        from fix_n64_save_header import fix
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'game.z64'
            initial=b'\x80\x37\x12\x40'+bytes(60)
            path.write_bytes(initial); fix(path)
            data=path.read_bytes()
            self.assertEqual(data[0x3c:0x3e],b'ED')
            self.assertEqual(data[0x3f],0x10)
            self.assertEqual(data[:0x3c],initial[:0x3c])
            path.write_bytes(bytes(64))
            with self.assertRaises(ValueError): fix(path)


class AdpcmTests(unittest.TestCase):
    def test_encoder_matches_fixed_yamaha_zero_vector(self):
        from neogeo_audio import encode
        self.assertEqual(encode([0]*8),bytes.fromhex('08080808'))

    def test_adpcm_alignment_tables_and_page_limits(self):
        from neogeo_audio import build, resample
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            meta=build([{'id':1,'type':6,'rate':8000,'samples':[1000,-1000]*400}],root)
            self.assertEqual(meta[0]['count']%512,0)
            self.assertEqual(meta[0]['rate'],18518)
            self.assertEqual((root/'macondo-v1.bin').stat().st_size,128*1024)
            self.assertIn('sample_count equ 1',(root/'sound_table.inc').read_text())
            with self.assertRaises(ValueError): resample([0]*200000,1000)


class AudioTests(unittest.TestCase):
    def test_pcm_stereo_downmix_across_native_drivers(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            path = root/'a.wav'
            with wave.open(str(path), 'wb') as sound:
                sound.setparams((2,1,8000,2,'NONE','not compressed'))
                sound.writeframes(bytes([128,128,255,1]))
            unsupported, size = compile_audio([(1,2,path)], root, 'n64', ROOT/'src/ports/common/audio.h')
            self.assertEqual((unsupported, size), ([],4))
            self.assertIn('0,0,', (root/'game_console_audio.h').read_text())
            for port in ('dreamcast','saturn','jaguar'):
                unsupported, size = compile_audio([(1,2,path)], root, port, ROOT/'src/ports/common/audio.h')
                self.assertEqual((unsupported,size),([],4))
            unsupported, size = compile_audio([(1,2,path)], root, 'neogeo', ROOT/'src/ports/common/audio.h')
            self.assertEqual(unsupported,[])
            self.assertEqual(size,128*1024)
            self.assertIn('NULL', (root/'game_console_audio.h').read_text())
            self.assertTrue((root/'sound_table.inc').is_file())

    def test_non_pcm_format_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            with self.assertRaisesRegex(ValueError, 'PCM WAV'):
                compile_audio([(1,2,root/'sound.ogg')], root, 'n64', ROOT/'src/ports/common/audio.h')

    def test_loopy_tone_scores_compile_to_midi_notes(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            score = root/'ping.m8t'
            score.write_text('# tone score\n440 4\n880 2\n', encoding='utf-8')
            unsupported, size = compile_audio([(5, 2, score)], root, 'loopy',
                                              ROOT/'src/ports/common/audio.h')
            self.assertEqual(unsupported, [])
            self.assertEqual(size, 6)
            header = (root/'game_console_audio.h').read_text()
            self.assertIn('LoopyTone', header)
            self.assertIn('69,81,', header)
            self.assertIn('{5,2,2,0,', header)
            # A PCM-only asset with no .m8t companion stays unsupported instead
            # of failing the export.
            wav = root/'lonely.wav'
            wav.write_bytes(b'RIFF')
            unsupported, size = compile_audio([(6, 2, wav)], root, 'loopy',
                                              ROOT/'src/ports/common/audio.h')
            self.assertEqual(len(unsupported), 1)
            self.assertEqual(size, 0)

    def test_loopy_sh1_assembly_rewrites_sh2_instructions(self):
        from loopy_sh1 import patch_assembly, overflow_branch_lines, pcrel_overflow_lines
        source = '''\t.text
_f:
\tdt\tr1
\tmul.l\tr2,r3
\tdmuls.l\tr2,r3
\tmov.w\t.L9,r4
\tbraf\tr4
\tnop
.L9:
\t.word\t.L7-.L9
.L7:
\trts
\tnop
'''
        patched = patch_assembly(source, 'sample.c')
        self.assertIn('\tadd\t#-1,r1', patched)
        self.assertIn('\ttst\tr1,r1', patched)
        self.assertNotIn('\tmul.l', patched)
        self.assertIn('\tmulu.w', patched)
        self.assertIn('__maco_dmuls', patched)
        self.assertNotIn('\tdmuls.l', patched)
        self.assertIn('\tjmp\t@r4', patched)
        self.assertIn('\t.long\t.L7', patched)
        self.assertNotIn('braf', patched)
        errors = 'sample.s:42: Error: displacement to defined symbol .L7 overflows 12-bit field'
        self.assertEqual(overflow_branch_lines(errors), [(42, '.L7')])
        self.assertEqual(pcrel_overflow_lines('sample.s:17: Error: pcrel too far'), [17])


@unittest.skipUnless(CC, 'Set MACO_TEST_CC to compile the native C regressions')
class NativeTests(unittest.TestCase):
    def test_typed_save_codec_and_foreign_data_protection(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            (root/'game_console_save.h').write_text('#define MACONDO_SAVE_ID 0x12345678u\n')
            out=root/('save.exe' if os.name=='nt' else 'save')
            args=[CC,'-O2','-Wall','-Wextra','-Werror','-std=c99','-I'+str(ROOT),'-I'+str(root),
                  str(ROOT/'tools/test_console_save.c'),str(ROOT/'src/ports/common/save.c'),'-o',str(out)]
            result=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result=subprocess.run([str(out)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_raster_clipping_flips_transparency_and_fades(self):
        with tempfile.TemporaryDirectory() as name:
            out = Path(name)/('raster.exe' if os.name == 'nt' else 'raster')
            args = [CC,'-O2','-Wall','-Wextra','-Werror','-std=c99','-I'+str(ROOT),
                    str(ROOT/'tools/test_console_raster.c'),str(ROOT/'src/ports/common/raster.c'),'-o',str(out)]
            result = subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result = subprocess.run([str(out)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_pcm_mixer_play_pause_stop_loop_and_stale_handle(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            declarations = []
            for ident, kind in [(1,2),(2,6)]:
                path = root/f'{ident}.wav'
                with wave.open(str(path),'wb') as sound:
                    sound.setparams((1,2,8000,4,'NONE','not compressed'))
                    sound.writeframes(struct.pack('<4h',2000,-2000,4000,-4000))
                declarations.append((ident,kind,path))
            compile_audio(declarations,root,'n64',ROOT/'src/ports/common/audio.h')
            out = root/('mixer.exe' if os.name == 'nt' else 'mixer')
            args = [CC,'-O2','-Wall','-Wextra','-Werror','-std=c99','-DMACONDO_CONSOLE_PCM',
                    '-I'+str(ROOT),'-I'+str(root),str(ROOT/'tools/test_console_mixer.c'),
                    str(ROOT/'src/ports/common/audio.c'),'-o',str(out)]
            result = subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result = subprocess.run([str(out)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__ == '__main__':
    unittest.main()
