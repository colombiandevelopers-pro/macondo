# Starlight Pinball

Recreación jugable de **Pinball (NES, 1984)** escrita en el lenguaje nativo `.maco` de **Macondo Game Engine** (compilación nativa AOT sin VM ni P-code en ROM), compatible con **Super Nintendo (`snes`)**, **Game Boy (`gb`)**, **Neo Geo Pocket Color (`ngpc`)**, **Sega Genesis/Mega Drive (`genesis`)**, **Game Boy Advance (`gba`)**, **Nintendo 64 (`n64`)** y **escritorio (`windows`/`.pcode`)**.

La partida usa **tres escenas conectadas** — mesa superior (A), mesa inferior con pasillo de lanzamiento (B) y fase bonus estilo *Breakout* (C) — en lugar de niveles por meta de puntos. En escritorio, SNES, Genesis y N64 se usan los mismos mapas Tiled y el mismo tileset de SNES (`table_*_snes.json` + `assets/snes/pinball_tiles.png`); GBA y las consolas de 160 px usan el conjunto estrecho.

## Controles

| Acción | Escritorio | SNES | Game Boy | NGPC | Genesis | GBA | N64 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Flipper izquierdo | `LEFT` o `A` | Cruceta izq. | Cruceta izq. | Cruceta izq. | Cruceta izq. | Cruceta izq. | Cruceta izq. |
| Flipper derecho | `RIGHT`, `D`, `SPACE`, `Z` o `X` | Cruceta der., `A` o `B` | Cruceta der., `A` o `B` | Cruceta der., `A` o `B` | Cruceta der., `A`, `B` o `C` | Cruceta der., `A` o `B`/Select | Cruceta der., `A`/`Z` o `B` |
| Cargar / soltar émbolo | Mantener y soltar `SPACE`/`Z` o `DOWN`/`S` | Mantener y soltar `A` o Abajo | Mantener y soltar `A` o Abajo | Mantener y soltar `A` o Abajo | Mantener y soltar `A` o Abajo | Mantener y soltar `A` o Abajo | Mantener y soltar `A`/`Z` o Abajo |
| Iniciar / reiniciar | `ENTER` (o `SPACE`/`Z` en título / game over) | `START` (o `A`) | `START` (o `A`) | `OPTION`/`START` (o `A`) | `START` (o `A`) | `START` (o `A`) | `START` (o `A`/`Z`) |
| Elegir Game A / Game B | `UP`/`W` y `DOWN`/`S` en el título | Arriba / Abajo | Arriba / Abajo | Arriba / Abajo | Arriba / Abajo | Arriba / Abajo | Arriba / Abajo |
| Mover plataforma bonus | `LEFT`/`A` y `RIGHT`/`D` | Izquierda / Derecha | Izquierda / Derecha | Izquierda / Derecha | Izquierda / Derecha | Izquierda / Derecha | Izquierda / Derecha |

- **Flippers**: el pivote está en el extremo ancho exterior; en reposo apuntan ~27° hacia abajo y al accionarse suben ~23° por encima de la horizontal (arco total ≈50°). La colisión usa una cápsula de 5 círculos solapados por flipper (desde pivote hasta punta) con rebote radial y lanzamiento fiable al accionar, incluyendo el barrido de la bola al girar.
- **Game A** usa gravedad `2` (bola más flotante); **Game B** usa gravedad `3` (más rápida y pesada).
- Se juega con **3 bolas**, puntuación máxima de **30.000** y **bola extra** única al alcanzar **20.000 puntos**. El récord se guarda con `save_var(high_score)`.

## Mecánicas

### Escena A — mesa superior

- **Carriles superiores** (500 / 1000 / 500): el lanzamiento desde el pasillo de B entra por el carril izquierdo si la potencia es `< 100`, por el central (1000 pts) si es `100..113`, o por el derecho si es `>= 114`. Con las 4 dianas caídas, cruzar un carril superior las rearma.
- **4 dianas de caída** (100 c/u; 1000 al completar las 4).
- **Contador superior izquierdo**: aumenta de 100 a 1000 pts por golpe.
- **4 luces laterales**: 100 pts por luz; al encender las 4 se otorgan 2000 pts y el contador vuelve a 100.
- **Bumper rosa** (100 pts) y **slingshots** laterales (10 pts).
- **Carril verde** (500 pts): activa las tres tragamonedas (`3`, `7`, `★`) y desactiva el poste de bloqueo. El blanco móvil `SlotTarget` detiene cada carril (100 pts):
  - `3-3-3`: 3330 pts y poste entre flippers durante 360 frames.
  - `7-7-7`: 7770 pts y poste durante 840 frames.
  - `★-★-★`: 10.000 pts, poste durante 9999 frames y **doble puntuación** en todos los premios.
- Al caer la bola por el fondo de la mesa superior pasa a la mesa inferior (B).

### Escena B — mesa inferior

- **Pasillo de lanzamiento**: mantener `FIRE`/`DOWN` carga el émbolo (`86..122`, +3 por frame) y al soltar se lanza la bola hacia los carriles superiores de A.
- **5 carriles de cartas**: 500 pts cada uno; completar las 5 otorga 5000 pts y levanta el **poste de bloqueo** entre los flippers (el carril verde lo cancela).
- **7 dianas** (100 c/u; 1000 al completar el banco): abren la **compuerta de salida** lateral. Al entrar la bola por la salida vuelve al pasillo de lanzamiento para un nuevo lanzamiento.
- **3 luces huevo → pollito**: cada rollover avanza su ciclo; al eclosionar los tres pollitos se otorgan 1000 pts y se activan los **topes** de las salidas laterales, que salvan la bola una vez por lado.
- **Agujero** de la parte superior: entra a la fase bonus (C).
- **Flippers** dobles y desagüe inferior: si la bola cae, se pierde una bola.
- Si la bola sube por los carriles de cartas y sale por el borde superior, regresa a la mesa superior (A).

### Escena C — fase bonus *Breakout* (rescate)

- **Plataforma móvil** controlada con izquierda/derecha: rebota la bola hacia arriba (impulso `-78`).
- **2 bumpers rosas** (100 pts).
- **Rejilla de 12 lámparas** (4 filas × 3 columnas, numeradas 1/2/3): cada golpe cambia su color (azul, rosa u oro) y da 100 pts. Cuando las 4 lámparas de una columna coinciden en color se otorgan 500 pts, se reduce en 1 la resistencia del suelo de esa columna, la columna se vuelve a mezclar (las lámparas se reinician en cada nueva entrada a la fase).
- **Suelo de 3 columnas** (3 golpes por columna): al agotarse el suelo de la columna donde camina la chica, ésta cae. Muévete con la plataforma para atraparla; una vez atrapada, llévala al borde izquierdo o derecho para ganar **10.000 pts** y restaurar los suelos. Si la chica cae fuera de la plataforma se pierde la bola. Al salir de la fase, el carril verde de A queda disponible de nuevo (`cd_green = 0`).
- La bola sale por el fondo o por las compuertas laterales y regresa a la mesa superior (A) por el *kicker* del agujero.

## Recursos y presupuestos de hardware

- **3 mapas Tiled** (`table_a_*`, `table_b_*`, `table_c_*`) con geometría distinta para pantallas anchas (`snes`/escritorio/`genesis`/`n64`, vista virtual 320×240; Genesis 320×224 con desplazamiento vertical de 16 px) y estrechas (`gb`/`ngpc` 160 px; `gba` 240×160 con el mapa estrecho desplazado 3 celdas = 48 px para centrarlo). Los archivos `table_*_snes.json` y `assets/snes/pinball_tiles.png` son compartidos por SNES, escritorio, Genesis y N64; GBA reutiliza los sprites/ tiles de NGPC con mapas propios `table_*_gba.json`.
- **Tileset canónico**: 49 GIDs de 16×16, 14 sprites estrechos, 4 sprites de punta de flipper y 27 sprites de celdas dinámicas para pantallas anchas. `make_assets.py` valida paletas por consola (≤15 colores por tile en SNES, ≤3 colores por sprite en GB/NGPC, ≤16 colores por paleta en Genesis/GBA) y el límite de tiles de fondo de SNES.
- **Variables globales**: exactamente 64 en `main.maco` (incluye 3 arreglos: `cell_art[24]`, `bonus_lamps[12]`, `floor_hp[3]` = 39 celdas, dentro del presupuesto de 64 de GB/NGPC/GBA/Genesis).
- **Entidades**: `Controller`, `Pinball`, `FlipperLeft`, `FlipperRight`, `Plunger`, `Bumper`, `SlotTarget`, `BonusPlayer`, `Lady`; en pantallas anchas se añaden 2 `FlipperTip` y las entidades `Cell` de cada celda dinámica (hasta 17 en la escena B; 27 entidades en total, dentro del límite de 32 de Genesis/N64 y del máximo de 8 entidades de las escenas estrechas en GB/NGPC/GBA). En GB/NGPC/GBA las celdas dinámicas se parchean sobre el mapa Tiled mediante `map_set` (overlay del motor).
- **Audio**: 7 pistas/efectos en `assets/audio/` en formato `.m8t` para los puertos de tonos y `.wav` PCM de 32 kHz generados por `make_assets.py` para N64 (el pipeline PCM de N64 exige WAV). GBA dispone de un solo canal de efecto de sonido en el motor nativo: todos los SFX comparten el tono `SFX_BUMPER` y el tema musical se reproduce aparte.
- **Render de escritorio**: `src/hal/hal_raylib.c` carga los JSON Tiled estáticos y el tileset PNG de SNES; los recursos se resuelven relativos al directorio del `.pcode`, por lo que se compila/ejecuta dentro del ejemplo o se copian `assets/` y `table_*_snes.json` junto al `.pcode`.

## Estructura del Proyecto

- `main.maco` — variables globales, entidades `Controller`, máquina de estados (título, juego, bola perdida, game over), HUD y título por plataforma (ancho, GB, GBA, NGPC).
- `config/platform_assets.maco` — IDs de assets, constantes de puntuación/física y declaraciones condicionales por consola.
- `config/layout.maco` — geometría generada de las escenas A/B/C para vista ancha, GBA y estrecha.
- `gameplay/01_common.maco` — tablas de celdas, puntuación con doble y bola extra, preparación de escenas, peticiones de transición y tragamonedas.
- `gameplay/02_physics.maco` — colisiones (bumpers y cápsula de flippers con rebote radial), slingshots, reglas de las escenas A y B, poste, topes y `step_ball`.
- `gameplay/03_bonus.maco` — lámparas, suelos y física de la escena C.
- `gameplay/04_entities.maco` — definición de entidades (`Pinball`, flippers, émbolo, bumpers, blanco de tragamonedas, celdas, plataforma bonus y chica).
- `make_assets.py` — generador reproducible de sprites, tilesets, mapas Tiled (`.json`/`.tsj`), `layout.maco` y audio `.m8t`/`.wav`.

## Regenerar Assets y Compilar

```powershell
# Regenerar sprites, tilesets, mapas Tiled, layout y audio (.m8t y .wav)
python examples/hard/starlight_pinball/make_assets.py

# Escritorio: compilar el P-code dentro del ejemplo para que resuelva assets/ y table_*_snes.json
.\macoc.exe examples/hard/starlight_pinball/main.maco examples/hard/starlight_pinball/main.pcode
.\macorun.exe examples/hard/starlight_pinball/main.pcode

# Super Nintendo (.sfc)
.\macoc.exe --port snes examples/hard/starlight_pinball/main.maco build/exports/starlight_pinball.sfc

# Game Boy (.gb, build MBC5 bancado; tarda unos minutos)
.\macoc.exe --port gb examples/hard/starlight_pinball/main.maco build/exports/starlight_pinball.gb

# Neo Geo Pocket Color (.ngc)
.\macoc.exe --port ngpc examples/hard/starlight_pinball/main.maco build/exports/starlight_pinball.ngc

# Sega Genesis / Mega Drive (.md)
.\macoc.exe --port genesis examples/hard/starlight_pinball/main.maco build/exports/starlight_pinball.md

# Game Boy Advance (.gba)
.\macoc.exe --port gba examples/hard/starlight_pinball/main.maco build/exports/starlight_pinball.gba

# Nintendo 64 (.z64)
.\macoc.exe --port n64 examples/hard/starlight_pinball/main.maco build/exports/starlight_pinball.z64
```

## Pruebas de Render con Libretro

```powershell
# SNES: título
python tools/run_libretro_frame.py C:/RetroArch-Win64/cores/snes9x_libretro.dll build/exports/starlight_pinball.sfc "$env:TEMP\snes_title.ppm" --frames 100 --system-dir C:/RetroArch-Win64/system

# Game Boy: gambatte muestra primero el logo de arranque (~220 frames)
python tools/run_libretro_frame.py C:/RetroArch-Win64/cores/gambatte_libretro.dll build/exports/starlight_pinball.gb "$env:TEMP\gb_title.ppm" --frames 420 --system-dir C:/RetroArch-Win64/system

# Neo Geo Pocket Color: título
python tools/run_libretro_frame.py C:/RetroArch-Win64/cores/mednafen_ngp_libretro.dll build/exports/starlight_pinball.ngc "$env:TEMP\ngpc_title.ppm" --frames 40 --system-dir C:/RetroArch-Win64/system

# Genesis: título y partida
python tools/run_libretro_frame.py C:/RetroArch-Win64/cores/genesis_plus_gx_libretro.dll build/exports/starlight_pinball.md "$env:TEMP\genesis_title.ppm" --frames 120 --system-dir C:/RetroArch-Win64/system

# GBA: mgba (el logo de arranque dura ~250 frames)
python tools/run_libretro_frame.py C:/RetroArch-Win64/cores/mgba_libretro.dll build/exports/starlight_pinball.gba "$env:TEMP\gba_title.ppm" --frames 350 --system-dir C:/RetroArch-Win64/system

# N64: título
python tools/run_libretro_frame.py C:/RetroArch-Win64/cores/parallel_n64_libretro.dll build/exports/starlight_pinball.z64 "$env:TEMP\n64_title.ppm" --frames 200 --system-dir C:/RetroArch-Win64/system
```
