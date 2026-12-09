/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* End-to-end test: run P-code generated from test_maco_arrays.maco. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"

uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
unsigned test_vm_event_peak=0;
#ifdef MACONDO_PS1
void ps1_save_variable(const VariableEntry* v) { (void)v; }
void ps1_restore_variable(VariableEntry* v) { (void)v; }
#endif
static int test_key=-1;
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { return (int)k==test_key; }
bool hal_platform_solid(uint8_t m,int16_t x,int16_t y) { (void)m;(void)x;(void)y; return false; }
void hal_play_sound(uint16_t n) { (void)n; }
void hal_stop_sound_effects(void) {}
void hal_play_music(uint16_t n) { (void)n; }
void hal_stop_music(void) {}
void hal_set_font(uint16_t n) { (void)n; }
void hal_set_text_color(uint8_t n) { (void)n; }
void hal_set_fade_color(uint8_t r,uint8_t g,uint8_t b) { (void)r;(void)g;(void)b; }
void hal_fade_in(uint16_t n) { (void)n; }
void hal_fade_out(uint16_t n) { (void)n; }
void hal_begin_frame(void) {}
void hal_end_frame(void) {}
void hal_draw_background(uint16_t n) { (void)n; }
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n;(void)l; }
void hal_clear_background(void) {}
bool hal_load_resource(uint16_t id,uint8_t type,const char* path) { (void)id;(void)type;(void)path;return true; }
void hal_unload_resource(uint16_t id,uint8_t type) { (void)id;(void)type; }
static int test_sprite_draws=0;
void hal_draw_sprite(uint16_t n,int16_t x,int16_t y,uint8_t f) { (void)n;(void)x;(void)y;(void)f; test_sprite_draws++; }
void hal_draw_text(const char* t,int16_t x,int16_t y,uint8_t c) { (void)t;(void)x;(void)y;(void)c; }
void hal_draw_tilemap(int16_t x,uint8_t n) { (void)x;(void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; }
uint8_t hal_render_mode(void) { return 0; }
uint16_t hal_max_sprites(void) { return 64; }
void hal_scroll_start(uint8_t t,uint16_t i,int16_t x,int16_t y) { (void)t;(void)i;(void)x;(void)y; }
void hal_scroll_stop(void) {}
void hal_scroll_draw(void) {}
static MacondoVM vm;
static int value(const char* name) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++)
        if (!strcmp(vm.header.variables[i].name,name)) return vm.header.variables[i].value.integer;
    assert(!"variable missing"); return 0;
}
static void set_value(const char* name, int n) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++) if (!strcmp(vm.header.variables[i].name,name)) {
        vm.header.variables[i].value.integer=n; return;
    }
    assert(!"variable missing");
}
static int test_array_base(const char* name) { return value(name) & 0xffff; }
static const char* text_value(const char* name) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++)
        if (!strcmp(vm.header.variables[i].name,name)) return vm.header.variables[i].value.string;
    assert(!"variable missing"); return "";
}
int main(int argc,char** argv) {
    assert(argc==2 || argc==3); vm_init(&vm); assert(vm_load_pcode(&vm,argv[1])); vm_step_frame(&vm);
    if (argc==3 && !strcmp(argv[2],"seed")) {
        uint32_t state=0x6d2b79f5u ^ (123u * 0x9e3779b9u);
        state=state*1664525u+1013904223u;
        assert(value("result")== (int)(state % 1001u));
        puts("OK: deterministic PRNG seeding"); return 0;
    }
    if (argc==3 && !strcmp(argv[2],"overflow")) {
        assert(value("count")==16 && value("after")==0);
        puts("OK: recursion limit interrupts the event safely"); return 0;
    }
    if (argc==3 && !strcmp(argv[2],"cpu")) {
        int frames=0, ai=test_array_base("ai_state");
        test_key=HAL_KEY_LEFT; vm_step_frame(&vm); assert(value("color")==1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3 && vm.array_cells[ai]==1);
        test_key=-1;
        while (vm.array_cells[ai] && frames++ < 4000) vm_step_frame(&vm);
        if (value("chess_side")!= -1) fprintf(stderr,"CPU did not move in %d frames\n",frames);
        assert(!vm.array_cells[ai] && value("chess_side")==-1 && frames<4000);
        printf("OK: CPU made a legal first move in %d frames\n",frames); return 0;
    }
    if (argc==3 && (!strcmp(argv[2],"cpu-depth2") || !strcmp(argv[2],"cpu-depth3") || !strcmp(argv[2],"cpu-depth4"))) {
        int frames=0, i, differences=0, ai=test_array_base("ai_state"), snapshot=test_array_base("think_board");
        int wanted=!strcmp(argv[2],"cpu-depth4") ? 4 : !strcmp(argv[2],"cpu-depth3") ? 3 : 2;
        int16_t original[128];
        test_key=HAL_KEY_RIGHT; vm_step_frame(&vm);
        if (wanted>=3) vm_step_frame(&vm);
        if (wanted>=4) vm_step_frame(&vm);
        assert(value("depth")==wanted);
        test_key=HAL_KEY_LEFT; vm_step_frame(&vm); assert(value("color")==1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3 && vm.array_cells[ai]==1);
        for (i=0;i<128;i++) original[i]=vm.array_cells[snapshot+i];
        test_key=-1;
        while (vm.array_cells[ai] && frames++ < 200000) {
            vm_step_frame(&vm);
            for (i=0;i<128;i++) assert(vm.array_cells[snapshot+i]==original[i]);
        }
        if (vm.array_cells[ai] || value("chess_side")!=-1)
            fprintf(stderr,"depth2 failed: state=%d side=%d frames=%d screen=%d status=%d ply=%d best=%d from=%d to=%d ok=%d\n",vm.array_cells[ai],value("chess_side"),frames,value("screen"),vm.array_cells[test_array_base("status_scan")],vm.array_cells[ai+7],vm.array_cells[ai+4],vm.array_cells[ai+2],vm.array_cells[ai+3],value("move_ok"));
        assert(!vm.array_cells[ai] && value("chess_side")==-1 && frames<200000);
        for (i=0;i<128;i++) if (vm.array_cells[i]!=original[i]) differences++;
        assert(differences==2);
        printf("OK: depth-%d CPU, restored board and snapshot in %d frames; event peak %u\n",wanted,frames,test_vm_event_peak); return 0;
    }
    if (argc==3 && !strcmp(argv[2],"cpu-vs-cpu")) {
        int frames=0, ai=test_array_base("ai_state");
        test_key=HAL_KEY_DOWN; vm_step_frame(&vm); assert(value("mode")==1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3 && vm.array_cells[ai]==1);
        test_key=-1;
        while (vm.array_cells[ai] && frames++ < 4000) vm_step_frame(&vm);
        assert(value("chess_side")==-1 && frames<4000);
        while ((vm.array_cells[ai] || value("chess_side")!=1) && frames++ < 8000) vm_step_frame(&vm);
        assert(!vm.array_cells[ai] && value("chess_side")==1 && frames<8000);
        printf("OK: both CPUs moved in %d frames\n",frames); return 0;
    }
    if (argc==3 && !strcmp(argv[2],"tournament")) {
        int round, base=test_array_base("bracket");
        test_key=HAL_KEY_UP; vm_step_frame(&vm); assert(value("mode")==3);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==1);
        test_key=HAL_KEY_RIGHT; vm_step_frame(&vm); assert(value("profile")==1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3);
        assert(vm.array_cells[base]==10 && vm.array_cells[base+1]==1);
        for (round=1;round<=3;round++) {
            set_value("screen",4); set_value("game_result",1); set_value("chess_side",-1);
            test_key=HAL_KEY_ENTER; vm_step_frame(&vm);
            assert(value("screen")==5 && vm.array_cells[base+8]==round && vm.array_cells[base]==10);
            assert(vm.background_id==55);
            test_key=HAL_KEY_ENTER; vm_step_frame(&vm);
            assert(value("screen")== (round==3 ? 6 : 3));
            assert(vm.background_id== (round==3 ? 56 : 3));
        }
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==0);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3);
        set_value("screen",4); set_value("game_result",1); set_value("chess_side",1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm);
        assert(value("screen")==5 && vm.array_cells[base+9]==1);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==5 && vm.array_cells[base+8]==2);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==5 && vm.array_cells[base+8]==3);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==7 && vm.background_id==57);
        assert(value("profile")==vm.array_cells[base]);
        assert(vm.pool[1].props[PROP_GRAPH] == 11 + 3 * value("profile"));
        assert(vm.frame_sprite_count > 0);
        assert(vm.frame_sprites[vm.frame_sprite_count-1].id ==
               (value("profile") < 6 ? 4 + value("profile") : 52 + value("profile")));
        puts("OK: tournament advancement, final, elimination and winner portrait/quote"); return 0;
    }
    if (argc==3 && !strcmp(argv[2],"chess")) {
        assert(vm.array_cells[0]==-4 && vm.array_cells[4]==-6 && vm.array_cells[16]==-1);
        assert(vm.array_cells[96]==1 && vm.array_cells[116]==6 && vm.array_cells[119]==4);
        assert(value("chess_score")==0 && value("chess_side")==1);
        test_key=HAL_KEY_UP; vm_step_frame(&vm); assert(value("mode")==3);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==1);
        test_key=HAL_KEY_LEFT; vm_step_frame(&vm); assert(value("profile")==9);
        assert(!strcmp(text_value("profile_name"),"ANDRES PAZ"));
        test_key=HAL_KEY_RIGHT; vm_step_frame(&vm); assert(value("profile")==0);
        test_key=HAL_KEY_RIGHT; vm_step_frame(&vm); assert(value("profile")==1);
        assert(vm.pool[1].props[PROP_GRAPH]==13);
        test_key=HAL_KEY_FIRE; vm_step_frame(&vm); assert(vm.pool[1].props[PROP_GRAPH]==14);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==0);
        test_key=HAL_KEY_UP; vm_step_frame(&vm); assert(value("mode")==2);
        test_key=HAL_KEY_ENTER; vm_step_frame(&vm); assert(value("screen")==3);
        assert(vm.array_cells[96]==1);
        assert(vm.frame_sprite_count==33);
        test_sprite_draws=0; vm_render_frame(&vm); assert(test_sprite_draws>=33);
        test_key=HAL_KEY_UP; vm_step_frame(&vm); assert(value("cursor_y")==6);
        test_key=HAL_KEY_FIRE; vm_step_frame(&vm); assert(value("selection")==1);
        test_key=HAL_KEY_UP; vm_step_frame(&vm); vm_step_frame(&vm);
        test_key=HAL_KEY_FIRE; vm_step_frame(&vm); assert(value("selection")==2 && value("move_ok")==1);
        test_key=HAL_KEY_FIRE; vm_step_frame(&vm); assert(value("selection")==0 && value("chess_side")==-1);
        assert(vm.array_cells[96]==0 && vm.array_cells[64]==1);
        puts("OK: MACO board, profiles and two-player pawn move"); return 0;
    }
    assert(value("i")==128); assert(vm.array_cells[0]==1); assert(vm.array_cells[8]==-1);
    assert(vm.array_cells[112]==113); assert(vm.array_cells[127]==-1);
    assert(vm.array_cells[129]==42 && vm.array_cells[130]==112); assert(value("sum")==122); assert(value("result")==1);
    assert(value("invalid")==0); assert(value("quotient")==0); assert(value("shifted")==21);
    assert(value("product")==120 && value("depth")==5);
    puts("OK: arrays, bounds, while, expressions, forward calls and recursion"); return 0;
}
