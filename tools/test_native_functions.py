# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Native source functions: validation and the ship collision/replacement lifecycle."""
from pathlib import Path
import subprocess
import tempfile
import unittest
import emulator_paths
from native_aot import generate

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / ('macoc.exe' if __import__('os').name == 'nt' else 'macoc')
CC = emulator_paths.config_path('native_cc', default='cc')
CAPS = {'text','tilemap','audio','fade','save','random'}

STUB = r'''
#include <assert.h>
#include "maco_rt.h"
static uint8_t start;
uint8_t maco_key_down(uint8_t key) { (void)key; return 0; }
uint8_t maco_key_pressed(uint8_t key) { return key == 6 && start; }
void maco_draw_text(const char *t,int16_t x,int16_t y) { (void)t;(void)x;(void)y; }
void maco_draw_int(int16_t v,int16_t x,int16_t y) { (void)v;(void)x;(void)y; }
void maco_play_sound(uint8_t id) { (void)id; }
void maco_play_music(uint8_t id) { (void)id; }
void maco_stop_music(void) {}
void maco_stop_sound_effects(void) {}
void maco_set_fade_color(int16_t r,int16_t g,int16_t b) { (void)r;(void)g;(void)b; }
void maco_fade(uint8_t in,uint16_t frames) { (void)in;(void)frames; }
void maco_save_var(uint8_t id,int16_t *v) { (void)id;(void)v; }
void maco_restore_var(uint8_t id,int16_t *v) { (void)id;(void)v; }
void plat_init(void) {}
uint8_t plat_solid(uint8_t l,int16_t x,int16_t y) { (void)l;(void)x;(void)y;return 0; }
void plat_begin_frame(void) {}
void plat_draw_sprite(uint8_t g,int16_t x,int16_t y,uint8_t f) { (void)g;(void)x;(void)y;(void)f; }
void plat_end_frame(uint8_t t,int16_t x) { (void)t;(void)x; }
void plat_clear_scene(void) {}
void plat_stop_music_if(uint8_t id) { (void)id; }
'''


@unittest.skipUnless(COMPILER.is_file(), 'build compiler first')
class Functions(unittest.TestCase):
    def compile(self, source, folder):
        output = folder / 'game.pcode'
        result = subprocess.run([str(COMPILER),'--port','sms',str(source),str(output)],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        return output.read_bytes()

    def test_native_ship_hit_replaces_enemy_once(self):
        if not CC.is_file(): self.skipTest('native host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as name:
            folder = Path(name)
            data = self.compile(ROOT/'examples/beginner/ship/main.maco',folder)
            code, program, _ = generate(data,'sms',CAPS,8)
            variables = {v[3]:v[0] for v in program.variables}
            # Ship function references allocate Laser=0, Explosion=1, Enemy=2,
            # then Player=3, Controller=4; no Tiled/type-based physics applies.
            main = f'''
int main(void) {{
    uint8_t i, controller = 255, enemy = 255, count = 0;
    maco_event_world();
    for (i=0;i<maco_pool_count;i++) if (maco_type[i]==4 && maco_active[i]) controller=i;
    assert(controller != 255);
    start=1; maco_event_update(controller); start=0;
    assert(maco_v{variables['game_state']}==1);
    for (i=0;i<maco_pool_count;i++) if (maco_type[i]==2 && maco_active[i]) {{ enemy=i;count++; }}
    assert(count==3 && enemy!=255);
    maco_v{variables['shot_active']}=1;
    maco_spawn(0,maco_p0[enemy],maco_p1[enemy]);
    maco_event_update(enemy);
    assert(!maco_active[enemy]);
    assert(maco_v{variables['score']}==100 && maco_v{variables['high_score']}==100);
    assert(maco_v{variables['shot_active']}==0);
    count=0;
    for (i=0;i<maco_pool_count;i++) {{
        assert(!maco_active[i] || maco_type[i]!=0);
        if (maco_active[i] && maco_type[i]==2) count++;
    }}
    assert(count==3);
    return 0;
}}
'''
            (folder/'maco_config.h').write_text('#define MACO_MAX_ENTITIES 8\n',encoding='ascii')
            test = folder/'test.c'
            test.write_text(code + STUB + '\n#include "maco_core.c"\n' + main,encoding='ascii')
            exe = folder/'test.exe'
            subprocess.run([str(CC),'-std=c99','-Wall','-Wextra','-I'+str(folder),'-I'+str(ROOT/'src/ports/native'),str(test),'-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    def test_platform_level_entities_are_spawned_explicitly(self):
        if not CC.is_file(): self.skipTest('native host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as name:
            folder = Path(name)
            data = self.compile(ROOT/'examples/beginner/platform8bitcolor/main.maco', folder)
            code, program, _ = generate(data, 'sms', CAPS, 8)
            level = next(v[0] for v in program.variables if v[3] == 'current_level')
            main = f'''
int main(void) {{
    uint8_t i, hero=255, enemies, gems, total;
    maco_event_world();
    start=1; maco_event_update(0); start=0;
    for(i=0;i<maco_pool_count;i++) if(maco_active[i] && maco_type[i]==0) hero=i;
    assert(hero != 255);
    for(uint8_t cycle=0;cycle<2;cycle++) {{
        maco_p0[hero]=622;
        maco_event_update(hero);
        assert(maco_active[hero] && maco_p0[hero]==32);
        assert(maco_v{level}==(cycle ? 0 : 1));
        enemies=gems=total=0;
        for(i=0;i<maco_pool_count;i++) if(maco_active[i]) {{
            total++;
            if(maco_type[i]==1) enemies++;
            if(maco_type[i]==2) gems++;
        }}
        assert(total==7 && enemies==2 && gems==3);
    }}
    return 0;
}}
'''
            (folder/'maco_config.h').write_text('#define MACO_MAX_ENTITIES 8\n',encoding='ascii')
            test=folder/'test.c'; exe=folder/'test.exe'
            test.write_text(code + STUB + '\n#include "maco_core.c"\n' + main,encoding='ascii')
            subprocess.run([str(CC),'-std=c99','-I'+str(folder),'-I'+str(ROOT/'src/ports/native'),str(test),'-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    def test_recursion_is_rejected_before_rom_build(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as name:
            folder=Path(name); source=folder/'recursive.maco'
            source.write_text('FUNCTION loop() {\ncall(loop);\n}\nWORLD {\ncall(loop);\n}\n',encoding='ascii')
            with self.assertRaisesRegex(ValueError,'recursive'):
                generate(self.compile(source,folder),'sms',CAPS,8)

    def test_world_cannot_call_entity_only_function(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as name:
            folder=Path(name); source=folder/'self.maco'
            source.write_text('FUNCTION move() {\nx += 1;\n}\nWORLD {\ncall(move);\n}\n',encoding='ascii')
            with self.assertRaisesRegex(ValueError,'requires an entity'):
                generate(self.compile(source,folder),'sms',CAPS,8)

    def test_world_function_spawn_does_not_index_none_slot(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as name:
            folder=Path(name); source=folder/'spawn.maco'
            source.write_text('FUNCTION create() {\nspawn(Actor, 16, 16);\n}\nENTITY Actor {\nON_CREATE {\ngraph = 1;\n}\n}\nWORLD {\ncall(create);\n}\n',encoding='ascii')
            code,_,_=generate(self.compile(source,folder),'sms',CAPS,8)
            self.assertIn('s == MACO_NONE ? 0 : maco_gen[s]',code)
            self.assertIn('s != MACO_NONE && (!maco_active[s]',code)


if __name__ == '__main__':
    unittest.main()
