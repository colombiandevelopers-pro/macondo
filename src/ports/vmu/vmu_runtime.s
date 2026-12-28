; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Sega Dreamcast VMU (Sanyo LC86K) runtime for the Macondo direct P-code to
; assembly backend (tools/build_vmu.py).  Syntax: tools/lc86k_asm.py.
;
; The generated part defines the RAM layout (.equ), the event routines, the
; dispatchers, the unrolled band routines and all ROM tables.  This file holds
; the hand-written engine: entity pool, platform physics, collision, text and
; sprite blit lists, the 48x32 LCD band compositor, Timer 0 frame pacing and the
; Timer 1 PWM tone channel.
;
; RAM is the 256-byte application bank (PSW.RAMBK0 = 1).  R0..R3 live at
; $00..$03, ta/tb are 16-bit argument registers, t0..t7 are leaf temporaries.
; Entity records are 9 bytes: x(2) y(2) v0(2) v1(2) graph|flip<<7 (1); the
; type ($FF = free) and the generation counter are separate arrays.
; The running entity is copied into the "self" area (same 9-byte layout) and
; written back after its event unless it was destroyed meanwhile.

; ------------------------------------------------------------------ vectors
        .org    $000
        jmpf    start
        .org    $003
        jmpf    nop_irq
        .org    $00b
        jmpf    nop_irq
        .org    $013
        jmpf    nop_irq
        .org    $01b
        jmpf    t1int
        .org    $023
        jmpf    nop_irq
        .org    $02b
        jmpf    nop_irq
        .org    $033
        jmpf    nop_irq
        .org    $03b
        jmpf    nop_irq
        .org    $043
        jmpf    nop_irq
        .org    $04b
        clr1    p3int,0
        clr1    p3int,1
nop_irq:
        reti

; Base timer interrupt: let the BIOS keep the clock running (standard VMU
; game skeleton: switch to the BIOS bank, the BIOS returns to t1int+9).
        .org    $130
t1int:
        push    ie
        clr1    ie,7
        not1    ext,0
        jmpf    t1int
        pop     ie
        reti

        .org    $1f0
goodbye:
        not1    ext,0
        jmpf    goodbye

; ------------------------------------------------------------- game header
        .org    $200
        .include_header

        .org    $480
; ------------------------------------------------------------------ start
start:
        clr1    ie,7
        mov     #$02,psw                ; application RAM bank, IRBK = 0
        mov     #$81,ocr                ; RC oscillator, cycle = clock / 6, main clock off
        mov     #0,t1cnt
        mov     #0,t0con
        mov     #$80,p1fcr              ; P1.7 = Timer 1 PWM output (speaker)
        clr1    p1,7
        mov     #$80,p1ddr
        mov     #0,p3ddr
        mov     #0,xbnk
        mov     #0,stad
        mov     #$09,mcr                ; graphics mode, refresh on
        mov     #$80,vccr               ; LCD on
        mov     #0,vrmad2
        set1    vsel,4                  ; work RAM auto-increment
        ; clear application RAM $04..$FF
        mov     #4,0
st_clear:
        mov     #0,@r0
        inc     0
        ld      0
        bnz     st_clear
        ; free entity slots
        mov     #ent_type,1
        mov     #NENT,t7
st_ents:
        mov     #$ff,@r1
        inc     1
        dbnz    t7,st_ents
        mov     #$ff,player
        mov     #8,fade_lvl
        mov     #8,fade_tgt
        callf   game_init               ; generated: variable initialisers
        ; clear the LCD once
        mov     #0,xbnk
        callf   clear_xram
        mov     #1,xbnk
        callf   clear_xram
        ; frame timer: Timer 0 low byte, 8-bit reload mode
        mov     #T0PRR_V,t0prr
        mov     #T0LR_V,t0lr
        mov     #0,t0con
        mov     #$40,t0con
        set1    ie,7
        mov     #$ff,self_slot
        callf   ev_world_entry
main_loop:
        callf   step_frame
        callf   render_frame
        callf   end_frame
        br      main_loop

clear_xram:
        mov     #$80,2
cx_loop:
        mov     #0,@r2
        inc     2
        ld      2
        bnz     cx_loop
        ret

; ---------------------------------------------------------------- helpers
; ACC = slot -> ACC = R0 = ent_base + 9 * slot
rec_addr:
        st      t7
        rol
        rol
        rol
        add     t7
        add     #ent_base
        st      0
        ret

; clamp ta to 0..(tiled ? 640 : 320)
clamp_x:
        bp      ta_hi,7,cl_zero
        ld      tiled
        bz      clx_320
        mov     #lo(640),acc
        sub     ta_lo
        mov     #hi(640),acc
        subc    ta_hi
        bn      psw,7,cl_ret
        mov     #lo(640),ta_lo
        mov     #hi(640),ta_hi
        ret
clx_320:
        mov     #lo(320),acc
        sub     ta_lo
        mov     #hi(320),acc
        subc    ta_hi
        bn      psw,7,cl_ret
        mov     #lo(320),ta_lo
        mov     #hi(320),ta_hi
        ret
cl_zero:
        mov     #0,ta_lo
        mov     #0,ta_hi
cl_ret:
        ret

; clamp ta to 0..240
clamp_y:
        bp      ta_hi,7,cl_zero
        mov     #240,acc
        sub     ta_lo
        mov     #0,acc
        subc    ta_hi
        bn      psw,7,cl_ret
        mov     #240,ta_lo
        mov     #0,ta_hi
        ret

; ta = ta * tb (low 16 bits); uses t0..t2
mul16:
        ld      ta_lo
        st      c
        ld      tb_lo
        st      b
        ld      ta_hi
        mul                             ; ACC:C = (ta * tb_lo) & $FFFF
        st      t0
        ld      c
        st      t1
        mov     #0,acc
        ld      ta_lo
        st      c
        ld      tb_hi
        st      b
        mov     #0,acc
        mul                             ; C = (ta_lo * tb_hi) & $FF
        ld      c
        add     t0
        st      ta_hi
        ld      t1
        st      ta_lo
        ret

; -------------------------------------------------------------- random
; 16-bit xorshift (7, 9, 8), same sequence as the desktop VM / native runtime.
random_next:
        ld      rnd_lo
        ror
        and     #$7f
        st      t0
        ld      rnd_hi
        and     #1
        ror
        or      t0
        st      t1
        ld      rnd_lo
        and     #1
        rol
        rol
        rol
        rol
        rol
        rol
        rol
        xor     rnd_lo
        st      rnd_lo
        ld      rnd_hi
        xor     t1
        st      rnd_hi
        ld      rnd_hi
        ror
        and     #$7f
        xor     rnd_lo
        st      rnd_lo
        ld      rnd_hi
        xor     rnd_lo
        st      rnd_hi
        ret

; ta = low, tb = high -> ta = random value in [low, high]
random_range:
        ; high <= low (signed): return low without advancing the state
        ld      tb_hi
        xor     #$80
        st      t7
        ld      ta_lo
        sub     tb_lo
        ld      ta_hi
        xor     #$80
        subc    t7
        bn      psw,7,rr_ret
        callf   random_next
        ; span = high - low + 1
        ld      tb_lo
        sub     ta_lo
        st      t2
        ld      tb_hi
        subc    ta_hi
        st      t3
        ld      t2
        add     #1
        st      t2
        ld      t3
        addc    #0
        st      t3
        ; span == 0 means the full signed range: low + state
        ld      t2
        or      t3
        bnz     rr_nonzero
        ld      ta_lo
        add     rnd_lo
        st      t4
        ld      ta_hi
        addc    rnd_hi
        st      ta_hi
        ld      t4
        st      ta_lo
        ret
rr_nonzero:
        ; span <= 255: one hardware 16 / 8 division gives the remainder
        ld      t3
        bnz     rr_wide
        ld      t2
        st      b
        ld      rnd_lo
        st      c
        ld      rnd_hi
        div
        ld      b
        add     ta_lo
        st      t4
        ld      ta_hi
        addc    #0
        st      ta_hi
        ld      t4
        st      ta_lo
        ret
rr_wide:
        ; 16-bit restoring division: state % span -> t4:t5 (work on a copy
        ; of the state in tb so the generated sequence is not disturbed)
        ld      rnd_lo
        st      tb_lo
        ld      rnd_hi
        st      tb_hi
        mov     #0,t4
        mov     #0,t5
        mov     #16,t6
rr_wide_loop:
        ld      tb_lo
        add     tb_lo
        st      tb_lo
        ld      tb_hi
        addc    tb_hi
        st      tb_hi
        ld      t4
        rolc
        st      t4
        ld      t5
        rolc
        st      t5
        bp      psw,7,rr_wide_sub
        ld      t4
        sub     t2
        st      t0
        ld      t5
        subc    t3
        bp      psw,7,rr_wide_next
        st      t5
        ld      t0
        st      t4
        br      rr_wide_next
rr_wide_sub:
        ld      t4
        sub     t2
        st      t4
        ld      t5
        subc    t3
        st      t5
rr_wide_next:
        dbnz    t6,rr_wide_loop
        ld      ta_lo
        add     t4
        st      t0
        ld      ta_hi
        addc    t5
        st      ta_hi
        ld      t0
        st      ta_lo
rr_ret:
        ret

; ta = value: mix into the PRNG (state ^= value * $9E37, never zero)
random_seed:
        mov     #$37,tb_lo
        mov     #$9e,tb_hi
        callf   mul16
        ld      ta_lo
        xor     rnd_lo
        st      rnd_lo
        ld      ta_hi
        xor     rnd_hi
        st      rnd_hi
        ld      rnd_lo
        or      rnd_hi
        bnz     rs_ret
        mov     #1,rnd_lo
rs_ret:
        ret

; ------------------------------------------------------- self / dispatch
; ACC = slot: run the update (or create) event of that entity
run_update:
        st      self_slot
        callf   self_load
        callf   dispatch_update
        jmpf    self_store_checked
run_create:
        st      self_slot
        callf   self_load
        callf   dispatch_create
        jmpf    self_store_checked

; copy record[self_slot] to the self area; ACC = type
self_load:
        ld      self_slot
        callf   rec_addr
        ld      @r0
        st      self_x
        inc     0
        ld      @r0
        st      self_x+1
        inc     0
        ld      @r0
        st      self_y
        inc     0
        ld      @r0
        st      self_y+1
        inc     0
        ld      @r0
        st      self_v0
        inc     0
        ld      @r0
        st      self_v0+1
        inc     0
        ld      @r0
        st      self_v1
        inc     0
        ld      @r0
        st      self_v1+1
        inc     0
        ld      @r0
        st      self_g
        ld      self_slot
        add     #ent_gen
        st      1
        ld      @r1
        st      self_gen
        ld      self_slot
        add     #ent_type
        st      1
        ld      @r1
        ret

; ACC = 1 when there is no self entity or it is still the same live entity
self_alive:
        ld      self_slot
        be      #$ff,sa_yes
        add     #ent_type
        st      1
        ld      @r1
        be      #$ff,sa_no
        ld      self_slot
        add     #ent_gen
        st      1
        ld      @r1
        bne     self_gen,sa_no
sa_yes:
        mov     #1,acc
        ret
sa_no:
        mov     #0,acc
        ret

self_store_checked:
        callf   self_alive
        bz      ssc_ret
        ld      self_slot
        be      #$ff,ssc_ret
        callf   rec_addr
        ld      self_x
        st      @r0
        inc     0
        ld      self_x+1
        st      @r0
        inc     0
        ld      self_y
        st      @r0
        inc     0
        ld      self_y+1
        st      @r0
        inc     0
        ld      self_v0
        st      @r0
        inc     0
        ld      self_v0+1
        st      @r0
        inc     0
        ld      self_v1
        st      @r0
        inc     0
        ld      self_v1+1
        st      @r0
        inc     0
        ld      self_g
        st      @r0
ssc_ret:
        ret

; after a nested spawn: ACC = 1 (self reloaded) or 0 (self is gone)
self_reload:
        callf   self_alive
        bz      srl_ret
        ld      self_slot
        be      #$ff,srl_one
        callf   self_load
srl_one:
        mov     #1,acc
srl_ret:
        ret

self_destroy:
        ld      self_slot
        add     #ent_type
        st      1
        mov     #$ff,@r1
        ret

; --------------------------------------------------------- entity pool
; ACC = type, ta = x, tb = y
ent_spawn:
        st      t4
        mov     #0,t6
        mov     #ent_type,1
es_find:
        ld      t6
        be      #NENT,es_ret
        ld      @r1
        be      #$ff,es_found
        inc     1
        inc     t6
        br      es_find
es_found:
        ld      t6
        add     #1
        st      t5
        ld      pool
        sub     t5
        bn      psw,7,es_pool_ok
        ld      t5
        st      pool
es_pool_ok:
        ld      t4
        st      @r1
        ld      t6
        add     #ent_gen
        st      1
        inc     @r1
        callf   clamp_x
        ld      t6
        callf   rec_addr
        ld      ta_lo
        st      @r0
        inc     0
        ld      ta_hi
        st      @r0
        inc     0
        ld      tb_lo
        st      ta_lo
        ld      tb_hi
        st      ta_hi
        callf   clamp_y
        ld      ta_lo
        st      @r0
        inc     0
        ld      ta_hi
        st      @r0
        inc     0
        mov     #5,t7
es_zero:
        mov     #0,@r0
        inc     0
        dbnz    t7,es_zero
        ld      t4
        bnz     es_novy
        mov     #0,pvy
es_novy:
        ld      depth
        be      #8,es_ret
        inc     depth
        ld      t6
        callf   run_create
        dec     depth
es_ret:
        ret

; ACC = type: free every entity of that type
destroy_type:
        st      t6
        mov     #ent_type,1
        mov     #0,t5
dt_loop:
        ld      t5
        be      pool,dt_ret
        ld      @r1
        bne     t6,dt_next
        mov     #$ff,@r1
dt_next:
        inc     1
        inc     t5
        br      dt_loop
dt_ret:
        ret

destroy_all:
        mov     #ent_type,1
        mov     #0,t5
da_loop:
        ld      t5
        be      pool,dt_ret
        mov     #$ff,@r1
        inc     1
        inc     t5
        br      da_loop

; free every entity except self, drop the tilemap
clear_scene:
        mov     #ent_type,1
        mov     #0,t5
cs_loop:
        ld      t5
        be      pool,cs_done
        be      self_slot,cs_next
        mov     #$ff,@r1
cs_next:
        inc     1
        inc     t5
        br      cs_loop
cs_done:
        mov     #0,tm_on
        mov     #0,level
        jmpf    update_tiled

; ACC = type -> ACC = 1 if any other live entity of that type is within 13 px
collide:
        st      t6
        mov     #0,t5
co_loop:
        ld      t5
        be      pool,co_no
        be      self_slot,co_next
        add     #ent_type
        st      1
        ld      @r1
        bne     t6,co_next
        ld      t5
        callf   rec_addr
        ld      self_x
        sub     @r0
        st      t0
        inc     0
        ld      self_x+1
        subc    @r0
        st      t1
        inc     0
        ld      t0
        add     #13
        st      t0
        ld      t1
        addc    #0
        bnz     co_next
        ld      t0
        sub     #27
        bn      psw,7,co_next
        ld      self_y
        sub     @r0
        st      t0
        inc     0
        ld      self_y+1
        subc    @r0
        st      t1
        ld      t0
        add     #13
        st      t0
        ld      t1
        addc    #0
        bnz     co_next
        ld      t0
        sub     #27
        bn      psw,7,co_next
        mov     #1,acc
        ret
co_next:
        inc     t5
        br      co_loop
co_no:
        mov     #0,acc
        ret

; -> ACC = player = first live entity of type 0 (or $FF)
find_player:
        mov     #ent_type,1
        mov     #0,t7
fp_loop:
        ld      t7
        be      pool,fp_none
        ld      @r1
        bz      fp_found
        inc     1
        inc     t7
        br      fp_loop
fp_found:
        ld      t7
        st      player
        ret
fp_none:
        mov     #$ff,player
        mov     #$ff,acc
        ret

; ------------------------------------------------------------- step frame
step_frame:
sf_trim:
        ld      pool
        bz      sf_trimmed
        add     #ent_type-1
        st      1
        ld      @r1
        bne     #$ff,sf_trimmed
        dec     pool
        br      sf_trim
sf_trimmed:
        callf   find_player
        ld      tiled
        bz      sf_events
        ld      player
        be      #$ff,sf_events
        callf   physics
sf_events:
        mov     #0,st_i
sf_loop:
        ld      st_i
        be      pool,sf_done
        add     #ent_type
        st      1
        ld      @r1
        be      #$ff,sf_next
        bne     #2,sf_run
        ; type 2 entities are updated by the platform physics
        ld      tiled
        bz      sf_run
        ld      tm_on
        bz      sf_run
        ld      player
        be      #$ff,sf_run
        add     #ent_type
        st      1
        ld      @r1
        bnz     sf_run
        br      sf_next
sf_run:
        ld      st_i
        callf   run_update
sf_next:
        inc     st_i
        br      sf_loop
sf_done:
        ret

; ---------------------------------------------------------- platform physics
; Player = type 0: walk 2 px, jump -10, gravity 1, land on solid 16x16 cells.
; Type 1 entities patrol, type 2 entities run their update event.
physics:
        ld      player
        callf   rec_addr
        ld      @r0
        st      t0
        inc     0
        ld      @r0
        st      t1                      ; t0:t1 = x
        bn      keys,0,ph_noleft
        ld      t0
        sub     #2
        st      t0
        ld      t1
        subc    #0
        st      t1
ph_noleft:
        bn      keys,1,ph_noright
        ld      t0
        add     #2
        st      t0
        ld      t1
        addc    #0
        st      t1
ph_noright:
        ; clamp 8..632 (signed)
        ld      t1
        xor     #$80
        st      t4
        ld      t0
        sub     #8
        ld      t4
        subc    #$80
        bn      psw,7,ph_xmin
        mov     #8,t0
        mov     #0,t1
ph_xmin:
        ld      t1
        xor     #$80
        st      t4
        mov     #lo(632),acc
        sub     t0
        mov     #$80^hi(632),acc
        subc    t4
        bn      psw,7,ph_xmax
        mov     #lo(632),t0
        mov     #hi(632),t1
ph_xmax:
        ld      player
        callf   rec_addr
        ld      t0
        st      @r0
        inc     0
        ld      t1
        st      @r0
        inc     0                       ; R0 -> y
        ; jump: pressed FIRE and solid(x, y + 9)
        bn      pressed,4,ph_nojump
        ld      t0
        st      ta_lo
        ld      t1
        st      ta_hi
        ld      @r0
        add     #9
        st      tb_lo
        inc     0
        ld      @r0
        addc    #0
        st      tb_hi
        callf   solid_at
        bz      ph_nojump
        mov     #$f6,pvy
ph_nojump:
        ld      pvy
        xor     #$80
        sub     #$88
        bn      psw,7,ph_novy
        inc     pvy
ph_novy:
        ; t2:t3 = y + vy
        ld      player
        callf   rec_addr
        add     #2
        st      0
        mov     #0,t4
        bn      pvy,7,ph_vpos
        mov     #$ff,t4
ph_vpos:
        ld      @r0
        add     pvy
        st      t2
        inc     0
        ld      @r0
        addc    t4
        st      t3
        bp      pvy,7,ph_nofloor
        ld      t2
        add     #8
        st      tb_lo
        ld      t3
        addc    #0
        st      tb_hi
        ld      t0
        sub     #4
        st      ta_lo
        ld      t1
        subc    #0
        st      ta_hi
        callf   solid_at
        bnz     ph_land
        ld      t0
        add     #4
        st      ta_lo
        ld      t1
        addc    #0
        st      ta_hi
        callf   solid_at
        bz      ph_nofloor
ph_land:
        ld      tb_lo
        and     #$f0
        sub     #8
        st      t2
        ld      tb_hi
        subc    #0
        st      t3
        mov     #0,pvy
ph_nofloor:
        ld      player
        callf   rec_addr
        add     #2
        st      0
        ld      t2
        st      @r0
        inc     0
        ld      t3
        st      @r0
        ; fell below the world: back to the start
        ld      t3
        xor     #$80
        st      t4
        mov     #240,acc
        sub     t2
        mov     #$80,acc
        subc    t4
        bn      psw,7,ph_noreset
        ld      player
        callf   rec_addr
        mov     #32,@r0
        inc     0
        mov     #0,@r0
        inc     0
        mov     #200,@r0
        inc     0
        mov     #0,@r0
        mov     #0,pvy
ph_noreset:
        ld      player
        callf   rec_addr
        ld      @r0
        sub     #lo(632)
        inc     0
        ld      @r0
        subc    #hi(632)
        bp      psw,7,ph_nolevel
        callf   change_level
ph_nolevel:
        mov     #0,ph_i
ph_loop:
        ld      ph_i
        be      pool,ph_done
        be      player,ph_next
        add     #ent_type
        st      1
        ld      @r1
        be      #1,ph_enemy
        be      #2,ph_gem
        br      ph_next
ph_gem:
        ld      ph_i
        callf   run_update
        br      ph_next
ph_enemy:
        ld      ph_i
        callf   rec_addr
        add     #4
        st      0
        ld      @r0
        st      t0
        inc     0
        ld      @r0
        st      t1
        ld      t0
        or      t1
        bnz     ph_hasv
        mov     #1,t0
        mov     #0,@r0
        dec     0
        mov     #1,@r0
ph_hasv:
        ld      ph_i
        callf   rec_addr
        ld      @r0
        add     t0
        st      @r0
        st      t2
        inc     0
        ld      @r0
        addc    t1
        st      @r0
        st      t3
        ; x < 48 -> v0 = 1
        ld      t3
        xor     #$80
        st      t4
        ld      t2
        sub     #48
        ld      t4
        subc    #$80
        bn      psw,7,ph_e1
        ld      ph_i
        callf   rec_addr
        add     #4
        st      0
        mov     #1,@r0
        inc     0
        mov     #0,@r0
ph_e1:
        ; x > 600 -> v0 = -1
        mov     #lo(600),acc
        sub     t2
        mov     #$80^hi(600),acc
        subc    t4
        bn      psw,7,ph_next
        ld      ph_i
        callf   rec_addr
        add     #4
        st      0
        mov     #$ff,@r0
        inc     0
        mov     #$ff,@r0
ph_next:
        inc     ph_i
        br      ph_loop
ph_done:
        ret

; built-in right-edge transition (reduced): next map, player back to 32,200
change_level:
        inc     level
        ld      level
        sub     #MAP_COUNT
        bp      psw,7,cl_lvl_ok
        mov     #0,level
cl_lvl_ok:
        ld      player
        callf   rec_addr
        mov     #32,@r0
        inc     0
        mov     #0,@r0
        inc     0
        mov     #200,@r0
        inc     0
        mov     #0,@r0
        mov     #0,pvy
        jmpf    update_tiled

; ta = x, tb = y (world pixels) -> ACC = 1 if the 16x16 cell is solid
; uses t4..t7, keeps ta/tb/t0..t3
solid_at:
        ld      ta_hi
        bp      acc,7,so_one
        ld      ta_lo
        sub     #$80
        ld      ta_hi
        subc    #2
        bn      psw,7,so_one            ; x >= 640
        ld      tb_hi
        bp      acc,7,so_zero           ; y < 0
        bnz     so_one
        ld      tb_lo
        sub     #240
        bn      psw,7,so_one            ; y >= 240
        ld      tb_lo
        ror
        ror
        ror
        ror
        and     #$0f
        st      t4                      ; row
        ld      ta_lo
        ror
        ror
        ror
        ror
        and     #$0f
        st      t5
        ld      ta_hi
        rol
        rol
        rol
        rol
        and     #$f0
        or      t5
        st      t5                      ; column
        ld      t4
        rol
        rol
        add     t4
        st      t6                      ; row * 5
        ld      t5
        ror
        ror
        ror
        and     #$1f
        add     t6
        st      t6
        mov     #lo(solid_ptrs),trl
        mov     #hi(solid_ptrs),trh
        ld      level
        rol
        st      t7
        ldc
        st      t4
        ld      t7
        add     #1
        ldc
        st      trh
        ld      t4
        st      trl
        ld      t6
        ldc
        st      t6
        mov     #lo(bit_tab),trl
        mov     #hi(bit_tab),trh
        ld      t5
        and     #7
        ldc
        and     t6
        bz      so_zero
so_one:
        mov     #1,acc
        ret
so_zero:
        mov     #0,acc
        ret

; -------------------------------------------------------------- text queue
; work RAM $00..TQ_SIZE-1 holds 6-byte blit entries: y, column, width,
; height, ROM pointer (lo, hi).  -> ACC = 1 and VRMAD at the new entry
tq_room:
        ld      tq_pos
        sub     #TQ_SIZE-5
        bp      psw,7,tq_ok
        mov     #0,acc
        ret
tq_ok:
        ld      tq_pos
        st      vrmad1
        mov     #0,vrmad2
        add     #6
        st      tq_pos
        mov     #1,acc
        ret

; TR = 6-byte ROM entry (pre-rendered text stamp)
tq_rom:
        callf   tq_room
        bz      tqr_ret
        mov     #0,acc
        ldc
        st      vtrbf
        mov     #1,acc
        ldc
        st      vtrbf
        mov     #2,acc
        ldc
        st      vtrbf
        mov     #3,acc
        ldc
        st      vtrbf
        mov     #4,acc
        ldc
        st      vtrbf
        mov     #5,acc
        ldc
        st      vtrbf
tqr_ret:
        ret

; tb = x, t0:t1 = y -> ACC = 1 if 0 <= x < 48 and 0 <= y < 32
txt_pos:
        ld      tb_hi
        bnz     tp_no
        ld      tb_lo
        sub     #48
        bn      psw,7,tp_no
        ld      t1
        bnz     tp_no
        ld      t0
        sub     #32
        bn      psw,7,tp_no
        mov     #1,acc
        ret
tp_no:
        mov     #0,acc
        ret

; ACC = glyph, tb_lo = x, t0 = y: queue one 4x6 character cell, x += 4
put_glyph:
        st      t5
        ld      tb_lo
        sub     #48
        bn      psw,7,pg_ret
        callf   tq_room
        bz      pg_ret
        ld      t0
        st      vtrbf
        ld      tb_lo
        ror
        ror
        ror
        and     #$1f
        st      vtrbf
        mov     #2,vtrbf
        mov     #6,vtrbf
        ld      t5
        rol
        rol
        rol
        and     #$f8
        st      t6
        ld      tb_lo
        and     #7
        or      t6
        st      c
        ld      t5
        ror
        ror
        ror
        ror
        ror
        and     #$07
        mov     #24,b
        mul
        st      t6
        ld      c
        add     #lo(glyph_blocks)
        st      vtrbf
        ld      t6
        addc    #hi(glyph_blocks)
        st      vtrbf
        ld      tb_lo
        add     #4
        st      tb_lo
pg_ret:
        ret

; ta = value, tb = x, t0:t1 = y
draw_int:
        callf   txt_pos
        bz      di_ret
        mov     #0,t4
        bn      ta_hi,7,di_pos
        mov     #GLYPH_MINUS,acc
        callf   put_glyph
        ld      ta_lo
        xor     #$ff
        add     #1
        st      ta_lo
        ld      ta_hi
        xor     #$ff
        addc    #0
        st      ta_hi
di_pos:
        ld      ta_lo
        st      c
        mov     #10,b
        ld      ta_hi
        div
        st      ta_hi
        ld      c
        st      ta_lo
        push    b
        inc     t4
        ld      ta_lo
        or      ta_hi
        bnz     di_pos
di_out:
        pop     acc
        callf   put_glyph
        dbnz    t4,di_out
di_ret:
        ret

; ACC = text id, tb = x, t0:t1 = y (dynamic position)
draw_str:
        st      t4
        callf   txt_pos
        bz      ds_ret
        mov     #lo(text_ptrs),trl
        mov     #hi(text_ptrs),trh
        ld      t4
        rol
        st      t4
        ldc
        st      t2
        ld      t4
        add     #1
        ldc
        st      t3
        mov     #0,t4
ds_loop:
        ld      t2
        st      trl
        ld      t3
        st      trh
        ld      t4
        ldc
        be      #$ff,ds_ret
        callf   put_glyph
        inc     t4
        br      ds_loop
ds_ret:
        ret

; ------------------------------------------------------------------ audio
; note tables: (T1 reload, ticks) pairs, a zero tick count ends the table
mus_load:
        ld      mus_lo
        st      trl
        ld      mus_hi
        st      trh
        mov     #1,acc
        ldc
        bnz     ml_ok
        ld      mus_s_lo
        st      mus_lo
        st      trl
        ld      mus_s_hi
        st      mus_hi
        st      trh
        mov     #1,acc
        ldc
ml_ok:
        st      mus_left
        mov     #0,acc
        ldc
        st      mus_per
        ret

sfx_load:
        ld      sfx_lo
        st      trl
        ld      sfx_hi
        st      trh
        mov     #1,acc
        ldc
        bnz     sl_ok
        mov     #0,sfx_on
        ret
sl_ok:
        st      sfx_left
        mov     #0,acc
        ldc
        st      sfx_per
        ret

; TR = note table, ACC = asset id
play_music:
        st      t4
        ld      mus_on
        bnz     pm_ret
        ld      t4
        st      mus_id
        mov     #1,mus_on
        ld      trl
        st      mus_lo
        st      mus_s_lo
        ld      trh
        st      mus_hi
        st      mus_s_hi
        callf   mus_load
        jmpf    tone_apply
pm_ret:
        ret

play_sfx:
        mov     #1,sfx_on
        ld      trl
        st      sfx_lo
        ld      trh
        st      sfx_hi
        callf   sfx_load
        jmpf    tone_apply

stop_music:
        mov     #0,mus_on
        jmpf    tone_apply

stop_sfx:
        mov     #0,sfx_on
        jmpf    tone_apply

audio_tick:
        mov     #0,t0
        ld      mus_on
        bz      at_sfx
        dec     mus_left
        ld      mus_left
        bnz     at_sfx
        ld      mus_lo
        add     #2
        st      mus_lo
        ld      mus_hi
        addc    #0
        st      mus_hi
        callf   mus_load
        mov     #1,t0
at_sfx:
        ld      sfx_on
        bz      at_apply
        dec     sfx_left
        ld      sfx_left
        bnz     at_apply
        ld      sfx_lo
        add     #2
        st      sfx_lo
        ld      sfx_hi
        addc    #0
        st      sfx_hi
        callf   sfx_load
        mov     #1,t0
at_apply:
        ld      t0
        bz      at_ret
        jmpf    tone_apply
at_ret:
        ret

; effects take priority over music; reload 0 is a rest
tone_apply:
        ld      sfx_on
        bz      ta_mus
        ld      sfx_per
        br      ta_set
ta_mus:
        ld      mus_on
        bz      ta_off
        ld      mus_per
ta_set:
        bz      ta_off
        st      t1lr
        ror
        and     #$7f
        or      #$80
        st      t1lc
        mov     #$50,t1cnt              ; T1L running, compare load enabled
        ret
ta_off:
        mov     #0,t1cnt
        ret

; ------------------------------------------------------------------- fade
fade_tick:
        ld      fade_cnt
        bz      ft_ret
        dec     fade_cnt
        ld      fade_cnt
        bnz     ft_ret
        ld      fade_lvl
        be      fade_tgt,ft_done
        bp      psw,7,ft_up
        dec     fade_lvl
        br      ft_chk
ft_up:
        inc     fade_lvl
ft_chk:
        ld      fade_lvl
        be      fade_tgt,ft_done
        ld      fade_dly
        st      fade_cnt
ft_ret:
        ret
ft_done:
        mov     #0,fade_cnt
        ret

; -------------------------------------------------------------- end frame
end_frame:
        bp      t0con,1,ef_late
ef_wait:
        bn      t0con,1,ef_wait
        br      ef_sync
ef_late:
        mov     #0,t0con                ; re-phase the frame timer after a late frame
        mov     #$40,t0con
        inc     late_lo
        ld      late_lo
        bnz     ef_sync
        inc     late_hi
ef_sync:
        clr1    t0con,1
        inc     frames_lo
        ld      frames_lo
        bnz     ef_count
        inc     frames_hi
ef_count:
        callf   fade_tick
        callf   audio_tick
        ld      p3
        xor     #$ff
        st      t0
        bp      t0,6,ef_quit            ; MODE: back to the VMU menu
        and     #$3f
        st      t0
        mov     #lo(key_tab),trl
        mov     #hi(key_tab),trh
        ld      t0
        ldc
        st      t1
        ld      keys
        xor     #$ff
        and     t1
        st      pressed
        ld      t1
        st      keys
        mov     #0,tq_pos
        ret
ef_quit:
        mov     #0,t1cnt
        jmpf    goodbye

; ------------------------------------------------------------ render frame
render_frame:
        mov     #0,scroll_lo
        mov     #0,scroll_hi
        ld      tiled
        bz      rf_noscroll
        ld      player
        be      #$ff,rf_find
        add     #ent_type
        st      1
        ld      @r1
        bz      rf_havep
rf_find:
        callf   find_player
rf_havep:
        ld      player
        be      #$ff,rf_noscroll
        callf   rec_addr
        ld      @r0
        sub     #24
        st      scroll_lo
        inc     0
        ld      @r0
        subc    #0
        st      scroll_hi
        bn      scroll_hi,7,rf_s1
        mov     #0,scroll_lo
        mov     #0,scroll_hi
rf_s1:
        mov     #lo(592),acc
        sub     scroll_lo
        mov     #hi(592),acc
        subc    scroll_hi
        bn      psw,7,rf_noscroll
        mov     #lo(592),scroll_lo
        mov     #hi(592),scroll_hi
rf_noscroll:
        callf   build_sprites
        callf   bg_prepare
        ; fade masks for the four row phases
        mov     #lo(fade_tab),trl
        mov     #hi(fade_tab),trh
        ld      fade_lvl
        rol
        rol
        st      t0
        ldc
        st      fm0
        ld      t0
        add     #1
        ldc
        st      fm1
        ld      t0
        add     #2
        ldc
        st      fm2
        ld      t0
        add     #3
        ldc
        st      fm3
        mov     #0,band_y0
        callf   band_render
        mov     #8,band_y0
        callf   band_render
        mov     #16,band_y0
        callf   band_render
        mov     #24,band_y0
        jmpf    band_render

band_render:
        callf   bg_band
        mov     #SQ_BASE,vrmad1
        mov     #0,vrmad2
        ld      sq_end
        callf   blit_list
        mov     #0,vrmad1
        ld      tq_pos
        callf   blit_list
        jmpf    band_copy

; sprite list: one 6-byte entry per visible entity, built once per frame
build_sprites:
        mov     #SQ_BASE,vrmad1
        mov     #0,vrmad2
        mov     #SQ_BASE,sq_end
        mov     #0,bs_i
bs_loop:
        ld      bs_i
        be      pool,bs_ret
        add     #ent_type
        st      1
        ld      @r1
        be      #$ff,bs_next
        ld      sq_end
        be      #SQ_END,bs_ret
        ld      bs_i
        callf   rec_addr
        add     #8
        st      1
        ld      @r1
        and     #$7f
        st      t0                      ; graph
        bz      bs_next
        sub     #SPR_MAX+1
        bn      psw,7,bs_next
        mov     #lo(spr_tab),trl
        mov     #hi(spr_tab),trh
        ld      t0
        rol
        rol
        st      t0                      ; graph * 4: ptr lo, ptr hi, top row, rows
        ldc
        st      t2
        ld      t0
        add     #1
        ldc
        st      t3
        ld      t2
        or      t3
        bz      bs_next
        ld      @r1
        rol
        and     #1
        st      t4                      ; flip
        ; sx = x - scroll - 8
        ld      @r0
        sub     scroll_lo
        st      t5
        inc     0
        ld      @r0
        subc    scroll_hi
        st      t6
        inc     0
        ld      t5
        sub     #8
        st      t5
        ld      t6
        subc    #0
        st      t6
        ld      t5
        add     #15
        st      t7
        ld      t6
        addc    #0
        bnz     bs_next
        ld      t7
        sub     #63
        bn      psw,7,bs_next           ; visible when -15 <= sx <= 47
        ld      t5
        add     #16
        ror
        ror
        ror
        and     #$1f
        sub     #2
        st      t6                      ; column -2..5
        ; sy = y - (tiled ? CAM_Y : 0) - 8
        ld      tiled
        bz      bs_y0
        mov     #CAM_Y+8,t7
        br      bs_y1
bs_y0:
        mov     #8,t7
bs_y1:
        ld      @r0
        sub     t7
        st      t7
        inc     0
        ld      @r0
        subc    #0
        st      t1
        ld      t7
        add     #15
        st      c
        ld      t1
        addc    #0
        bnz     bs_next
        ld      c
        sub     #47
        bn      psw,7,bs_next           ; visible when -15 <= sy <= 31
        ld      t0
        add     #2
        ldc
        add     t7
        st      vtrbf                   ; first opaque row
        ld      t6
        st      vtrbf
        mov     #3,vtrbf
        ld      t0
        add     #3
        ldc
        st      vtrbf                   ; opaque rows
        ; block = base + (flip * 8 + (sx & 7)) * 96
        ld      t4
        rol
        rol
        rol
        st      t1
        ld      t5
        and     #7
        or      t1
        st      c
        mov     #96,b
        mov     #0,acc
        mul
        st      t1
        ld      c
        add     t2
        st      vtrbf
        ld      t1
        addc    t3
        st      vtrbf
        ld      sq_end
        add     #6
        st      sq_end
bs_next:
        inc     bs_i
        br      bs_loop
bs_ret:
        ret

; ACC = end offset of the list, VRMAD1 = first entry
blit_list:
        st      bl_end
bl_next:
        ld      vrmad1
        be      bl_end,bl_ret
        ld      vtrbf
        st      bl_sy
        ld      vtrbf
        st      bl_col
        ld      vtrbf
        st      bl_w
        ld      vtrbf
        st      bl_h
        ld      vtrbf
        st      trl
        ld      vtrbf
        st      trh
        ; biased (+128) rows: t0 = sy, t1 = band top; reject entries outside the band
        ld      bl_sy
        xor     #$80
        st      t0
        ld      band_y0
        add     #$88
        st      t4
        ld      t0
        sub     t4
        bn      psw,7,bl_next
        ld      band_y0
        add     #$80
        st      t1
        ld      t0
        add     bl_h
        st      t3
        ld      t1
        sub     t3
        bn      psw,7,bl_next
        ld      t0
        sub     t1
        bp      psw,7,bl_s_band
        ld      t0
        br      bl_s_set
bl_s_band:
        ld      t1
bl_s_set:
        st      t2                      ; first row
        ld      t0
        add     bl_h
        st      t3
        ld      t1
        add     #8
        st      t4
        ld      t3
        sub     t4
        bp      psw,7,bl_e_set
        ld      t4
        st      t3
bl_e_set:
        ld      t3
        sub     t2
        bp      psw,7,bl_next
        bz      bl_next
        st      bl_cnt
        ld      t2
        sub     t0
        st      c
        ld      bl_w
        rol
        st      b
        mov     #0,acc
        mul
        ld      c
        st      bl_ix                   ; source row * 2 * width
        ld      t2
        sub     t1
        rol
        rol
        rol
        add     bl_col
        add     #band+2
        st      1
        ld      bl_w
        be      #3,bl_row3
        bne     #2,bl_row
bl_row2:
        ld      bl_ix
        ldc
        and     @r1
        st      t5
        ld      bl_ix
        add     #2
        ldc
        or      t5
        st      @r1
        inc     1
        ld      bl_ix
        add     #1
        ldc
        and     @r1
        st      t5
        ld      bl_ix
        add     #3
        ldc
        or      t5
        st      @r1
        ld      bl_ix
        add     #4
        st      bl_ix
        ld      1
        add     #7
        st      1
        dbnz    bl_cnt,bl_row2
        br      bl_next
bl_row3:
        ld      bl_ix
        ldc
        and     @r1
        st      t5
        ld      bl_ix
        add     #3
        ldc
        or      t5
        st      @r1
        inc     1
        ld      bl_ix
        add     #1
        ldc
        and     @r1
        st      t5
        ld      bl_ix
        add     #4
        ldc
        or      t5
        st      @r1
        inc     1
        ld      bl_ix
        add     #2
        ldc
        and     @r1
        st      t5
        ld      bl_ix
        add     #5
        ldc
        or      t5
        st      @r1
        ld      bl_ix
        add     #6
        st      bl_ix
        ld      1
        add     #6
        st      1
        dbnz    bl_cnt,bl_row3
        br      bl_next
bl_row:
        ld      bl_w
        st      bl_k
bl_byte:
        ld      bl_ix
        ldc
        and     @r1
        st      t5
        ld      bl_ix
        add     bl_w
        ldc
        or      t5
        st      @r1
        inc     1
        inc     bl_ix
        dbnz    bl_k,bl_byte
        ld      bl_ix
        add     bl_w
        st      bl_ix
        ld      1
        add     #8
        sub     bl_w
        st      1
        dbnz    bl_cnt,bl_row
        br      bl_next
bl_ret:
        ret

bg_prepare:
        ld      tiled
        bz      bp_ret
        ld      scroll_lo
        and     #7
        st      bg_shift
        ld      scroll_lo
        ror
        ror
        ror
        and     #$1f
        st      bg_col
        ld      scroll_hi
        ror
        ror
        ror
        and     #$e0
        or      bg_col
        st      bg_col
        mov     #lo(plane_ptrs),trl
        mov     #hi(plane_ptrs),trh
        ld      bg_shift
        rol
        st      t0
        ldc
        st      bg_pl_lo
        ld      t0
        add     #1
        ldc
        st      bg_pl_hi
bp_ret:
        ret

; tile indices of the band: t0..t6 (pre-doubled), TR = planes of the shift
bg_fetch:
        mov     #lo(map_ptrs),trl
        mov     #hi(map_ptrs),trh
        ld      level
        rol
        rol
        st      t0
        ld      band_y0
        ror
        ror
        ror
        and     #3
        add     t0
        rol
        st      t0
        ldc
        st      t1
        ld      t0
        add     #1
        ldc
        st      trh
        ld      t1
        add     bg_col
        st      trl
        ld      trh
        addc    #0
        st      trh
        mov     #0,acc
        ldc
        st      t0
        mov     #1,acc
        ldc
        st      t1
        mov     #2,acc
        ldc
        st      t2
        mov     #3,acc
        ldc
        st      t3
        mov     #4,acc
        ldc
        st      t4
        mov     #5,acc
        ldc
        st      t5
        mov     #6,acc
        ldc
        st      t6
        ; right-hand halves sit one byte after the left-hand ones
        ld      t1
        add     #1
        st      bgu1
        ld      t2
        add     #1
        st      bgu2
        ld      t3
        add     #1
        st      bgu3
        ld      t4
        add     #1
        st      bgu4
        ld      t5
        add     #1
        st      bgu5
        ld      t6
        add     #1
        st      bgu6
        ld      bg_pl_lo
        st      trl
        ld      bg_pl_hi
        st      trh
        ret
