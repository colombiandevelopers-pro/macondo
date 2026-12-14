# Estado de la batería de validación

Resultados verificados en esta instalación Windows x64 (RetroArch + cores
libretro, runner headless OpenGL WGL para Flycast/Dreamcast, MAME standalone
para Neo Geo y VM real para Windows). Es una prueba automatizada de arranque,
render y sonido; no sustituye pruebas en hardware físico.

## Resumen

| Verdicto | Cantidad | Significado |
| --- | ---: | --- |
| **PASS** | 35 | Compila, arranca en emulador/VM, dibuja píxeles no negros y emite audio no nulo. |
| **BUILD** | 0 | Compila sin emulación. |
| **FAIL** | 0 | Fallo de compilación, render o audio. |
| **Total** | 35 | **100 % de los ports emulables validados (35/35 PASS).** |

## Resultados por port

| Port | Render (px / estado) | Audio (pico) | Verdicto |
| --- | ---: | ---: | --- |
| windows (VM) | música 1 / sprites 600 / textos 1500 / fondos 300 | efectos 4 | **PASS** |
| apple2 | 41 546 | 6 408 | **PASS** |
| atari2600 | 43 840 | 21 844 | **PASS** |
| atari5200 | 80 640 | 2 759 | **PASS** |
| atari7800 | 1 918 | 24 576 | **PASS** |
| atari8 | 80 640 | 2 759 | **PASS** |
| bbc | 1 964 | 6 309 | **PASS** |
| c64 | 94 575 | 9 862 | **PASS** |
| coleco | 49 152 | 6 144 | **PASS** |
| cpc | 39 292 | 14 348 | **PASS** |
| dreamcast | 74 560 | 32 768 | **PASS** |
| gb | 22 974 | 4 912 | **PASS** |
| gba | 38 400 | 13 056 | **PASS** |
| gbc | 23 040 | 4 509 | **PASS** |
| genesis | 71 056 | 5 282 | **PASS** |
| gg | 23 040 | 5 243 | **PASS** |
| intv | 78 848 | 2 048 | **PASS** |
| jaguar | 1 072 | 5 000 | **PASS** |
| lynx | 16 320 | 3 979 | **PASS** |
| msx | 65 280 | 12 330 | **PASS** |
| n64 | 148 125 | 4 790 | **PASS** |
| neogeo | 4 096 (RAM fix+sprite) | 4 537 | **PASS** |
| nes | 134 833 | 7 961 | **PASS** |
| ngpc | 24 320 | 4 372 | **PASS** |
| nds (NooDS) | 639; 421 píxeles de juego cambian | 20 341 | **PASS** |
| pce | 56 923 | 7 067 | **PASS** |
| ps1 | 76 800 | 7 680 | **PASS** |
| saturn | 17 503 | 9 428 | **PASS** |
| sg1000 | 49 152 | 10 113 | **PASS** |
| sms | 47 340 | 5 230 | **PASS** |
| snes | 42 857 | 15 131 | **PASS** |
| vectrex | 172 | 12 288 | **PASS** |
| vic20 | 124 416 | 15 016 | **PASS** |
| wswan | 32 256 | 11 673 | **PASS** |
| zx | 75 913 | 11 923 | **PASS** |

## Bugs reales resueltos para llegar a 35/35 PASS

Además de los 7 bugs previos (`tick > 30000`, BRR SNES, opciones N64, log VICE,
direcciones POKEY/GTIA en Atari 5200, `mstereo`/prescaler en Lynx y BIOS de
Saturn), se descubrieron y corrigieron 5 defectos reales en puertos y runner:

1. **Atari 7800 (sin render ni audio → PASS):** `plat_atari7800.c` definía una
   DLL Maria de solo 8 líneas de escaneo (ocultando casi toda la pantalla) y
   escribía `TIA_AUDC0 = 0x0A` con períodos sin acotar a 5 bits. Se reconstruyó
   la DLL NTSC completa de 64 líneas con Display Lists constantes en ROM (0 B
   de RAM extra) y se corrigió `TIA_AUDC0 = 0x04` + fórmula de 5 bits (`1..31`).
2. **VIC-20 (cuelgue y silencio → PASS):** cuatro bugs encadenados:
   (a) `vic20-game.cfg` carecía de relleno `STUBRAM` entre `$120D` y `$2000`;
   (b) `VIC.addr` era `0x4E` en lugar de `0xCE` (pantalla `$1000`, charset
   `$1800`); (c) `plat_vic20.c` no activaba el bit 7 de habilitación (`0x80`)
   en los registros de voz del VIC-I y el período quedaba saturado; (d) el core
   `vice_xvic` arrancaba sin expansión de RAM (`vice_vic20_memory_expansions = 24kB`).
3. **Intellivision (silencio → PASS):** `nano_intv.s` escribía en `$01F0/$01F1`
   como par registro/dato estilo AY-3-8910 en lugar de los registros directos
   del AY-3-8914 (`$01F0` período lo, `$01F4` hi, `$01F8` enable `0x3E`,
   `$01FB` volumen). Además el HUD de `main.maco` se adaptó a 20 columnas para
   ajustarse a BACKTAB y caber en 4 KiB exactos.
4. **Dreamcast (cuelgue en `flycast` → PASS):** `tools/console_hw_headless.c`
   sobrescribía `cb->context_reset` de Flycast en lugar de conservarlo e
   invocarlo tras crear el contexto OpenGL/FBO, provocando desreferencia nula.
   Ahora crea un FBO real, conserva y llama `context_reset`/`context_destroy`,
   fuerza intérprete SH4 estable y captura el frame real del juego (`320×240`,
   `Game ID [T-MACO]`, 17 colores y pico de audio 32 768).
5. **ZX Spectrum (tick de audio faltante → PASS):** `plat_zx.c` no llamaba a
   `audio_tick()` antes de `beeper_frame()` en `plat_end_frame()`, impidiendo
   avanzar música/SFX de forma consistente.
6. **Nintendo DS (frame congelado / HUD invisible / audio cortado → PASS):**
   el backend ya no bloquea el loop esperando `VCOUNT` dentro de la llamada de
   frame, que algunos cores libretro no avanzan; el HUD BGR555 ahora activa el
   bit de opacidad. `soundPreparePcm` usa las 512 palabras completas del bloque
   mono, no la mitad. La IDE prefiere NooDS para ROMs homebrew cuando está
   disponible; RetroArch y
   Dolphin reciben un override temporal que evita pausar al perder el foco. La
   batería verifica movimiento entre los frames 40 y 240.

## Cómo reproducir

```powershell
# Regenerar recursos y ejecutar la batería completa (35 ports)
python examples/test/test_battery/make_assets.py
python tools/test_battery.py --workers 1

# Subconjunto de ports
python tools/test_battery.py --ports gba,nes,ps1,dreamcast,vic20,intv,atari7800
python tools/test_battery.py --ports nds
```

Nota: Saturn comparte recursos temporales si se compila en paralelo con PS1;
ejecute con `--workers 1` para una corrida determinista de los 35 ports.
El informe en máquina queda en `build/exports/battery-validation/report.json` y
`report.md`, con las capturas `<port>.ppm` y `<port>.wav`.
