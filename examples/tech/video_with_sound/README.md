# Video con sonido (`video_with_sound`)

Este ejemplo demuestra video con audio sincronizado usando **siempre el archivo
fuente original** (`OVERGROWN - Blender Feature Film (Teaser).mp4`, `1146x480 @
24 fps`, `1:21` / `81.09 s`, audio `48 kHz` estéreo). **No** se guarda un
`.mpg` pre-reescalado en `assets/`: cada exportador decide la resolución y el
códec óptimos según las capacidades del destino.

## Regla de preservación de resolución

En `tools/video_to_macondo.py` (`prepare_mpeg1_for_port` / `CONSOLE_MAX_VIDEO_RES`):

- Si la entrada ya es **MPEG-PS** (`.mpg`/`.mpeg`) y su resolución es `<=` al
  máximo del destino, **no se reconvierte** (se copia tal cual).
- Si la entrada es otro contenedor (p. ej. `.mp4`) y cabe dentro del máximo del
  destino, se codifica a MPEG-1/MP2 **conservando su resolución original**
  (redondeada a múltiplo de 16 para macrobloques MPEG-1; p. ej. `1146x480` ->
  `1152x480` en escritorio, Xbox 360, PS3, Switch y Android).
- Solo se reduce resolución (manteniendo relación de aspecto) cuando el video
  excede el límite de la consola (o en `ps2`/`dreamcast` al transcodificar desde
  `.mp4`, para mantener decodificación `pl_mpeg` fluida en tiempo real con
  filtrado bilineal por hardware en salida).

## Script de ejemplo

`main.maco` declara el video original y controla la reproducción desde
`ON_UPDATE` (`WORLD` solo se ejecuta una vez al iniciar):

```maco
#define VID_MAIN 10
ASSET video VID_MAIN "OVERGROWN - Blender Feature Film (Teaser).mp4";
```

| Llamada | Efecto |
| --- | --- |
| `play_video(id[, loop])` | Inicia o mantiene activo el asset `video` `id` con audio sincronizado. `loop=1` repite de forma continua; `loop=0` (por defecto) reproduce una vez y detiene al terminar. |
| `pause_video(id)` | Alterna pausa/reanudación del video y su audio. |
| `stop_video(id)` | Detiene y oculta el video activo (`stop_video(0)` detiene cualquiera). |

Controles: `BUTTON_A` / `SPACE` alterna pausa/reanudación; `BUTTON_START` /
`ENTER` detiene o vuelve a reproducir desde el inicio.

## Matriz de plataformas 32/64-bit y escritorio

Los backends de alta resolución usan `macondo_video_set_direct(1)` y
`macondo_video_get_frame()` (`src/ports/common/video.c`) para presentar el
frame MPEG-1 **directamente en la resolución nativa del framebuffer** (1:1 sin
escalar cuando cabe en pantalla), superponiendo únicamente los píxeles no
negros del HUD (`320x240`). Ya no se reduce el video a `320x240` antes de
mostrarlo.

| Plataforma | Códec | Tope passthrough | Stream MPEG / MVID (`OVERGROWN` `1146x480`) | Presentación en pantalla | Almacenamiento / estado |
| --- | --- | --- | --- | --- | --- |
| Escritorio (`windows`/`linux`/`macos`) | MPEG-1 PS (`pl_mpeg`) | `1920x1080` | `1152x480 @ 24 fps`, `48 kHz` MP2 (`20.47 MB`) | Directo RGB888 bilineal a resolución real de ventana/fullscreen (aspecto preservado) + HUD transparente | `MCRES003` en `.exe` o caché FFmpeg desde `.mp4` — **probado en `macorun.exe` y `.exe`** |
| Nintendo Switch (`switch`, AArch64) | MPEG-1 PS (`pl_mpeg`) | `1280x720` | `1152x480 @ 24 fps`, `48 kHz` MP2 (`.nro` `20.65 MB`) | **1:1 en `1280x720`** (RGB565) + HUD `3x` | Embebido `.rodata` (compila; sin emulador local) |
| PlayStation 3 (`ps3`, PPC64 BE) | MPEG-1 PS (`pl_mpeg`) | `1280x720` | `480x208 @ 24 fps`, `32 kHz` MP2 (`.self` `20.14 MB`, tope `_SOFT_MPEG_ENCODE_CAP` `480x272` al transcodificar desde `.mp4`) | **Escalado hardware RSX** (`GCM_TRANSFER_INTERPOLATOR_LINEAR`) + conversión directa `XRGB8888` + una copia a staging RSX + caché `vw x vh` + `-O3 -fno-math-errno` + cap `dt<=0.125s` + fallback `audio_stall_frames` | Embebido `.rodata` (compila; `rpcs3_libretro.dll` lanza `regex_error`, no probado en vivo) |
| Xbox 360 (`xbox360`, PPC32 BE) | MPEG-1 PS (`pl_mpeg`) | `1280x720` | `1152x480 @ 24 fps`, `48 kHz` MP2 (`.xex` `20.98 MB`) | **1:1 en `1280x720`** (`display_path` HW y fallback `VdSwap` en Xenia) + HUD `3x` | Embebido `.rodata`; `video.c`/`raster.c` en `-O0` y `backend.c` en `-O2` (evita `mcrf` y crashes en Xenia) — **probado en Xenia y Xenia Canary** |
| Android (`android`, AArch64) | MPEG-1 PS (`pl_mpeg`) | `1280x720` | `1152x480 @ 24 fps`, `48 kHz` MP2 (`.apk` `20.14 MB`) | **Textura GLES 2.0 `GL_LINEAR`** + HUD `colorkey` + skip de subidas (`frame_gen`) + `-O3` | Embebido `.rodata` (compila; sin emulador local) |
| PortMaster (`portmaster`, AArch64) | MPEG-1 PS (`pl_mpeg`) | `1280x720` | `1152x480 @ 24 fps`, `48 kHz` MP2 (`.zip` `20.55 MB`) | **Textura GLES 2.0 `GL_LINEAR`** (+ fallback `SDL_Renderer`) + HUD `colorkey` + `-O3` | Embebido `.rodata` via `.incbin` (compila con Zig; sin hardware local) |
| WebAssembly (`wasm`, Emscripten) | MPEG-1 PS (`pl_mpeg`) | `1280x720` | `1152x480 @ 24 fps`, `48 kHz` MP2 (`.html` `28.43 MB`) | **Textura SDL2 lineal** + HUD `ARGB8888` + audio `48 kHz`/`2048` (`SDL_AUDIO_ALLOW_FREQUENCY_CHANGE`, cola `~170 ms`) + botón **Enable Audio** y `resume()` en gestos | Streaming `--embed-file` MEMFS `/video_10.bin` (compila con `-sINITIAL_MEMORY=67108864` y `-O3 -fno-math-errno`; probar audio en navegador) |
| PS Vita (`vita`, ARMv7-A) | MPEG-1 PS (`pl_mpeg`) | `960x544` | `480x208 @ 24 fps`, `44.1 kHz` MP2 (`.vpk` `7.10 MB`, tope `_SOFT_MPEG_ENCODE_CAP` `480x272` al transcodificar desde `.mp4`) | **Fast-path 2x entero (`960x416`)** en CDRAM doble buffer + conversión directa `ABGR8888` + reloj ARM `444 MHz`/Bus `222 MHz`/GPU `222 MHz` + `-O3 -fno-math-errno` sin `WaitVblankStart` | Embebido `.rodata` (compila; `vita3k_libretro.dll` sin salida en probe headless) |
| Xbox (`xbox`) | MPEG-1 PS (`pl_mpeg`) | `640x480` | `640x272 @ 24 fps`, `32 kHz` MP2 (`.xbe` `11.05 MB` / `.iso` `11.60 MB`) | **1:1 en `640x480`** (SDL2 RGB565) + HUD `2x` + `-O3 -fno-math-errno` + callback de audio SDL directo al anillo AC97 + fallback `audio_stall_frames` | Embebido — **probado en `xemu.exe` 0.8.139 (NV2A framebuffer `vid_max=255`, video avanzando continuamente t=8..26 s)** |
| GameCube / Wii (`gamecube`/`wii`) | MPEG-1 PS (`pl_mpeg`) | `640x480` | `640x272 @ 24 fps`, `32 kHz` MP2 (`10.63` / `10.85 MB`) | **1:1 en `640x480`** (GX `1024x512` RGB565) + HUD `2x` | Embebido (compila; sin emulador local) |
| PlayStation Portable (`psp`) | MPEG-1 PS (`pl_mpeg`) | `480x272` | `480x208 @ 24 fps`, `32 kHz` MP2 (`.pbp` `7.51 MB`) | **1:1 en `480x272`** (GU `512x512` `GU_PSM_5551`) + HUD alpha test | Embebido (compila; sin emulador local) |
| Nintendo 3DS (`3ds`) | MPEG-1 PS (`pl_mpeg`) | `400x240` | `400x176 @ 24 fps`, `32 kHz` MP2 (`.3dsx` `5.14 MB`) | **1:1 en `400x240`** (BGR8) con transposición `16x16`, caché `top_video_cache`, NDSP `4x2048` + **fallback CSND (`32 kHz` mono)** si falta `dspfirm.cdc` | Streaming RomFS `romfs:/ASSETS/VIDEO_10.BIN` — **probado en `azahar_libretro.dll` (`glcore`/`gl`): video y audio CSND OK sin `dspfirm.cdc`; `citra_libretro.dll`/`citra2018_libretro.dll` tienen `csnd:SND` como stub (mudos sin `dspfirm.cdc`). Default del IDE actualizado a `azahar_libretro.dll`** |
| PlayStation 2 (`ps2`) | MPEG-1 PS (`pl_mpeg`) | `640x480` | `320x128 @ 24 fps`, `32 kHz` MP2 (aspecto `2.39:1`) | Canvas `320x240` -> GS `GS_FILTER_LINEAR` (`640x512`) | Streaming `\ASSETS\VIDEO_10.BIN;1` — **probado en PCEE2** |
| Dreamcast (`dreamcast`) | MPEG-1 PS (`pl_mpeg`) | `640x480` | `320x128 @ 24 fps`, `32 kHz` MP2 (aspecto `2.39:1`) | Canvas `320x240` -> PowerVR `DM_640x480` (`PVR_FILTER_BILINEAR`) | Streaming `/cd/ASSETS/VIDEO_10.BIN` + hilo audio — **probado en Flycast** |
| PlayStation 1 (`ps1`) | **Hardware MDEC BS v2** | `320x240` | `320x144 @ 12 fps` (`q=12`, auto-fit sin barras), SPU ADPCM `16.13 kHz` | MDEC directo + `MoveImage` | Streaming CD prefetch 32 sectores (`7.79 MB`) — **probado 40 s en SwanStation** |
| Nintendo 64 (`n64`) | **MVID v2** | `320x240` | `256x192 @ 12 fps`, 128 col., IMA ADPCM `16 kHz`, **81 s completos** (`10.83 MB`) | Canvas `320x240` | Streaming `MVAR` + `dma_read` + caché ADPCM — **probado en ParaLLEl N64** |
| Sega Saturn (`saturn`) | **MVID v2** | `320x240` | `160x120 @ 10 fps`, 64 col., IMA ADPCM `16 kHz`, **81 s completos** (`3.87 MB`) | Canvas `320x240` (`-O3`, blit `uint32_t`) | Streaming `V10.BIN` con prefetch CD asíncrono del siguiente bloque, caché de 16 sectores, ventanas ADPCM ampliadas y salto a keyframes — **probado en Mednafen (video sincronizado a 30 s) y Kronos (10 fps)** |
| MS-DOS (`msdos`) | MPEG-1 PS (`pl_mpeg`) | `320x240` | `320x240` cap, MPEG-1/MP2 (`.exe` `5.86 MB`) | Canvas `320x240` 16bpp + `AUDIOSTREAM` (`2048` frames) | Embebido `.incbin` COFF `.data` — **probado en DOSBox Pure (`320x240`, `40525` px no negros, audio `peak 5651`)** |
| Nintendo DS (`nds`) | **MVID v2** | `256x192` | `256x192 @ 8 fps`, 32 col., IMA ADPCM `8 kHz`, **81 s completos** (`.nds` `6.32 MB`) | Pantalla superior `256x192` (paleta indexada 1:1 directa por CPU + HUD cacheado; 60 Hz por sondeo `VCOUNT`) | **Streaming NitroFS** `nitro:/video_10.bin` (sin cargar 5 MB en RAM ARM9) con **lectura directa Slot-1 `B7`** por bloques cuando el emulador no monta DLDI/argv — **probado en NooDS (core por defecto del IDE) y melonDS DS: frames MVID 15/79/159 en capturas de 120/600/1200 cuadros, audio 1x sincronizado (envolvente 0.999 más allá de 19 s, `peak` 6336 NooDS / 6180 melonDS DS tras el arranque)** |
| Bandai Pippin (`pippin`) | **MVID v2** | `240x180` | `240x180 @ 12 fps`, 128 col., IMA ADPCM `16 kHz`, **81 s completos** (`main-pippin.iso` `9.75 MB`) | Canvas `320x240` (`MACONDO_VIDEO_FREESTANDING`, `-O3`) | **Streaming CD HFS** `V10.BIN` vía **MESH SCSI ID 3** (`GC_MESH` + caché doble 16 sectores, `MESH_INTMASK=0`) — **probado en DingusPPC (`frame 900 -> 1200 -> 1500` avanzando nítido, audio `22.75 s`, `peak 32639`, `rms 2451.5`, 0 bloques mudos)** |
| 3DO (`3do`, ARM60) | **MVID v2** | `240x180` | `128x96 @ 10 fps`, 64 col., IMA ADPCM `16 kHz`, **81 s completos** (`.iso` `4.76 MB`) | Salida `320x240` RGB555 con **escalado entero 2x** a `256x192` centrado; composición directa indexada + lista de overlays HUD cacheada (sin limpiar el canvas cada cuadro) | **Streaming CD Portfolio OS + AudioFolio** (`OpenDiskFile("/CD-ROM/V10.BIN")` + `CMD_READ` asíncrono `SendIO`/`WaitIO`, 4 ranuras de 32 KiB con pools vídeo/audio; `mixer4x2.dsp`/`mixer2x2.dsp` + `varmono16.dsp`, doble buffer `2x8192` a 16 kHz) y reloj de reproducción `WhereAttachment` monotónico — **probado en `opera_libretro.dll` (1200 cuadros = frame MVID 138, audio 1x con retardo constante 6.05 s y correlación 0.999, `peak 11396`; `platform8bitcolor`, `sprite_showcase` y `test_battery` OK)** |
| FM Towns (`fmtowns`, i386) | **MVID v2** | `240x180` | `160x120 @ 10 fps`, 64 col., IMA ADPCM `11025 Hz`, **81 s completos** (`main-fmtowns.iso` `4.13 MB`) | Canvas `320x240` `GRB555` (`dirty rects`, `-O3` en `video.c`/`audio.c`/`backend.c`) | **Streaming CD ISO9660 + RF5C68** (`V10.BIN` en PVD/raíz + PIO `0x04C0–0x04C6`, caché LRU `4x8` sectores; ch.6 ring `32 KiB` `0x8000..0xFFFE`, `VIDEO_STEP=0x043C`, timer `1 µs` `0x0026` monotónico) — **probado en `geartowns_libretro.dll` (`50.32 s`, `11432` px, `peak 9605`, `rms 1382.0`, 0 silencios desde `6.5 s`, `autocorr 0.080–0.254`)** |
| NEC PC-FX (`pcfx`, V810) | **MVID v2** | `160x120` | `160x120 @ 10 fps`, 64 col., IMA ADPCM `16 kHz`, **81 s completos** (`main-pcfx.bin` `3.89 MB`) | Buffer `160x120` `RGBA5551` → cubo 3-3-2 8bpp en `256x240` (`-O3`, sube solo 120 filas de video tras sembrar HUD) | **Streaming CD KING SCSI PIO + ADPCM ping-pong** (`0x80000600`/`0x80000604`, `STATUS=0x04`, metadata `MVD1` en sector 1 `0x80`, caché doble 16 sectores; OKI 4-bit `s16 >> 2` en KRAM `0x10000..0x13FFF`, `KING` `0x5A`+`0x53` con fallback `console_clock()`, `SoundBox` `0x80000114..0x80000118`) — **probado en `mednafen_pcfx_libretro.dll` (`50.01 s`, `50365` px, `peak 21160`, `rms 1420.2`, 0 silencios desde `16.0 s`)** |
| GamePark GP32 (`gp32`) | **MVID v2** | `240x180` | `160x120 @ 10 fps`, 64 col., IMA ADPCM `16 kHz` (`.fxe` `441 KB`) | Canvas `320x240` (`MACONDO_VIDEO_FREESTANDING`) | Embebido `.incbin` — **probado en MAME (frame 360 OK, audio `peak 32767`)** |
| Nokia N-Gage (`ngage`) | **MVID v2** | `160x120` | `160x120 @ 10 fps`, 32 col., IMA ADPCM `16 kHz` (`10 s`, `.sis` `372 KB`) | Canvas `176x208` (`MACONDO_VIDEO_FREESTANDING`) | Embebido `.incbin`; audio por dispatch HLE de EKA2L1 (stream PCM 16 kHz estéreo, cubeb) |
| Sega 32X (`sega32x`) | Fallback | — | Sprites animados + tono | Wrapper Genesis 68k (`320x224`, `audio peak 2016` en PicoDrive) | Envuelve build Genesis 68k (requiere runtime dual SH-2/VDP 32X para video real) |
| CD32 (`cd32`), CD-i (`cdi`), Sega CD (`segacd`), Neo Geo CD (`neogeocd`), Jaguar (`jaguar`), Archimedes (`archimedes`) | Fallback | — | Sprites animados + tono | Nativo consola | `cd32`: `loader.asm` apaga AmigaDOS y Akiko CD DMA + runtime 4bpp planar; `cdi`: 68000 15 MHz con `CLUT7` 4bpp (16 col.) y sin `V*.BIN` en `cdi_master.py`; `segacd`: sin puente IPC Sub-CPU `CDBREAD` + VDP 4bpp; `neogeocd`: solo PoC ASM de 26 líneas sin runtime C; resto: 4bpp/RAM limitada sin streaming CD |
| 8/16-bit (`snes`, `gba`, `gb`, `nes`, etc.) | Fallback | — | Sprites animados + tono (`.m8t` / `.wav`) | Nativo consola | Sin decodificador de video |

## Compilar y exportar

```powershell
.\macoc.exe --port windows examples/tech/video_with_sound/main.maco build/video.exe
.\macoc.exe --port ps2 examples/tech/video_with_sound/main.maco build/video.iso
.\macoc.exe --port dreamcast examples/tech/video_with_sound/main.maco build/video.cdi
.\macoc.exe --port ps1 examples/tech/video_with_sound/main.maco build/video.cue
.\macoc.exe --port saturn examples/tech/video_with_sound/main.maco build/video_saturn.cue
.\macoc.exe --port n64 examples/tech/video_with_sound/main.maco build/video.z64
.\macoc.exe --port xbox360 examples/tech/video_with_sound/main.maco build/video.xex
.\macoc.exe --port ps3 examples/tech/video_with_sound/main.maco build/video.self
.\macoc.exe --port vita examples/tech/video_with_sound/main.maco build/video.vpk
```

> Nota: `macorun.exe` (y el editor al ejecutar `main.maco` directamente)
> reproduce recursos empaquetados en `.exe` (`MCRES003`), archivos `.mpg`/`.mvid`
> sueltos y también fuentes `.mp4`/etc. convirtiéndolas automáticamente con
> FFmpeg a un caché temporal MPEG-1 (`%TEMP%\macondo_video_cache`) sin tocar
> `assets/`.
