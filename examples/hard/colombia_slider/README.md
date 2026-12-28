# Colombia Slider (`examples/hard/colombia_slider`)

Juego original de puzle deslizante (**Slider / 15-Puzzle**) con **10 niveles** basados en paisajes icónicos de **Colombia** ilustrados en **pixel-art estilo anime con paleta unificada de 13 colores**. Escrito íntegramente en `.maco` nativo para **Macondo Game Engine** (compilación AOT sin VM ni P-code en ROM) y compilable para **Escritorio**, **Super Nintendo (`snes`)**, **Game Boy (`gb`)**, **Neo Geo Pocket Color (`ngpc`)**, **GameCube (`gamecube`)** y **MS-DOS (`msdos`)**.

## Controles

| Acción | Escritorio (`macorun` / Windows) | SNES | Game Boy | NGPC |
| --- | --- | --- | --- | --- |
| Mover cursor / elegir destino | Flechas o `WASD` | Cruceta | Cruceta | Cruceta / stick |
| Deslizar pieza / iniciar / continuar | `Espacio` o `Z` (`FIRE`) | `A` | `A` | `A` |
| Ver foto completa de referencia (mantener en juego) | `X` (`ESC`) | `B` | `B` | `B` |
| Cambiar dificultad `3x3 Fácil` / `4x4 Clásico` (en selector) | `X` (`ESC`) | `B` | `B` | `B` |
| Volver al selector de destinos (en juego) | `Enter` (`ENTER`) | `Start` | `Start` | `Option` |
| Confirmar en menú / galería | `Enter` o `Espacio` | `Start` o `A` | `Start` o `A` | `Option` o `A` |

> **Nota de escritorio:** En Macondo, la tecla `X` corresponde al botón secundario `ESC` (`B` en consolas), ya que la tecla física `Esc` cierra la ventana de escritorio.

## Los 10 destinos turísticos de Colombia

| Nivel | Destino | Región | Descripción anime pixel-art |
| --- | --- | --- | --- |
| 1 | `Caño Cristales` | Meta | Río de los cinco colores (magenta, oro, naranja, cian y lima) con rocas y macarenia |
| 2 | `Piedra del Peñol` | Antioquia | Monolito gigante de granito con escalera en zigzag y torre mirador sobre el embalse |
| 3 | `Valle de Cocora` | Quindío | Palmas de cera altísimas entre neblina y montañas verdes andinas |
| 4 | `Ciudad Amurallada` | Cartagena | Balcones coloniales con buganvillas, muralla de piedra, garita y atardecer caribeño |
| 5 | `Desierto de la Tatacoa` | Huila | Cañones rojizos y ocres, cactus y Vía Láctea bajo cielo estrellado y luna creciente |
| 6 | `Ciudad Perdida` | Sierra Nevada | Terrazas circulares ancestrales tayrona, escalinata de piedra y cascada selvática |
| 7 | `Santuario de Las Lajas` | Nariño | Basílica neogótica blanca y puente de arcos sobre el cañón del río Guáitara |
| 8 | `Punta Gallinas` | La Guajira | Dunas doradas de Taroa encontrándose con las olas turquesa del Caribe |
| 9 | `Nevado del Ruiz` | Caldas / Tolima | Cumbre volcánica nevada con columna de vapor y frailejones al amanecer |
| 10 | `Barichara` | Santander | Calles empedradas, techos de teja de barro, torre colonial y cañón del Suárez |

Todos los tableros iniciales (`3x3` y `4x4`) están generados mediante pasos válidos inversos y validados matemáticamente por paridad de inversiones para garantizar resolubilidad del 100%. El progreso desbloqueado (`unlocked_level`) se persiste mediante `save_var` y `restore_var`.

## Arquitectura multiplataforma y presupuestos de hardware

- **Entidades simultáneas (máximo 4 ≤ 8 en GB/NGPC, 32 en SNES, 4096 en escritorio):**
  - `PlatformGuard` (blueprint 0 reservado, nunca se instancia)
  - `TileCursor` (1 entidad: máquina de estados, HUD dinámico, entrada, marco selector de 4 esquinas)
  - `SlidingPiece` (1 entidad: animación de deslizamiento de 4 frames antes de fijar la ficha)
  - `SparkleFX` (2 entidades: destellos orbitales en la revelación limpia y la galería final)
- **Arreglos estáticos:**
  - En GB y NGPC: `board[16]` + `goal_board[16]` + `best_moves[10]` + `shown_board[16]` = **58 celdas** (`≤ 64` máximo de 8-bit).
  - En SNES: añade tablas empaquetadas de tiles de 14 bits (`snes_lvl4[320]` + `snes_lvl3[180]` = 500 celdas; total **558 ≤ 4096**).
- **Renderizado adaptado por `#if`:**
  - **Escritorio (`320x240`):** Lienzo completo de **`192x192` px** (`OFFSET_X = 32, OFFSET_Y = 32`, `48x48` en `4x4` y `64x64` en `3x3`) mediante `map_create`/`map_set` sobre el atlas unificado `desktop_tiles.png` (13 colores anime).
  - **Super Nintendo (`256x224`):** Marco de galería de **`192x192` px** en BG1 (`assets/maps/frame_snes.json`, `snes_unscaled`) con puzle continuo de sprites OAM `16x16` (`128x128` en `4x4` = 60 sprites, `96x96` en `3x3` = 32 sprites, muy por debajo del límite hardware de 128 OAM y 96 assets totales de `macoc`). `assets/snes/lvl_01..10.png` también exporta los 10 paisajes completos a `192x192` cuantizados por bloques `16x16` a máximo 4 colores/bloque.
  - **Game Boy (`160x144`):** Lienzo de **`128x128` px** alineado a la banda fija de HUD de 16 px (`OFFSET_X = 16`, mundo `OFFSET_Y = 112` → pantalla `y = 16..144`), usando parcheo `map_set` de 64 celdas exactas y tileset 2bpp monocromático DMG con dithering ordenado Bayer `4x4` (130 tiles `8x8` únicos de fondo; total VRAM `≤ 225/256`).
  - **Neo Geo Pocket Color (`160x152`):** Lienzo de **`128x128` px** (`OFFSET_X = 16`, mundo `OFFSET_Y = 112` → pantalla `y = 24..152`), tileset 2bpp color (`60` metatiles, `192` tiles `8x8` únicos `<< 512` Character RAM) y máximo 4 sprites simultáneos (`≤ 8`).
  - **GameCube y MS-DOS (`320x240`):** Usan la misma vista 1:1 de sprites `16x16` que PS1 (`128x128` en `4x4` = 60 sprites, `96x96` en `3x3` = 32 sprites) con el marco de galería de 160x160 (`frame_ps1.json`, anillo en columnas 5..14 y filas 2..11) y `frame_tiles.png`. El HUD y los prompts se derivan de `examples/common/responsive_ui.maco` (`MACO_UI_*`): en `320x240` (modo *roomy*, sin compactar) las filas de texto quedan en `y = 0, 16, 32`, el tablero `4x4` en `x = 96, y = 48` (`3x3` en `x = 112, y = 64`, centrado con 16 px de margen) y el prompt inferior en `y = 232`, sin solapes con el marco. El test `tools/test_responsive_ui.py` valida estas posiciones y el mapa para ambos puertos.
- **Audio chiptune (`.m8t`):** `slide.m8t` (deslizamiento seco), `bump.m8t` (bloqueo), `win.m8t` (fanfarria) y `bgm_colombia.m8t` (loop andino). En SNES/escritorio suenan los cuatro archivos; en GB/NGPC el runtime nativo de un canal SFX reproduce `slide.m8t` y la melodía `bgm_colombia.m8t`.

## Estructura del proyecto

- `main.maco` — Punto de entrada, variables globales, arreglos estáticos e inicialización de `WORLD`.
- `config/platform_assets.maco` — Constantes de tablero, presupuestos y declaraciones condicionales `ASSET` por plataforma (`gb`, `ngpc`, `snes` y escritorio).
- `data/colombia_destinations.maco` — Semillas iniciales verificadas (`3x3` y `4x4`) y tablas compactas de tiles para los 10 paisajes (generado por el script de arte).
- `gameplay/01_puzzle_logic.maco` — Lógica de `board[16]`, búsqueda de hueco, barajado válido inverso, validación de victoria, persistencia y renderizado condicional.
- `gameplay/02_cursor_and_slide.maco` — Entidades `PlatformGuard`, `TileCursor`, `SlidingPiece` y `SparkleFX`, junto con el HUD y vista previa de referencia.
- `tools/generate_colombia_slider_assets.py` — Generador Python (Pillow/NumPy con respaldo stdlib automático) de los 10 paisajes anime para las 4 plataformas, tilesets, mapas Tiled JSON/TSJ, audios `.m8t` y tablas `.maco`.
- `README.md` — Esta guía.

## Arte compuesto por tiles (8x8)

Los 10 paisajes se componen en `tools/colombia_art.py` como rejillas `8x8` de tiles nombrados de `16x16` (cada tile son cuatro sellos de `8x8`). Como la imagen se construye **a partir del mismo diccionario** que empaqueta cada consola, el mapeo es exacto: no hay aproximación de pinturas con unos pocos tiles. Esto mantiene el mismo aspecto en Escritorio, SNES, GB y NGPC, y cada tablero `4x4` usa 16 metatiles distintos (9 en `3x3`).

## Comandos de compilación y ejecución

Ejecuta todos los comandos desde la raíz del repositorio:

```powershell
# (Opcional) Regenerar arte, mapas Tiled, audios .m8t y tablas de niveles
python examples/hard/colombia_slider/tools/generate_colombia_slider_assets.py

# Escritorio (P-code + ejecución con macorun)
.\macoc.exe examples/hard/colombia_slider/main.maco
.\macorun.exe examples/hard/colombia_slider/main.pcode

# Escritorio (ejecutable embebido de Windows)
.\macoc.exe --port windows examples/hard/colombia_slider/main.maco build/exports/colombia_slider.exe

# Super Nintendo (SNES)
.\macoc.exe --port snes examples/hard/colombia_slider/main.maco build/exports/colombia_slider.sfc

# Game Boy (GB)
.\macoc.exe --port gb examples/hard/colombia_slider/main.maco build/exports/colombia_slider.gb

# Neo Geo Pocket Color (NGPC)
.\macoc.exe --port ngpc examples/hard/colombia_slider/main.maco build/exports/colombia_slider.ngc

# GameCube (DOL con devkitPPC + libogc)
.\macoc.exe --port gamecube examples/hard/colombia_slider/main.maco build/exports/colombia_slider_gc.dol

# MS-DOS (EXE DJGPP + Allegro 4; genera también msdos.mac junto al ejecutable)
.\macoc.exe --port msdos examples/hard/colombia_slider/main.maco build/exports/colombia_slider_dos.exe
```
