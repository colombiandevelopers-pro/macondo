# Macondo IDE

A minimal, English-language PySide6 IDE for Macondo Game Engine scripts and resources. The application source, configuration, documentation, tests, build files and Windows distribution live in this directory.

![Macondo IDE workspace](docs/workspace.png)

## Start on Windows

**Packaged application:** double-click `run.bat` or `dist/MacondoIDE/MacondoIDE.exe`. Keep the entire `dist/MacondoIDE` directory together: the executable needs its `_internal` runtime folder. Python is not required for the packaged application.

**From source:** run `setup.bat`, then `run.bat`. The launcher uses the packaged build when it is newer than the IDE sources; if you edited the IDE, it runs `main.py` from the virtual environment so the changes are visible immediately. To explicitly run the latest source:

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe main.py ..\examples\platform\platform_game.maco
.\.venv\Scripts\python.exe main.py ..\examples\platform
```

The setup script uses Python 3.13. Install that interpreter with `py install 3.13` when using Python Install Manager. PySide6/PyInstaller must support the interpreter you select; the project's initially installed Python 3.15 is not used by this build.

## Linux / macOS (source)

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Select native `macoc` and `macorun` executables in **Macondo > Settings**. The checked-in configuration is for Windows. Packaging is host-native: `python build.py` does not cross-compile an application for another OS. Linux/macOS source operation has not been tested on this Windows machine.

## Workspace

- **File > Open File** supports multiple selections. **Open Directory** changes the Explorer root without closing existing tabs. Opening an outside file from the file dialog adopts its containing directory so the Explorer remains useful.
- The Explorer always includes both folders and files. Double-click a file to open it. Right-click for directory navigation, directory search, and `.maco` compile/export actions.
- **View > Explorer** (`Ctrl+B`) hides or restores the directory panel. Search and Build Output are also dockable, hideable panels.
- Tabs are closeable and reorderable. The window title shows the active file's full path in parentheses, including image and audio tabs. **View > Show Tab Bar** can hide the tab strip; `Ctrl+Tab` and `Ctrl+Shift+Tab` still switch files.
- Text editing includes undo/redo, line numbers, current-line highlighting, automatic indentation, Tab/Shift+Tab indentation, word wrap and Go to Line.
- Highlighting covers `.maco`, `.h`, `.hpp`, `.c`, `.cpp`, `.json` and `.xml`, including Tiled JSON/XML variants. Target `#if`/`#else`, `MACONDO_*`, `current_platform` and `_os` constants are highlighted; see `../documentation/PLATFORM_CONDITIONALS.md`. Other UTF-8 text files can also be edited.
- PNG, JPEG/JPG and BMP files open in image tabs with fit-to-window, actual-size and 10-1600% zoom. Pixel art uses nearest-neighbor scaling. Maximum zoom is reduced for large images to limit rendered pixmaps to approximately 64 megapixels.
- `.m8t`, `.wav`, `.ogg` and `.mp3` files open in a one-shot audio player tab. Double-clicking an audio file plays it without looping; the tab also provides pause, stop, seek and volume controls. `.m8t` tone lists are synthesised in memory with the desktop engine's square wave. Use **Open as Text** in the Explorer context menu to edit the tone list itself.
- UTF-8, UTF-8 BOM and BOM-marked UTF-16 are supported. Encoding and the detected line-ending convention are preserved; mixed line endings are normalized to that convention. Other encodings and binary files are rejected instead of silently corrupting them. Text tabs have a 16 MiB limit; images have a 64-megapixel guard in addition to Qt's allocation limit.

## Session and recovery

`config/settings.json` stores preferences and engine paths. Relative tool paths in that file are resolved relative to this `IDE` directory, **not** to the launcher's working directory. Settings saved from the UI use resolved absolute paths; after moving the installation run `maco-doctor.bat --fix` on Windows or `python3 tools/maco_doctor.py --fix` on Linux/macOS to update `settings.json`, `session.json` and the cached emulator paths, or update them from the UI.

`config/retroarch_cores.json` is the cached compatibility list used by **Run the game in the emulator**: for every console port it stores the installed cores that can open that port's output and the preferred default. The IDE only reads this file at startup; it never scans RetroArch's cores or `.info` files itself. After installing, removing or updating cores, rebuild the cache from the engine directory:

```powershell
python IDE/retroarch_cores.py
python IDE/retroarch_cores.py --verbose
```

The script reads RetroArch's `info/*.info` metadata (`systemid` and `supported_extensions`) and writes the cache next to `settings.json`. Per-system choices made in **Macondo > Settings** are stored as `retroarch_core_map` in `settings.json` and are not modified by the rebuild script.

`config/retrobat_systems.json` is the equivalent cached list for **RetroBat** (for example `C:\retrobat`). It is built from RetroBat's `emulationstation/.emulationstation/es_systems.cfg` and `es_settings.cfg`, records each system's standalone and libretro emulators, and marks which ones are actually installed:

```powershell
python IDE/retrobat_systems.py
python IDE/retrobat_systems.py --verbose
```

**Run the game in the emulator** uses RetroArch when a compatible cached core exists and automatically falls back to RetroBat when only a RetroBat emulator supports the port (Switch `.nro` is the common case; NDS, 3DS, GameCube and Wii can use either). The **Launcher**, **RetroArch core** and **RetroBat emulator** columns in **Macondo > Settings** override this per system. The RetroBat directory is also configurable there; standalone RetroBat emulators are started through `emulationstation/emulatorLauncher.exe`. For Nintendo DS homebrew exports the IDE prefers NooDS when it is installed: some melonDS libretro variants do not advance the DS frame loop used by the native port.

**Focus handling when a game is launched:** the emulator runs detached, so the editor normally keeps the focus. Emulators that pause when their window is inactive then freeze the game on its first frame ("sprites move at the start and stop"). The IDE prevents this without touching your emulator configuration:

- **RetroArch:** every RetroArch launch (including GameCube/Wii through the Dolphin core) gets a temporary `--appendconfig` pointing at `macondo-retroarch-launch.cfg` in the system temp folder. It sets `pause_nonactive = "false"` and `config_save_on_exit = "false"`, so the override lasts for that run only and is never saved back into your `retroarch.cfg`.
- **Standalone Dolphin:** GameCube/Wii `.dol` files are started with `-C Interface.PauseOnFocusLost=False -e <rom>` when the selected RetroBat emulator is Dolphin.

Emulators started through RetroBat's `emulatorLauncher.exe` read their own configuration instead of the IDE's arguments. If a game still freezes when you switch back to the editor, set `pause_nonactive = "false"` in RetroBat's `emulators/retroarch/retroarch.cfg` and `PauseOnFocusLost = False` under `[Interface]` in `emulators/dolphin-emu/User/Config/Dolphin.ini`.

`config/session.json` stores the workspace root, last browsing directory, selected Explorer path, open tabs, active tab, cursor positions, scroll offsets, panel layout, window geometry and image zoom. Audio player tabs are intentionally not restored, so reopening a workspace never starts playback by itself. Every 20 seconds it also checkpoints modified/untitled buffers for crash recovery. Recovery is not a replacement for saving source files.

Closing prompts to save, discard or cancel for every modified file. Discarded buffers are not resurrected on the next launch. Save operations use atomic file replacement and warn before overwriting externally changed text. Unmodified text tabs reload external changes when the app regains focus. There is no automatic image refresh.

Use `--no-session` for a clean start, or `--config-dir PATH` for an independent workspace profile. Preferences include an option to disable automatic session restoration. The configuration directory must be writable. Recovery files contain the plaintext contents of unsaved buffers; do not commit them or store secrets in them. Unexpected exceptions are logged to `config/ide.log` (rotated).

## Find and replace

- `Ctrl+F`: find in active file; `Ctrl+H`: replace in active file.
- `F3` / `Shift+F3`: next/previous, wrapping at the ends.
- Match case, whole word and Python-style regular expressions are available. Plain-text replacement treats backslashes literally; regex replacement accepts Python backreferences such as `\1` or `\g<name>`.
- **Replace all in file** is one editor Undo step and does not save automatically.
- `Ctrl+Shift+F` / `Ctrl+Shift+H`: directory search/replacement. Set a root and semicolon-separated filename patterns. Double-click or press Enter on a result to navigate.
- Directory operations use **saved files on disk**, not unsaved editor buffers. Save changes before searching if you want to include them. Directory regex matching is **line-based**, unlike regex matching in the active file.
- Search runs in a cancellable background thread, skips symlinks, common tool/cache folders and `.macondo-backups`, and limits individual file sizes (2 MiB by default). Results stop at 10,000 matches; narrow the query if this happens.
- Directory replacement requires a complete, current search and an explicit confirmation. Modified open files must be saved and searched again first. Files changed since the search are skipped. Affected tabs are reloaded after replacement.
- Original bytes are backed up to `<search-root>/.macondo-backups/<timestamp-id>/<relative-path>` **before** each replacement. To undo, copy the required backup files over the originals. Directory replacement is per-file, not a transaction across the entire directory: cancellation/errors can leave some files replaced, with their originals backed up. Review the summary and error output. Keep backups until you have checked the results.

## Macondo tools

**Macondo > Settings** selects the engine directory, compiler, desktop runtime, the RetroArch executable and the RetroBat directory. For each console it also offers a launcher override (Auto, RetroArch or RetroBat), a RetroArch core and a RetroBat emulator. The choices come from the cached `config/retroarch_cores.json` and `config/retrobat_systems.json` lists described above; choose **Detected default** to follow a future rebuild. **Open Engine Configuration** edits the existing engine `maco.config`; SDK paths remain owned by the compiler's configuration system. See the engine's `BUILDING.md` for dependencies.

- **Compile Selected Script** (`F7`) saves `<name>.pcode` next to the selected `<name>.maco`, regardless of the workspace or engine working directory. The command-line compiler also accepts `macoc <source.maco>` without an output argument and uses the same default. An explicit compiler output path is still respected.
- **Compile and Run** (`F5`) runs `macorun` only after successful compilation.
- **Test profile** (toolbar) runs the game on the PC as a console would: with a profile selected, `F5` compiles `macoc --port <console>` to `<name>.<console>.pcode` (same `#if` branches and assets as the export) and starts `macorun --profile-spec`, which applies the console's entity slots, array cells, screen size, camera, frame rate and missing features. Every difference is reported once in Build Output, with a summary on exit. The profiles come from `cfg/target_profiles.json` (`python tools/target_profiles.py --json`).
- **Check Script for Test Profile** (`Ctrl+F7`) and **Check Script for All Profiles** run `tools/maco_check.py`: the exporter's AOT translation without console SDKs. **Compare Desktop vs Console** (`Ctrl+Shift+F7`) runs `tools/test_profile_parity.py`, which compares the desktop VM and the native console core frame by frame. See `documentation/TARGET_PROFILES.md`.
- **Export Selected Script to Port** invokes `macoc --port <target> <source> <output>`. The export dialog lists desktop targets and all console ports: GBA (`.gba`), Genesis (`.bin`), SNES (`.sfc`), PS1 (`.cue`), PS2 (`.elf`), PSP (`.pbp`), Xbox (`.xbe`, plus the `.iso` companion xemu boots), Android (`.apk`), GameCube (`.dol`), Wii (`.dol`), Nintendo DS (`.nds`), Nintendo 3DS (`.3dsx`), Switch (`.nro`), Dreamcast (`.cdi`), Saturn (`.cue`), N64 (`.z64`), Jaguar (`.cof`), Neo Geo (`.zip`), GB/NES/GBC/SMS/GG/PCE, SG-1000 (`.sg`), ColecoVision (`.col`), MSX (`.rom`), Atari 8-bit (`.xex`), Atari 5200 (`.a52`), Atari Lynx (`.lnx`), Commodore 64 (`.prg`), WonderSwan (`.ws`), ZX Spectrum (`.tap`), Amstrad CPC (`.dsk`), Apple II (`.dsk`), BBC Micro (`.ssd`), Commodore VIC-20 (`.prg`), Atari 7800 (`.a78`), Neo Geo Pocket Color (`.ngc`), Vectrex (`.vec`), Intellivision (`.int`) and Atari 2600 (`.a26`). GBA/Jaguar/N64/Saturn/Neo Geo, GameCube/Wii/NDS/3DS/Switch, PS2/PSP/Xbox/Android and the Wave-1/2/NPGC targets use native AOT code; per-target notes explain experimental limits, including the pending Project64 3.x display compatibility. The save dialog chooses the output location.
- The active `.maco` tab is the menu target; if none is active, the selected `.maco` in the Explorer is used. Explorer context-menu commands always use the right-clicked script. Untitled scripts must be saved first.
- Modified files are saved with confirmation before building, including open includes. Commands receive separate arguments (no shell interpolation), and use the configured **engine directory** as their working directory to preserve the engine's existing asset path conventions. New projects should follow those asset conventions; the IDE does not rewrite resource declarations.
- Build Output captures compiler/runtime messages without blocking editing. Compiler diagnostics use `full/source/path.maco:line: error: message`, preserving the original file and line through nested includes. Unknown statements, ignored header tails, malformed calls and unclosed blocks now fail compilation instead of being silently accepted. One compiler/game process runs at a time. `Shift+F5` requests a stop (including the process tree on Windows; only the direct process on Unix).
- On Windows, desktop exports that fail specifically with `[WinError 32]` (temporary file sharing locks) are retried up to three times with a short delay, visibly logged in Build Output. Stop cancels pending retries. Other failures and console exports are not automatically retried.
- Exporting uses your existing SDKs and configured runtimes; the IDE does not install console SDKs or turn experimental ports into fully supported ports. Install the Neo Geo Pocket Color toolchain with `python tools/setup_ngpc_windows.py` from the engine root, then keep `ngpcraft` in `maco.config`. Install GameCube/Wii/NDS/3DS/Switch support with `python tools/setup_devkit_ports.py --install` (devkitPro packages `gamecube-dev`, `wii-dev`, `nds-dev`, `3ds-dev` and `switch-dev`). Install the PS2/PSP/Xbox/Android SDKs with `python tools/setup_next_ports.py`. Desktop cross-export requires a runtime built for the target. GBA/Genesis/SNES/PS1 limitations are those documented by the engine.
- The packaged IDE does **not** embed the engine/compiler, Raylib or SDKs. In the supplied layout they are located above `IDE`. Windows exported games may still require `raylib.dll` next to the game.

## Build and test

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\build.bat
.\.venv\Scripts\python.exe tests/smoke_distribution.py
```

The last command checks the packaged Windows GUI starts, opens a script, persists its workspace, and exits normally. `--smoke-test` can also be passed directly to `main.py` or the packaged executable for startup diagnostics (use an isolated `--config-dir`).

The build script creates an icon, a PyInstaller specification, build intermediates under `build/`, and a windowed one-directory distribution under `dist/MacondoIDE/`. Build output is self-contained for Qt/Python, not for the Macondo engine. The package excludes unused WebEngine/QML/PDF modules. Keep `README.md`, `config/`, and `assets/` here if using this layout; **Help > IDE Guide** opens this file.

The automated tests use Qt's offscreen platform, temporary profiles/files, and the real compiler when available. They do not prove that every console SDK or generated ROM works; test those targets with your hardware/emulator and SDK installation.

## License

GNU General Public License, version 2, consistent with the surrounding Macondo Game Engine project. No affiliation with other development tools is implied.
