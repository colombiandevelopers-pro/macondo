# Macondo Chess

Chess game written in `.maco` modules, with human vs human, human vs CPU,
CPU vs CPU and an eight-player national championship knockout tournament.
There are ten rival profiles, expressive portraits, backgrounds, standings
and victory quotes. Tournament pairings that do not include the player are
**simulated randomly**; they are not engine games.

## Controls

- Menu: up/down change the mode; left changes the color; right changes the
  CPU depth between 1 and 4; START/ENTER continues.
- Tournament: left/right choose a rival; fire/space changes their expression;
  START/ENTER confirms. Each profile uses its preset depth.
- Board: the arrow keys move the cursor. Fire/space selects the piece, then
  the destination, and finally confirms. Green marks a legal move; red marks
  an illegal one. Pointing at another own piece changes the selection.
  START/ENTER returns to the menu. `THINKING` is shown during the CPU turn and
  `CHECKING` while checking the end of a game.
- After a tournament game, START shows the standings and START advances
  through the remaining rounds up to the final screen, even if the player has
  been eliminated. A drawn game is replayed.

## Engine and limits

The CPU uses a 0x88 board, positional tables, negamax with alpha-beta pruning
and quiescence search up to four additional levels. The search is spread
across frames and the visible board stays stable while it thinks. Higher
depths can take **a long time**: in a desktop test, the initial position at
depth 4 needed about 2600 frames; on PS1 it can be slower. START abandons the
game. No Elo rating is guaranteed. Positional tables and the stack live in VM
memory, so this version does not match the 170-byte budget proposed for
NES/GB.

Check, mate, stalemate, castling and en passant are validated. Promotion is
automatic to queen, as in the original code. Threefold repetition is detected
by comparing the full position, including turn, castling rights and legal en
passant capture. Common insufficient-material cases are also recognized
(bare kings, a single bishop/knight or only same-colored bishops); other rare
dead positions are not analyzed. The 50-move and repetition draws are applied
automatically without requiring a claim. The quiescence limit can affect the
evaluation of extreme tactical positions.

The PS1 and Dreamcast native AOT exports are compiled with their SDKs; host
tests verify rules and search. In nullDC the menu and the initial chess board
are visible, and `platform8bitcolor` reaches the game with HUD and terrain.
The complete chess game has not been validated on hardware; PS1 has not been
tested in DuckStation or on a physical console either. Both ports remain
experimental.

## Building

From the project root, on Windows:

```powershell
python tools/chess/build_desktop.py
.\build\chess-prototype.exe
```

The script rebuilds the compiler and the VM in `build` without replacing the
original binaries at the root, packages the resources and copies `raylib.dll`
next to the executable. For PS1, after building the desktop compiler:

```powershell
.\build\macoc-expanded.exe --port ps1 examples\hard\chess\main.maco build\chess-prototype-ps1.cue
```

Distribute the `.cue` and its `.bin` together. The generators and the C
reference engine for the tests are in `tools/chess`, outside the game
directory; they are not linked into the game. The scripts in that directory
regenerate resources, profiles, workers and positional tables. Sprite IDs are
in `constants.maco`; pieces, portraits and quotes use contiguous ranges, so
changing their values requires keeping that layout.

## Tests

```powershell
.\build\macoc-expanded.exe tools\test_chess_rules.maco build\test-chess-rules.pcode
.\build\macoc-expanded.exe tools\test_chess_status.maco build\test-chess-status.pcode
.\build\macoc-expanded.exe tools\test_chess_draws.maco build\test-chess-draws.pcode
.\build\macoc-expanded.exe tools\test_chess_search.maco build\test-chess-search.pcode
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_rules.c tools\chess\chess.c src\vm\vm.c -o build\test-chess-rules.exe
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_status.c tools\chess\chess.c src\vm\vm.c -o build\test-chess-status.exe
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_draws.c src\vm\vm.c -o build\test-chess-draws.exe
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_DISABLE_PERSISTENCE -DMACONDO_TEST_EVENT_BUDGET tools\test_chess_search.c tools\chess\chess.c src\vm\vm.c -o build\test-chess-search.exe
.\build\test-chess-rules.exe .\build\test-chess-rules.pcode
.\build\test-chess-status.exe .\build\test-chess-status.pcode
.\build\test-chess-draws.exe .\build\test-chess-draws.pcode
.\build\test-chess-search.exe .\build\test-chess-search.pcode
```

To exercise the PS1 P-code on the host, without emulating graphics or hardware:

```powershell
.\build\macoc-expanded.exe --port ps1 examples\hard\chess\main.maco build\chess-ps1-test.pcode
& .\.toolchain\mingw\mingw64\bin\gcc.exe -O2 -Wall -Wextra -Werror -std=c99 -DMACONDO_PS1 -DMACONDO_TEST_EVENT_BUDGET -include stdio.h tools\test_maco_arrays.c src\vm\vm.c -o build\test-chess-ps1vm.exe
.\build\test-chess-ps1vm.exe .\build\chess-ps1-test.pcode chess
.\build\test-chess-ps1vm.exe .\build\chess-ps1-test.pcode cpu-depth2
.\build\test-chess-ps1vm.exe .\build\chess-ps1-test.pcode tournament
```

The tests compare MACO moves with the C reference engine in eleven positions,
covering endgames, repetitions, tactics and board restoration. They also
exercise game modes and the tournament bracket with `tools/test_maco_arrays.c`.
They do not replace a full play-through test. The language extension is
documented in `src/compiler/LANGUAGE_EXTENSIONS.md`.
