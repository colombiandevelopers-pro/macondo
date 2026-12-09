# Verification record

Verified on Windows 11 x64 on 2026-12-03.

## Tool versions

- Python 3.13.17 in `IDE/.venv`.
- PySide6 6.12.1.
- PyInstaller 6.22.3.
- Existing engine `macoc.exe`, `macorun.exe`, `maco.config`, and desktop export driver.

## Automated checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Result: **32 IDE tests passed**. Coverage includes:

- UTF-8/UTF-16, BOMs, CRLF/LF/CR preservation and atomic writes.
- Binary-file rejection and search filters.
- Literal/regex replacement, file backups and stale-result protection.
- Directory result limits and background-worker UI integration.
- Duplicate tabs, save conflict confirmation, close cancellation and discard behavior.
- Session recovery of modified disk files and unsaved buffers.
- Unicode search positions, indentation, font settings and syntax highlighting.
- PNG, JPEG and BMP image loading/zoom.
- Real `macoc.exe` P-code compilation.
- A deliberately failing compile does not launch the runtime.
- Real Windows native executable export, including source/output paths with spaces.
- Bounded retry and cancellation behavior for temporary Windows file locks.
- The complete source entry point starts and closes successfully.
- Active-tab changes update the full file path in parentheses in the window title.
- Compilation writes P-code beside the source even with a different workspace root.
- An included syntax error reports its original path/line in Build Output and does not launch the runtime.

## Compiler diagnostics update (IDE 1.1)

The compiler was rebuilt as the root `macoc.exe`, and the packaged IDE was rebuilt as `dist/MacondoIDE/MacondoIDE.exe`.

Additional automated checks:

- **19 compiler diagnostic/output-location tests passed** in `tools/test_compiler_diagnostics.py`.
- **7 existing build configuration/compiler integration tests passed** in `tools/test_build_port.py` with `MACO_TEST_COMPILER` pointing to the rebuilt compiler.
- **11 existing language acceptance/rejection cases passed** in `tools/test_maco_language.py` using the rebuilt compiler.
- The C audio compiler/VM regression test (`tools/test_audio_control.c`) passed.
- Platform, ship, chess and sprite-showcase examples compiled successfully, along with four chess test scripts and the array language test script.

The intentional error in `examples/benchmark/entities/controller.maco` was preserved. Compiling `examples/benchmark/main.maco` now fails at the included file's **line 4**, with `Unexpected text after '{'`, rather than reporting success.

The new diagnostic tests cover nested includes, restoration of parent-file line numbers, missing includes, malformed statements/calls, unclosed blocks, deferred undefined-function errors, macro/comment/string handling, default P-code output paths and preservation of previous output on failure.

## GUI checks

The native Windows platform plugin was used to open the platform example, its constants, a Tiled JSON map and a PNG image. The example compiled successfully to P-code with **499 bytecode instructions**. A native-window capture is saved in `docs/workspace.png`.

The packaged application is checked separately using:

```powershell
.\.venv\Scripts\python.exe tests/smoke_distribution.py
```

This opens the actual PyInstaller executable with a temporary profile, loads the platform script, verifies normal exit, and checks session persistence. It is not a test of every interactive operation in the frozen application.

## Boundaries

- Linux and macOS execution/packaging were not tested on this Windows host.
- The IDE exposes all seven existing export targets. Full console exports, generated ROMs/disc images and cross-desktop runtimes were not validated as part of this IDE work; they depend on the engine and installed SDKs.
- The desktop export driver occasionally encountered temporary `[WinError 32]` sharing locks. The IDE now logs and retries only this specific desktop-export failure, up to three times. The retry remains in the IDE; the compiler source has subsequently been updated for original-source diagnostics and optional P-code output paths (see below).
- Qt's offscreen Windows plugin has no system font database in this environment. Automated widget tests use that plugin, but the screenshot and packaged startup check use the native Windows plugin, where fonts render normally.
