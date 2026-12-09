Macondo Nano console examples
=============================

These four small games demonstrate the new Macondo Nano console ports:

  nano_catch    shared demo; the same .maco source targets all three ports
  vector_rocks  shooter (Vectrex and Intellivision; too many entity types for
                the two-slot Atari 2600 runtime)
  vcs_brick     bat-and-ball (Atari 2600-focused)
  intv_lander   gravity/thrust lander (Intellivision-focused)

The Vectrex versions draw vector shapes and print their own title, controls
and score. The Atari 2600 and Intellivision kernels draw primitive
playfield/card shapes; the Intellivision renderer also draws text and decimal
values, so its demos explain themselves in-game. No external sprite or sound
assets are required.

Build (Vectrex, validated):
  macoc --port vectrex examples/other/nano_catch/main.maco  build/nano_catch.vec
  macoc --port vectrex examples/other/vector_rocks/main.maco build/vector_rocks.vec
  macoc --port vectrex examples/other/vcs_brick/main.maco   build/vcs_brick.vec
  macoc --port vectrex examples/other/intv_lander/main.maco build/intv_lander.vec

The same sources compile for the other two Nano targets:
  macoc --port intv     examples/other/nano_catch/main.maco build/nano_catch.int
  macoc --port atari2600 examples/other/nano_catch/main.maco build/nano_catch.a26

Port status
-----------
* Vectrex: complete and validated with the bundled vecx libretro core.
  The kernel is an original 6809 P-code interpreter plus a vector kernel
  (no BIOS ROM code is included; only documented BIOS entry points are used).
* Atari 2600: the original 6502 interpreter and TIA playfield kernel are
  implemented and a 4 KiB cartridge is produced. Stella boots it, renders
  entities, runs create/update programs, reads the joystick directions and the
  joystick fire line (INPT4), and plays a short TIA beep for PLAY_SOUND.
  nano_catch, vcs_brick and intv_lander render and play on the 2600;
  vector_rocks uses three entity types and is rejected by the two-slot
  2600 runtime. The runtime also keeps its eight-register and four-variable
  limits.
* Intellivision: the original CP1610 P-code interpreter + STIC kernel runs.
  freeintv (with exec.bin/grom.bin) boots the 4 KiB cartridge, takes over the
  EXEC title and executes the P-code. The hand controller is read directly
  from $01FE/$01FF (disc plus action buttons), so the games are playable
  rather than attract-only. The kernel supports four entity slots, all six
  properties, collision/destroy/random operations, DRAW_TEXT/DRAW_VAR on the
  STIC backtab and a PSG beep for PLAY_SOUND. All four demos build; nano_catch,
  vcs_brick, intv_lander and vector_rocks run, and vector_rocks scores.
* The compiler accepts whitespace around spawn offsets, so both
  `spawn(Bullet, x, y-14)` and `spawn(Bullet, x, y - 14)` mean the same thing.

Controls
--------
  LEFT / RIGHT  move the catcher, ship or bat
  FIRE          start, shoot, or thrust (lander)
  ENTER         alternate start button on the Vectrex
  Intellivision disc + action buttons map to the same directions and FIRE.

nano_catch
  Catch the falling dots. Each catch scores a point; a missed dot costs a
  life. Three misses end the game. The title lists the controls.

vector_rocks
  Move the ship and shoot the falling rock before it reaches you. A rock
  that lands costs a life.

vcs_brick
  Move the bat, bounce the ball and hit the moving target. A missed ball
  costs a life. On the 2600 the attract mode uses the TIA playfield and the
  joystick fire button starts and scores; the full explanation lives here and
  in the title screen on the other ports.

intv_lander
  Hold FIRE to thrust against gravity. Land softly on the square pad; a
  hard touchdown crashes the lander.

Emulators
---------
The repository includes libretro cores under .toolchain/console-ports:
  vecx      Vectrex (no external BIOS required)
  stella    Atari 2600
  freeintv  Intellivision (requires user-supplied exec.bin and grom.bin)
Use tools/run_libretro_frame.py to boot a ROM headlessly and capture a frame.

Nano instruction subset
-----------------------
The demos use only: LOADI, MOV, ADD, SUB, ADDI, SUBI, GET_PROP, SET_PROP,
KEY_DOWN, KEY_PRESSED, CMP_LT/GT/EQ/NE/LE/GE, JMP, JMP_FALSE, SPAWN, DESTROY,
COLLISION, PLAY_SOUND, DRAW_TEXT, SET_POSITION, LOAD_VAR, STORE_VAR, DRAW_VAR,
MOVE_LEFT/RIGHT/BY_V0, RANDOM_PROP, RANDOM_SEED, DESTROY_ENTITIES, DESTROY_ALL,
CLEAR_SCENE, CALL and DRAW_SPRITE. Anything outside the subset is rejected at
build time, so a game never silently changes meaning on a console.
