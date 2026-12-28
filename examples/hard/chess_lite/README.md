# CHESS LITE

Ajedrez ligero para consolas de 8 y 16 bits y escritorio, escrito en Macondo y
basado en el motor C optimizado adjunto `engine/nes_chess_engine.c` (negamax
iterativo, poda alfa-beta, búsqueda de quietud, tablero 0x88, evaluación
incremental material + PST).

La versión jugable es un port fiel del motor a `.maco` (`engine/chess_engine.maco`)
que respeta el presupuesto de RAM/arreglos de las consolas de 8 bits y reparte la
búsqueda entre frames para poder animar el indicador de "pensando".

## Controles

| Pantalla | D-Pad | FIRE (A / Espacio) | ENTER (START / OPTION) |
|---|---|---|---|
| Menú principal | Arriba/abajo: elige fila; izquierda/derecha: cambia modo o dificultad | Cambia el ajuste enfocado / inicia partida en START GAME | Cambia el ajuste enfocado / inicia partida en START GAME |
| Partida (turno humano) | Mueve el cursor por el tablero | Selecciona pieza / confirma destino | Cancela la partida y vuelve al menú |
| Partida (CPU pensando) | — | — | Cancela la búsqueda y vuelve al menú |
| Fin de partida | — | Vuelve al menú | Vuelve al menú |

En Game Boy, `FIRE` corresponde a A/B y `ENTER` a START/SELECT (mapeo estándar
del puerto `gb` de Macondo). En MSX, SG-1000, ColecoVision, Master System, Game
Gear, WonderSwan y Commodore 64, el botón A del joystick/pad actúa como `FIRE`
(selecciona y confirma jugadas); en C64 el disparo del joystick también sirve
para navegar el menú. En SG-1000 ambos botones del mando actúan como `FIRE` para
que cualquier botón sea utilizable en partida.

## Menú principal y modos

El menú principal es una lista vertical despejada con tres filas:

- **GAME MODE**: `PLAYER VS CPU` (el jugador controla las blancas; la CPU juega
  las negras) o `CPU VS CPU` (la CPU juega ambos bandos).
- **DIFFICULTY**: `EASY`, `MEDIUM` o `HARD`.
- **START GAME**: inicia la partida con el modo y nivel activos.

La fila enfocada se resalta entre guiones (`- ... -`). Arriba/abajo cambia la
fila, izquierda/derecha (o FIRE/ENTER en las filas de ajuste) cambia el valor, y
FIRE/ENTER sobre `START GAME` inicia la partida. La línea inferior muestra la
ayuda contextual (`LEFT/RIGHT: CHANGE` o `FIRE/ENTER: START`).

Mientras la CPU busca su jugada se muestra `CPU THINKING` y un spinner animado
de 4 fotogramas (`think1..think4.bmp`) junto a la barra de estado. La búsqueda se
reanuda cada frame hasta completar la jugada o alcanzar el límite de nodos del
nivel.

## Dificultad y motor

| Nivel | Profundidad base | Límite de iteraciones (8 bits / 16 bits / escritorio) |
|---|---:|---|
| EASY | 1 ply + quietud | 500 / 900 / 120 |
| MEDIUM | 2 ply + quietud | 1800 / 4000 / 350 |
| HARD | 3 ply + quietud | 4500 / 12000 / 800 |

- `MAX_PLY = 5`: permite profundidad 3 con 1 ply de capturas en HARD, 2 plies
  de capturas en MEDIUM y 3 en EASY (el último ply solo evalúa `stand-pat`). El
  motor C original usaba `MAX_PLY = 8`; el presupuesto de 64 celdas de arreglo
  de los puertos de 8 bits obliga a empaquetar el tablero y la pila.
- **Tablero**: 64 casillas en 32 celdas `int16` (código de pieza de 4 bits por
  casilla).
- **Pila de búsqueda**: 5 plies × 6 celdas `int16` = 30 celdas. Cada ply guarda
  `alpha`, `beta`, `best`, estado del generador (`sq`, `dir_idx`, `phase`,
  `target`) y el registro de deshacer del movimiento entrante (`from`, `to`,
  pieza capturada y pieza movida). Total: 62 de 64 celdas disponibles.
- **Evaluación**: valores material del motor C (100/320/330/500/900/20000) y la
  misma tabla PST de 64 posiciones, calculada aritméticamente para no gastar RAM.
- **Generación de movimientos**: mismo generador con estado (`next_move`), con
  capturas primero, avance doble de peón, promoción automática a dama y captura
  al rey como jugada de mate.
- **Búsqueda reanudable**: `search_step` ejecuta una iteración del bucle
  iterativo; `search_run` consume un presupuesto de iteraciones por frame. El
  tablero real se restaura al final de cada frame de búsqueda y se vuelve a
  aplicar al reanudar (usando los registros de deshacer de `st[]`), de modo que
  el renderizador nunca ve posiciones temporales de la búsqueda; al terminar o
  cancelar también queda siempre en la posición raíz.
- **Límites heredados del motor C**: no hay enroque, captura al paso ni
  validación de jaque; el rey puede ser capturado (gana quien captura al rey) y
  los peones promocionan siempre a dama. Si el bando no tiene jugadas se declara
  tablas por ahogado.
- En escritorio el evento `ON_UPDATE` de la VM se interrumpe a las 40 000
  instrucciones; por eso el presupuesto es de 2 iteraciones por frame y los
  límites de nodos son menores. En AOT nativo no existe esa interrupción.

## Condicionales de plataforma y recursos escalados

Los scripts `main.maco`, `config/config.maco`, `modules/game.maco` y
`modules/game_view.maco` usan `#if` de Macondo para seleccionar recursos y
estrategia de render por familia de consola:

| Familia | Condición | Sprites / tiles | Tablero | Audio |
|---|---|---|---|---|
| Game Boy | `MACONDO_GB` | `assets/gb/` (3 tonos + transparencia por tile 8×8), `assets/gb/board_tiles.png` monocromo | Overlay de mapa Tiled (`map_set`) | `.m8t` |
| GBC / Neo Geo Pocket Color | `MACONDO_GBC \|\| MACONDO_NGPC` | `assets/4c/` (3 colores opacos + transparencia), `assets/4c/board_tiles.png` | Overlay de mapa Tiled (`map_set`) | `.m8t` |
| NES / SMS / GG / MSX / SG-1000 / ColecoVision / WonderSwan | `CHESS_TILE_MODE == 1` | `assets/` UI color + `assets/board_tiles.png` | Overlay de mapa Tiled (`map_set`) | `.m8t` |
| Commodore 64 | `MACONDO_C64` (`CHESS_TILE_MODE == 1`) | `assets/` UI color + `assets/c64/board_tiles.png` (2 colores: negro + 1 color por celda) | Overlay de mapa Tiled (`map_set`) sobre fondo negro | `.m8t` |
| GBA / Genesis / SNES / PCE y resto AOT | `CHESS_TILE_MODE == 0` | `assets/` sprites 16×16 de piezas + UI, `assets/board_tiles.png` | Tablero Tiled estático + piezas como sprites (`draw_sprite`) | `.m8t` |
| Escritorio / 32 bits | `else` | `assets/` sprites color | Fondo bitmap `assets/desktop/board_bg.bmp` + piezas como sprites | `.wav` |

- Las piezas en modo tile-overlay se dibujan en el mapa base con 26 tiles
  (casillas claras/oscuras vacías y 24 variantes pieza×color de casilla). El
  cursor, la marca de selección, la flecha del menú y el spinner son sprites
  hardware de 16×16.
- En modo sprite (16 bits/escritorio) el mapa base solo contiene las casillas
  vacías y las 32 piezas se dibujan cada frame con `draw_sprite`.
- **Layout responsive (UX/HUD)**: `config/config.maco` deriva la geometría del
  tablero de `examples/common/responsive_ui.maco` (`MACO_UI_W/H`, `HUD_*`,
  `MACO_UI_CHAR_*`, `MACO_UI_HUD_STEP`). El tablero de 8×8 celdas de 16 px
  (128×128) se centra horizontalmente y se centra verticalmente en la banda de
  juego bajo el HUD, ajustado a la rejilla de celdas de 16 px. `BOARD_TX/TY` y
  `make_assets.py` comparten la misma fórmula, que genera el mapa Tiled (o el
  fondo de escritorio) y las coordenadas de sprites de cada target:
  - **Escritorio (320×240)**: tablero en celdas (6..13, 4..11) = rect
    x 96..224, y 64..192; HUD en filas 0 y 16; piezas en `BPX=104, BPY=72`.
  - **NES (256×240)**: tablero centrado en celdas (4..11, 4..11) =
    x 64..192, y 64..192, debajo del HUD en filas 1-2 (overscan superior) y
    dentro del área visible 8..232; cursor/selección en `BPX=72, BPY=72`.
  - **SNES**: como el mapa usa `snes_unscaled`, el runtime nativo trabaja en
    coordenadas 1:1 de 256×224; `config.maco` remapea los macros `MACO_UI_*` de
    SNES a esa vista compacta (texto 8×8, 32×28, HUD en filas 0-1) y el tablero
    queda en celdas (4..11, 3..10) = x 64..192, y 48..176, con HUD superior y
    spinner arriba a la derecha (`BPX=72, BPY=56`).
  - **GBA**: mapa `board_map_gba.json` en celdas (3..9, 6..13) =
    x 48..176, y 16..144; **Genesis/Sega CD**: `board_map_genesis.json` en
    celdas (6..13, 4..11), que con `MACO_CAM_Y=16` queda en pantalla en
    x 96..224, y 48..176; **PCE**: `board_map_pce.json` en celdas (4..11, 4..11),
    con cámara 16 queda en x 64..192, y 48..176. El mapa por defecto
    (`board_map.json`) usa celdas (6..13, 4..11).
  - **SMS / MSX / SG-1000 / ColecoVision**: `board_map_sms.json` /
    `board_map_tms.json` en celdas (4..11, 5..12); con cámara 48 queda en
    pantalla en x 64..192, y 32..160. **GB/GBC/GG/NGPC/WonderSwan** conservan
    su rejilla de 160/224 px con el tablero justo bajo el HUD, y **C64/C128/
    MEGA65** mantienen su playfield de caracteres con origen de sprite propio.
- El escritorio no tiene renderizador Tiled genérico: usa `board_bg.bmp` como
  fondo (tablero centrado en x 96..224, y 64..192) y las mismas 32 piezas como
  sprites.
- En **SMS** (`plat_gbdk` pliega las filas de texto >= 48 sobre la banda HUD
  de 0..5), el menú usa automáticamente el layout compacto de seis filas para
  no solapar líneas.
- `CHESS_TILE_MODE`, los recursos y el mapa Tiled se eligen en tiempo de
  compilación; las ramas inactivas no se empaquetan.

## Recursos

Generar todos los recursos originales (sprites, tiles, mapas Tiled y sonido):

```powershell
python examples/hard/chess_lite/make_assets.py
```

Salidas principales:

- `assets/*.bmp`, `assets/gb/*.bmp`, `assets/4c/*.bmp`: 19 sprites 16×16 por
  variante (12 piezas, cursor, flecha, marca y 4 fotogramas de spinner).
- `assets/board_tiles.png`, `assets/gb/board_tiles.png`,
  `assets/4c/board_tiles.png`: hoja de 26 tiles de 16×16;
  `assets/c64/board_tiles.png` es la variante de 2 colores para VIC-II.
- `assets/maps/board_tiles*.tsj` y `assets/maps/board_map*.json`: mapas Tiled 40×15
  generados con la posición responsive del tablero (`board_map.json`,
  `board_map_gb.json`, `board_map_4c.json`, `board_map_nes.json`,
  `board_map_snes.json`, `board_map_sms.json`, `board_map_tms.json`,
  `board_map_wswan.json`, `board_map_c64.json`, `board_map_gba.json`,
  `board_map_genesis.json` y `board_map_pce.json`); `board_map_snes.json` pide
  rasterizado sin escalar (`snes_unscaled`).
- `assets/desktop/board_bg.bmp`: fondo 320×240 con el tablero centrado en
  x 96..224, y 64..192 para escritorio.
- `assets/move.m8t` y `assets/move.wav`: sonido de jugada.

## Compilar

Desde la raíz del repositorio (Windows):

```powershell
# Escritorio (P-code + VM y ejecutable nativo)
.\macoc.exe examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.pcode
.\macorun.exe build\chess_lite\chess_lite.pcode
.\macoc.exe --port windows examples\hard\chess_lite\main.maco build\chess_lite\chess_lite_win.exe

# 8 bits
.\macoc.exe --port gb   examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.gb
.\macoc.exe --port gbc  examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.gbc
.\macoc.exe --port nes  examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.nes
.\macoc.exe --port ngpc examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.ngc
.\macoc.exe --port sms    examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.sms
.\macoc.exe --port gg     examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.gg
.\macoc.exe --port msx    examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.rom
.\macoc.exe --port sg1000 examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.sg
.\macoc.exe --port coleco examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.col
.\macoc.exe --port c64    examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.prg
.\macoc.exe --port wswan  examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.ws

# 16 bits
.\macoc.exe --port gba     examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.gba
.\macoc.exe --port genesis examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.bin
.\macoc.exe --port snes    examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.sfc
.\macoc.exe --port pce     examples\hard\chess_lite\main.maco build\chess_lite\chess_lite.pce
```

Notas:

- NES usa el perfil automático MMC3 con código bancarizado porque el runtime
  más el motor no caben en NROM; el build imprime los bytes usados de cada
  ventana.
- La compilación de Game Boy con GBDK/SDCC usa `--max-allocs-per-node25000` y
  tarda varios minutos (dos pasadas de `lcc`/SDCC) en este entorno; es normal.
- La exportación a NGPC usa el soporte de overlay de mapas añadido al runtime
  (`map_set` sobre el mapa Tiled precargado, con tabla de parches compacta).
- NES/GB/NGPC/GBC/SMS/GG/MSX/SG-1000/ColecoVision/C64/WonderSwan usan overlay
  de mapa para las piezas: el tileset completo (26 tiles de tablero) se empaqueta
  y `map_set` actualiza solo la casilla movida; el cursor, la selección y el
  spinner son sprites hardware. En MSX el `crt0.s` replica el slot de cartucho
  de la página 1 en la página 2 para que C-BIOS y MSX reales vean el código por
  encima de `$7FFF`; en C64 el tablero usa la hoja de 2 colores `assets/c64/`.

## Archivos

| Archivo | Contenido |
|---|---|
| `main.maco` | Declaraciones `ASSET` por plataforma, `ENTITY Game` (entrada, menú, turnos) y `WORLD`. |
| `config/config.maco` | Constantes del motor, IDs de recursos, geometría, layouts por plataforma y presupuestos de búsqueda. |
| `modules/state.maco` | Variables globales de UI y estado de partida. |
| `modules/menu_view.maco` | Dibujo del menú (textos, marcas de modo/dificultad y cursor), incluido en `ON_UPDATE`. |
| `modules/game_view.maco` | Dibujo de la partida (HUD, piezas sprite, cursor, selección y spinner), incluido en `ON_UPDATE`. |
| `modules/game.maco` | Flujo de partida, sincronización del mapa, inicio/cancelación y commit de jugadas. |
| `engine/chess_engine.maco` | Port del motor C: tablero empaquetado, evaluación, generador, make/unmake y búsqueda reanudable. |
| `engine/nes_chess_engine.c` | Copia del motor C optimizado adjunto, como referencia. |
| `make_assets.py` | Generador de sprites, tiles, mapas Tiled, fondo de escritorio y audio. |
| `assets/` (`assets/maps/`) | Recursos escalados (`assets/gb`, `assets/4c`, `assets/c64`, `assets/desktop`), hojas de tiles y mapas Tiled con los desplazamientos por consola. |

## Verificación realizada

- **Escritorio (VM headless)**: prueba de integración del motor (búsqueda MEDIUM
  y HARD restauran tablero y evaluación; la jugada devuelta es legal) y prueba
  del juego (navegación de menú, selección de CPU vs CPU, dificultad HARD,
  estado `CPU THINKING`, jugada de CPU, cancelación con ENTER, e2-e4 del jugador
  y respuesta de la CPU en EASY).
- **ROMs nativas generadas**: GB, NES (MMC3 code-banked), NGPC, GBA, Genesis,
  SNES, PC Engine, SMS, GG, MSX, SG-1000, ColecoVision, Commodore 64 y
  WonderSwan. Los recursos escalados se empaquetan según la rama `#if` activa.
- **Verificación visual**: menú y partida CPU vs CPU (EASY, con spinner
  `CPU THINKING`, tablero completo y piezas) capturados con RetroArch
  (gambatte, fceumm, mednafen_ngp, mgba, genesis_plus_gx, snes9x,
  mednafen_pce_fast, gearsystem, gearcoleco, bluemsx, vice_x64 y
  mednafen_wswan) y con el ejecutable de escritorio (`PrintWindow` /
  captura de cliente). En MSX, SG-1000, ColecoVision, SMS, GG, Commodore 64 y
  WonderSwan se comprobó el menú, el tablero centrado con piezas, la selección
  de piezas y el movimiento del jugador con respuesta de la CPU.
- **Layout responsive verificado tras el rediseño**: capturas de partida en
  NES (256×240), SNES (256×224, tablero 1:1 con HUD superior), escritorio
  (320×240), GBA (240×160), Genesis (320×224), PC Engine (256×224) y menú
  compacto en SMS (256×192); todos muestran el tablero centrado bajo el HUD
  dentro del área visible. El pcode preprocesa/compila para GB, GBC, NES, NGPC,
  SMS, GG, MSX, SG-1000, ColecoVision, C64, WonderSwan, GBA, Genesis, SNES,
  PCE y escritorio.
- No se ha probado hardware físico ni se ha medido Elo; los puertos de consola
  de Macondo siguen siendo exportaciones nativas experimentales en su mayoría.
